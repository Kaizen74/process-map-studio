"""Source actions (PRD §4 Sources, §3.7 S0): upload, read, registry edits, delete, passages.

Uploads are stored and then read by a background job (phase P2): documents into anchored passages,
transcripts into speaker turns. Images inside PDFs become suggestions only.
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, BinaryIO

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction
from app.actions import versions as versions_action
from app.actions.engagements import ENGAGEMENT_MISSING, actor_name
from app.actions.redaction import NAME_ORIGINS
from app.config import AppConfig
from app.db import session_scope
from app.domain.enums import SourceKind
from app.domain.models import (
    NameReplacement,
    ParsedDocument,
    SegmentPage,
    SegmentPatch,
    SegmentView,
    SopCounts,
    SopEntry,
    SopMapLine,
    SopRegister,
    SourcePatch,
    SourceReadInfo,
    SourceView,
    SpeakerView,
)
from app.domain.result import Err, ErrorKind, Ok, Result
from app.repositories import audit
from app.repositories import claims as claims_repo
from app.repositories import elements as map_repo
from app.repositories import engagements as engagements_repo
from app.repositories import jobs as jobs_repo
from app.repositories import outline as outline_repo
from app.repositories import redaction as redaction_repo
from app.repositories import sources as repo
from app.repositories import versions as versions_repo
from app.services import exports, grounding, parsing
from app.services import images as pictures
from app.services import sop_register as register_rules
from app.services.grounding import DEFAULT_REPLACEMENT

Sessions = sessionmaker[Session]
Enqueue = Callable[[str], None]

MAX_BYTES = 50 * 1024 * 1024
FORMATS = {"docx", "pdf", "txt", "vtt", "srt", "xlsx", "csv", "eml"}
READ_JOB = "read_source"
SOURCE_MISSING = "That source doesn't exist. It may have been deleted."
BAD_FORMAT = "Process Map Studio reads .docx, .pdf, .txt, .vtt, .srt, .xlsx, .csv and .eml files."
TOO_BIG = "That file is larger than 50 MB. Split it or save a smaller copy, then upload again."
EMPTY = "The file is empty."
BAD_KIND = "Please choose what kind of source this is."
BAD_DATE = "Please enter the version date as YYYY-MM-DD, YYYY-MM or YYYY, or leave it blank."
BAD_OWNER = "Owner: up to 120 characters, one line."
CANT_READ_TAIL = " Check it opens on your computer, then upload it again."
# §3.20 (DECISIONS 110): the SOP register.
SOP_KINDS = frozenset({SourceKind.SOP.value, SourceKind.MANUAL.value})
REGISTER_DATE = re.compile(r"^\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?$")
BAD_REGISTER_DATE = "Enter the date as YYYY, YYYY-MM or YYYY-MM-DD, or leave it blank."
BAD_TITLE = "Title: up to 200 characters, one line."
BAD_ROLE = "Choose one of this engagement's roles."
BAD_OTHER_ROLE = "Name the role in up to 80 characters, one line."
PERSON = "Name the role, not the person."
NOT_AN_SOP = "Only an SOP or a manual has an owner role, an updater and review dates."


def guess_kind(filename: str) -> SourceKind:
    """A sensible default kind from the file name; Eric can change it in the registry."""
    name = filename.lower()
    if name.endswith((".xlsx", ".csv")):
        return SourceKind.WORKING_SPREADSHEET
    if name.endswith(".eml"):
        return SourceKind.EMAIL_THREAD
    if "charter" in name or "policy" in name:  # intent sources (§3.16, P13a)
        return SourceKind.POLICY_OR_CHARTER
    if name.endswith((".vtt", ".srt")) or "transcript" in name or "interview" in name:
        return SourceKind.INTERVIEW_TRANSCRIPT
    if (
        re.search(r"(^|[^a-z])jd([^a-z]|$)", name)
        or "job description" in name
        or "job_description" in name
    ):
        return SourceKind.JOB_DESCRIPTION
    if "sop" in name:
        return SourceKind.SOP
    if "manual" in name:
        return SourceKind.MANUAL
    return SourceKind.OTHER


def _check_meta(
    kind: str | None, version_date: str | None, owner: str | None
) -> Result[dict[str, object]]:
    fields: dict[str, object] = {}
    if kind is not None:
        if kind not in {k.value for k in SourceKind}:
            return Err(ErrorKind.VALIDATION, BAD_KIND, {"field": "kind"})
        fields["kind"] = kind
    if version_date is not None:
        date = version_date.strip()
        # DECISIONS 112: a month or a year too, as the Capability Compass writes them.
        if date and not REGISTER_DATE.match(date):
            return Err(ErrorKind.VALIDATION, BAD_DATE, {"field": "version_date"})
        fields["version_date"] = date
    if owner is not None:
        text = owner.strip()
        if len(text) > 120 or "\n" in text:
            return Err(ErrorKind.VALIDATION, BAD_OWNER, {"field": "owner"})
        fields["owner"] = text
    return Ok(fields)


def _save_upload(stream: BinaryIO, target: Path) -> Result[int]:
    """Copy the upload to disk in chunks, stopping at the size limit."""
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with target.open("wb") as out:
            while chunk := stream.read(1024 * 1024):
                written += len(chunk)
                if written > MAX_BYTES:
                    out.close()
                    target.unlink(missing_ok=True)
                    return Err(ErrorKind.VALIDATION, TOO_BIG, {"field": "file"})
                out.write(chunk)
    except OSError as exc:
        target.unlink(missing_ok=True)
        return Err(
            ErrorKind.IO,
            "The file couldn't be saved in the app's data folder.",
            {"reason": type(exc).__name__},
        )
    if written == 0:
        target.unlink(missing_ok=True)
        return Err(ErrorKind.VALIDATION, EMPTY, {"field": "file"})
    return Ok(written)


def _parse(info: SourceReadInfo) -> Result[ParsedDocument]:
    """Read the stored file the way its format and kind call for (API_CONTRACT.md → Sources)."""
    path = Path(info.stored_path)
    transcript = info.kind == SourceKind.INTERVIEW_TRANSCRIPT.value
    if info.format == "vtt":
        return parsing.parse_vtt(path)
    if info.format == "srt":
        return parsing.parse_srt(path)
    if info.format == "xlsx":  # spreadsheets and emails (R11) are read the same whatever the kind
        return parsing.parse_xlsx(path)
    if info.format == "csv":
        return parsing.parse_csv(path)
    if info.format == "eml":
        return parsing.parse_eml(path)
    if info.format == "txt":
        return (
            parsing.parse_transcript_text(path) if transcript else parsing.parse_text_document(path)
        )
    if info.format == "docx":
        result = parsing.parse_docx(path)
    elif transcript:
        result = parsing.parse_pdf_text(path)
    else:  # a process document: running headers, contents and broken lines tidied (DECISIONS 114)
        result = parsing.parse_pdf_document(path)
    match result:
        case Ok(value=document) if transcript:
            return Ok(
                document.model_copy(update={"segments": parsing.detect_speakers(document.segments)})
            )
        case _:
            return result


def _queue_read(session: Session, engagement_id: str, source_id: str) -> str:
    job = jobs_repo.create(
        session, engagement_id=engagement_id, job_type=READ_JOB, target_id=source_id
    )
    return job.id


def _public(session: Session, view: SourceView) -> SourceView:
    """The source as shown outside the owner-only places: names hidden in file name and error."""
    terms = redaction.name_replacements(session, view.engagement_id)
    return view.model_copy(
        update={
            "filename": redaction.hide(view.filename, terms),
            "error": redaction.hide(view.error, terms),
        }
    )


def upload_source(
    config: AppConfig,
    sessions: Sessions,
    engagement_id: str,
    *,
    filename: str,
    stream: BinaryIO,
    content_type: str,
    enqueue: Enqueue,
    kind: str | None = None,
    version_date: str | None = None,
    owner: str | None = None,
    controlled_copy: bool = False,
) -> Result[SourceView]:
    """Store the file and queue it to be read in the background (PRD §4: parsing runs as a job)."""
    display_name = Path(filename or "").name.strip() or "unnamed"
    fmt = Path(display_name).suffix.lower().lstrip(".")
    if fmt not in FORMATS:
        return Err(ErrorKind.VALIDATION, BAD_FORMAT, {"field": "file"})
    match _check_meta(kind or guess_kind(display_name).value, version_date, owner):
        case Err() as err:
            return err
        case Ok(value=meta):
            pass
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)

    source_id = str(uuid.uuid4())
    target = config.data_dir / "sources" / engagement_id / f"{source_id}.{fmt}"
    match _save_upload(stream, target):
        case Err() as err:
            return err
        case Ok():
            pass

    actor = actor_name(config)
    with session_scope(sessions) as session:
        repo.create(
            session,
            source_id,
            {
                "engagement_id": engagement_id,
                "filename": display_name,
                "stored_path": str(target),
                "mime": content_type or "",
                "format": fmt,
                "controlled_copy": controlled_copy,
                "text_status": "pending",
                **meta,
            },
        )
        job_id = _queue_read(session, engagement_id, source_id)
        engagements_repo.touch(session, engagement_id)
        audit.record(
            session,
            actor=actor,
            action="Added source",
            target_type="source",
            target_id=source_id,
            engagement_id=engagement_id,
            after={"filename": display_name, "kind": meta["kind"]},
        )
        stored = repo.get(session, source_id)
        assert stored is not None
        view = _public(session, stored)
    enqueue(job_id)  # after the commit, so the worker finds the rows
    return Ok(view.model_copy(update={"job_id": job_id}))


def read_source(config: AppConfig, sessions: Sessions, source_id: str) -> Result[str]:
    """The reading job: parse the stored file into passages (PRD §3.7 S0).

    Flags instruction-like passages (G9), adds name-like speaker labels to the redaction terms
    (G10) and saves PDF images as suggestions. A file that can't be read is marked failed with a
    plain reason; its row stays so Eric can see it.
    """
    with session_scope(sessions) as session:
        info = repo.reading_info(session, source_id)
        if info is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        known_roles = engagements_repo.role_names(session, info.engagement_id)
        want_images = info.format == "pdf" and not repo.has_images(session, source_id)

    match _parse(info):
        case Err(message=message) as err:
            mark_unreadable(sessions, source_id, message + CANT_READ_TAIL)
            return Err(err.kind, message + CANT_READ_TAIL, err.details)
        case Ok(value=document):
            pass
    segments = [
        s.model_copy(update={"instruction_like": grounding.detect_instruction_like(s.text)})
        for s in document.segments
    ]
    images = parsing.extract_pdf_images(Path(info.stored_path)) if want_images else Ok([])
    names = sorted(
        {s.speaker_label for s in segments if parsing.looks_like_name(s.speaker_label, known_roles)}
    )

    with session_scope(sessions) as session:
        if repo.reading_info(session, source_id) is None:  # deleted while it was being read
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        repo.replace_segments(session, source_id, segments)
        repo.set_read_result(
            session,
            source_id,
            status="ready",
            ocr_pages=document.ocr_pages,
            diagram_pages=document.diagram_pages,
        )
        for hidden in _people_to_hide(document.hidden_names, known_roles):  # email headers (R11)
            if redaction_repo.find(session, info.engagement_id, hidden, NAME_ORIGINS) is None:
                redaction_repo.add(
                    session,
                    engagement_id=info.engagement_id,
                    term=hidden,
                    replacement=DEFAULT_REPLACEMENT,
                    origin="email_header",
                )
        for name in names:
            if redaction_repo.find(session, info.engagement_id, name, NAME_ORIGINS) is None:
                redaction_repo.add(
                    session,
                    engagement_id=info.engagement_id,
                    term=name,
                    replacement=DEFAULT_REPLACEMENT,
                    origin="speaker_map",
                )
        if isinstance(images, Ok) and images.value:
            folder = config.data_dir / "images" / info.engagement_id
            folder.mkdir(parents=True, exist_ok=True)
            for number, image in enumerate(images.value, start=1):
                # Saved already re-encoded without metadata (constraint 11), with a thumbnail.
                match pictures.clean_extracted(image.data):
                    case Err():
                        continue  # a picture that can't be opened isn't worth suggesting
                    case Ok(value=(clean, facts)):
                        pass
                path = folder / f"{source_id}-p{image.page}-{number}.{facts.extension}"
                path.write_bytes(clean)
                if isinstance(thumb := pictures.make_thumbnail(clean), Ok):
                    pictures.thumb_path(str(path)).write_bytes(thumb.value)
                repo.add_suggested_image(
                    session,
                    source_id=source_id,
                    stored_path=str(path),
                    page=image.page,
                    caption=f"Image from {info.filename}, page {image.page}",
                )
    return Ok(f"Read {len(segments)} passages.")


def _people_to_hide(names: list[str], known_roles: frozenset[str]) -> list[str]:
    """From an email's headers: every address, and each display name that looks like a person's
    name ("Tan, Wei Ming"), not a team or one of the engagement's roles ("Load Control")."""
    return [
        n for n in names if "@" in n or parsing.looks_like_name(n.replace(",", " "), known_roles)
    ]


