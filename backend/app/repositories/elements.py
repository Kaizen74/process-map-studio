"""Map repository (PRD §3.5): phases, elements, their claims, edges, RACI, evidence, constraints,
AI flags, merge proposals, validation questions and the sources a draft was made from.

Everything here belongs to one version; deleting the version (or an element) cascades.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.domain.enums import ImageStatus, ReviewStatus
from app.domain.graph import (
    AiFlagRecord,
    ConstraintRecord,
    EdgeRecord,
    ElementRecord,
    EvidencePassage,
    EvidenceRecord,
    MergeProposalRecord,
    PhaseRecord,
    QuestionRecord,
    RaciRecord,
    Record,
)
from app.repositories.read_memo import remembered
from app.repositories.tables import (
    AiFlag,
    Claim,
    Constraint,
    Edge,
    Element,
    ElementClaim,
    EvidenceLink,
    Image,
    MergeProposal,
    Phase,
    Raci,
    Row,
    Source,
    SourceSegment,
    ValidationQuestion,
    VersionSource,
)


def _add[R: Record](
    session: Session, table: type[Row], records: Sequence[R], **extra: Any
) -> list[R]:
    """Insert records (their `id` is ignored) and return them with their new IDs."""
    rows = [table(**r.model_dump(exclude={"id"}), **extra) for r in records]
    session.add_all(rows)
    session.flush()
    return [type(r).model_validate(row) for r, row in zip(records, rows, strict=True)]


def _for_elements(version_id: str) -> Any:
    return select(Element.id).where(Element.version_id == version_id)


# --- Writing -----------------------------------------------------------------------------------


def add_phases(
    session: Session, version_id: str, phases: Sequence[PhaseRecord]
) -> list[PhaseRecord]:
    return _add(session, Phase, phases, version_id=version_id)


def replace_phases(
    session: Session,
    version_id: str,
    phases: Sequence[PhaseRecord],
    member_ids: Sequence[list[str]],
) -> list[PhaseRecord]:
    """The version's phases replaced by these, each element in `member_ids[i]` placed in phase i
    (spine mode, DECISIONS 124: a draft's phases are its stages); the old phases are removed."""
    old = list(session.scalars(select(Phase).where(Phase.version_id == version_id)))
    added = _add(session, Phase, phases, version_id=version_id)
    for record, members in zip(added, member_ids, strict=True):
        for element in session.scalars(select(Element).where(Element.id.in_(members))):
            element.phase_id = record.id
    for row in old:
        for element in session.scalars(select(Element).where(Element.phase_id == row.id)):
            element.phase_id = None
        session.delete(row)
    session.flush()
    return added


def add_elements(
    session: Session, version_id: str, elements: Sequence[ElementRecord]
) -> list[ElementRecord]:
    return _add(session, Element, elements, version_id=version_id)


def update_element(
    session: Session, element_id: str, fields: dict[str, Any]
) -> ElementRecord | None:
    row = session.get(Element, element_id)
    if row is None:
        return None
    for name, value in fields.items():
        if name not in ElementRecord.model_fields or name == "id":
            raise ValueError(f"not an element field: {name}")
        setattr(row, name, value)
    session.flush()
    return ElementRecord.model_validate(row)


def set_edge_basis(session: Session, edge_id: str, basis: str) -> None:
    """Record why a line's order is known (B.34), e.g. when a system trace is frozen."""
    row = session.get(Edge, edge_id)
    if row is not None:
        row.sequence_basis = basis
        session.flush()


def delete_elements(session: Session, element_ids: Sequence[str]) -> None:
    if element_ids:
        session.execute(delete(Element).where(Element.id.in_(element_ids)))
        session.flush()


def link_claims(session: Session, element_id: str, claim_ids: Sequence[str]) -> None:
    session.add_all(ElementClaim(element_id=element_id, claim_id=c) for c in claim_ids)
    session.flush()


def unlink_claims(session: Session, claim_ids: Sequence[str]) -> None:
    if claim_ids:
        session.execute(delete(ElementClaim).where(ElementClaim.claim_id.in_(claim_ids)))
        session.flush()


def add_edges(session: Session, version_id: str, edges: Sequence[EdgeRecord]) -> list[EdgeRecord]:
    return _add(session, Edge, edges, version_id=version_id)


def add_raci(session: Session, entries: Sequence[RaciRecord]) -> list[RaciRecord]:
    return _add(session, Raci, entries)


def add_evidence(session: Session, links: Sequence[EvidenceRecord]) -> list[EvidenceRecord]:
    return _add(session, EvidenceLink, links)


def add_constraints(
    session: Session, constraints: Sequence[ConstraintRecord]
) -> list[ConstraintRecord]:
    return _add(session, Constraint, constraints)


def add_ai_flags(session: Session, flags: Sequence[AiFlagRecord]) -> list[AiFlagRecord]:
    return _add(session, AiFlag, flags)


def add_merge_proposals(
    session: Session, version_id: str, proposals: Sequence[MergeProposalRecord]
) -> list[MergeProposalRecord]:
    return _add(session, MergeProposal, proposals, version_id=version_id)


def add_questions(
    session: Session, version_id: str, questions: Sequence[QuestionRecord]
) -> list[QuestionRecord]:
    return _add(session, ValidationQuestion, questions, version_id=version_id)


def add_version_sources(session: Session, version_id: str, source_ids: Sequence[str]) -> None:
    session.add_all(VersionSource(version_id=version_id, source_id=s) for s in source_ids)
    session.flush()


# --- Reading -----------------------------------------------------------------------------------


@remembered
def phases(session: Session, version_id: str) -> list[PhaseRecord]:
    rows = session.scalars(
        select(Phase).where(Phase.version_id == version_id).order_by(Phase.sort_order, Phase.id)
    )
    return [PhaseRecord.model_validate(r) for r in rows]


@remembered
def elements(session: Session, version_id: str) -> list[ElementRecord]:
    """In the order they were created (the pipeline creates them in process order)."""
    rows = session.scalars(
        select(Element)
        .where(Element.version_id == version_id)
        .order_by(Element.created_at, Element.id)
    )
    return [ElementRecord.model_validate(r) for r in rows]


@remembered
def element_claims(session: Session, version_id: str) -> dict[str, list[str]]:
    """Element ID → the IDs of the verified claims it is built from."""
    rows = session.execute(
        select(ElementClaim.element_id, ElementClaim.claim_id)
        .where(ElementClaim.element_id.in_(_for_elements(version_id)))
        .order_by(ElementClaim.created_at, ElementClaim.id)
    )
    out: dict[str, list[str]] = {}
    for element_id, claim_id in rows:
        out.setdefault(element_id, []).append(claim_id)
    return out


@remembered
def edges(session: Session, version_id: str) -> list[EdgeRecord]:
    rows = session.scalars(
        select(Edge).where(Edge.version_id == version_id).order_by(Edge.created_at, Edge.id)
    )
    return [EdgeRecord.model_validate(r) for r in rows]


def raci(session: Session, version_id: str) -> list[RaciRecord]:
    rows = session.scalars(
        select(Raci)
        .where(Raci.element_id.in_(_for_elements(version_id)))
        .order_by(Raci.created_at, Raci.id)
    )
    return [RaciRecord.model_validate(r) for r in rows]


def constraints(session: Session, version_id: str) -> list[ConstraintRecord]:
    rows = session.scalars(
        select(Constraint)
        .where(Constraint.element_id.in_(_for_elements(version_id)))
        .order_by(Constraint.created_at, Constraint.id)
    )
    return [ConstraintRecord.model_validate(r) for r in rows]


def ai_flags(session: Session, version_id: str) -> list[AiFlagRecord]:
    rows = session.scalars(
        select(AiFlag)
        .where(AiFlag.element_id.in_(_for_elements(version_id)))
        .order_by(AiFlag.created_at, AiFlag.id)
    )
    return [AiFlagRecord.model_validate(r) for r in rows]


def merge_proposals(session: Session, version_id: str) -> list[MergeProposalRecord]:
    rows = session.scalars(
        select(MergeProposal)
        .where(MergeProposal.version_id == version_id)
        .order_by(MergeProposal.created_at, MergeProposal.id)
    )
    return [MergeProposalRecord.model_validate(r) for r in rows]


def questions(session: Session, version_id: str) -> list[QuestionRecord]:
    rows = session.scalars(
        select(ValidationQuestion)
        .where(ValidationQuestion.version_id == version_id)
        .order_by(ValidationQuestion.created_at, ValidationQuestion.id)
    )
    return [QuestionRecord.model_validate(r) for r in rows]


@remembered
def version_source_ids(session: Session, version_id: str) -> list[str]:
    rows = session.scalars(
        select(VersionSource.source_id)
        .where(VersionSource.version_id == version_id)
        .order_by(VersionSource.created_at, VersionSource.id)
    )
    return list(rows)


def evidence(session: Session, version_id: str) -> list[EvidencePassage]:
    """Evidence links of a version's elements and RACI entries, with their passages."""
    raci_ids = select(Raci.id).where(Raci.element_id.in_(_for_elements(version_id)))
    rows = session.execute(
        select(EvidenceLink, SourceSegment, Source)
        .join(SourceSegment, SourceSegment.id == EvidenceLink.segment_id)
        .join(Source, Source.id == SourceSegment.source_id)
        .where(
            EvidenceLink.element_id.in_(_for_elements(version_id))
            | EvidenceLink.raci_id.in_(raci_ids)
        )
        .order_by(EvidenceLink.created_at, EvidenceLink.id)
    )
    return [
        EvidencePassage(
            evidence=EvidenceRecord.model_validate(link),
            source_id=source.id,
            source_name=source.filename,
            source_format=source.format,
            seq=segment.seq,
            page=segment.page,
            section=segment.section,
            text=segment.text,
            start_ms=segment.start_ms,
        )
        for link, segment, source in rows
    ]


def step_counts(session: Session, version_id: str) -> tuple[int, int]:
    """(steps, steps needing a check): activities, decisions and approvals of a version."""
    rows = session.execute(
        select(Element.needs_check).where(
            Element.version_id == version_id,
            Element.kind.in_(("activity", "decision", "approval")),
        )
    ).all()
    return len(rows), sum(1 for (needs_check,) in rows if needs_check)


def open_question_count(session: Session, version_id: str) -> int:
    return len(
        session.scalars(
            select(ValidationQuestion.id).where(
                ValidationQuestion.version_id == version_id, ValidationQuestion.status == "open"
            )
        ).all()
    )


def element_version_id(session: Session, element_id: str) -> str | None:
    """The version an element belongs to, or None if there is no such element."""
    return session.scalar(select(Element.version_id).where(Element.id == element_id))


def image_count(session: Session, element_id: str) -> int:
    """Images on an element that haven't been discarded (PRD §5.5 marker, §5.7.7 section 10)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(Image)
            .where(Image.element_id == element_id, Image.status != ImageStatus.DISCARDED.value)
        )
        or 0
    )


def suggested_image_count(session: Session, version_id: str) -> int:
    """Suggested images still waiting for Keep or Discard on the version's steps that aren't
    rejected (Q6; a rejected step isn't on the map, so its pictures aren't reviewed)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(Image)
            .join(Element, Element.id == Image.element_id)
            .where(
                Element.version_id == version_id,
                Element.review_status != ReviewStatus.REJECTED.value,
                Image.status == ImageStatus.SUGGESTED.value,
            )
        )
        or 0
    )


