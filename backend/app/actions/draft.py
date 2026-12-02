"""Drafting (PRD §3.7 pipeline, §4 Pipeline, §5.4 Draft): start, run and report the draft job.

In phase P3 the job reads scanned pages (S0), extracts claims from every ready source (S1) and
checks each one as it arrives (G3-G5, G10). The later stages are listed as `later`. The draft
version is created when the job starts.

Keep the reading (R2e, DECISIONS 127): each part of the run that finishes (a source read, a
source's claims extracted and checked, each later stage) is recorded on the version. Every stage
stores its results in one go at its end, so a stage that fails stores nothing. When a draft fails
after at least one source's claims were stored, it is kept as a stopped draft (never listed,
reviewed or published), and Try again carries on with the parts not yet done. The plan of the run
(spine mode or not, and which sources) is recorded too: if either changed, Try again starts over.
A draft with nothing read yet, and a refresh, are deleted as before.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.actions import causes, draft_cost, redaction, refresh, run_records
from app.actions import images as images_action
from app.actions import versions as versions_action
from app.actions.engagements import ENGAGEMENT_MISSING, actor_name
from app.actions.readiness import get_readiness
from app.config import AppConfig
from app.db import session_scope
from app.domain.enums import SourceKind
from app.domain.models import (
    ClaimRecord,
    DraftStarted,
    DraftState,
    DraftSummary,
    JobClaims,
    JobStage,
    JobView,
    OutsideFlowClaim,
    OutsideFlowClaims,
    OutsideFlowQuestion,
    ReasonCount,
    RefreshChanges,
    RejectedClaim,
    RejectedClaims,
    SourceBreakdown,
    StoppedDraft,
    VersionView,
)
from app.domain.result import Err, ErrorKind, Ok, Result
from app.pipeline import (
    s0_normalise,
    s1_extract,
    s2_canonicalise,
    s2_fit,
    s3_calibrate,
    s3b_verify,
    s3c_sensemaking,
    s4_assemble,
    s4b_translate,
    s5_questions,
)
from app.pipeline.context import AiContext, ai_context
from app.repositories import ai_calls, audit, claims, versions
from app.repositories import elements as map_repo
from app.repositories import engagements as engagements_repo
from app.repositories import jobs as jobs_repo
from app.repositories import sources as sources_repo
from app.services import parsing, prompts

Sessions = sessionmaker[Session]

# R2a (DECISIONS 123): the stages that read and check (S0 and S1 are called directly) use the
# reading model; S2, S4, S4b, S5 and the questions use the drafting model.
READING_STAGES = frozenset(
    {s2_fit.fit, s3_calibrate.calibrate, s3b_verify.verify, s3c_sensemaking.sense}
)
Enqueue = Callable[[str], None]

DRAFT_JOB = "draft"
REFRESH_JOB = "refresh"
MAP_JOBS = (DRAFT_JOB, REFRESH_JOB)
BUILDING = "building"  # the state of the version a refresh is building
FIRST_LABEL = "v0.1"
STAGES = (
    ("read", "Reading the documents"),
    ("extract", "Extracting steps from each source"),
    ("check", "Checking every quote against your documents"),
    ("compare", "Comparing sources"),
    ("verify", "Independent verification"),
    ("build", "Building the map"),
    ("questions", "Writing validation questions"),
)
BUILT = {sid for sid, _ in STAGES}  # every stage runs since phase P4
# Where the progress bar stands when each part of the run is done.
READ_SHARE, EXTRACT_SHARE, COMPARE_SHARE, VERIFY_SHARE, BUILD_SHARE = 0.05, 0.55, 0.7, 0.8, 0.9

BUSY = "A draft map is already being made."
NOT_CURRENT = "Only the current draft can be refreshed."
PUBLISHED = "This process has a published map. Reopen it as a new draft on the Published screen."
HAS_STEPS = (
    "This draft has steps you've already reviewed. Refresh it from the sources on the Review "
    "screen instead."
)
VERSION_MISSING = "That version doesn't exist."
UNEXPECTED = (
    "Something went wrong while drafting the map. Nothing was saved. Try again, or use Copy "
    "details to report it."
)


STOPPED_NOTE = (
    " The facts already read and checked are kept: Try again carries on from {stage} without "
    "reading the documents again."
)
NOTHING_SAVED = " Nothing was saved."
NO_STOPPED = "There is no stopped draft."


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def initial_stages() -> list[JobStage]:
    return [
        JobStage(id=sid, name=name, status="waiting" if sid in BUILT else "later")
        for sid, name in STAGES
    ]


def next_label(earlier: str | None) -> str:
    """v0.1 for the first draft; v0.2, v0.3 … when a new draft replaces an earlier one. A draft
    reopened from a published version ("v1.1 draft") keeps its label when it is refreshed."""
    if earlier and earlier.endswith(" draft"):
        return earlier
    if earlier and earlier.startswith("v0.") and earlier[3:].isdigit():
        return f"v0.{int(earlier[3:]) + 1}"
    return FIRST_LABEL


Stage = Callable[..., Result[object]]


def _run(
    stage: Stage,
    config: AppConfig,
    sessions: Sessions,
    ctx: AiContext,
    version_id: str,
    job_id: str,
) -> Result[object]:
    return stage(config, sessions, ctx, version_id=version_id, job_id=job_id)  # fmt: skip


def unexpected_message(sessions: Sessions, job_id: str) -> str:
    """What a draft that raised an unexpected error says: kept as a stopped draft, or not."""
    with session_scope(sessions) as session:
        job = jobs_repo.get(session, job_id)
        found = versions.stopped(session, job.engagement_id) if job and job.engagement_id else None
    if found is None or job is None or found[0].id != job.target_id:
        return UNEXPECTED
    return UNEXPECTED.replace(NOTHING_SAVED, "") + STOPPED_NOTE.format(stage=stage_name(found[1]))


def plan_unit(spine_mode: bool, source_ids: list[str]) -> str:
    """What a stopped draft must still match to be carried on (R2e)."""
    digest = hashlib.sha256(",".join(sorted(source_ids)).encode()).hexdigest()[:16]
    return f"plan:{'spine' if spine_mode else 'free'}:{digest}"


def stage_unit(sid: str, stage: Stage) -> str:
    return f"{sid}:{stage.__module__.rsplit('.', 1)[-1]}.{stage.__name__}"


def stage_name(sid: str) -> str:
    return next((name for s, name in STAGES if s == sid), sid)


def _lint(
    _config: AppConfig, sessions: Sessions, _ctx: AiContext, *, version_id: str, job_id: str
) -> Result[object]:
    """The lint rules on the assembled map; the report is stored on the version."""
    return versions_action.lint_version(sessions, version_id, ask=False)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# --- Starting ----------------------------------------------------------------------------------


def start_draft(
    config: AppConfig, sessions: Sessions, engagement_id: str, enqueue: Enqueue
) -> Result[DraftStarted]:
    match get_readiness(config, sessions, engagement_id):
        case Err() as err:
            return err
        case Ok(value=ready):
            pass
    if not ready.ready_to_draft:
        missing = ready.missing
        return Err(
            ErrorKind.CONFLICT, f"The draft can't start yet: {missing[0]}.", {"missing": missing}
        )
    if (refused := draft_cost.over_limit(config, sessions, engagement_id)) is not None:
        return refused
    with session_scope(sessions) as session:
        latest = _latest_map_job(session, engagement_id)
        if latest is not None and latest.status in jobs_repo.UNFINISHED:
            return Err(ErrorKind.CONFLICT, BUSY, {"job_id": latest.id})
        draft = versions.current_draft(session, engagement_id)
        if draft is not None and versions.reviewed_count(session, draft.id) > 0:
            return Err(ErrorKind.CONFLICT, HAS_STEPS, {"version_id": draft.id})
        if draft is None and versions.latest_published(session, engagement_id) is not None:
            return Err(ErrorKind.CONFLICT, PUBLISHED)
        # R2e: a stopped draft is carried on (run_draft starts over if its plan changed).
        stopped = versions.stopped(session, engagement_id)
        job = jobs_repo.create(
            session,
            engagement_id=engagement_id,
            job_type=DRAFT_JOB,
            target_id=stopped[0].id if stopped else None,
            stages=initial_stages(),
        )
    enqueue(job.id)
    return Ok(DraftStarted(job_id=job.id))


def start_refresh(
    config: AppConfig, sessions: Sessions, version_id: str, enqueue: Enqueue
) -> Result[DraftStarted]:
    """Refresh draft from sources (PRD §3.5): the whole pipeline again, folded into this draft."""
    with session_scope(sessions) as session:
        version = versions.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        current = versions.current_draft(session, version.engagement_id)
        if current is None or current.id != version.id:
            return Err(ErrorKind.CONFLICT, NOT_CURRENT)
    match get_readiness(config, sessions, version.engagement_id):
        case Err() as err:
            return err
        case Ok(value=ready):
            pass
    if not ready.ready_to_draft:
        missing = ready.missing
        return Err(
            ErrorKind.CONFLICT, f"The draft can't start yet: {missing[0]}.", {"missing": missing}
        )
    if (refused := draft_cost.over_limit(config, sessions, version.engagement_id)) is not None:
        return refused
    with session_scope(sessions) as session:
        latest = _latest_map_job(session, version.engagement_id)
        if latest is not None and latest.status in jobs_repo.UNFINISHED:
            return Err(ErrorKind.CONFLICT, BUSY, {"job_id": latest.id})
        job = jobs_repo.create(
            session,
            engagement_id=version.engagement_id,
            job_type=REFRESH_JOB,
            target_id=version.id,
            stages=initial_stages(),
        )
    enqueue(job.id)
    return Ok(DraftStarted(job_id=job.id))


def _latest_map_job(session: Session, engagement_id: str) -> JobView | None:
    """The newest draft or refresh job of an engagement."""
    jobs = [j for t in MAP_JOBS if (j := jobs_repo.latest(session, engagement_id, t))]
    return max(jobs, key=lambda j: j.created_at, default=None)


# --- Running -----------------------------------------------------------------------------------


class _Progress:
    """Writes the job's stages, current stage name and progress as the run moves on."""

    def __init__(self, sessions: Sessions, job_id: str) -> None:
        self.sessions = sessions
        self.job_id = job_id
        self.stages = initial_stages()

    def _save(self, *, stage: str | None = None, progress: float | None = None) -> None:
        with session_scope(self.sessions) as session:
            jobs_repo.update(
                session, self.job_id, stage=stage, progress=progress, stages=self.stages
            )

    def _set(self, sid: str, **fields: object) -> JobStage:
        stage = next(s for s in self.stages if s.id == sid)
        for name, value in fields.items():
            setattr(stage, name, value)
        return stage

    def start(self, *sids: str) -> None:
        names = [self._set(sid, status="running", started_at=now_iso()).name for sid in sids]
        self._save(stage=names[0])

    def done(self, *sids: str) -> None:
        for sid in sids:
            self._set(sid, status="done", finished_at=now_iso())
        self._save()

    def progress(self, value: float) -> None:
        self._save(progress=round(min(max(value, 0.0), 1.0), 3))

    def skip(self, sid: str) -> None:
        now = now_iso()
        self._set(sid, status="skipped", started_at=now, finished_at=now)
        self._save()

    def fail(self) -> None:
        for stage in self.stages:
            if stage.status == "running":
                stage.status = "failed"
                stage.finished_at = now_iso()
        self._save()


