"""The review queue of a draft on common steps (PRD §3.21, R2d; API_CONTRACT.md → GET
/api/versions/{vid}/review-queue; DECISIONS 126): review by exception. At most 20 items, ranked
by impact, each opening the step (or the common steps panel) it is about:

1. decision rights unclear: a decision or approval whose Accountable is contested or held by two
   roles;
2. a role conflict: the sources disagree about who does a step (contested on ownership);
3. a common step with no evidence yet (not drawn);
4. a group of facts that fit no common step;
5. a step the independent check found only partly supported;
6. a step with low confidence (below 0.50).

Only steps still waiting for review raise items 1, 2, 5 and 6: confirming, editing or rejecting a
step settles them. Nothing here calls Claude or changes the map. Steps with item 1, 2 or 6 are
left out of "Confirm the remaining steps" (`held`), as partly supported ones always were, so
nothing that raised an item is confirmed without Eric opening it (constraint 8).
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction, spine_fit
from app.db import session_scope
from app.domain.enums import ElementKind, ReviewStatus, SourceState
from app.domain.graph import ElementRecord, RaciRecord
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.spine import CommonStepsView, ReviewItem, ReviewQueue
from app.pipeline import s2_fit
from app.repositories import claims as claims_repo
from app.repositories import elements as map_repo
from app.repositories import versions as versions_repo
from app.services import calibration
from app.services.exports import plural

Sessions = sessionmaker[Session]

VERSION_MISSING = "That version doesn't exist."
LIMIT = 20
KINDS = ("decision_rights", "role_conflict", "no_evidence", "candidate", "partial",
         "low_confidence")  # fmt: skip
STEP_KINDS = {ElementKind.ACTIVITY.value, ElementKind.DECISION.value, ElementKind.APPROVAL.value}
DECIDING = {ElementKind.DECISION.value, ElementKind.APPROVAL.value}
CONTESTED = {SourceState.CONTESTED.value, SourceState.TRACE_CONTRADICTED.value}
OWNERSHIP = "ownership"
# Why "Confirm the remaining steps" leaves a step for Eric (the partly supported reason is
# next_steps.PARTLY, as before R2d).
HOLD = {
    "decision_rights": "Decision rights unclear: settle who is accountable first.",
    "role_conflict": "The sources disagree about who does it: check its lane first.",
    "low_confidence": "Thin evidence: check it first.",
}
TITLES = {
    "decision_rights": "Decision rights unclear: {name}",
    "role_conflict": "Sources disagree on who does it: {name}",
    "no_evidence": "No evidence yet: {name}",
    "candidate": "Facts that fit no common step: {name}",
    "partial": "Only partly supported: {name}",
    "low_confidence": "Thin evidence: {name}",
}
DETAILS = {
    "decision_rights": "More than one role is accountable, or the accountable role is contested. "
    "Settle who is accountable, then confirm the step.",
    "role_conflict": "The sources name different roles for this step. Check its evidence and its "
    "lane, then confirm or edit it.",
    "no_evidence": "No passage read describes it, so it isn't drawn. It is drawn once a source "
    "does, and it is asked about in the validation questions.",
    "candidate": "{facts}: make them a new common step, detail of a step, or out of scope under "
    "Common steps.",
    "partial": "The independent check found only part of it in your sources. Look at the "
    "evidence, then confirm or edit it.",
    "low_confidence": "Its evidence is thin (confidence {confidence:.2f}). Check the evidence, "
    "then confirm or edit it.",
}


def _contested_rights(kind: str, raci: list[RaciRecord]) -> bool:
    """A decision or approval whose Accountable is contested or held by two roles (the rule of
    services/accountability.rights)."""
    holders = [r for r in raci if r.letter == "A"]
    return (
        kind in DECIDING
        and bool(holders)
        and (any(r.contested for r in holders) or len({r.role_id for r in holders}) > 1)
    )


def step_kinds(e: ElementRecord, raci: list[RaciRecord]) -> list[str]:
    """The queue items one step raises, most important first (none once it is reviewed)."""
    if e.kind not in STEP_KINDS or e.review_status != ReviewStatus.DRAFT.value:
        return []
    found = []
    if _contested_rights(e.kind, raci):
        found.append("decision_rights")
    if e.source_state in CONTESTED and OWNERSHIP in e.divergence_types:
        found.append("role_conflict")
    if e.needs_check:
        found.append("partial")
    if e.confidence is not None and e.confidence < calibration.LOW_CONFIDENCE:
        found.append("low_confidence")
    return found


def _raci_by_step(session: Session, version_id: str) -> dict[str, list[RaciRecord]]:
    by_step: dict[str, list[RaciRecord]] = {}
    for r in map_repo.raci(session, version_id):
        by_step.setdefault(r.element_id, []).append(r)
    return by_step


def held(session: Session, version_id: str) -> dict[str, str]:
    """Step id → why "Confirm the remaining steps" leaves it for Eric (spine mode only; the
    first reason wins)."""
    version = versions_repo.get(session, version_id)
    if version is None or not s2_fit.in_spine_mode(session, version.engagement_id):
        return {}
    raci = _raci_by_step(session, version_id)
    reasons = {}
    for e in map_repo.elements(session, version_id):
        kinds = [k for k in step_kinds(e, raci.get(e.id, [])) if k in HOLD]
        if kinds:
            reasons[e.id] = HOLD[kinds[0]]
    return reasons


def ranked(session: Session, version_id: str, view: CommonStepsView) -> list[ReviewItem]:
    """Every item, ranked: by kind, then the common step order (stages, then steps)."""
    codes = {s.element_id: s.code for st in view.stages for s in st.steps if s.element_id}
    order = {s.code: n for n, s in enumerate(s for st in view.stages for s in st.steps)}
    raci = _raci_by_step(session, version_id)
    found: list[tuple[int, int, int, ReviewItem]] = []

    def add(kind: str, position: int, name: str, element_id: str | None, code: str | None,
            **values: object) -> None:  # fmt: skip
        item = ReviewItem(kind=kind, title=TITLES[kind].format(name=name),
                          detail=DETAILS[kind].format(**values), element_id=element_id,
                          code=code)  # fmt: skip
        found.append((KINDS.index(kind), position, len(found), item))

    steps = map_repo.elements(session, version_id)
    for n, e in enumerate(steps):
        code = codes.get(e.id)
        name = f"{code} {e.label}" if code else e.label
        position = order.get(code, len(order) + n)
        for kind in step_kinds(e, raci.get(e.id, [])):
            add(kind, position, name, e.id, code, confidence=e.confidence or 0.0)
    for stage in view.stages:
        for step in stage.steps:
            if not step.on_map:
                add("no_evidence", order[step.code], f"{step.code} {step.name} ({stage.name})",
                    None, step.code)  # fmt: skip
    for n, c in enumerate(view.candidates):
        if c.status == "open":
            where = " · ".join(x for x in (c.source, c.section) if x) or "a source"
            add("candidate", n, where, None, None, facts=plural(len(c.claims), "fact"))
    return [item for *_, item in sorted(found, key=lambda f: f[:3])]


def review_queue(sessions: Sessions, version_id: str) -> Result[ReviewQueue]:
    with session_scope(sessions) as session:
        version = versions_repo.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        view = spine_fit.view(session, version_id, version.engagement_id)
        rejected = len(claims_repo.rejected_rows(session, version_id))
        if not view.spine_mode:
            return Ok(ReviewQueue(spine_mode=False, total=0, limit=LIMIT, items=[],
                                  rejected_claims=rejected))  # fmt: skip
        items = ranked(session, version_id, view)
        terms = redaction.name_replacements(session, version.engagement_id)
    shown = [
        item.model_copy(update={"title": redaction.hide(item.title, terms)})
        for item in items[:LIMIT]
    ]
    return Ok(ReviewQueue(spine_mode=True, total=len(items), limit=LIMIT, items=shown,
                          rejected_claims=rejected))  # fmt: skip
