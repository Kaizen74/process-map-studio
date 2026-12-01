"""S2 in spine mode (PRD §3.21, R2b; DECISIONS 122, 124): the checked claims fitted to the locked
common steps instead of grouped into steps Claude invents.

One call (the reading model) says which common step each checked claim describes (`S2_fit`). Then,
with no AI:
- every common step at least one claim fits becomes a map step: its name, kind and code (the step's
  stable key is `spine:<id>`, the key its code was given under, so it keeps that code);
- its lane comes from the roles its claims name (activity: who does it; approval: who approves;
  decision: who decides), matched to the role list only; a role phrase that is no lane's name or
  other name leaves the step without a lane and is listed once for Eric (R1d);
- a common step no claim fits is not drawn ("No evidence yet");
- claims that fit no step are grouped by the source section they come from as candidates for Eric.
After S4, `apply_stages` makes the stages the map's phases.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction
from app.config import AppConfig
from app.db import session_scope
from app.domain import ai_schemas
from app.domain.enums import Provenance
from app.domain.graph import ElementRecord, PhaseRecord
from app.domain.models import AiCallRecord, NameReplacement, RoleView
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.spine import StageView
from app.pipeline import s2_canonicalise as s2
from app.pipeline.context import AiContext, ai_failure, calls_in, format_failure, record_calls
from app.repositories import elements as map_repo
from app.repositories import engagements as engagements_repo
from app.repositories import outline as outline_repo
from app.repositories import role_list as role_list_repo
from app.repositories import spine as spine_repo
from app.repositories import spine_candidates as candidates_repo
from app.repositories import versions as versions_repo
from app.services import ai_service, grounding, prompts

Sessions = sessionmaker[Session]

STAGE_ID = "S2_fit"
NONE = "none"
KEY_PREFIX = "spine:"  # the code register key of a common step (DECISIONS 118)
FORMAT_FAILED = (
    "Claude's answer for 'Matching facts to the common steps' didn't match the expected format "
    "twice. Nothing was saved. Try again, or use Copy details to report it."
)
# Which role a step's lane is (constraint 5), from the fields its claims name, in this order.
LANE_FIELDS = {
    "activity": ("responsible_role",),
    "approval": ("accountable_role", "responsible_role"),
    "decision": ("decider_role", "responsible_role"),
}


@dataclass(slots=True)
class FitTally:
    steps: int = 0
    no_evidence: int = 0
    candidates: int = 0
    phrases: int = 0
    scrubbed: int = 0


@dataclass(frozen=True, slots=True)
class SpineStep:
    id: str
    code: str
    name: str
    kind: str
    stage_id: str


def locked_stages(session: Session, engagement_id: str) -> list[StageView]:
    """The engagement's locked stages, in order, each with the steps this unit maps (common
    steps and its own local steps; another unit's local steps are left out)."""
    engagement = engagements_repo.get(session, engagement_id)
    unit = (engagement.country or engagement.name) if engagement else ""
    return [
        stage.model_copy(
            update={"steps": [s for s in stage.steps if s.code and s.local_to in ("", unit)]}
        )
        for stage in spine_repo.stages(session, engagement_id)
        if stage.locked_at
    ]


def in_spine_mode(session: Session, engagement_id: str) -> bool:
    """A draft fits its claims to the common steps once at least one stage is locked."""
    return bool(locked_stages(session, engagement_id))


def spine_steps(stages: list[StageView]) -> list[SpineStep]:
    return [
        SpineStep(id=step.id, code=step.code or "", name=step.name, kind=step.kind,
                  stage_id=stage.id)
        for stage in stages
        for step in stage.steps
    ]  # fmt: skip


def render_steps(stages: list[StageView], terms: list[NameReplacement]) -> str:
    esc = prompts.escape
    lines = ["<steps>"]
    for stage in stages:
        for step in stage.steps:
            lines.append(
                f'<step code="{esc(step.code or "")}" kind="{esc(step.kind)}" '
                f'stage="{esc(redaction.hide(stage.name, terms))}">'
                f"{esc(redaction.hide(step.name, terms))}</step>"
            )
    lines.append("</steps>")
    return "\n".join(lines)


def blocks_for(
    stages: list[StageView],
    refs: list[s2.ClaimRef],
    roles: list[RoleView],
    terms: list[NameReplacement],
) -> list[dict[str, object]]:
    text = "\n".join([render_steps(stages, terms), s2.render(refs, roles)])
    return [{"type": "text", "text": text}]


def _known(name: str, roles: list[RoleView]) -> RoleView | None:
    key = grounding.normalise_text(name)
    if not key:
        return None
    for role in roles:
        if key in {grounding.normalise_text(n) for n in (role.name, *role.aliases)}:
            return role
    return None


def lane_phrase(kind: str, claims: list[s2.ClaimRef]) -> str:
    """The role phrase the claims name for the step's lane: the most named, first named on a tie."""
    for field in LANE_FIELDS.get(kind, ("responsible_role",)):
        named = [
            " ".join(v.split())
            for c in claims
            if isinstance(v := c.record.payload.get(field, ""), str) and v.strip()
        ]
        if named:
            counts = Counter(named)
            return max(named, key=lambda n: (counts[n], -named.index(n)))
    return ""


