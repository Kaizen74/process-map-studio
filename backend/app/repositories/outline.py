"""What to read in a document (DECISIONS 119): the only database access for `section_choices`,
and the per-section counts the outline is made from."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.domain.outline import SectionStats
from app.repositories.tables import SectionChoice, Source, SourceSegment

INCLUDE = "include"


def sections(session: Session, source_id: str) -> list[SectionStats]:
    """Every top-level section of the source in reading order, with its passages counted."""
    rows = session.execute(
        select(
            SourceSegment.section,
            func.min(SourceSegment.seq),
            func.min(SourceSegment.page),
            func.max(SourceSegment.page),
            func.count(),
            func.coalesce(func.sum(func.length(SourceSegment.text)), 0),
        )
        .where(SourceSegment.source_id == source_id)
        .group_by(SourceSegment.section)
        .order_by(func.min(SourceSegment.seq))
    ).all()
    pages: dict[str, set[int]] = {}
    for section, page in session.execute(
        select(SourceSegment.section, SourceSegment.page)
        .where(SourceSegment.source_id == source_id, SourceSegment.page.is_not(None))
        .distinct()
    ):
        if page is not None:
            pages.setdefault(section, set()).add(page)
    return [
        SectionStats(
            key=key,
            first_seq=first,
            page_from=low,
            page_to=high,
            pages=sorted(pages.get(key, set())),
            passages=count,
            characters=int(chars),
        )
        for key, first, low, high, count, chars in rows
    ]


def diagram_pages(session: Session, source_id: str) -> list[int]:
    row = session.get(Source, source_id)
    return list(row.diagram_pages or []) if row else []


def choices(session: Session, source_id: str) -> dict[str, tuple[str, str | None]]:
    """section key -> (use, stage ID); empty when Eric hasn't chosen (the whole file is read)."""
    rows = session.scalars(select(SectionChoice).where(SectionChoice.source_id == source_id))
    return {r.section_key: (r.use, r.stage_id) for r in rows}


def replace_choices(
    session: Session, source_id: str, chosen: Sequence[tuple[str, str, str | None]]
) -> None:
    """Replace the source's choices with (key, use, stage ID) rows; none clears them."""
    session.execute(delete(SectionChoice).where(SectionChoice.source_id == source_id))
    for key, use, stage_id in chosen:
        session.add(SectionChoice(source_id=source_id, section_key=key, use=use, stage_id=stage_id))
    session.flush()


def skipped_sections(session: Session, source_id: str) -> set[str]:
    """The sections not read in a draft: marked reference only or left out."""
    return set(
        session.scalars(
            select(SectionChoice.section_key).where(
                SectionChoice.source_id == source_id, SectionChoice.use != INCLUDE
            )
        )
    )


def skipped_characters(session: Session, source_ids: list[str]) -> int:
    """The characters of the sources' passages in sections a draft doesn't read."""
    if not source_ids:
        return 0
    total = session.scalar(
        select(func.coalesce(func.sum(func.length(SourceSegment.text)), 0))
        .join(
            SectionChoice,
            (SectionChoice.source_id == SourceSegment.source_id)
            & (SectionChoice.section_key == SourceSegment.section),
        )
        .where(SourceSegment.source_id.in_(source_ids), SectionChoice.use != INCLUDE)
    )
    return int(total or 0)


def source_state(session: Session, source_id: str) -> tuple[str, str, str] | None:
    """(engagement ID, kind, text status) of a source, or None."""
    row = session.get(Source, source_id)
    return (row.engagement_id, row.kind, row.text_status) if row else None


def skipped_passages(session: Session, source_id: str) -> set[str]:
    """The IDs of the source's passages (interviewer turns aside) in sections a draft doesn't
    read, for the share of the file the map cites."""
    return set(
        session.scalars(
            select(SourceSegment.id)
            .join(
                SectionChoice,
                (SectionChoice.source_id == SourceSegment.source_id)
                & (SectionChoice.section_key == SourceSegment.section),
            )
            .where(
                SourceSegment.source_id == source_id,
                SourceSegment.is_interviewer.is_(False),
                SectionChoice.use != INCLUDE,
            )
        )
    )


def segment_sections(session: Session, segment_ids: Sequence[str]) -> dict[str, tuple[str, str]]:
    """segment ID -> (source ID, section label), for grouping facts by where they come from."""
    if not segment_ids:
        return {}
    rows = session.execute(
        select(SourceSegment.id, SourceSegment.source_id, SourceSegment.section).where(
            SourceSegment.id.in_(list(segment_ids))
        )
    )
    return {sid: (source, section) for sid, source, section in rows}
