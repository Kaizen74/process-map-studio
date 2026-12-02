"""What to read in a document (PRD §3.21, R1b; API_CONTRACT.md → What to read in a document;
DECISIONS 119).

A document is shown as its outline: the passages grouped by the top-level section they were read
under (DECISIONS 114). Eric marks each section Read, Reference only or Leave out; a draft then
reads only the sections marked Read (S1 `prepare`). Nothing here calls Claude: the suggestion and
the flowchart flag come from fixed rules on the title and the pages read box by box.
"""

from __future__ import annotations

import hashlib
import re
from typing import get_args

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction
from app.actions.engagements import actor_name
from app.config import AppConfig
from app.db import session_scope
from app.domain.enums import SourceKind
from app.domain.outline import (
    OutlineIn,
    OutlineSection,
    OutlineTotals,
    SectionKind,
    SectionStats,
    SectionUse,
    SourceOutline,
)
from app.domain.result import Err, ErrorKind, Ok, Result
from app.repositories import audit
from app.repositories import outline as repo
from app.repositories import spine as spine_repo

Sessions = sessionmaker[Session]

SOURCE_MISSING = "That source doesn't exist. It may have been deleted."
WHOLE_INTERVIEW = "An interview is read whole: choosing sections is for documents."
NOT_READ = "This file hasn't been read yet."
BAD_USE = "Choose Read, Reference only or Leave out."
UNKNOWN_SECTION = "That section isn't in this document any more. Reload the outline."
UNKNOWN_STAGE = "That stage isn't in this engagement."
NOTHING_READ = "Mark at least one section Read, or clear the choices to read the whole document."
FRONT_TITLE = "Before the first section"

USES: tuple[str, ...] = get_args(SectionUse)
INCLUDE: SectionUse = "include"
REFERENCE: SectionUse = "reference"
OUT: SectionUse = "out"

# Fixed rules on a section's title (R1b): suggestions only, Eric decides.
_FLOWCHART = re.compile(r"flow\s?-?charts?|process\s+flows?|work\s?flows?|swim\s?lanes?", re.I)
_OUT = re.compile(
    r"\b(contents|revision|amendment|change\s+record|document\s+control|abbreviations?|acronyms?"
    r"|definitions?|glossary|distribution\s+list|approval\s+page)\b",
    re.I,
)
_REFERENCE = re.compile(
    r"\b(lists?|charges?|rates?|tariffs?|fees?|permits?|codes?|forms?|checklists?|contacts?"
    r"|templates?|directory|telephone|samples?|specimens?)\b",
    re.I,
)
_APPENDIX = re.compile(r"^(appendix|annex|attachment)\b", re.I)


