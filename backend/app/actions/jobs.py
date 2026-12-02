"""Jobs (PRD §4 Pipeline): run, report and resume background work.

`run_job` is what the worker thread (app/worker.py) calls for each job ID. Every outcome is written
to the jobs table, including unexpected errors, so a job never stays "running" forever.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from app.actions import (
    comparisons,
    draft,
    event_logs,
    gap,
    intent_ai,
    interview,
    log_alignment,
    sources,
    spine_proposal,
)
from app.config import AppConfig
from app.db import session_scope
from app.domain.models import JobView
from app.domain.result import Err, ErrorKind, Ok, Result
from app.repositories import ai_calls
from app.repositories import jobs as repo
from app.repositories import sources as sources_repo

log = logging.getLogger(__name__)
Sessions = sessionmaker[Session]
Enqueue = Callable[[str], None]

JOB_MISSING = "That job doesn't exist."
# Jobs whose AI usage is shown on the job itself.
AI_JOBS = (*gap.GAP_JOBS, interview.GUIDE_JOB, log_alignment.ALIGN_JOB, *intent_ai.INTENT_JOBS)
READ_STAGE = "Reading the file"
UNEXPECTED = (
    "Something went wrong while reading this file. Nothing else was changed. "
    "Try uploading it again, or use Copy details to report it."
)


def get_job(sessions: Sessions, job_id: str) -> Result[JobView]:
    with session_scope(sessions) as session:
        job = repo.get(session, job_id)
        if job is None:
            return Err(ErrorKind.NOT_FOUND, JOB_MISSING)
        if job.type in AI_JOBS:
            return Ok(job.model_copy(update={"usage": ai_calls.usage_for_job(session, job.id)}))
        return Ok(draft.with_progress(session, job))


def _finish(sessions: Sessions, job_id: str, result: Result[str]) -> None:
    with session_scope(sessions) as session:
        match result:
            case Ok(value=message):
                repo.update(session, job_id, status="done", progress=1.0, message=message)
            case Err(kind=ErrorKind.NOT_FOUND):
                repo.update(
                    session,
                    job_id,
                    status="done",
                    progress=1.0,
                    message="The source was deleted before it was read.",
                )
            case Err(message=message):
                repo.update(session, job_id, status="failed", error=message)


def _run_read(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = sources.read_source(config, sessions, job.target_id or "")
    except Exception as exc:  # recorded for Eric in plain words, and in the app log for a fix
        log.exception("Reading job %s failed", job.id)
        sources.mark_unreadable(sessions, job.target_id or "", UNEXPECTED)
        result = Err(ErrorKind.IO, UNEXPECTED, {"type": type(exc).__name__})
    _finish(sessions, job.id, result)


def _run_draft(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = draft.run_draft(config, sessions, job.id)
    except Exception as exc:  # run_draft already removed its version, or kept it stopped (R2e)
        log.exception("Draft job %s failed", job.id)
        message = draft.unexpected_message(sessions, job.id)
        result = Err(ErrorKind.IO, message, {"type": type(exc).__name__})
    with session_scope(sessions) as session:
        match result:
            case Ok(value=message):
                repo.update(session, job.id, status="done", progress=1.0, message=message)
            case Err(message=message):
                repo.update(session, job.id, status="failed", error=message)


def _run_gap(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = gap.run_analysis(config, sessions, job.id)
    except Exception as exc:  # the analysis was already marked failed by run_analysis
        log.exception("Gap analysis job %s failed", job.id)
        result = Err(ErrorKind.IO, gap.UNEXPECTED, {"type": type(exc).__name__})
    with session_scope(sessions) as session:
        match result:
            case Ok(value=message):
                repo.update(session, job.id, status="done", progress=1.0, message=message)
            case Err(message=message):
                repo.update(session, job.id, status="failed", error=message)


def _run_guide(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = interview.run_guide(config, sessions, job.id)
    except Exception as exc:  # nothing is saved before the guide is complete
        log.exception("Interview guide job %s failed", job.id)
        result = Err(ErrorKind.IO, interview.GUIDE_FAILED, {"type": type(exc).__name__})
    _finish(sessions, job.id, result)


def _run_import(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = event_logs.run_import(config, sessions, job.id)
    except Exception as exc:  # the events saved so far are removed by mark_failed (R12)
        log.exception("System log import job %s failed", job.id)
        event_logs.mark_failed(sessions, job.target_id or "")
        result = Err(ErrorKind.IO, event_logs.UNEXPECTED, {"type": type(exc).__name__})
    _record(sessions, job.id, result)


def _run_align(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = log_alignment.run_suggest(config, sessions, job.id)
    except Exception as exc:  # suggestions are stored only at the very end
        log.exception("Alignment suggestion job %s failed", job.id)
        result = Err(ErrorKind.IO, log_alignment.UNEXPECTED, {"type": type(exc).__name__})
    _record(sessions, job.id, result)


def _run_country_match(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = comparisons.run_suggest(config, sessions, job.id)
    except Exception as exc:  # suggestions are stored only at the very end
        log.exception("Country matching job %s failed", job.id)
        result = Err(ErrorKind.IO, comparisons.UNEXPECTED, {"type": type(exc).__name__})
    _record(sessions, job.id, result)


def _run_spine_proposal(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    try:
        result = spine_proposal.run_propose(config, sessions, job.id)
    except Exception as exc:  # the proposal is stored only at the very end
        log.exception("Common step proposal job %s failed", job.id)
        spine_proposal.abandon(sessions, job.id)
        result = Err(ErrorKind.IO, spine_proposal.UNEXPECTED, {"type": type(exc).__name__})
    _record(sessions, job.id, result)


def _run_intent(config: AppConfig, sessions: Sessions, job: JobView) -> None:
    run = intent_ai.run_extract if job.type == intent_ai.EXTRACT_JOB else intent_ai.run_compare
    try:
        result = run(config, sessions, job.id)
    except Exception as exc:  # proposals are stored only at the very end
        log.exception("Intent job %s failed", job.id)
        result = Err(ErrorKind.IO, intent_ai.UNEXPECTED, {"type": type(exc).__name__})
    _record(sessions, job.id, result)


def _record(sessions: Sessions, job_id: str, result: Result[str]) -> None:
    with session_scope(sessions) as session:
        match result:
            case Ok(value=message):
                repo.update(session, job_id, status="done", progress=1.0, message=message)
            case Err(message=message):
                repo.update(session, job_id, status="failed", error=message)


def run_job(config: AppConfig, sessions: Sessions, job_id: str) -> None:
    """Run one job and record how it went. Jobs already finished are left alone."""
    with session_scope(sessions) as session:
        job = repo.get(session, job_id)
        if job is None or job.status not in repo.UNFINISHED:
            return
        first_stage = READ_STAGE if job.type == sources.READ_JOB else ""
        repo.update(session, job_id, status="running", stage=first_stage, progress=0.0)
    if job.type == sources.READ_JOB:
        _run_read(config, sessions, job)
    elif job.type in draft.MAP_JOBS:
        _run_draft(config, sessions, job)
    elif job.type in gap.GAP_JOBS:
        _run_gap(config, sessions, job)
    elif job.type == interview.GUIDE_JOB:
        _run_guide(config, sessions, job)
    elif job.type == event_logs.IMPORT_JOB:
        _run_import(config, sessions, job)
    elif job.type == log_alignment.ALIGN_JOB:
        _run_align(config, sessions, job)
    elif job.type in intent_ai.INTENT_JOBS:
        _run_intent(config, sessions, job)
    elif job.type == comparisons.MATCH_JOB:
        _run_country_match(config, sessions, job)
    elif job.type == spine_proposal.PROPOSE_JOB:
        _run_spine_proposal(config, sessions, job)
    else:
        _finish(sessions, job_id, Err(ErrorKind.VALIDATION, f"Unknown job type: {job.type}."))


def resume_jobs(sessions: Sessions, enqueue: Enqueue) -> list[str]:
    """At start-up: run unfinished jobs again, and read files still waiting (e.g. from phase P1)."""
    with session_scope(sessions) as session:
        waiting = repo.unfinished(session)
        for job in waiting:
            repo.update(session, job.id, status="queued", stage="", progress=0.0)
        busy = repo.unfinished_targets(session, sources.READ_JOB)
        created = [
            repo.create(
                session,
                engagement_id=info.engagement_id,
                job_type=sources.READ_JOB,
                target_id=info.id,
            )
            for info in sources_repo.pending(session)
            if info.id not in busy
        ]
    job_ids = [job.id for job in waiting] + [job.id for job in created]
    for job_id in job_ids:
        enqueue(job_id)
    return job_ids
