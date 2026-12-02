"""Claude's proposals of a stage's common steps (DECISIONS 120): the only database access for
`spine_proposals`."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.tables import SpineProposal

DONE = "done"  # a payload key: set once the job has stored its checked steps


def latest(session: Session, stage_id: str) -> SpineProposal | None:
    """The stage's latest finished proposal (a job still running has none yet)."""
    query = select(SpineProposal).where(SpineProposal.stage_id == stage_id)
    rows = session.scalars(query.order_by(SpineProposal.created_at.desc(), SpineProposal.id))
    return next((r for r in rows if r.payload.get(DONE)), None)


def by_job(session: Session, job_id: str) -> SpineProposal | None:
    return session.scalars(select(SpineProposal).where(SpineProposal.job_id == job_id)).first()


def start(session: Session, stage_id: str, job_id: str, request: dict[str, Any]) -> str:
    """The row a proposal job fills in: what Eric asked for, nothing proposed yet."""
    row = SpineProposal(stage_id=stage_id, job_id=job_id, payload={"request": request}, used=[])
    session.add(row)
    session.flush()
    return row.id


def finish(
    session: Session, proposal_id: str, model: str, instructions: str, payload: dict[str, Any]
) -> None:
    row = session.get(SpineProposal, proposal_id)
    if row is not None:
        row.model = model
        row.instructions = instructions
        row.payload = {**row.payload, **payload, DONE: True}
        session.flush()


def discard(session: Session, proposal_id: str) -> None:
    row = session.get(SpineProposal, proposal_id)
    if row is not None:
        session.delete(row)
        session.flush()


def mark_used(session: Session, proposal_id: str, numbers: list[int]) -> None:
    row = session.get(SpineProposal, proposal_id)
    if row is not None:
        row.used = sorted(set(row.used) | set(numbers))
        session.flush()