def element(session: Session, element_id: str) -> ElementRecord | None:
    row = session.get(Element, element_id)
    return ElementRecord.model_validate(row) if row else None


def replace_constraints(
    session: Session, element_id: str, constraints: Sequence[ConstraintRecord]
) -> None:
    session.execute(delete(Constraint).where(Constraint.element_id == element_id))
    _add(session, Constraint, constraints)


def replace_ai_flag(session: Session, element_id: str, flag: AiFlagRecord | None) -> None:
    session.execute(delete(AiFlag).where(AiFlag.element_id == element_id))
    if flag is not None:
        _add(session, AiFlag, [flag])


def replace_raci(session: Session, element_id: str, entries: Sequence[RaciRecord]) -> None:
    """Set a step's RACI. An entry that stays (same role and letter) keeps its row and so the
    passages behind it; entries that go are deleted with their evidence links."""
    rows = list(session.scalars(select(Raci).where(Raci.element_id == element_id)))
    wanted = {(e.role_id, e.letter): e for e in entries}
    for row in rows:
        entry = wanted.pop((row.role_id, row.letter), None)
        if entry is None:
            session.execute(delete(EvidenceLink).where(EvidenceLink.raci_id == row.id))
            session.delete(row)
        else:
            row.contested = entry.contested
    _add(session, Raci, list(wanted.values()))
    session.flush()


