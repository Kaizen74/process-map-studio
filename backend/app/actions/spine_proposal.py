"""Claude proposes a stage's common steps (PRD §3.21, R1c; API_CONTRACT.md → Claude proposes the
common steps; DECISIONS 120).

Optional and on demand. Claude reads one to three documents' sections marked Read (linked to the
stage when any are) and proposes at most 15 steps, each with a word-for-word quote. Every quote
passes the grounding checks (§3.8: the passage was sent, the quote is in it) or the step is left
out and counted; nothing reaches the stage until Eric chooses the steps to use.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.actions import outline, redaction, spine
from app.actions import settings as settings_action
from app.actions.engagements import actor_name
from app.config import MODEL_PRICES_FILE, AppConfig
from app.db import session_scope
from app.domain import ai_schemas
from app.domain.enums import SourceKind
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.spine import (
    ChecklistResult,
    PricePerMillion,
    Proposal,
    ProposalCandidate,
    ProposalEvidence,
    ProposalSource,
    ProposalView,
    ProposedStep,
    ProposeIn,
    ProposeStarted,
    SpineStepIn,
    SpineView,
    UseProposalIn,
)
from app.pipeline import s1_extract, sp_propose
from app.pipeline.context import ai_context
from app.repositories import audit
from app.repositories import jobs as jobs_repo
from app.repositories import outline as outline_repo
from app.repositories import sources as sources_repo
from app.repositories import spine as spine_repo
from app.repositories import spine_proposals as repo
from app.services import cost, grounding

Sessions = sessionmaker[Session]
Enqueue = Any  # Callable[[str], None]

PROPOSE_JOB = "spine_proposal"
ASKED = "Asked Claude to propose common steps"
MAX_DOCUMENTS = 3
MAX_CHARACTERS = 150_000  # about 40,000 tokens: under US$1 a stage (DECISIONS 116 R1.3)
MAX_CHECKLIST = 20
CHECKLIST_ITEM_LIMIT = 40

CHOOSE_DOCUMENTS = "Choose one to three documents."
NOT_A_DOCUMENT = "That document isn't in this engagement, or can't be read for steps."
NOTHING_TO_READ = "Nothing to read: mark at least one section Read in the chosen documents."
TOO_LONG = (
    "The chosen sections are too long to send at once. Mark fewer sections Read, or link only "
    "this stage's sections to it."
)
BAD_CHECKLIST = "Keep the checklist to 20 items of up to 40 characters."
BUSY = "Claude is already proposing steps for this stage."
NO_PROPOSAL = "There is no proposal for this stage yet."
CHOOSE_STEPS = "Choose at least one proposed step."
UNKNOWN_STEP = "That step isn't in the proposal. Reload the page."
UNEXPECTED = (
    "Something went wrong while Claude proposed the steps. Nothing was saved. Try again, or use "
    "Copy details to report it."
)
PROPOSED = "Claude proposed {n} {steps}."
LEFT_OUT = (
    " {m} {were} left out because {they} failed the checks (a quote not found in the documents, "
    "a name to hide, or a repeat)."
)
OUTPUT_TOKENS = 4000  # an answer of 15 steps with quotes stays well under this
PROMPT_TOKENS = 2000
TOKENS_PER_CHARACTER = 0.3


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


# --- What would be sent -----------------------------------------------------------------------


def _readable(session: Session, engagement_id: str) -> list[tuple[str, str, str]]:
    """(source ID, file name, format) of the engagement's documents that can be read for steps."""
    skip = {SourceKind.INTERVIEW_TRANSCRIPT.value, SourceKind.POLICY_OR_CHARTER.value}
    return [
        (s.id, s.filename, s.format)
        for s in sources_repo.list_for_engagement(session, engagement_id)
        if s.text_status == "ready" and s.kind not in skip
    ]


def _sections_for(session: Session, source_id: str, stage_id: str) -> tuple[list[str], bool]:
    """The section labels sent for this stage, and whether any is linked to it: the sections
    marked Read and linked to the stage, else every section marked Read (all, with no choice)."""
    found = [s.key for s in outline_repo.sections(session, source_id)]
    chosen = outline_repo.choices(session, source_id)
    if not chosen:
        return found, False
    read = [k for k in found if chosen.get(k, (outline.INCLUDE, None))[0] == outline.INCLUDE]
    linked = [k for k in read if chosen.get(k, ("", None))[1] == stage_id]
    return (linked, True) if linked else (read, False)