def discard_unfinished(sessions: Sessions, job: JobView) -> None:
    """A refresh run again (after a restart) first removes its half-built version. A draft's
    version is carried on, or removed, by run_draft itself (R2e)."""
    if job.type == REFRESH_JOB and job.engagement_id:
        with session_scope(sessions) as session:
            for half in versions.building(session, job.engagement_id):
                versions.delete(session, half.id)


def run_draft(config: AppConfig, sessions: Sessions, job_id: str) -> Result[str]:
    """Run one draft job. On failure its version is kept as a stopped draft when something was
    read, else deleted with everything stored for it (R2e)."""
    with session_scope(sessions) as session:
        job = jobs_repo.get(session, job_id)
    if job is None or job.engagement_id is None:
        return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
    discard_unfinished(sessions, job)
    progress = _Progress(sessions, job_id)
    progress.start("read")

    match ai_context(config):
        case Err() as err:
            progress.fail()
            return err
        case Ok(value=ctx):
            pass
    engagement_id = job.engagement_id
    refreshing = job.type == REFRESH_JOB
    with session_scope(sessions) as session:
        earlier = versions.current_draft(session, engagement_id)
        if refreshing and (earlier is None or earlier.id != job.target_id):
            progress.fail()
            return Err(ErrorKind.CONFLICT, NOT_CURRENT)
        # A policy or charter states what the organisation intends, not how the process runs: it
        # feeds intent statements only (§3.16, constraint 25), never the steps (P13a).
        ready = [
            s
            for s in sources_repo.list_for_engagement(session, engagement_id)
            if s.text_status == "ready" and s.kind != SourceKind.POLICY_OR_CHARTER.value
        ]
        # In spine mode (a locked stage, DECISIONS 124) the claims are fitted to the common steps
        # instead of grouped into new steps, and the stages become the map's phases once built.
        spine_mode = s2_fit.in_spine_mode(session, engagement_id)
        plan = plan_unit(spine_mode, [s.id for s in ready])
        # R2e: a stopped draft (or one a restart interrupted) is carried on if its plan holds.
        carried = versions.get(session, job.target_id) if job.target_id and not refreshing else None
        if carried is not None and plan in versions.done_units(session, carried.id):
            versions.resume(session, carried.id)
            version = carried
        else:
            if carried is not None:
                versions.delete(session, carried.id)
            version = versions.create(
                session,
                engagement_id=engagement_id,
                label=next_label(earlier.label if earlier else None),
                state=BUILDING if refreshing else "draft",
            )
            if not refreshing:
                jobs_repo.update(session, job_id, target_id=version.id)
            map_repo.add_version_sources(session, version.id, [s.id for s in ready])
            versions.mark_done(session, version.id, plan)
        done = set(versions.done_units(session, version.id))

    def finished(unit: str) -> None:
        with session_scope(sessions) as session:
            versions.mark_done(session, version.id, unit)

    def failed(err: Err) -> Err:
        stopped_at = next((s.id for s in progress.stages if s.status == "running"), "read")
        progress.fail()
        with session_scope(sessions) as session:
            units = versions.done_units(session, version.id)
            if refreshing or not any(u.startswith("extract:") for u in units):
                versions.delete(session, version.id)
                return err
            versions.stop(session, version.id, stopped_at)
        note = STOPPED_NOTE.format(stage=stage_name(stopped_at))
        return Err(err.kind, err.message.replace(NOTHING_SAVED, "") + note, err.details,
                   err.api_code)  # fmt: skip

    try:
        for source in ready:
            if source.format == "pdf" and source.ocr_pages and f"read:{source.id}" not in done:
                match s0_normalise.read_scanned_pages(
                    config, sessions, ctx.reading(), source_id=source.id, job_id=job_id
                ):
                    case Err() as err:
                        return failed(err)
                    case Ok():
                        finished(f"read:{source.id}")
        progress.done("read")
        progress.progress(READ_SHARE)

        progress.start("extract", "check")
        for index, source in enumerate(ready, start=1):
            if f"extract:{source.id}" in done:
                continue
            match s1_extract.extract_source(
                config,
                sessions,
                ctx.reading(),
                version_id=version.id,
                source_id=source.id,
                job_id=job_id,
            ):
                case Err() as err:
                    return failed(err)
                case Ok():
                    finished(f"extract:{source.id}")
            share = READ_SHARE + (EXTRACT_SHARE - READ_SHARE) * index / max(len(ready), 1)
            progress.progress(share)
        progress.done("extract", "check")

        # The later stages, each on everything stored so far (PRD §3.7).
        group: Stage = s2_fit.fit if spine_mode else s2_canonicalise.canonicalise
        build: list[Stage] = [s3c_sensemaking.sense, s4_assemble.assemble]
        if spine_mode:
            build.append(s2_fit.apply_stages)
        later: list[tuple[str, list[Stage], float]] = [
            ("compare", [group, s3_calibrate.calibrate], COMPARE_SHARE),
            ("verify", [s3b_verify.verify, s3_calibrate.ground_in_claims], VERIFY_SHARE),
            ("build", [*build, s4b_translate.translate, _lint], BUILD_SHARE),
            ("questions", [s5_questions.ask, s3c_sensemaking.ask, s4b_translate.ask], 1.0),
        ]
        for sid, stages, share in later:
            # With the verifier off, S3b only records "not run"; the stepper says it was skipped.
            skipped = sid == "verify" and not ctx.verifier_enabled
            if not skipped:
                progress.start(sid)
            for stage in stages:
                if (unit := stage_unit(sid, stage)) in done:
                    continue  # R2e: done before the draft stopped
                # R2a (DECISIONS 123): reading stages use the reading model.
                stage_ctx = ctx.reading() if stage in READING_STAGES else ctx
                if isinstance(
                    outcome := _run(stage, config, sessions, stage_ctx, version.id, job_id), Err
                ):
                    return failed(outcome)
                finished(unit)
            if skipped:
                progress.skip(sid)
            else:
                progress.done(sid)
            progress.progress(share)
    except Exception:
        failed(Err(ErrorKind.IO, UNEXPECTED))
        raise

    kept_note = ""
    made = run_records.made_with(ctx)
    record, codebook_version = made.model_dump(), made.instructions.get(prompts.CODEBOOK)
    with session_scope(sessions) as session:
        if refreshing and earlier is not None:
            before_record = versions.run_record(session, earlier.id)
            changed = refresh.fold(session, earlier.id, version.id)
            kept = changed.kept
            versions.set_label(session, earlier.id, version.label)
            versions.set_run_record(session, earlier.id, record, codebook_version)
            versions.delete(session, version.id)
            audit.record(
                session,
                actor=actor_name(config),
                action="Refreshed draft from sources",
                target_type="version",
                target_id=earlier.id,
                engagement_id=engagement_id,
                version_id=earlier.id,
                before={"label": earlier.label, "run_record": before_record},
                after={
                    "label": version.label,
                    "kept_steps": kept,
                    "run_record": record,
                    "changes": changed.model_dump(),
                },
            )
            result_id = earlier.id
            kept_note = (
                f" {_plural(kept, 'step')} you reviewed stayed as they were. {_changed(changed)}"
            )
        else:
            # The new draft replaces an earlier one none of whose steps has been reviewed yet.
            for old in versions.drafts(session, engagement_id):
                if old.id != version.id and versions.reviewed_count(session, old.id) == 0:
                    versions.delete(session, old.id)
            versions.set_run_record(session, version.id, record, codebook_version)
            versions.finish(session, version.id)
            result_id = version.id
        # PDF pictures suggested on the steps whose verified evidence cites their page (P8).
        images_action.attach_suggestions(session, result_id)
        # Cause-library entries for contested and trace-contradicted steps (P9).
        causes.collect(session, result_id)
    if refreshing:
        versions_action.lint_version(sessions, result_id)
    with session_scope(sessions) as session:
        summary = _summary(session, result_id)
    return Ok(
        f"Draft {version.label} is ready: {_plural(summary.steps, 'step')} drafted, "
        f"{summary.needs_check} to check, {_plural(summary.rejected, 'rejected claim')}, "
        f"{_plural(summary.open_questions, 'open question')}."
        f"{_aside(summary.outside_flow, summary.outside_flow_questions)}"
        f"{kept_note}"
    )