def mark_unreadable(sessions: Sessions, source_id: str, message: str) -> None:
    with session_scope(sessions) as session:
        repo.set_read_result(session, source_id, status="failed", error=message)


def list_sources(sessions: Sessions, engagement_id: str) -> Result[list[SourceView]]:
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        views = repo.list_for_engagement(session, engagement_id)
        found = _current_map_citations(session, engagement_id)
        coverage = _coverage(session, [v.id for v in views], found)
        usage = _usage(session, engagement_id, [v.id for v in views])
        return Ok(
            [
                _public(session, v).model_copy(
                    update={"coverage_pct": coverage[v.id], **usage[v.id]}
                )
                for v in views
            ]
        )


STATE_WORDS = {"draft": "draft", "published": "published", "superseded": "earlier version"}


def _usage(
    session: Session, engagement_id: str, source_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """DECISIONS 114: the versions drafted from each source and the current map's steps built
    from it, so deleting a source a draft depends on is never a surprise."""
    made = versions_repo.made_from(session, source_ids)
    version_id = versions_repo.current_map_id(session, engagement_id)
    citing = map_repo.steps_citing(session, version_id, source_ids) if version_id else {}
    return {
        sid: {
            "used_by": [f"{label} ({STATE_WORDS.get(state, state)})" for label, state in made[sid]],
            "steps_citing": citing.get(sid, 0),
        }
        for sid in source_ids
    }


def sop_register(sessions: Sessions, engagement_id: str) -> Result[SopRegister]:
    """§3.20 (DECISIONS 110): the SOPs and manuals with their owners, updaters, review dates and
    controlled copies, and the counts the Sources screen shows. Names hidden."""
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        views = [_public(session, v) for v in repo.list_for_engagement(session, engagement_id)]
        terms = redaction.name_replacements(session, engagement_id)
        roles = {r.id: r.name for r in engagements_repo.list_roles(session, engagement_id)}
        line = _map_line(session, engagement_id)
    found = register_rules.entries(views, roles, date.today().isoformat())
    hidden = [
        SopEntry.model_validate(asdict(e)).model_copy(
            update={
                "title": redaction.hide(e.title, terms),
                "owner": redaction.hide(e.owner, terms),
                "updated_by": redaction.hide(e.updated_by, terms),
            }
        )
        for e in found
    ]
    return Ok(SopRegister(counts=SopCounts.model_validate(asdict(register_rules.counts(found))),
                          entries=hidden, map=line))  # fmt: skip


def _map_line(session: Session, engagement_id: str) -> SopMapLine | None:
    """DECISIONS 113: on the map Eric is working on (the draft, else the latest published
    version), the steps citing no SOP or manual."""
    version_id = versions_repo.current_map_id(session, engagement_id)
    version = versions_repo.get(session, version_id) if version_id else None
    graph = versions_action.build_graph(session, version_id) if version_id else None
    if version is None or graph is None:
        return None
    steps = exports.steps(exports.on_the_map(graph))
    uncited = register_rules.uncited_steps(steps)
    return SopMapLine(version_label=version.label, steps=len(steps), uncited=len(uncited),
                      uncited_ids=uncited)  # fmt: skip


def get_source(sessions: Sessions, source_id: str) -> Result[SourceView]:
    with session_scope(sessions) as session:
        view = repo.get(session, source_id)
        if view is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        found = _current_map_citations(session, view.engagement_id)
        coverage = _coverage(session, [source_id], found)[source_id]
        usage = _usage(session, view.engagement_id, [source_id])[source_id]
        return Ok(_public(session, view).model_copy(update={"coverage_pct": coverage, **usage}))


def _reading_changes(fmt: str, old_kind: str, new_kind: str) -> bool:
    """Whether a new kind means the file must be read again (transcript ↔ document)."""
    transcript = SourceKind.INTERVIEW_TRANSCRIPT.value
    return fmt in {"txt", "docx", "pdf"} and (old_kind == transcript) != (new_kind == transcript)


def update_source(
    config: AppConfig, sessions: Sessions, source_id: str, data: SourcePatch, enqueue: Enqueue
) -> Result[SourceView]:
    sent = data.model_dump(exclude_unset=True)
    match _check_meta(sent.get("kind"), sent.get("version_date"), sent.get("owner")):
        case Err() as err:
            return err
        case Ok(value=fields):
            pass
    if sent.get("controlled_copy") is not None:
        fields["controlled_copy"] = bool(sent["controlled_copy"])
        fields["controlled_copy_set"] = True  # §3.20: Eric set it, so "no" now means no
    actor = actor_name(config)
    job_id = None
    with session_scope(sessions) as session:
        before = repo.get(session, source_id)
        if before is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        match _register_fields(session, before, sent, str(fields.get("kind", before.kind))):
            case Err() as err:
                return err
            case Ok(value=register):
                fields.update(register)
        changed = {k: v for k, v in fields.items() if getattr(before, k) != v}
        if (
            "kind" in changed
            and _reading_changes(before.format, before.kind, str(changed["kind"]))
            and not repo.has_corrected_segments(session, source_id)
        ):
            fields["text_status"] = "pending"
            fields["error"] = ""
            job_id = _queue_read(session, before.engagement_id, source_id)
        updated = repo.update(session, source_id, fields)
        assert updated is not None
        view = _public(session, updated)
        if changed:
            engagements_repo.touch(session, before.engagement_id)
            audit.record(
                session,
                actor=actor,
                action="Edited source details",
                target_type="source",
                target_id=source_id,
                engagement_id=before.engagement_id,
                before={k: getattr(before, k) for k in changed},
                after=changed,
            )
    if job_id:
        enqueue(job_id)
        return Ok(view.model_copy(update={"job_id": job_id}))
    return Ok(view)


def _register_fields(session: Session, before: SourceView, sent: dict[str, Any],
                     kind: str) -> Result[dict[str, object]]:  # fmt: skip
    """§3.20 (DECISIONS 110): the SOP register fields sent, checked. Roles are the engagement's;
    "other role" text and the title never hold a name on the list of names to hide; choosing a
    role clears the other text and the other way round."""
    register = {
        "title", "owner_role_id", "owner_checked", "updated_by_role_id", "updated_by_other",
        "last_reviewed", "review_due", "controlled_copy_known",
    }  # fmt: skip
    asked = register & set(sent)
    sop = kind in SOP_KINDS
    if not asked and not (sop and "owner" in sent):
        return Ok({})
    if asked - {"title", "controlled_copy_known"} and not sop:
        return Err(ErrorKind.VALIDATION, NOT_AN_SOP, {"field": sorted(asked)[0]})
    terms = [t.term for t in redaction.name_replacements(session, before.engagement_id)]
    roles = {r.id: r.name for r in engagements_repo.list_roles(session, before.engagement_id)}
    out: dict[str, object] = {}

    def invalid(field: str, message: str) -> Err:
        return Err(ErrorKind.VALIDATION, message, {"field": field})

    if sent.get("title") is not None:
        title = " ".join(str(sent["title"]).split())
        if len(title) > 200:
            return invalid("title", BAD_TITLE)
        if grounding.scan_redaction_terms(title, terms):
            return invalid("title", PERSON)
        out["title"] = title
    for field in ("last_reviewed", "review_due"):
        if sent.get(field) is not None:
            date = str(sent[field]).strip()
            if date and not REGISTER_DATE.match(date):
                return invalid(field, BAD_REGISTER_DATE)
            out[field] = date
    for role_field, text_field in (("owner_role_id", "owner"),
                                   ("updated_by_role_id", "updated_by_other")):  # fmt: skip
        if role_field in sent:
            role = sent[role_field]
            if role is not None and role not in roles:
                return invalid(role_field, BAD_ROLE)
            out[role_field] = role
            if role is not None:
                # The owner's text keeps the role's name, so the source list in exports reads it.
                out[text_field] = roles[role] if text_field == "owner" else ""
        if sop and sent.get(text_field) is not None and sent.get(role_field) is None:
            text = " ".join(str(sent[text_field]).split())
            if len(text) > 80:
                return invalid(text_field, BAD_OTHER_ROLE)
            if text and grounding.scan_redaction_terms(text, terms):
                return invalid(text_field, PERSON)
            out[text_field] = text
            if text:
                out[role_field] = None
    if sop and ("owner_role_id" in out or "owner" in out):
        out["owner_checked"] = True  # Eric chose or typed it as a role
    if sent.get("owner_checked") is not None:
        out["owner_checked"] = bool(sent["owner_checked"])
    if sent.get("controlled_copy_known") is False:
        out["controlled_copy"], out["controlled_copy_set"] = False, False
    return Ok(out)


def delete_source(config: AppConfig, sessions: Sessions, source_id: str) -> Result[None]:
    actor = actor_name(config)
    with session_scope(sessions) as session:
        before = repo.get(session, source_id)
        if before is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        drafted = versions_repo.made_from(session, [source_id])[source_id]
        # DECISIONS 114: the drafts made from it say so, until they are refreshed.
        versions_repo.note_removed_source(session, source_id, before.filename)
        removed = repo.delete(session, source_id)
        assert removed is not None
        engagements_repo.touch(session, before.engagement_id)
        audit.record(
            session,
            actor=actor,
            action="Deleted source",
            target_type="source",
            target_id=source_id,
            engagement_id=before.engagement_id,
            before={
                "filename": before.filename,
                "kind": before.kind,
                "used_by": [label for label, _ in drafted],
            },
        )
    file_path, image_paths = removed
    data_root = config.data_dir.resolve()
    thumbs = [str(pictures.thumb_path(name)) for name in image_paths]
    for name in (file_path, *image_paths, *thumbs):
        path = Path(name).resolve()
        if path.is_relative_to(data_root):  # never delete anything outside the data folder
            path.unlink(missing_ok=True)
    return Ok(None)


def _segment_view(
    fmt: str,
    item: dict[str, Any],
    terms: list[NameReplacement] | None,
    cited: set[str],
    other_flow: frozenset[str] = frozenset(),
    not_read: frozenset[str] = frozenset(),
) -> SegmentView:
    """One passage; `terms` hides names, `None` means raw (owner-only correction editor)."""
    role = item["speaker_role"] or ("Interviewer" if item["is_interviewer"] else None)
    return SegmentView(
        id=item["id"],
        seq=item["seq"],
        anchor=parsing.segment_anchor(
            fmt=fmt,
            seq=item["seq"],
            page=item["page"],
            section=item["section"],
            text=item["text"],
            start_ms=item["start_ms"],
        ),
        page=item["page"],
        section=item["section"] if terms is None else redaction.hide(item["section"], terms),
        speaker_role=role,
        text=item["text"] if terms is None else redaction.hide(item["text"], terms),
        cited=item["id"] in cited,
        other_flow=item["id"] in other_flow,
        not_read=item["section"] in not_read,
        instruction_like=item["instruction_like"],
        question_id=item["question_id"],
        speaker_label=item["speaker_label"] if terms is None else None,
        corrected=item["corrected"],
    )


PASSAGE_ELSEWHERE = "That passage isn't in this source."
AROUND_OR_UNCITED = "Show uncited passages can't be used when opening a passage."


# --- Coverage (PRD §3.8 G11, phase P9) ---------------------------------------------------------


def _current_map_citations(
    session: Session, engagement_id: str
) -> tuple[set[str], set[str]] | None:
    """(passages the current map cites, sources it was made from), or None without a map."""
    map_id = versions_repo.current_map_id(session, engagement_id)
    if map_id is None:
        return None
    drafted_from = set(map_repo.version_source_ids(session, map_id))
    return claims_repo.cited_segment_ids(session, map_id), drafted_from


def _other_flow(session: Session, engagement_id: str, cited: set[str]) -> frozenset[str]:
    """Passages the current map doesn't cite that a claim or question it set aside as another
    flow's does (DECISIONS 94): the viewer says "Other flow" for them, not "Uncited"."""
    map_id = versions_repo.current_map_id(session, engagement_id)
    if map_id is None:
        return frozenset()
    claims = claims_repo.outside_flow_rows(session, map_id)
    questions = claims_repo.list_unknowns(session, map_id, outside_flow=True)
    ids = {sid for _, record in claims for sid in record.segment_ids}
    ids |= {sid for question in questions for sid in question.segment_ids}
    return frozenset(ids - cited)


def _coverage(
    session: Session, source_ids: list[str], found: tuple[set[str], set[str]] | None
) -> dict[str, float | None]:
    """Share of each source's passages (interviewer turns left out) the current map cites, as a
    percentage with one decimal; None without a map made from that source."""
    if found is None:
        return {sid: None for sid in source_ids}
    cited, drafted_from = found
    measured = [sid for sid in source_ids if sid in drafted_from]
    counts = repo.coverage_counts(session, measured, cited)
    for sid in measured:  # sections Eric left out aren't read, so they don't count (DECISIONS 119)
        skipped = outline_repo.skipped_passages(session, sid)
        if skipped:
            hit, total = counts[sid]
            counts[sid] = (hit - len(skipped & cited), total - len(skipped))
    return {
        sid: round(100 * counts[sid][0] / counts[sid][1], 1)
        if sid in counts and counts[sid][1]
        else None
        for sid in source_ids
    }


def list_segments(
    sessions: Sessions,
    source_id: str,
    page: int = 1,
    page_size: int = 200,
    *,
    raw: bool = False,
    around: str | None = None,
    uncited_only: bool = False,
) -> Result[SegmentPage]:
    """One page of passages; with `around`, the page that holds that passage; with
    `uncited_only`, only the passages the current map doesn't cite (G11)."""
    if page < 1 or not 1 <= page_size <= 500:
        return Err(
            ErrorKind.VALIDATION,
            "Page must be 1 or more, and page size 1 to 500.",
            {"field": "page"},
        )
    if uncited_only and around is not None:
        return Err(ErrorKind.VALIDATION, AROUND_OR_UNCITED, {"field": "uncited_only"})
    with session_scope(sessions) as session:
        source = repo.get(session, source_id)
        if source is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        if around is not None:
            position = repo.segment_position(session, source_id, around)
            if position is None:
                return Err(ErrorKind.NOT_FOUND, PASSAGE_ELSEWHERE)
            page = position // page_size + 1
        found = _current_map_citations(session, source.engagement_id)
        cited = found[0] if found else set()
        items, total = repo.segment_page(
            session, source_id, page, page_size, uncited_besides=cited if uncited_only else None
        )
        coverage = _coverage(session, [source_id], found).get(source_id)
        other = _other_flow(session, source.engagement_id, cited)
        elsewhere = repo.count_among(session, source_id, set(other))
        terms = None if raw else redaction.name_replacements(session, source.engagement_id)
        skipped = frozenset(outline_repo.skipped_sections(session, source_id))
    segments = [_segment_view(source.format, item, terms, cited, other, skipped) for item in items]
    pages = max(1, math.ceil(total / page_size))
    found_page = SegmentPage(
        segments=segments,
        total=total,
        page=page,
        pages=pages,
        coverage_pct=coverage,
        other_flow=elsewhere,
    )
    return Ok(found_page)


# --- Speakers and corrections (owner-only places, PRD §3.8 G10) ------------------------------


SEGMENT_MISSING = "That passage doesn't exist."
BAD_TEXT = "Please keep the passage between 1 and 5,000 characters."
BAD_ROLE = "Choose one of this engagement's roles, or Interviewer."


def get_speakers(sessions: Sessions, source_id: str) -> Result[list[SpeakerView]]:
    with session_scope(sessions) as session:
        if repo.get(session, source_id) is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        return Ok(repo.speakers(session, source_id))


def map_speakers(
    config: AppConfig, sessions: Sessions, source_id: str, mapping: dict[str, str | None]
) -> Result[list[SpeakerView]]:
    """Map speaker labels to roles or Interviewer; name-like labels show as the mapped role."""
    actor = actor_name(config)
    with session_scope(sessions) as session:
        source = repo.get(session, source_id)
        if source is None:
            return Err(ErrorKind.NOT_FOUND, SOURCE_MISSING)
        labels = {s.label for s in repo.speakers(session, source_id)}
        roles = {r.id: r.name for r in engagements_repo.list_roles(session, source.engagement_id)}
        known = engagements_repo.role_names(session, source.engagement_id)
        for label, target in mapping.items():  # check everything before changing anything
            if label not in labels:
                return Err(
                    ErrorKind.VALIDATION,
                    f"There is no speaker called {label} in this file.",
                    {"field": "label"},
                )
            if target is not None and target != "interviewer" and target not in roles:
                return Err(ErrorKind.VALIDATION, BAD_ROLE, {"field": "role_id"})
        for label, target in mapping.items():
            interviewer = target == "interviewer"
            role_id = None if target is None or interviewer else target
            repo.map_speaker(session, source_id, label, role_id=role_id, is_interviewer=interviewer)
            on_list = redaction_repo.find(session, source.engagement_id, label, NAME_ORIGINS)
            if parsing.looks_like_name(label, known) or on_list is not None:
                shown = (
                    "Interviewer" if interviewer else roles.get(role_id or "", DEFAULT_REPLACEMENT)
                )
                redaction.set_speaker_term(session, source.engagement_id, label, shown)
        if mapping:
            engagements_repo.touch(session, source.engagement_id)
            audit.record(
                session,
                actor=actor,
                action="Mapped speakers",
                target_type="source",
                target_id=source_id,
                engagement_id=source.engagement_id,
                after={"speakers_mapped": sum(1 for t in mapping.values() if t is not None)},
            )
        return Ok(repo.speakers(session, source_id))


def correct_segment(
    config: AppConfig, sessions: Sessions, segment_id: str, data: SegmentPatch
) -> Result[SegmentView]:
    """The correction editor: save the passage as typed (owner-only; returned raw)."""
    text = data.text.strip()
    if not text or len(text) > 5000:
        return Err(ErrorKind.VALIDATION, BAD_TEXT, {"field": "text"})
    actor = actor_name(config)
    with session_scope(sessions) as session:
        source_id = repo.segment_source(session, segment_id)
        source = repo.get(session, source_id) if source_id else None
        if source is None:
            return Err(ErrorKind.NOT_FOUND, SEGMENT_MISSING)
        item = repo.correct_segment(
            session,
            segment_id,
            text=text,
            instruction_like=grounding.detect_instruction_like(text),
        )
        assert item is not None
        audit.record(
            session,
            actor=actor,
            action="Corrected a passage",
            target_type="segment",
            target_id=segment_id,
            engagement_id=source.engagement_id,
        )
        found = _current_map_citations(session, source.engagement_id)
    return Ok(_segment_view(source.format, item, None, found[0] if found else set()))
