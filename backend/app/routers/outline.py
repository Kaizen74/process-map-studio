"""What to read in a document (API_CONTRACT.md → What to read in a document; DECISIONS 119)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.actions import outline
from app.domain.outline import OutlineIn, SourceOutline
from app.routers.http import unwrap

router = APIRouter(prefix="/api", tags=["outline"])


@router.get("/sources/{source_id}/outline")
def get_outline(request: Request, source_id: str) -> SourceOutline:
    return unwrap(outline.get_outline(request.app.state.sessions, source_id))


@router.put("/sources/{source_id}/outline")
def save_outline(request: Request, source_id: str, body: OutlineIn) -> SourceOutline:
    state = request.app.state
    return unwrap(outline.save_outline(state.config, state.sessions, source_id, body))