def _match(
    output: ai_schemas.S2FitOutput, refs: list[s2.ClaimRef], codes: set[str]
) -> tuple[dict[str, list[s2.ClaimRef]], list[s2.ClaimRef]]:
    """(code -> claims, claims fitting no step). A claim may fit several steps (a job description
    listing several duties); a code not in the spine or a claim not supplied is ignored, and a
    claim with no valid code fits no step."""
    by_ref = {c.ref: c for c in refs}
    placed: dict[str, list[str]] = {}
    for m in output.matches:
        code = m.step_code.strip()
        if m.claim_ref in by_ref and code in codes:
            placed.setdefault(m.claim_ref, [])
            if code not in placed[m.claim_ref]:
                placed[m.claim_ref].append(code)
    fitted: dict[str, list[s2.ClaimRef]] = {}
    left: list[s2.ClaimRef] = []
    for c in refs:
        if c.ref not in placed:
            left.append(c)
        for code in placed.get(c.ref, []):
            fitted.setdefault(code, []).append(c)
    return fitted, left


def fit(
    config: AppConfig,
    sessions: Sessions,
    ctx: AiContext,
    *,
    version_id: str,
    job_id: str | None = None,
) -> Result[FitTally]:
    tally = FitTally()
    with session_scope(sessions) as session:
        version = versions_repo.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, "That version doesn't exist.")
        engagement_id = version.engagement_id
        stages = locked_stages(session, engagement_id)
        refs = s2.claim_refs(session, version_id)
        roles = engagements_repo.list_roles(session, engagement_id)
        terms = redaction.name_replacements(session, engagement_id)
    steps = spine_steps(stages)
    tally.no_evidence = len(steps)
    if not refs or not steps:
        return Ok(tally)
    match prompts.load_prompt(STAGE_ID):
        case Err() as err:
            return err
        case Ok(value=prompt):
            pass
    match prompts.load_prompt(ai_service.REPAIR_STAGE):
        case Err() as err:
            return err
        case Ok(value=repair):
            pass
    call = ai_service.StageCall(
        stage_id=STAGE_ID,
        prompt_version=prompt.version,
        system=prompt.text,
        blocks=blocks_for(stages, refs, roles, terms),
        output_model=ai_schemas.S2FitOutput,
        model=ctx.model,
        repair_prompt=repair.text,
        effort=ctx.effort,
        structured_outputs=ctx.structured_outputs,
    )
    result = ai_service.call_claude(ctx.conn, call)
    used: list[AiCallRecord] = result.value.calls if isinstance(result, Ok) else calls_in(result)
    with session_scope(sessions) as session:
        record_calls(session, job_id, used)
    match result:
        case Err(kind=ErrorKind.AI_FORMAT) as err:
            return format_failure(err, FORMAT_FAILED)
        case Err() as err:
            return ai_failure(err)
        case Ok(value=answer):
            pass
    output = ai_schemas.S2FitOutput.model_validate(answer.data)
    fitted, left = _match(output, refs, {s.code for s in steps})

    with session_scope(sessions) as session:
        for step in steps:
            claims = fitted.get(step.code, [])
            if not claims:
                continue
            phrase, hits = s2._scrub(lane_phrase(step.kind, claims), terms)
            tally.scrubbed += hits
            role = _known(phrase, roles)
            if (
                role is not None
                and not grounding.verify_roles(
                    [role.name], s2.claims_text(claims), [[role.name, *role.aliases]]
                ).passed
            ):
                role = None  # a lane only from a role the step's claims name (G5)
            observed = any(c.record.provenance == Provenance.OBSERVED.value for c in claims)
            [element] = map_repo.add_elements(
                session,
                version_id,
                [
                    ElementRecord(
                        stable_key=f"{KEY_PREFIX}{step.id}",
                        kind=step.kind,
                        label=step.name,
                        lane_role_id=role.id if role else None,
                        provenance=(
                            Provenance.OBSERVED.value if observed else Provenance.INFERRED.value
                        ),
                    )
                ],
            )
            map_repo.link_claims(session, element.id, [c.claim_id for c in claims])
            tally.steps += 1
            if role is None and phrase:
                role_list_repo.record_waiting(
                    session, engagement_id, version_id, phrase,
                    grounding.normalise_text(phrase), element.stable_key,
                )  # fmt: skip
                tally.phrases += 1
        tally.no_evidence = len(steps) - tally.steps
        groups: dict[tuple[str | None, str], list[str]] = {}
        where = outline_repo.segment_sections(
            session, [c.record.segment_ids[0] for c in left if c.record.segment_ids]
        )
        for c in left:
            first = c.record.segment_ids[0] if c.record.segment_ids else ""
            found_source, found_section = where.get(first, (c.record.source_id, ""))
            groups.setdefault((found_source, found_section), []).append(c.claim_id)
        for (group_source, group_section), claim_ids in groups.items():
            candidates_repo.add(session, version_id, group_source, group_section, claim_ids)
        tally.candidates = len(groups)
    return Ok(tally)


def apply_stages(
    config: AppConfig,
    sessions: Sessions,
    ctx: AiContext,
    *,
    version_id: str,
    job_id: str | None = None,
) -> Result[int]:
    """The map's phases are its locked stages, in order, each holding its steps (no AI)."""
    with session_scope(sessions) as session:
        version = versions_repo.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, "That version doesn't exist.")
        stages = locked_stages(session, version.engagement_id)
        by_key = {e.stable_key: e.id for e in map_repo.elements(session, version_id)}
        members = [
            [by_key[k] for s in stage.steps if (k := f"{KEY_PREFIX}{s.id}") in by_key]
            for stage in stages
        ]
        phases = [PhaseRecord(name=stage.name, sort_order=n) for n, stage in enumerate(stages, 1)]
        map_repo.replace_phases(session, version_id, phases, members)
        return Ok(len(phases))
