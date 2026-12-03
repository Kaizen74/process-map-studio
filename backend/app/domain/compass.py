"""The shared language with Eric's other apps (2026-11-12, DECISIONS 95): the Capability Compass
hand-off this app reads and the "What we are testing" items it keeps. IDs are stored exactly as
received; this app never mints an ID with a prefix it doesn't own."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

HANDOFF_FORMAT = "compass-handoff"
VERDICTS = ("open", "supported", "refuted")


class CompassRole(BaseModel):
    """A role of the hand-off (`roles[]`), as received: offered to link a lane (DECISIONS 113)."""

    ref: str
    title: str
    cluster_ref: str = ""


class CompassLink(BaseModel):
    """What an engagement keeps of the hand-off it started from."""

    key: str
    pilot_ref: str
    cluster_ref: str
    cluster_name: str = ""
    cell_refs: list[str] = []
    interview_prompts: list[str] = []  # suggested probes only: never a claim, step or source
    ready: bool = True
    generated_at: str = ""
    country: str = ""  # the packet's engagement.country, as received (DECISIONS 98)
    # The pilot's process owner as the packet names it (DECISIONS 110): offered on the scope card,
    # set only when Eric confirms it.
    process_owner: str = ""
    # The hand-off's roles (DECISIONS 113): a lane may be linked to one; absent before.
    roles: list[CompassRole] = []


class SameProcess(BaseModel):
    """An engagement on this machine mapping the same pilot of the same frame in another country
    (PRD §3.19): offered as the one to start from."""

    engagement_id: str
    name: str
    country: str
    process_name: str
    has_published: bool


class HandoffStage(BaseModel):
    """A stage of the pilot's value stream as the packet gives it (CC1; DECISIONS 131)."""

    ref: str
    name: str
    order: int
    starts_when: str = ""
    ends_when: str = ""


class HandoffPilot(BaseModel):
    ref: str
    cluster_ref: str
    cluster_name: str
    name: str
    process_name: str
    process_kpi: str
    industry: str
    in_scope_roles: list[str]
    interview_prompts: list[str]
    cell_refs: list[str]
    same_process: list[SameProcess] = []
    process_owner: str = ""  # DECISIONS 110: the packet's pilots[].process_owner, as received
    stages: list[HandoffStage] = []  # DECISIONS 131: pilots[].stages (CC1), in order, at most 7


class HandoffPrinciple(BaseModel):
    ref: str
    text: str
    refuted_by: str = ""


class HandoffPreview(BaseModel):
    key: str
    organisation: str
    generated_at: str
    ready: bool
    verdict: str
    open: list[str]
    pilots: list[HandoffPilot]
    principles: list[HandoffPrinciple]
    country: str = ""
    roles: list[CompassRole] = []


class HandoffIn(BaseModel):
    handoff: Any = None


class CompassStart(BaseModel):
    """On POST /engagements: the file again and the pilot Eric chose."""

    handoff: Any = None
    pilot_ref: str = ""


class GradeView(BaseModel):
    """The shared grade of a finding (DECISIONS 96): the one in force, the one the rules
    suggest, and whether Eric chose it himself."""

    grade: str  # confirmed · indicated · hypothesis
    suggested: str
    chosen_by_owner: bool
    rules_version: str


class GradeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grade: str | None = None  # null: back to the suggested grade


class GradeChosen(BaseModel):
    """A discrepancy after Eric chose its grade (null: the suggested grade stands)."""

    item_id: str
    code: str
    grade_chosen: str | None


class TestingItem(BaseModel):
    id: str
    ref: str
    text: str
    refuted_by: str
    origin: str  # compass · owner
    verdict: str  # open · supported · refuted
    evidence_refs: list[str]
    note: str


class TestingCreate(BaseModel):
    ref: str = ""
    text: str = ""
    refuted_by: str = ""


class TestingPatch(BaseModel):
    verdict: str | None = None
    evidence_refs: list[str] | None = None
    note: str | None = None
    text: str | None = None
    refuted_by: str | None = None


class ReadinessItem(BaseModel):
    """DECISIONS 113: one line of "Ready to send to the Capability Compass"."""

    key: str
    text: str
    done: int | None
    total: int | None
    complete: bool | None  # None: shown for information
    screen: str  # the nav key where it is recorded


class CompassReadiness(BaseModel):
    version_id: str
    version_label: str
    state: str
    items: list[ReadinessItem]
