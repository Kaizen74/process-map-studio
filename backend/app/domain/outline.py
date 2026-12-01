"""What to read in a document (PRD §3.21, R1b; DECISIONS 119): request and response shapes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SectionUse = Literal["include", "reference", "out"]
SectionKind = Literal["front", "section", "appendix"]


class SectionStats(BaseModel):
    """One top-level section as stored: its passages counted, in reading order."""

    key: str
    first_seq: int
    page_from: int | None
    page_to: int | None
    pages: list[int]
    passages: int
    characters: int


class OutlineSection(BaseModel):
    key: str
    title: str
    kind: SectionKind
    page_from: int | None
    page_to: int | None
    passages: int
    characters: int
    flowchart: bool
    suggested: SectionUse
    use: SectionUse
    stage_id: str | None


class OutlineTotals(BaseModel):
    sections: int
    read: int
    reference: int
    out: int
    pages: int
    pages_read: int
    characters: int
    characters_read: int


class SourceOutline(BaseModel):
    source_id: str
    chosen: bool
    sections: list[OutlineSection]
    totals: OutlineTotals


class SectionChoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    use: str
    stage_id: str | None = None


class OutlineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sections: list[SectionChoiceIn]