def _candidates(session: Session, engagement_id: str, stage_id: str) -> list[ProposalCandidate]:
    out = []
    for source_id, filename, _ in _readable(session, engagement_id):
        labels, linked = _sections_for(session, source_id, stage_id)
        stats = {s.key: s for s in outline_repo.sections(session, source_id)}
        out.append(
            ProposalCandidate(
                source_id=source_id,
                filename=filename,
                sections=len(labels),
                characters=sum(stats[k].characters for k in labels if k in stats),
                linked=linked,
            )
        )
    return out


def _documents(
    session: Session, engagement_id: str, stage_id: str, source_ids: list[str]
) -> list[sp_propose.Document]:
    """The chosen documents as sent: their sections for this stage, names hidden."""
    terms = redaction.name_replacements(session, engagement_id)
    formats = {sid: (name, fmt) for sid, name, fmt in _readable(session, engagement_id)}
    documents = []
    for number, source_id in enumerate(source_ids, start=1):
        filename, fmt = formats[source_id]
        labels, _ = _sections_for(session, source_id, stage_id)
        wanted = set(labels)
        stats = {s.key: s for s in outline_repo.sections(session, source_id)}
        diagrams = set(outline_repo.diagram_pages(session, source_id))
        every = sources_repo.stored_segments(session, source_id)
        stored = [s for s in every if s.section in wanted]
        shown = s1_extract.prompt_segments(stored, fmt, terms)
        grouped: dict[str, list[sp_propose.Passage]] = {}
        for raw, seg in zip(stored, shown, strict=True):
            grouped.setdefault(raw.section, []).append(
                sp_propose.Passage(
                    ref=f"d{number}p{raw.seq}",
                    segment_id=seg.segment_id,
                    source_id=source_id,
                    anchor=seg.anchor,
                    text=seg.text,
                )
            )
        sections = tuple(
            sp_propose.Section(
                title=redaction.hide(label, terms) if label else outline.FRONT_TITLE,
                flowchart=label in stats and outline.is_flowchart(stats[label], diagrams),
                passages=tuple(grouped[label]),
            )
            for label in labels
            if label in grouped
        )
        documents.append(
            sp_propose.Document(
                ref=f"d{number}",
                source_id=source_id,
                title=redaction.hide(filename, terms),
                sections=sections,
            )
        )
    return documents


# --- The view ---------------------------------------------------------------------------------


def _prices(config: AppConfig) -> PricePerMillion | None:
    match settings_action.effective_settings(config):
        case Ok(value=values):
            model = values["ANTHROPIC_MODEL"]
        case _:
            return None
    try:
        text = MODEL_PRICES_FILE.read_text(encoding="utf-8")
    except OSError:
        return None
    match cost.read_prices(text):
        case Ok(value=prices) if model in prices.per_million:
            price_in, price_out = prices.per_million[model]
            return PricePerMillion(input=price_in, output=price_out)
        case _:
            return None


def _proposal(session: Session, stage_id: str) -> Proposal | None:
    row = repo.latest(session, stage_id)
    if row is None:
        return None
    data = row.payload
    return Proposal(
        job_id=row.job_id,
        created_at=row.created_at,
        model=row.model,
        instructions=row.instructions,
        documents=[ProposalSource(**d) for d in data.get("documents", [])],
        steps=[ProposedStep(**s) for s in data.get("steps", [])],
        checklist=[ChecklistResult(**c) for c in data.get("checklist", [])],
        left_out=int(data.get("left_out", 0)),
        used=list(row.used),
    )


def get_proposal(config: AppConfig, sessions: Sessions, stage_id: str) -> Result[ProposalView]:
    with session_scope(sessions) as session:
        found = spine_repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, spine.STAGE_MISSING)
        engagement_id, _ = found
        return Ok(
            ProposalView(
                stage_id=stage_id,
                documents=_candidates(session, engagement_id, stage_id),
                max_documents=MAX_DOCUMENTS,
                max_characters=MAX_CHARACTERS,
                price_per_million=_prices(config),
                proposal=_proposal(session, stage_id),
            )
        )


def estimate_usd(characters: int, price: PricePerMillion) -> float:
    """What one proposal of this many characters would cost at most, in US$ (the screen shows
    the same figure from the same numbers)."""
    tokens_in = PROMPT_TOKENS + round(characters * TOKENS_PER_CHARACTER)
    return round((tokens_in * price.input + OUTPUT_TOKENS * price.output) / 1_000_000, 2)


# --- Starting and running the job -------------------------------------------------------------


def _invalid(field: str, message: str) -> Err:
    return Err(ErrorKind.VALIDATION, message, {"field": field})


def _checklist(items: list[str]) -> Result[list[str]]:
    clean = list(dict.fromkeys(" ".join(i.split()) for i in items if i.strip()))
    if len(clean) > MAX_CHECKLIST or any(len(i) > CHECKLIST_ITEM_LIMIT for i in clean):
        return _invalid("checklist", BAD_CHECKLIST)
    return Ok(clean)