# --- Reporting ---------------------------------------------------------------------------------


def _changed(changed: RefreshChanges) -> str:
    """What the refresh drafted differently among the steps not yet reviewed, in one sentence."""
    parts = [
        f"{_plural(len(changed.new_steps), 'new step')}" if changed.new_steps else "",
        f"{_plural(len(changed.no_longer_drafted), 'step')} no longer drafted"
        if changed.no_longer_drafted
        else "",
        f"{len(changed.renamed)} renamed" if changed.renamed else "",
    ]
    listed = [p for p in parts if p]
    if not listed:
        return "The steps you hadn't reviewed came out the same as before."
    return f"Among the steps you hadn't reviewed: {', '.join(listed)}."


def last_refresh(session: Session, job: JobView | None, version_id: str) -> RefreshChanges | None:
    """What the latest refresh changed, when the newest map job is a finished refresh of this
    draft (from its audit row)."""
    if job is None or job.type != REFRESH_JOB or job.status != "done":
        return None
    if job.target_id != version_id:
        return None
    for row in audit.list_for_version(session, version_id):
        if row["action"] == "Refreshed draft from sources":
            stored = (row["after"] or {}).get("changes")
            return RefreshChanges.model_validate(stored) if stored else None
    return None


def _aside(count: int, questions: int = 0) -> str:
    """The claims and questions about other flows, when there are any (Review → Outside this
    flow)."""
    parts = [_plural(n, word) for n, word in ((count, "claim"), (questions, "question")) if n]
    if not parts:
        return ""
    return f" {' and '.join(parts)} about other flows set aside: see Outside this flow."


