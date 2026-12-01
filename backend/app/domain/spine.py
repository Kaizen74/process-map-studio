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
