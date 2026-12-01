"""A role list per unit (PRD §3.21, R1d; DECISIONS 121): request and response shapes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.domain.models import RoleView


class PhraseView(BaseModel):
    id: str
    phrase: str
    status: str  # open or mapped
    role_id: str | None
    waiting: int


class RoleListView(BaseModel):
    lanes_from_list: bool
    families_linked: int
    phrases: list[PhraseView]
    # Only after mapping a phrase: the steps of the current draft placed in the lane.
    placed: int | None = None


class LanesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lanes_from_list: bool


class PhraseChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_id: str | None = None
    dismiss: bool = False


class FamilyLane(BaseModel):
    role_id: str
    name: str
    how: Literal["family", "name"]


class FamilyPreview(BaseModel):
    ref: str
    name: str
    headcount: int
    titles: list[str]
    lane: FamilyLane | None


class FamiliesPreview(BaseModel):
    country: str
    families: list[FamilyPreview]


class FamiliesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: dict[str, Any]
    refs: list[str] = []


class FamiliesApplied(BaseModel):
    roles: list[RoleView]
    added: int
    linked: int