def _summary(session: Session, version_id: str) -> DraftSummary:
    counts = claims.counts(session, version_id)
    steps, needs_check = map_repo.step_counts(session, version_id)
    return DraftSummary(
        steps=steps,
        needs_check=needs_check,
        verified=counts.get("verified", 0),
        rejected=counts.get("rejected", 0),
        open_questions=map_repo.open_question_count(session, version_id),
        scrubbed=claims.scrub_count(session, version_id),
        outside_flow=counts.get("outside_flow", 0),
        outside_flow_questions=claims.unknown_count(session, version_id, outside_flow=True),
        sources=_by_source(session, version_id),
    )


def _reason_words(guardrail: str, reason: str) -> str:
    """A rejection reason as the Draft screen says it (DECISIONS 114)."""
    if guardrail == "G3":
        return "cites a passage that wasn't sent"
    if reason.startswith("role not found"):
        return "names a role the cited passage doesn't"
    if reason.startswith("number not found"):
        return "states a number the cited passage doesn't"
    if reason.startswith("quote longer"):
        return "quote too long"
    if guardrail == "G4":
        return "quote not found in the cited passage"
    return "failed another check"


def _by_source(session: Session, version_id: str) -> list[SourceBreakdown]:
    """What each source gave the draft, in the order drafted (DECISIONS 114). Names hidden."""
    order = map_repo.version_source_ids(session, version_id)
    found = {s.id: s for s in sources_repo.get_many(session, order)}
    if not found:
        return []
    terms = redaction.name_replacements(session, next(iter(found.values())).engagement_id)
    facts: dict[str, list[tuple[str, str, str]]] = {sid: [] for sid in found}
    for source_id, status, guardrail, reason in claims.reading_facts(session, version_id):
        if source_id in facts:
            facts[source_id].append((status, guardrail, reason))
    steps = map_repo.steps_citing(session, version_id, list(found))
    out = []
    for sid, source in found.items():
        rows = facts[sid]
        reasons: dict[str, int] = {}
        for status, guardrail, reason in rows:
            if status == "rejected":
                words = _reason_words(guardrail, reason)
                reasons[words] = reasons.get(words, 0) + 1
        out.append(
            SourceBreakdown(
                source_id=sid,
                filename=redaction.hide(source.filename, terms),
                kind=source.kind,
                found=len(rows),
                verified=sum(r[0] == "verified" for r in rows),
                rejected=sum(r[0] == "rejected" for r in rows),
                outside_flow=sum(r[0] == "outside_flow" for r in rows),
                steps=steps.get(sid, 0),
                reasons=[
                    ReasonCount(reason=k, count=v)
                    for k, v in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))
                ],
            )
        )
    return out