def edge(session: Session, edge_id: str) -> tuple[str, EdgeRecord] | None:
    """(version ID, edge), or None if there is no such edge."""
    row = session.get(Edge, edge_id)
    return (row.version_id, EdgeRecord.model_validate(row)) if row else None


def update_edge(session: Session, edge_id: str, fields: dict[str, Any]) -> EdgeRecord | None:
    row = session.get(Edge, edge_id)
    if row is None:
        return None
    for name, value in fields.items():
        if name not in EdgeRecord.model_fields or name == "id":
            raise ValueError(f"not an edge field: {name}")
        setattr(row, name, value)
    session.flush()
    return EdgeRecord.model_validate(row)


def delete_edge(session: Session, edge_id: str) -> None:
    session.execute(delete(Edge).where(Edge.id == edge_id))


def stable_keys(session: Session, version_id: str) -> set[str]:
    return set(session.scalars(select(Element.stable_key).where(Element.version_id == version_id)))


def question(session: Session, question_id: str) -> tuple[str, QuestionRecord] | None:
    """(version ID, question), or None."""
    row = session.get(ValidationQuestion, question_id)
    return (row.version_id, QuestionRecord.model_validate(row)) if row else None


def set_question_status(session: Session, question_id: str, status: str) -> QuestionRecord:
    row = session.get(ValidationQuestion, question_id)
    assert row is not None
    row.status = status
    session.flush()
    return QuestionRecord.model_validate(row)


