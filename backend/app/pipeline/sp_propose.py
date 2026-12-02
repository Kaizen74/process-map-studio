"""SP_propose (PRD §3.21, R1c; DECISIONS 120): Claude proposes a stage's common steps from one to
three documents' sections marked Read, with a word-for-word quote for each step.

One call sees the stage (name, what starts and ends it), Eric's milestone checklist and the
passages, grouped by section (flowcharts marked), names already hidden by the caller. The answer
is unchecked here: `actions.spine_proposal` keeps only steps whose quotes pass the grounding
checks, and nothing reaches the stage until Eric chooses the steps to use.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.db import session_scope
from app.domain import ai_schemas
from app.domain.models import AiCallRecord
from app.domain.result import Err, ErrorKind, Ok, Result
from app.pipeline.context import AiContext, ai_failure, calls_in, format_failure, record_calls
from app.services import ai_service, prompts

Sessions = sessionmaker[Session]

STAGE_ID = "SP_propose"
STAGE_NAME = "Proposing the common steps"
FORMAT_FAILED = (
    "Claude's answer for 'Proposing the common steps' didn't match the expected format twice. "
    "Nothing was saved. Try again, or use Copy details to report it."
)


@dataclass(frozen=True, slots=True)
class Passage:
    ref: str  # "d1p12": the document and the passage's place in it
    segment_id: str
    source_id: str
    anchor: str
    text: str  # names already hidden


@dataclass(frozen=True, slots=True)
class Section:
    title: str  # names already hidden
    flowchart: bool
    passages: tuple[Passage, ...]


@dataclass(frozen=True, slots=True)
class Document:
    ref: str  # "d1"
    source_id: str
    title: str  # the file name, names already hidden
    sections: tuple[Section, ...]


def blocks_for(
    stage: dict[str, str], checklist: list[str], documents: list[Document]
) -> list[dict[str, object]]:
    e = prompts.escape
    lines = [
        f"<stage>\n{e(json.dumps(stage, ensure_ascii=False, indent=1))}\n</stage>",
        f"<checklist>\n{e(json.dumps(checklist, ensure_ascii=False))}\n</checklist>",
        "<documents>",
    ]
    for doc in documents:
        lines.append(f'<document id="{e(doc.ref)}" title="{e(doc.title)}">')
        for section in doc.sections:
            chart = ' flowchart="yes"' if section.flowchart else ""
            lines.append(f'<section title="{e(section.title)}"{chart}>')
            lines.extend(
                f'<segment id="{e(p.ref)}" anchor="{e(p.anchor)}">{e(p.text)}</segment>'
                for p in section.passages
            )
            lines.append("</section>")
        lines.append("</document>")
    lines.append("</documents>")
    return [{"type": "text", "text": "\n".join(lines)}]


def propose(
    sessions: Sessions,
    ctx: AiContext,
    stage: dict[str, str],
    checklist: list[str],
    documents: list[Document],
    job_id: str,
) -> Result[ai_schemas.SPOutput]:
    """Claude's proposal (unchecked), or the failure in plain words. Every call made is recorded
    against the job, successful or not."""
    match prompts.load_prompt(STAGE_ID):
        case Err() as err:
            return err
        case Ok(value=prompt):
            pass
    match prompts.load_prompt(ai_service.REPAIR_STAGE):
        case Err() as err:
            return err
        case Ok(value=repair):
            pass
    call = ai_service.StageCall(
        stage_id=STAGE_ID,
        prompt_version=prompt.version,
        system=prompt.text,
        blocks=blocks_for(stage, checklist, documents),
        output_model=ai_schemas.SPOutput,
        model=ctx.model,
        repair_prompt=repair.text,
        effort=ctx.effort,
        structured_outputs=ctx.structured_outputs,
    )
    result = ai_service.call_claude(ctx.conn, call)
    used: list[AiCallRecord] = result.value.calls if isinstance(result, Ok) else calls_in(result)
    with session_scope(sessions) as session:
        record_calls(session, job_id, used)
    match result:
        case Err(kind=ErrorKind.AI_FORMAT) as err:
            return format_failure(err, FORMAT_FAILED)
        case Err() as err:
            return ai_failure(err)
        case Ok(value=answer):
            pass
    return Ok(ai_schemas.SPOutput.model_validate(answer.data))


def prompt_version() -> str:
    """The instruction file's version, for the proposal's run record."""
    match prompts.load_prompt(STAGE_ID):
        case Ok(value=prompt):
            return prompt.version
        case _:
            return ""