def with_progress(session: Session, job: JobView) -> JobView:
    """A draft job with its token usage and the claims checked so far (API_CONTRACT → Jobs)."""
    if job.type not in MAP_JOBS:
        return job
    usage = ai_calls.usage_for_job(session, job.id)
    checked = JobClaims()
    target = job.target_id
    if job.type == REFRESH_JOB and job.engagement_id:  # claims are checked into the new version
        half = versions.building(session, job.engagement_id)
        target = half[0].id if half else None
    if target and versions.get(session, target) is not None:
        counts = claims.counts(session, target)
        checked = JobClaims(verified=counts.get("verified", 0), rejected=counts.get("rejected", 0))
    return job.model_copy(update={"usage": usage, "claims": checked})


def get_draft(sessions: Sessions, engagement_id: str) -> Result[DraftState]:
    with session_scope(sessions) as session:
        if engagements_repo.get(session, engagement_id) is None:
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        job = _latest_map_job(session, engagement_id)
        unfinished = job is not None and job.status in jobs_repo.UNFINISHED
        # A new draft being made isn't shown until it is done; a refreshed draft stays shown.
        building = job.target_id if job and unfinished and job.type == DRAFT_JOB else None
        current: VersionView | None = next(
            (v for v in versions.drafts(session, engagement_id) if v.id != building), None
        )
        return Ok(
            DraftState(
                job=with_progress(session, job) if job else None,
                version=current,
                summary=_summary(session, current.id) if current else None,
                last_refresh=last_refresh(session, job, current.id) if current else None,
                stopped=None if unfinished else _stopped(session, engagement_id),
            )
        )


