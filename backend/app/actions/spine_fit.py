"""The common steps of a draft (PRD §3.21, R2b; API_CONTRACT.md → The common steps of a draft;
DECISIONS 124): which are on the map, which have no evidence yet, and the facts that fit none,
which Eric makes a new common step, detail of a step, or out of scope. Nothing here calls Claude.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction, spine
from app.actions.engagements import actor_name
from app.config import AppConfig
from app.db import session_scope
from app.domain.enums import VerificationStatus
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.spine import (
    CandidateChoice,
    CandidateClaim,
    CandidateView,
    CommonStepsView,
    MapStage,
    MapStepRef,
    SpineStepIn,
)
from app.pipeline import s2_fit
from app.repositories import audit
from app.repositories import claims as claims_repo
from app.repositories import elements as map_repo
from app.repositories import sources as sources_repo
from app.repositories import spine_candidates as repo
from app.repositories import versions as versions_repo

Sessions = sessionmaker[Session]

VERSION_MISSING = "That version doesn't exist."
CANDIDATE_MISSING = "That group of facts isn't listed any more."
NOT_A_DRAFT = "This version is published: open a new draft to change what it holds."
ALREADY = "This group of facts has already been decided."
CHOOSE_STAGE = "Choose the stage the new common step belongs to."
CHOOSE_STEP = "Choose the step these facts are detail of."
DETAIL_OF = "Detail of {name}."
OUT = "Out of scope: listed under Outside this flow."
NEW_STEP = "New common step {code} {name}: drawn at the next refresh."


def _view(session: Session, version_id: str, engagement_id: str) -> CommonStepsView:
    stages = s2_fit.locked_stages(session, engagement_id)
    by_key = {e.stable_key: e.id for e in map_repo.elements(session, version_id)}
    terms = redaction.name_replacements(session, engagement_id)
    shown = []
    missing = 0
    for stage in stages:
        steps = []
        for step in stage.steps:
            element = by_key.get(f"{s2_fit.KEY_PREFIX}{step.id}")
            missing += element is None
            steps.append(MapStepRef(id=step.id, code=step.code, name=step.name, kind=step.kind,
                                    on_map=element is not None, element_id=element))  # fmt: skip
        shown.append(MapStage(id=stage.id, name=stage.name, order=stage.order, steps=steps))
    candidates = []
    for c in repo.for_version(session, version_id):
        claims = claims_repo.by_ids(session, list(c.claim_ids))
        source = sources_repo.get(session, c.source_id) if c.source_id else None
        candidates.append(
            CandidateView(
                id=c.id,
                source=source.filename if source else "",
                section=redaction.hide(c.section, terms),
                status=c.status,
                resolution=c.resolution,
                claims=[
                    CandidateClaim(
                        id=cid,
                        text=redaction.hide(str(claims[cid].payload.get("text", "")), terms),
                        quote=redaction.hide(claims[cid].quote, terms),
                    )
                    for cid in c.claim_ids
                    if cid in claims
                ],
            )
        )
    return CommonStepsView(spine_mode=bool(stages), stages=shown, no_evidence=missing,
                           candidates=candidates)  # fmt: skip


def common_steps(sessions: Sessions, version_id: str) -> Result[CommonStepsView]:
    with session_scope(sessions) as session:
        version = versions_repo.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        return Ok(_view(session, version_id, version.engagement_id))


def _invalid(field: str, message: str) -> Err:
    return Err(ErrorKind.VALIDATION, message, {"field": field})


def decide(
    config: AppConfig, sessions: Sessions, candidate_id: str, body: CandidateChoice
) -> Result[CommonStepsView]:
    """A new common step (at the end of a locked stage, with the next code), detail of a step
    on this draft (its facts become the step's evidence), or out of scope."""
    with session_scope(sessions) as session:
        found = repo.get(session, candidate_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, CANDIDATE_MISSING)
        version = versions_repo.get(session, found.version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        if version.state != "draft":
            return Err(ErrorKind.CONFLICT, NOT_A_DRAFT)
        if found.status != repo.OPEN:
            return Err(ErrorKind.CONFLICT, ALREADY)
        eid, claim_ids = version.engagement_id, list(found.claim_ids)
        if body.action == "new_step":
            stages = {s.id: s for s in s2_fit.locked_stages(session, eid)}
            if body.stage_id not in stages:
                return _invalid("stage_id", CHOOSE_STAGE)
            match spine.add_one(session, eid, body.stage_id,
                                SpineStepIn(name=body.name or "", kind=body.kind)):  # fmt: skip
                case Err() as err:
                    return err
                case Ok(value=(code, name)):
                    resolution = NEW_STEP.format(code=code, name=name)
            repo.resolve(session, candidate_id, repo.NEW_STEP, resolution)
        elif body.action == "detail":
            elements = {e.id: e for e in map_repo.elements(session, found.version_id)}
            element = elements.get(body.element_id or "")
            if element is None or element.kind in ("start", "end"):
                return _invalid("element_id", CHOOSE_STEP)
            map_repo.link_claims(session, element.id, claim_ids)
            repo.resolve(session, candidate_id, repo.DETAIL, DETAIL_OF.format(name=element.label))
        else:
            claims_repo.set_status(session, claim_ids, VerificationStatus.OUTSIDE_FLOW.value)
            repo.resolve(session, candidate_id, repo.OUT, OUT)
        audit.record(session, actor=actor_name(config), action="Decided facts that fit no step",
                     target_type="spine_candidate", target_id=candidate_id, engagement_id=eid,
                     version_id=found.version_id,
                     after={"action": body.action, "claims": len(claim_ids)})  # fmt: skip
        return Ok(_view(session, found.version_id, eid))
