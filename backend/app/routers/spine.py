"""Stages and common steps (API_CONTRACT.md → Stages and common steps; DECISIONS 118)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.actions import spine
from app.domain.spine import SpineStepIn, SpineStepPatch, SpineView, StageIn, StagePatch
from app.routers.http import unwrap

router = APIRouter(prefix="/api", tags=["spine"])


@router.get("/engagements/{engagement_id}/spine")
def get_spine(request: Request, engagement_id: str) -> SpineView:
    return unwrap(spine.get_spine(request.app.state.sessions, engagement_id))


@router.post("/engagements/{engagement_id}/stages", status_code=201)
def add_stage(request: Request, engagement_id: str, body: StageIn) -> SpineView:
    state = request.app.state
    return unwrap(spine.add_stage(state.config, state.sessions, engagement_id, body))


@router.patch("/stages/{stage_id}")
def update_stage(request: Request, stage_id: str, body: StagePatch) -> SpineView:
    state = request.app.state
    return unwrap(spine.update_stage(state.config, state.sessions, stage_id, body))


@router.delete("/stages/{stage_id}")
def delete_stage(request: Request, stage_id: str) -> SpineView:
    state = request.app.state
    return unwrap(spine.delete_stage(state.config, state.sessions, stage_id))


@router.post("/stages/{stage_id}/lock")
def lock_stage(request: Request, stage_id: str) -> SpineView:
    state = request.app.state
    return unwrap(spine.lock_stage(state.config, state.sessions, stage_id))


@router.post("/stages/{stage_id}/steps", status_code=201)
def add_step(request: Request, stage_id: str, body: SpineStepIn) -> SpineView:
    state = request.app.state
    return unwrap(spine.add_step(state.config, state.sessions, stage_id, body))


@router.patch("/spine-steps/{step_id}")
def update_step(request: Request, step_id: str, body: SpineStepPatch) -> SpineView:
    state = request.app.state
    return unwrap(spine.update_step(state.config, state.sessions, step_id, body))


@router.delete("/spine-steps/{step_id}")
def delete_step(request: Request, step_id: str) -> SpineView:
    state = request.app.state
    return unwrap(spine.delete_step(state.config, state.sessions, step_id))
