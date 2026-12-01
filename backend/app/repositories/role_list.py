"""A role list per unit (DECISIONS 121): the only database access for `role_phrases` and the
engagement's `lanes_from_list` switch."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.tables import Engagement, RolePhrase

OPEN, MAPPED, DISMISSED = "open", "mapped", "dismissed"


@dataclass(frozen=True, slots=True)
class Phrase:
    id: str
    engagement_id: str
    phrase: str
    status: str
    role_id: str | None
    version_id: str | None
    step_keys: tuple[str, ...]


def _view(row: RolePhrase) -> Phrase:
    return Phrase(row.id, row.engagement_id, row.phrase, row.status, row.role_id,
                  row.version_id, tuple(row.step_keys))  # fmt: skip


def lanes_from_list(session: Session, engagement_id: str) -> bool:
    row = session.get(Engagement, engagement_id)
    return bool(row and row.lanes_from_list)


def set_lanes_from_list(session: Session, engagement_id: str, on: bool) -> None:
    row = session.get(Engagement, engagement_id)
    if row is not None:
        row.lanes_from_list = on
        session.flush()


def phrases(session: Session, engagement_id: str) -> list[Phrase]:
    rows = session.scalars(
        select(RolePhrase)
        .where(RolePhrase.engagement_id == engagement_id)
        .order_by(RolePhrase.created_at, RolePhrase.id)
    )
    return [_view(r) for r in rows]


def phrase(session: Session, phrase_id: str) -> Phrase | None:
    row = session.get(RolePhrase, phrase_id)
    return _view(row) if row else None


def record_waiting(
    session: Session, engagement_id: str, version_id: str, text: str, key: str, step_key: str
) -> None:
    """A step of draft `version_id` waits for the phrase (normalised `key`). A dismissed phrase
    stays dismissed; a phrase met again in a new draft lists that draft's steps only."""
    row = session.scalars(
        select(RolePhrase).where(
            RolePhrase.engagement_id == engagement_id, RolePhrase.phrase_key == key
        )
    ).first()
    if row is None:
        row = RolePhrase(engagement_id=engagement_id, phrase=text, phrase_key=key, status=OPEN,
                         version_id=version_id, step_keys=[])  # fmt: skip
        session.add(row)
    if row.status == DISMISSED:
        return
    if row.status == MAPPED:  # its lane no longer has it among its names: ask again
        row.status, row.role_id = OPEN, None
    if row.version_id != version_id:
        row.version_id, row.step_keys = version_id, []
    if step_key not in row.step_keys:
        row.step_keys = [*row.step_keys, step_key]
    session.flush()


def set_status(session: Session, phrase_id: str, status: str, role_id: str | None) -> None:
    row = session.get(RolePhrase, phrase_id)
    if row is not None:
        row.status, row.role_id = status, role_id
        session.flush()