def move_questions(session: Session, from_ids: Sequence[str], to_id: str) -> None:
    if from_ids:
        session.execute(
            update(ValidationQuestion)
            .where(ValidationQuestion.element_id.in_(from_ids))
            .values(element_id=to_id)
        )


def merge_proposal(session: Session, proposal_id: str) -> tuple[str, MergeProposalRecord] | None:
    """(version ID, proposal), or None."""
    row = session.get(MergeProposal, proposal_id)
    return (row.version_id, MergeProposalRecord.model_validate(row)) if row else None


def set_merge_decision(
    session: Session, proposal_id: str, decision: str, decided_at: str
) -> MergeProposalRecord:
    row = session.get(MergeProposal, proposal_id)
    assert row is not None
    row.decision = decision
    row.decided_at = decided_at
    session.flush()
    return MergeProposalRecord.model_validate(row)


def move_evidence(session: Session, link_ids: Sequence[str], to_element_id: str) -> None:
    """Hand element evidence links to another element; a second link to the same passage with
    the same stance is dropped."""
    for link_id in link_ids:
        link = session.get(EvidenceLink, link_id)
        if link is None:
            continue
        twin = session.scalars(
            select(EvidenceLink.id).where(
                EvidenceLink.element_id == to_element_id,
                EvidenceLink.segment_id == link.segment_id,
                EvidenceLink.stance == link.stance,
            )
        ).first()
        if twin is not None:
            session.delete(link)
        else:
            link.element_id = to_element_id
    session.flush()


def delete_evidence(session: Session, link_ids: Sequence[str]) -> None:
    if link_ids:
        session.execute(delete(EvidenceLink).where(EvidenceLink.id.in_(link_ids)))
        session.flush()


def steps_citing(session: Session, version_id: str, source_ids: list[str]) -> dict[str, int]:
    """For each source, how many of the version's steps (not rejected) are built from a claim
    taken from it (DECISIONS 114: the warning before a source is deleted)."""
    rows = session.execute(
        select(Claim.source_id, func.count(func.distinct(Element.id)))
        .join(ElementClaim, ElementClaim.claim_id == Claim.id)
        .join(Element, Element.id == ElementClaim.element_id)
        .where(
            Element.version_id == version_id,
            Element.review_status != "rejected",
            Element.kind.in_(("activity", "decision", "approval")),
            Claim.source_id.in_(source_ids),
        )
        .group_by(Claim.source_id)
    )
    counts = {sid: 0 for sid in source_ids}
    counts.update({str(sid): int(n) for sid, n in rows})
    return counts