def start_propose(
    config: AppConfig, sessions: Sessions, stage_id: str, body: ProposeIn, enqueue: Enqueue
) -> Result[ProposeStarted]:
    match _checklist(body.checklist):
        case Err() as err:
            return err
        case Ok(value=checklist):
            pass
    chosen = list(dict.fromkeys(body.source_ids))
    if not 1 <= len(chosen) <= MAX_DOCUMENTS:
        return _invalid("source_ids", CHOOSE_DOCUMENTS)
    with session_scope(sessions) as session:
        found = spine_repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, spine.STAGE_MISSING)
        engagement_id, stage = found
        if stage.locked_at:
            return Err(ErrorKind.CONFLICT, spine.STAGE_LOCKED)
        candidates = {c.source_id: c for c in _candidates(session, engagement_id, stage_id)}
        if any(sid not in candidates for sid in chosen):
            return _invalid("source_ids", NOT_A_DOCUMENT)
        characters = sum(candidates[sid].characters for sid in chosen)
        if characters == 0:
            return _invalid("source_ids", NOTHING_TO_READ)
        if characters > MAX_CHARACTERS:
            return _invalid("source_ids", TOO_LONG)
        if stage_id in jobs_repo.unfinished_targets(session, PROPOSE_JOB):
            return Err(ErrorKind.CONFLICT, BUSY)
        job = jobs_repo.create(
            session, engagement_id=engagement_id, job_type=PROPOSE_JOB, target_id=stage_id
        )
        repo.start(session, stage_id, job.id, {"source_ids": chosen, "checklist": checklist})
        asked = {"documents": [candidates[s].filename for s in chosen], "checklist": checklist}
        audit.record(session, actor=actor_name(config), action=ASKED, target_type="stage",
                     target_id=stage_id, engagement_id=engagement_id, after=asked)  # fmt: skip
    enqueue(job.id)
    return Ok(ProposeStarted(job_id=job.id, stage_id=stage_id))


def _evidence(
    ref: str, quote: str, passages: dict[str, sp_propose.Passage], filenames: dict[str, str]
) -> ProposalEvidence | None:
    """The evidence item when the passage was sent and the quote is in it (G3, G4), else None."""
    if not grounding.verify_segments([ref], passages).passed:
        return None
    passage = passages[ref]
    if not grounding.verify_quote(quote, passage.text).passed:
        return None
    return ProposalEvidence(
        source_id=passage.source_id,
        filename=filenames[passage.source_id],
        segment_id=passage.segment_id,
        anchor=passage.anchor,
        quote=" ".join(quote.split()),
    )


def check(
    answer: ai_schemas.SPOutput,
    documents: list[sp_propose.Document],
    filenames: dict[str, str],
    checklist: list[str],
    hidden: list[str],
) -> tuple[list[ProposedStep], list[ChecklistResult], int]:
    """Only steps with at least one quote that passes, a clean name and no repeat, at most 15;
    a milestone only from Eric's checklist. The steps kept, the checklist and how many were left
    out."""
    passages = {p.ref: p for d in documents for s in d.sections for p in s.passages}
    items = {i.casefold(): i for i in checklist}
    kept: list[ProposedStep] = []
    seen: set[str] = set()
    left_out = 0
    for step in answer.steps:
        name = " ".join(step.name.split())
        key = grounding.normalise_text(name)
        evidence: list[ProposalEvidence] = []
        for item in step.evidence:
            found = _evidence(item.ref, item.quote, passages, filenames)
            if found and all(e.segment_id != found.segment_id for e in evidence):
                evidence.append(found)
        bad_name = (
            not key
            or len(name) > spine.STEP_NAME_LIMIT
            or bool(grounding.scan_redaction_terms(name, hidden))
        )
        if not evidence or bad_name or key in seen or len(kept) >= spine.MAX_STEPS:
            left_out += 1
            continue
        seen.add(key)
        kept.append(
            ProposedStep(
                n=len(kept) + 1,
                name=name,
                kind=step.kind,
                milestone=items.get(step.milestone.strip().casefold(), ""),
                evidence=evidence,
            )
        )
    mentioned: dict[str, ProposalEvidence] = {}
    for entry in answer.checklist:
        typed = items.get(entry.item.strip().casefold())
        if typed and typed not in mentioned:
            found = _evidence(entry.ref, entry.quote, passages, filenames)
            if found:
                mentioned[typed] = found
    results = [
        ChecklistResult(item=i, mentioned=i in mentioned, evidence=mentioned.get(i))
        for i in checklist
    ]
    return kept, results, left_out