def _stopped(session: Session, engagement_id: str) -> StoppedDraft | None:
    found = versions.stopped(session, engagement_id)
    if found is None:
        return None
    version, stage = found
    units = versions.done_units(session, version.id)
    return StoppedDraft(
        version_id=version.id,
        label=version.label,
        stage=stage,
        stage_name=stage_name(stage),
        sources_read=sum(1 for u in units if u.startswith("extract:")),
        claims_kept=claims.counts(session, version.id).get("verified", 0),
    )


def delete_stopped(config: AppConfig, sessions: Sessions, engagement_id: str) -> Result[None]:
    """Delete a stopped draft and what it read; the next draft starts from the beginning."""
    with session_scope(sessions) as session:
        if engagements_repo.get(session, engagement_id) is None:
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        latest = _latest_map_job(session, engagement_id)
        if latest is not None and latest.status in jobs_repo.UNFINISHED:
            return Err(ErrorKind.CONFLICT, BUSY, {"job_id": latest.id})
        found = versions.stopped(session, engagement_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, NO_STOPPED)
        version, stage = found
        versions.delete(session, version.id)
        audit.record(session, actor=actor_name(config), action="Deleted stopped draft",
                     target_type="version", target_id=version.id, engagement_id=engagement_id,
                     before={"label": version.label, "stopped_stage": stage},
                     after=None)  # fmt: skip
    return Ok(None)


