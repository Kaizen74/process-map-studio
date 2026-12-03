"""Stages and common steps (PRD §3.21, R1a; DECISIONS 116, 118).

An engagement maps one value stream in one unit. Each stage holds the common step list (the
spine) shared by every unit. Before the lock anything may change; the lock gives each step its
`S-nn` code from the engagement's code register (the same register as the map's steps, so a code
is never given twice), and from then on steps are only renamed, given a milestone, or added. A
stage is never unlocked: its codes may already be in other units and apps.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction
from app.actions.engagements import ENGAGEMENT_MISSING, actor_name
from app.config import AppConfig
from app.db import session_scope
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.spine import (
    SpineStepIn,
    SpineStepPatch,
    SpineView,
    StageIn,
    StagePatch,
)
from app.repositories import audit, codes
from app.repositories import engagements as engagements_repo
from app.repositories import spine as repo
from app.services import grounding

Sessions = sessionmaker[Session]

MAX_STAGES = 7  # R2c (E5, DECISIONS 125): the overview holds 3 to 7 stages; was 12 (R1a)
MAX_STEPS = 15  # DECISIONS 116 D4: an L3 map holds at most 15 steps
MIN_TO_LOCK = 2
STAGE_NAME_LIMIT = 80
STEP_NAME_LIMIT = 120
WHEN_LIMIT = 200
MILESTONE_LIMIT = 40
KINDS = {"activity", "decision", "approval"}

STAGE_MISSING = "That stage doesn't exist."
STEP_MISSING = "That step doesn't exist."
STAGE_LOCKED = "This stage is locked: its steps' codes may already be in other units and apps."
STEP_LOCKED = "This step is locked: only its name and milestone can change."
ALREADY_LOCKED = "This stage is already locked."
LOCAL_BEFORE_LOCK = (
    "Lock the stage first: a step for one unit only is added after the common list is agreed."
)
TOO_FEW = "A stage needs at least 2 steps before it is locked."
TOO_MANY_STAGES = "An engagement holds at most 7 stages: merge stages."
TOO_MANY_STEPS = (
    "A stage holds at most 15 steps: fold the rest into a step's checks, or split the stage."
)
NAME_THE_WORK = "Name the work, not the person."
STAGE_NAME = "Type the stage's name."
STEP_NAME = "Type the step's name."
BAD_KIND = "Choose activity, decision or approval."
TOO_LONG = "Keep it under {n} characters."


def _invalid(field: str, message: str) -> Err:
    return Err(ErrorKind.VALIDATION, message, {"field": field})


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _ref(step_id: str) -> str:
    """The code register key of a common step: the map's step drawn from it uses the same key
    (R2), so the two always share one code."""
    return f"spine:{step_id}"


def _clean(
    value: str, field: str, limit: int, hidden: list[str], *, required: str = ""
) -> Result[str]:
    text = " ".join(value.split())
    if required and not text:
        return _invalid(field, required)
    if len(text) > limit:
        return _invalid(field, TOO_LONG.format(n=limit))
    if grounding.scan_redaction_terms(text, hidden):
        return _invalid(field, NAME_THE_WORK)
    return Ok(text)


def _view(session: Session, engagement_id: str) -> SpineView:
    return SpineView(
        stages=repo.stages(session, engagement_id),
        max_steps=MAX_STEPS,
        codes_from=codes.next_number(session, engagement_id, codes.STEP),
    )


def _hidden(session: Session, engagement_id: str) -> list[str]:
    return [t.term for t in redaction.name_replacements(session, engagement_id)]


def get_spine(sessions: Sessions, engagement_id: str) -> Result[SpineView]:
    with session_scope(sessions) as session:
        if engagements_repo.get(session, engagement_id) is None:
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        return Ok(_view(session, engagement_id))


def _stage_fields(
    session: Session, engagement_id: str, stage_id: str | None, body: StageIn | StagePatch
) -> Result[dict[str, Any]]:
    hidden = _hidden(session, engagement_id)
    out: dict[str, Any] = {}
    if body.name is not None:
        match _clean(body.name, "name", STAGE_NAME_LIMIT, hidden, required=STAGE_NAME):
            case Err() as err:
                return err
            case Ok(value=name):
                pass
        taken = {s.name.casefold() for s in repo.stages(session, engagement_id) if s.id != stage_id}
        if name.casefold() in taken:
            return _invalid("name", f"There is already a stage called {name}.")
        out["name"] = name
    for field in ("starts_when", "ends_when"):
        value = getattr(body, field)
        if value is not None:
            match _clean(value, field, WHEN_LIMIT, hidden):
                case Err() as err:
                    return err
                case Ok(value=text):
                    out[field] = text
    return Ok(out)


def add_stage(
    config: AppConfig, sessions: Sessions, engagement_id: str, body: StageIn
) -> Result[SpineView]:
    with session_scope(sessions) as session:
        if engagements_repo.get(session, engagement_id) is None:
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        if len(repo.stages(session, engagement_id)) >= MAX_STAGES:
            return _invalid("name", TOO_MANY_STAGES)
        match _stage_fields(session, engagement_id, None, body):
            case Err() as err:
                return err
            case Ok(value=fields):
                pass
        stage_id = repo.add_stage(session, engagement_id, fields)
        audit.record(session, actor=actor_name(config), action="Added stage",
                     target_type="stage", target_id=stage_id, engagement_id=engagement_id,
                     after=fields)  # fmt: skip
        return Ok(_view(session, engagement_id))


def update_stage(
    config: AppConfig, sessions: Sessions, stage_id: str, body: StagePatch
) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
        engagement_id, before = found
        match _stage_fields(session, engagement_id, stage_id, body):
            case Err() as err:
                return err
            case Ok(value=fields):
                pass
        if fields:
            repo.update_stage(session, stage_id, fields)
        if body.order is not None and body.order != before.order:
            repo.move_stage(session, stage_id, body.order)
            fields["order"] = body.order
        if fields:
            audit.record(session, actor=actor_name(config), action="Edited stage",
                         target_type="stage", target_id=stage_id, engagement_id=engagement_id,
                         before={k: getattr(before, k) for k in fields}, after=fields)  # fmt: skip
        return Ok(_view(session, engagement_id))


def delete_stage(config: AppConfig, sessions: Sessions, stage_id: str) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
        engagement_id, before = found
        if before.locked_at:
            return Err(ErrorKind.CONFLICT, STAGE_LOCKED)
        repo.delete_stage(session, stage_id)
        audit.record(session, actor=actor_name(config), action="Removed stage",
                     target_type="stage", target_id=stage_id, engagement_id=engagement_id,
                     before={"name": before.name, "steps": len(before.steps)})  # fmt: skip
        return Ok(_view(session, engagement_id))


def _step_fields(
    session: Session, engagement_id: str, body: SpineStepIn | SpineStepPatch, *, adding: bool
) -> Result[dict[str, Any]]:
    hidden = _hidden(session, engagement_id)
    out: dict[str, Any] = {}
    if body.name is not None or adding:
        match _clean(body.name or "", "name", STEP_NAME_LIMIT, hidden, required=STEP_NAME):
            case Err() as err:
                return err
            case Ok(value=name):
                out["name"] = name
    if body.kind is not None:
        if body.kind not in KINDS:
            return _invalid("kind", BAD_KIND)
        out["kind"] = body.kind
    if body.milestone is not None:
        match _clean(body.milestone, "milestone", MILESTONE_LIMIT, hidden):
            case Err() as err:
                return err
            case Ok(value=milestone):
                out["milestone"] = milestone
    return Ok(out)


def add_step(
    config: AppConfig, sessions: Sessions, stage_id: str, body: SpineStepIn
) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
        engagement_id, stage = found
        locked = bool(stage.locked_at)
        if body.local and not locked:
            return Err(ErrorKind.CONFLICT, LOCAL_BEFORE_LOCK)
        if len(stage.steps) >= MAX_STEPS:
            return _invalid("name", TOO_MANY_STEPS)
        match _step_fields(session, engagement_id, body, adding=True):
            case Err() as err:
                return err
            case Ok(value=fields):
                pass
        if body.local:
            engagement = engagements_repo.get(session, engagement_id)
            assert engagement is not None
            fields["local_to"] = engagement.country or engagement.name
        # After the lock a new step is placed last and gets its code at once.
        after = None if locked else body.after_id
        step_id = repo.add_step(session, stage_id, fields, after)
        if locked:
            given = codes.ensure(session, engagement_id, codes.STEP, [_ref(step_id)])
            repo.update_step(session, step_id, {"code": given[_ref(step_id)]})
            fields["code"] = given[_ref(step_id)]
        audit.record(session, actor=actor_name(config), action="Added common step",
                     target_type="spine_step", target_id=step_id, engagement_id=engagement_id,
                     after={**fields, "stage": stage.name})  # fmt: skip
        return Ok(_view(session, engagement_id))


def update_step(
    config: AppConfig, sessions: Sessions, step_id: str, body: SpineStepPatch
) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = repo.step(session, step_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STEP_MISSING)
        engagement_id, stage_id, before = found
        stage = repo.stage(session, stage_id)
        assert stage is not None
        locked = bool(stage[1].locked_at)
        if locked and (
            (body.kind is not None and body.kind != before.kind)
            or (body.order is not None and body.order != before.order)
        ):
            return Err(ErrorKind.CONFLICT, STEP_LOCKED)
        match _step_fields(session, engagement_id, body, adding=False):
            case Err() as err:
                return err
            case Ok(value=fields):
                pass
        if fields:
            repo.update_step(session, step_id, fields)
        if body.order is not None and body.order != before.order:
            repo.move_step(session, step_id, body.order)
            fields["order"] = body.order
        if fields:
            audit.record(session, actor=actor_name(config), action="Edited common step",
                         target_type="spine_step", target_id=step_id,
                         engagement_id=engagement_id,
                         before={k: getattr(before, k) for k in fields}, after=fields)  # fmt: skip
        return Ok(_view(session, engagement_id))


def delete_step(config: AppConfig, sessions: Sessions, step_id: str) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = repo.step(session, step_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STEP_MISSING)
        engagement_id, stage_id, before = found
        stage = repo.stage(session, stage_id)
        assert stage is not None
        if stage[1].locked_at:
            return Err(ErrorKind.CONFLICT, STEP_LOCKED)
        repo.delete_step(session, step_id)
        audit.record(session, actor=actor_name(config), action="Removed common step",
                     target_type="spine_step", target_id=step_id, engagement_id=engagement_id,
                     before={"name": before.name})  # fmt: skip
        return Ok(_view(session, engagement_id))


def lock_stage(config: AppConfig, sessions: Sessions, stage_id: str) -> Result[SpineView]:
    """Give every step its code, in order, from the engagement's register, and lock the stage."""
    with session_scope(sessions) as session:
        found = repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
        engagement_id, stage = found
        if stage.locked_at:
            return Err(ErrorKind.CONFLICT, ALREADY_LOCKED)
        if len(stage.steps) < MIN_TO_LOCK:
            return _invalid("steps", TOO_FEW)
        given = codes.ensure(session, engagement_id, codes.STEP, [_ref(s.id) for s in stage.steps])
        for s in stage.steps:
            repo.update_step(session, s.id, {"code": given[_ref(s.id)]})
        repo.lock_stage(session, stage_id, _now())
        audit.record(session, actor=actor_name(config), action="Locked stage",
                     target_type="stage", target_id=stage_id, engagement_id=engagement_id,
                     after={"name": stage.name,
                            "codes": [given[_ref(s.id)] for s in stage.steps]})  # fmt: skip
        return Ok(_view(session, engagement_id))


