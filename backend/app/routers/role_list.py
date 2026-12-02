"""A role list per unit (API_CONTRACT.md → A role list per unit; DECISIONS 121)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.actions import role_list
from app.domain.role_list import (
    FamiliesApplied,
    FamiliesIn,
    FamiliesPreview,
    LanesIn,
    PhraseChoice,
    RoleListView,
)
from app.routers.http import unwrap

router = APIRouter(prefix="/api", tags=["role-list"])


@router.get("/engagements/{engagement_id}/role-list")
def get_role_list(request: Request, engagement_id: str) -> RoleListView:
    return unwrap(role_list.get_role_list(request.app.state.sessions, engagement_id))


@router.put("/engagements/{engagement_id}/role-list")
def set_lanes(request: Request, engagement_id: str, body: LanesIn) -> RoleListView:
    state = request.app.state
    return unwrap(role_list.set_lanes(state.config, state.sessions, engagement_id, body))


@router.put("/role-phrases/{phrase_id}")
def map_phrase(request: Request, phrase_id: str, body: PhraseChoice) -> RoleListView:
    state = request.app.state
    return unwrap(role_list.map_phrase(state.config, state.sessions, phrase_id, body))


@router.post("/engagements/{engagement_id}/role-families/preview")
def preview_families(request: Request, engagement_id: str, body: FamiliesIn) -> FamiliesPreview:
    return unwrap(role_list.preview_families(request.app.state.sessions, engagement_id, body))


@router.post("/engagements/{engagement_id}/role-families")
def import_families(request: Request, engagement_id: str, body: FamiliesIn) -> FamiliesApplied:
    state = request.app.state
    return unwrap(role_list.import_families(state.config, state.sessions, engagement_id, body))