def _first_passage(
    cited: dict[str, tuple[Any, str]], segment_ids: list[str]
) -> tuple[str, str | None]:
    """The anchor and ID of the first cited passage still stored ("", None when gone)."""
    first = next((cited[s] for s in segment_ids if s in cited), None)
    if first is None:
        return "", None
    seg, fmt = first
    anchor = parsing.segment_anchor(fmt=fmt, seq=seg.seq, page=seg.page, section=seg.section,
                                    text=seg.text, start_ms=seg.start_ms)  # fmt: skip
    return anchor, seg.id


def _source_names(session: Session, rows: list[tuple[str, ClaimRecord]]) -> dict[str, str]:
    names: dict[str, str] = {}
    for _, record in rows:
        if record.source_id not in names:
            source = sources_repo.get(session, record.source_id)
            names[record.source_id] = source.filename if source else ""
    return names


def rejected_claims(sessions: Sessions, version_id: str) -> Result[RejectedClaims]:
    with session_scope(sessions) as session:
        version = versions.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        terms = redaction.name_replacements(session, version.engagement_id)
        rows = claims.rejected_rows(session, version_id)
        cited = sources_repo.segment_rows(
            session, [sid for _, record in rows for sid in record.segment_ids]
        )
        names = _source_names(session, rows)
        items = []
        for claim_id, record in rows:
            anchor, segment_id = _first_passage(cited, record.segment_ids)
            items.append(
                RejectedClaim(
                    id=claim_id,
                    claim_text=redaction.hide(str(record.payload.get("text", "")), terms),
                    source_id=record.source_id,
                    source_name=redaction.hide(names[record.source_id], terms),
                    anchor=anchor,
                    reason=redaction.hide(record.rejection_reason, terms),
                    guardrail=record.rejection_guardrail,
                    stage=record.stage,
                    passage_available=segment_id is not None,
                    segment_id=segment_id,
                )
            )
        return Ok(
            RejectedClaims(
                items=items,
                total=len(items),
                scrub_count=claims.scrub_count(session, version_id),
                instruction_like_count=sources_repo.instruction_like_count(
                    session, version.engagement_id
                ),
            )
        )