def section_id(label: str) -> str:
    """A section's ID in the API: short, stable across re-reading, and never the heading itself
    (a heading may hold a name on the list of names to hide)."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()[:12]


def _kind(key: str) -> SectionKind:
    if not key:
        return "front"
    return "appendix" if _APPENDIX.match(key) else "section"


def is_flowchart(stats: SectionStats, diagrams: set[int]) -> bool:
    return bool(diagrams.intersection(stats.pages)) or bool(_FLOWCHART.search(stats.key))


def _suggested(stats: SectionStats, flowchart: bool) -> SectionUse:
    """Leave out the front matter and the document's own housekeeping; keep lists and tables as
    reference; read the rest, and always a flowchart."""
    if flowchart:
        return INCLUDE
    if not stats.key or _OUT.search(stats.key):
        return OUT
    if _REFERENCE.search(stats.key):
        return REFERENCE
    return INCLUDE


def _use(value: str) -> SectionUse:
    if value == REFERENCE:
        return REFERENCE
    return OUT if value == OUT else INCLUDE


def _outline(session: Session, source_id: str) -> SourceOutline:
    found = repo.sections(session, source_id)
    diagrams = set(repo.diagram_pages(session, source_id))
    chosen = repo.choices(session, source_id)
    engagement_id = (repo.source_state(session, source_id) or ("",))[0]
    terms = redaction.name_replacements(session, engagement_id)
    sections: list[OutlineSection] = []
    for stats in found:
        flowchart = is_flowchart(stats, diagrams)
        use, stage_id = chosen.get(stats.key, (INCLUDE, None))
        sections.append(
            OutlineSection(
                key=section_id(stats.key),
                title=redaction.hide(stats.key, terms) if stats.key else FRONT_TITLE,
                kind=_kind(stats.key),
                page_from=stats.page_from,
                page_to=stats.page_to,
                passages=stats.passages,
                characters=stats.characters,
                flowchart=flowchart,
                suggested=_suggested(stats, flowchart),
                use=_use(use),
                stage_id=stage_id if use == INCLUDE else None,
            )
        )
    read = [s for s in sections if s.use == INCLUDE]
    pages_read = {p for stats in found if chosen.get(stats.key, (INCLUDE,))[0] == INCLUDE
                  for p in stats.pages}  # fmt: skip
    totals = OutlineTotals(
        sections=len(sections),
        read=len(read),
        reference=sum(s.use == REFERENCE for s in sections),
        out=sum(s.use == OUT for s in sections),
        pages=len({p for stats in found for p in stats.pages}),
        pages_read=len(pages_read),
        characters=sum(s.characters for s in sections),
        characters_read=sum(s.characters for s in read),
    )
    return SourceOutline(source_id=source_id, chosen=bool(chosen), sections=sections, totals=totals)


def _readable(session: Session, source_id: str) -> Result[str]:
    """The source's engagement ID, or why it has no outline."""
    state = repo.source_state(session, source_id)
    if state is None:
        return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
    engagement_id, kind, status = state
    if kind == SourceKind.INTERVIEW_TRANSCRIPT.value:
        return Err(ErrorKind.CONFLICT, WHOLE_INTERVIEW)
    if status != "ready":
        return Err(ErrorKind.CONFLICT, NOT_READ)
    return Ok(engagement_id)


def get_outline(sessions: Sessions, source_id: str) -> Result[SourceOutline]:
    with session_scope(sessions) as session:
        match _readable(session, source_id):
            case Err() as err:
                return err
            case Ok():
                pass
        return Ok(_outline(session, source_id))


def _invalid(field: str, message: str) -> Err:
    return Err(ErrorKind.VALIDATION, message, {"field": field})


def save_outline(
    config: AppConfig, sessions: Sessions, source_id: str, body: OutlineIn
) -> Result[SourceOutline]:
    """Save Eric's choices; an empty list clears them (the whole document is read again)."""
    with session_scope(sessions) as session:
        match _readable(session, source_id):
            case Err() as err:
                return err
            case Ok(value=engagement_id):
                pass
        keys = {section_id(s.key): s.key for s in repo.sections(session, source_id)}
        stages = {s.id for s in spine_repo.stages(session, engagement_id)}
        chosen: dict[str, tuple[str, str | None]] = {}
        for item in body.sections:
            if item.use not in USES:
                return _invalid("use", BAD_USE)
            if item.key not in keys:
                return _invalid("key", UNKNOWN_SECTION)
            if item.stage_id is not None and item.stage_id not in stages:
                return _invalid("stage_id", UNKNOWN_STAGE)
            label = keys[item.key]  # stored by heading, shown by ID
            chosen[label] = (item.use, item.stage_id if item.use == INCLUDE else None)
        if chosen and all(chosen.get(label, (INCLUDE,))[0] != INCLUDE for label in keys.values()):
            return _invalid("sections", NOTHING_READ)
        repo.replace_choices(session, source_id, [(k, u, st) for k, (u, st) in chosen.items()])
        counts = {use: sum(u == use for u, _ in chosen.values()) for use in USES}
        audit.record(session, actor=actor_name(config), action="Chose sections to read",
                     target_type="source", target_id=source_id, engagement_id=engagement_id,
                     after=counts if chosen else {"whole_document": True})  # fmt: skip
        return Ok(_outline(session, source_id))
