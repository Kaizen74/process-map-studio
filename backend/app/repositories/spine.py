"""Stages and common steps (DECISIONS 118): the only database access for `value_stream_stages`
and `spine_steps`."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.spine import SpineStepView, StageView
from app.repositories.tables import SpineStep, ValueStreamStage


def _steps(session: Session, stage_id: str) -> list[SpineStep]:
    query = select(SpineStep).where(SpineStep.stage_id == stage_id)
    return list(session.scalars(query.order_by(SpineStep.sort_order, SpineStep.created_at)))


def _stages(session: Session, engagement_id: str) -> list[ValueStreamStage]:
    query = select(ValueStreamStage).where(ValueStreamStage.engagement_id == engagement_id)
    return list(
        session.scalars(query.order_by(ValueStreamStage.sort_order, ValueStreamStage.created_at))
    )


def _step_view(row: SpineStep) -> SpineStepView:
    return SpineStepView(
        id=row.id,
        code=row.code,
        name=row.name,
        kind=row.kind,
        order=row.sort_order,
        milestone=row.milestone,
        local_to=row.local_to,
    )


def stages(session: Session, engagement_id: str) -> list[StageView]:
    """Every stage of the engagement in order, each with its steps in order."""
    return [
        StageView(
            id=s.id,
            name=s.name,
            order=s.sort_order,
            starts_when=s.starts_when,
            ends_when=s.ends_when,
            locked_at=s.locked_at,
            steps=[_step_view(x) for x in _steps(session, s.id)],
            compass_ref=s.compass_ref,
        )
        for s in _stages(session, engagement_id)
    ]


def stage(session: Session, stage_id: str) -> tuple[str, StageView] | None:
    """(engagement ID, stage) or None."""
    row = session.get(ValueStreamStage, stage_id)
    if row is None:
        return None
    found = next(s for s in stages(session, row.engagement_id) if s.id == stage_id)
    return row.engagement_id, found


def step(session: Session, step_id: str) -> tuple[str, str, SpineStepView] | None:
    """(engagement ID, stage ID, step) or None."""
    row = session.get(SpineStep, step_id)
    if row is None:
        return None
    parent = session.get(ValueStreamStage, row.stage_id)
    assert parent is not None
    return parent.engagement_id, row.stage_id, _step_view(row)


def add_stage(session: Session, engagement_id: str, fields: dict[str, Any]) -> str:
    order = len(_stages(session, engagement_id)) + 1
    row = ValueStreamStage(engagement_id=engagement_id, sort_order=order, **fields)
    session.add(row)
    session.flush()
    return row.id


def update_stage(session: Session, stage_id: str, fields: dict[str, Any]) -> None:
    row = session.get(ValueStreamStage, stage_id)
    assert row is not None
    for key, value in fields.items():
        setattr(row, key, value)
    session.flush()


def move_stage(session: Session, stage_id: str, order: int) -> None:
    row = session.get(ValueStreamStage, stage_id)
    assert row is not None
    rows = [s for s in _stages(session, row.engagement_id) if s.id != stage_id]
    rows.insert(max(0, min(order - 1, len(rows))), row)
    for number, s in enumerate(rows, start=1):
        s.sort_order = number
    session.flush()


def delete_stage(session: Session, stage_id: str) -> None:
    row = session.get(ValueStreamStage, stage_id)
    if row is None:
        return
    engagement_id = row.engagement_id
    session.delete(row)
    session.flush()
    for number, s in enumerate(_stages(session, engagement_id), start=1):
        s.sort_order = number
    session.flush()


def lock_stage(session: Session, stage_id: str, at: str) -> None:
    row = session.get(ValueStreamStage, stage_id)
    assert row is not None
    row.locked_at = at
    session.flush()


def add_step(
    session: Session, stage_id: str, fields: dict[str, Any], after_id: str | None = None
) -> str:
    rows = _steps(session, stage_id)
    row = SpineStep(stage_id=stage_id, sort_order=0, **fields)
    session.add(row)
    place = next((i + 1 for i, r in enumerate(rows) if r.id == after_id), len(rows))
    rows.insert(place, row)
    for number, r in enumerate(rows, start=1):
        r.sort_order = number
    session.flush()
    return row.id


def update_step(session: Session, step_id: str, fields: dict[str, Any]) -> None:
    row = session.get(SpineStep, step_id)
    assert row is not None
    for key, value in fields.items():
        setattr(row, key, value)
    session.flush()


def move_step(session: Session, step_id: str, order: int) -> None:
    row = session.get(SpineStep, step_id)
    assert row is not None
    rows = [r for r in _steps(session, row.stage_id) if r.id != step_id]
    rows.insert(max(0, min(order - 1, len(rows))), row)
    for number, r in enumerate(rows, start=1):
        r.sort_order = number
    session.flush()


def delete_step(session: Session, step_id: str) -> None:
    row = session.get(SpineStep, step_id)
    if row is None:
        return
    stage_id = row.stage_id
    session.delete(row)
    session.flush()
    for number, r in enumerate(_steps(session, stage_id), start=1):
        r.sort_order = number
    session.flush()
