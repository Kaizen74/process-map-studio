"""Stages and common steps (PRD §3.21; DECISIONS 116, 118): request and response shapes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SpineKind = Literal["activity", "decision", "approval"]


class SpineStepView(BaseModel):
    id: str
    code: str | None
    name: str
    kind: str
    order: int
    milestone: str
    local_to: str


class StageView(BaseModel):
    id: str
    name: str
    order: int
    starts_when: str
    ends_when: str
    locked_at: str | None
    steps: list[SpineStepView]
    compass_ref: str | None = None  # DECISIONS 131: ST-1 when it came from the Compass hand-off


class SpineView(BaseModel):
    stages: list[StageView]
    max_steps: int
    codes_from: int


class StageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = ""
    starts_when: str = ""
    ends_when: str = ""


class StagePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    starts_when: str | None = None
    ends_when: str | None = None
    order: int | None = None


class SpineStepIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = ""
    kind: str = "activity"
    milestone: str = ""
    after_id: str | None = None
    local: bool = False


class SpineStepPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    kind: str | None = None
    milestone: str | None = None
    order: int | None = None


# --- Claude proposes the common steps (R1c; DECISIONS 120) ------------------------------------


class ProposalEvidence(BaseModel):
    source_id: str
    filename: str
    segment_id: str
    anchor: str
    quote: str


class ProposedStep(BaseModel):
    n: int
    name: str
    kind: str
    milestone: str
    evidence: list[ProposalEvidence]


class ChecklistResult(BaseModel):
    item: str
    mentioned: bool
    evidence: ProposalEvidence | None


class ProposalSource(BaseModel):
    source_id: str
    filename: str


class Proposal(BaseModel):
    job_id: str
    created_at: str
    model: str
    instructions: str
    documents: list[ProposalSource]
    steps: list[ProposedStep]
    checklist: list[ChecklistResult]
    left_out: int
    used: list[int]


class ProposalCandidate(BaseModel):
    """A document that can be read for steps, with what would be sent for this stage."""

    source_id: str
    filename: str
    sections: int
    characters: int
    linked: bool


class PricePerMillion(BaseModel):
    input: float
    output: float


class ProposalView(BaseModel):
    stage_id: str
    documents: list[ProposalCandidate]
    max_documents: int
    max_characters: int
    price_per_million: PricePerMillion | None
    proposal: Proposal | None


class ProposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_ids: list[str]
    checklist: list[str] = []


class ProposeStarted(BaseModel):
    job_id: str
    stage_id: str


class UseProposalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steps: list[int]


# --- The common steps of a draft (R2b; DECISIONS 124) -----------------------------------------


class MapStepRef(BaseModel):
    id: str
    code: str | None
    name: str
    kind: str
    on_map: bool
    element_id: str | None


class MapStage(BaseModel):
    id: str
    name: str
    order: int
    steps: list[MapStepRef]


class CandidateClaim(BaseModel):
    id: str
    text: str
    quote: str


class CandidateView(BaseModel):
    id: str
    source: str
    section: str
    status: str  # open, new_step, detail, out
    resolution: str
    claims: list[CandidateClaim]


class CommonStepsView(BaseModel):
    spine_mode: bool
    stages: list[MapStage]
    no_evidence: int
    candidates: list[CandidateView]


class CandidateChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["new_step", "detail", "out"]
    stage_id: str | None = None
    name: str | None = None
    kind: SpineKind = "activity"
    element_id: str | None = None


# --- The review queue of a draft on common steps (R2d; DECISIONS 126) -------------------------


class ReviewItem(BaseModel):
    #: decision_rights · role_conflict · no_evidence · candidate · partial · low_confidence
    kind: str
    title: str
    detail: str
    element_id: str | None
    code: str | None


class ReviewQueue(BaseModel):
    spine_mode: bool
    total: int
    limit: int
    items: list[ReviewItem]
    rejected_claims: int
