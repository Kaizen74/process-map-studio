"""Stages and common steps (API_CONTRACT.md → Stages and common steps; DECISIONS 118)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.actions import spine, spine_fit, spine_proposal
from app.domain.spine import (
    CandidateChoice,
    CommonStepsView,
    ProposalView,
    ProposeIn,
    ProposeStarted,
    SpineStepIn,
    SpineStepPatch,
    SpineView,
    StageIn,
    StagePatch,
    UseProposalIn,
)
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


# --- Claude proposes the common steps (R1c; DECISIONS 120) ------------------------------------


@router.get("/stages/{stage_id}/proposal")
def get_proposal(request: Request, stage_id: str) -> ProposalView:
    state = request.app.state
    return unwrap(spine_proposal.get_proposal(state.config, state.sessions, stage_id))


@router.post("/stages/{stage_id}/propose", status_code=202)
def propose(request: Request, stage_id: str, body: ProposeIn) -> ProposeStarted:
    state = request.app.state
    return unwrap(
        spine_proposal.start_propose(
            state.config, state.sessions, stage_id, body, state.worker.submit
        )
    )


@router.post("/stages/{stage_id}/proposal/use")
def use_proposal(request: Request, stage_id: str, body: UseProposalIn) -> SpineView:
    state = request.app.state
    return unwrap(spine_proposal.use_proposal(state.config, state.sessions, stage_id, body))


# --- The common steps of a draft (R2b; DECISIONS 124) -----------------------------------------


@router.get("/versions/{version_id}/common-steps")
def common_steps(request: Request, version_id: str) -> CommonStepsView:
    return unwrap(spine_fit.common_steps(request.app.state.sessions, version_id))


@router.put("/spine-candidates/{candidate_id}")
def decide_candidate(request: Request, candidate_id: str, body: CandidateChoice) -> CommonStepsView:
    state = request.app.state
    return unwrap(spine_fit.decide(state.config, state.sessions, candidate_id, body))