def add_proposed(
    session: Session, engagement_id: str, stage_id: str, items: list[SpineStepIn]
) -> Result[list[str]]:
    """Add steps Claude proposed and Eric chose (R1c, DECISIONS 120) at the end of an unlocked
    stage, with the same checks as typing them. The IDs of the steps added."""
    found = repo.stage(session, stage_id)
    if found is None:
        return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
    _, stage = found
    if stage.locked_at:
        return Err(ErrorKind.CONFLICT, STAGE_LOCKED)
    if len(stage.steps) + len(items) > MAX_STEPS:
        return _invalid("steps", TOO_MANY_STEPS)
    added = []
    for item in items:
        match _step_fields(session, engagement_id, item, adding=True):
            case Err() as err:
                return err
            case Ok(value=fields):
                added.append(repo.add_step(session, stage_id, fields))
    return Ok(added)


def add_one(
    session: Session, engagement_id: str, stage_id: str, item: SpineStepIn
) -> Result[tuple[str, str]]:
    """Add one common step at the end of a stage, with the same checks as typing it; on a locked
    stage it gets the next code at once (R2b candidates, DECISIONS 124). (code or "", name)."""
    found = repo.stage(session, stage_id)
    if found is None:
        return Err(ErrorKind.NOT_FOUND, STAGE_MISSING)
    _, stage = found
    if len(stage.steps) >= MAX_STEPS:
        return _invalid("name", TOO_MANY_STEPS)
    match _step_fields(session, engagement_id, item, adding=True):
        case Err() as err:
            return err
        case Ok(value=fields):
            pass
    step_id = repo.add_step(session, stage_id, fields)
    code = ""
    if stage.locked_at:
        code = codes.ensure(session, engagement_id, codes.STEP, [_ref(step_id)])[_ref(step_id)]
        repo.update_step(session, step_id, {"code": code})
    return Ok((code, str(fields["name"])))


def spine_view(session: Session, engagement_id: str) -> SpineView:
    return _view(session, engagement_id)


def has_locked_stage(session: Session, engagement_id: str) -> bool:
    return any(s.locked_at for s in repo.stages(session, engagement_id))


def copy_spine(session: Session, from_id: str, to_id: str) -> int:
    """Every stage and step of one engagement into a new one (another unit), with the same codes
    claimed in the new engagement's register. Returns the number of steps copied."""
    copied = 0
    for stage in repo.stages(session, from_id):
        fields = {"name": stage.name, "starts_when": stage.starts_when,
                  "ends_when": stage.ends_when, "compass_ref": stage.compass_ref}  # fmt: skip
        new_stage = repo.add_stage(session, to_id, fields)
        for step in stage.steps:
            new_step = repo.add_step(session, new_stage, {
                "name": step.name, "kind": step.kind, "milestone": step.milestone,
                "local_to": step.local_to,
            })  # fmt: skip
            if step.code and codes.claim(session, to_id, codes.STEP, _ref(new_step), step.code):
                repo.update_step(session, new_step, {"code": step.code})
            copied += 1
        if stage.locked_at:
            repo.lock_stage(session, new_stage, stage.locked_at)
    return copied