def _run(config: AppConfig, sessions: Sessions, job_id: str) -> Result[str]:
    with session_scope(sessions) as session:
        row = repo.by_job(session, job_id)
        if row is None:
            return Err(ErrorKind.NOT_FOUND, NO_PROPOSAL)
        proposal_id, stage_id = row.id, row.stage_id
        request = dict(row.payload.get("request", {}))
        found = spine_repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, spine.STAGE_MISSING)
        engagement_id, stage = found
        if stage.locked_at:
            return Err(ErrorKind.CONFLICT, spine.STAGE_LOCKED)
        source_ids = [s for s in request.get("source_ids", [])
                      if s in {sid for sid, _, _ in _readable(session, engagement_id)}]  # fmt: skip
        if not source_ids:
            return _invalid("source_ids", NOT_A_DOCUMENT)
        documents = _documents(session, engagement_id, stage_id, source_ids)
        filenames = {sid: name for sid, name, _ in _readable(session, engagement_id)}
        terms = redaction.name_replacements(session, engagement_id)
        hidden = [t.term for t in terms]
        stage_text = {
            "name": redaction.hide(stage.name, terms),
            "starts_when": redaction.hide(stage.starts_when, terms),
            "ends_when": redaction.hide(stage.ends_when, terms),
        }
    checklist = [str(i) for i in request.get("checklist", [])]
    match ai_context(config):
        case Err() as err:
            return err
        case Ok(value=ctx):
            pass
    match sp_propose.propose(sessions, ctx, stage_text, checklist, documents, job_id):
        case Err() as err:
            return err
        case Ok(value=answer):
            pass
    steps, results, left_out = check(answer, documents, filenames, checklist, hidden)
    payload = {
        "documents": [{"source_id": s, "filename": filenames[s]} for s in source_ids],
        "steps": [s.model_dump() for s in steps],
        "checklist": [c.model_dump() for c in results],
        "left_out": left_out,
    }
    instructions = f"{sp_propose.STAGE_ID} v{sp_propose.prompt_version()}"
    with session_scope(sessions) as session:
        repo.finish(session, proposal_id, ctx.model, instructions, payload)
    message = PROPOSED.format(n=len(steps), steps=_plural(len(steps), "step", "steps"))
    if left_out:
        message += LEFT_OUT.format(
            m=left_out, were=_plural(left_out, "was", "were"), they=_plural(left_out, "it", "they")
        )
    return Ok(message)


def run_propose(config: AppConfig, sessions: Sessions, job_id: str) -> Result[str]:
    """The proposal job. On failure its unfinished row is removed: nothing half-made is kept."""
    result = _run(config, sessions, job_id)
    if isinstance(result, Err):
        abandon(sessions, job_id)
    return result


def abandon(sessions: Sessions, job_id: str) -> None:
    with session_scope(sessions) as session:
        row = repo.by_job(session, job_id)
        if row is not None and not row.payload.get(repo.DONE):
            repo.discard(session, row.id)


# --- Using the proposal -----------------------------------------------------------------------


def use_proposal(
    config: AppConfig, sessions: Sessions, stage_id: str, body: UseProposalIn
) -> Result[SpineView]:
    with session_scope(sessions) as session:
        found = spine_repo.stage(session, stage_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, spine.STAGE_MISSING)
        engagement_id, stage = found
        if stage.locked_at:
            return Err(ErrorKind.CONFLICT, spine.STAGE_LOCKED)
        row = repo.latest(session, stage_id)
        if row is None:
            return Err(ErrorKind.NOT_FOUND, NO_PROPOSAL)
        numbers = list(dict.fromkeys(body.steps))
        if not numbers:
            return _invalid("steps", CHOOSE_STEPS)
        proposed = {int(s["n"]): s for s in row.payload.get("steps", [])}
        if any(n not in proposed for n in numbers):
            return _invalid("steps", UNKNOWN_STEP)
        items = [
            SpineStepIn(
                name=proposed[n]["name"],
                kind=proposed[n]["kind"],
                milestone=proposed[n]["milestone"],
            )
            for n in numbers
        ]
        match spine.add_proposed(session, engagement_id, stage_id, items):
            case Err() as err:
                return err
            case Ok():
                pass
        repo.mark_used(session, row.id, numbers)
        audit.record(session, actor=actor_name(config), action="Used proposed common steps",
                     target_type="stage", target_id=stage_id, engagement_id=engagement_id,
                     after={"steps": numbers, "job_id": row.job_id})  # fmt: skip
        return Ok(spine.spine_view(session, engagement_id))