def outside_flow(sessions: Sessions, version_id: str) -> Result[OutsideFlowClaims]:
    """Claims that passed every check but describe another flow the documents also cover
    (DECISIONS 81): kept out of this map, listed so nothing is dropped silently."""
    with session_scope(sessions) as session:
        version = versions.get(session, version_id)
        if version is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        terms = redaction.name_replacements(session, version.engagement_id)
        rows = claims.outside_flow_rows(session, version_id)
        asked = claims.list_unknowns(session, version_id, outside_flow=True)
        cited = sources_repo.segment_rows(
            session,
            [sid for _, record in rows for sid in record.segment_ids]
            + [sid for u in asked for sid in u.segment_ids],
        )
        names = _source_names(session, rows)
        for u in asked:
            if u.source_id not in names:
                source = sources_repo.get(session, u.source_id)
                names[u.source_id] = source.filename if source else ""
        items = []
        for claim_id, record in rows:
            anchor, segment_id = _first_passage(cited, record.segment_ids)
            items.append(
                OutsideFlowClaim(
                    id=claim_id,
                    claim_text=redaction.hide(str(record.payload.get("text", "")), terms),
                    claim_type=record.claim_type,
                    source_id=record.source_id,
                    source_name=redaction.hide(names[record.source_id], terms),
                    anchor=anchor,
                    passage_available=segment_id is not None,
                    segment_id=segment_id,
                )
            )
        questions = []
        for u in asked:
            anchor, segment_id = _first_passage(cited, u.segment_ids)
            questions.append(
                OutsideFlowQuestion(
                    question=redaction.hide(u.question, terms),
                    source_id=u.source_id,
                    source_name=redaction.hide(names[u.source_id], terms),
                    anchor=anchor,
                    passage_available=segment_id is not None,
                    segment_id=segment_id,
                )
            )
        return Ok(
            OutsideFlowClaims(items=items, questions=questions, total=len(items) + len(questions))
        )
