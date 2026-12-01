"""Facts that fit no common step (DECISIONS 124): the only database access for
`spine_candidates`."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.tables import SpineCandidate

OPEN, NEW_STEP, DETAIL, OUT = "open", "new_step", "detail", "out"


@dataclass(frozen=True, slots=True)
class Candidate:
    id: str
    version_id: str
    source_id: str | None
    section: str
    claim_ids: tuple[str, ...]
    status: str
    resolution: str


def _view(row: SpineCandidate) -> Candidate:
    return Candidate(row.id, row.version_id, row.source_id, row.section, tuple(row.claim_ids),
                     row.status, row.resolution)  # fmt: skip


def add(
    session: Session, version_id: str, source_id: str | None, section: str, claim_ids: list[str]
) -> str:
    row = SpineCandidate(version_id=version_id, source_id=source_id, section=section,
                         claim_ids=claim_ids, status=OPEN, resolution="")  # fmt: skip
    session.add(row)
    session.flush()
    return row.id


def for_version(session: Session, version_id: str) -> list[Candidate]:
    rows = session.scalars(
        select(SpineCandidate)
        .where(SpineCandidate.version_id == version_id)
        .order_by(SpineCandidate.created_at, SpineCandidate.id)
    )
    return [_view(r) for r in rows]


def get(session: Session, candidate_id: str) -> Candidate | None:
    row = session.get(SpineCandidate, candidate_id)
    return _view(row) if row else None


def resolve(session: Session, candidate_id: str, status: str, resolution: str) -> None:
    row = session.get(SpineCandidate, candidate_id)
    if row is not None:
        row.status, row.resolution = status, resolution
        session.flush()
