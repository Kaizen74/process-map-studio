"""Versions and their graph (PRD §3.5 versions, §3.6 graph JSON).

`build_graph` assembles the graph of one version from the stored map: every element with its time,
decision rights, handoffs, RACI, constraints, AI flag and evidence. Every source the draft was made
from appears in an element's evidence; a source with nothing to say about the element is shown as
`silent` with no passage (constraint 4). Names are hidden in every text (G10); verbatim quotes and
images are never part of the graph.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from sqlalchemy.orm import Session, sessionmaker

from app.actions import lenses, redaction, system_trace, view_translation
from app.db import session_scope
from app.domain.enums import (
    EdgeKind,
    ElementKind,
    ReviewStatus,
    SourceKind,
    Stance,
    VersionState,
)
from app.domain.graph import (
    AlignmentRow,
    AnswerQuote,
    CycleTime,
    EdgeRecord,
    ElementDetail,
    ElementRecord,
    EvidenceCard,
    Graph,
    GraphAiFlag,
    GraphConstraint,
    GraphDecision,
    GraphEdge,
    GraphElement,
    GraphEvidence,
    GraphHandoff,
    GraphPaperDecider,
    GraphPhase,
    GraphProcess,
    GraphRaci,
    GraphRole,
    GraphSystem,
    GraphTime,
    GraphVersion,
    LintReport,
    RaciDetail,
    RaciSource,
    WorkTypeCue,
)
from app.domain.interview import QuestionBank
from app.domain.layout import Layout
from app.domain.models import ClaimRecord
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.sensemaking import ExceptionEdgeInput, ExceptionStepInput, View
from app.repositories import claims as claims_repo
from app.repositories import codes as codes_repo
from app.repositories import elements as map_repo
from app.repositories import engagements as engagements_repo
from app.repositories import gap as gap_repo
from app.repositories import reality_snapshots as snapshots_repo
from app.repositories import sources as sources_repo
from app.repositories import versions as versions_repo
from app.services import (
    accountability,
    alignment,
    exceptions,
    interview_templates,
    layout,
    lint,
    parsing,
    translation,
    views,
)

Sessions = sessionmaker[Session]

VERSION_MISSING = "That version doesn't exist."
FROZEN = {VersionState.PUBLISHED.value, VersionState.SUPERSEDED.value}
ELEMENT_MISSING = "That step doesn't exist."
# Edges that leave the main path: exception routes and loops back.
OFF_MAIN_PATH = {
    EdgeKind.NO.value,
    EdgeKind.REJECT.value,
    EdgeKind.REWORK.value,
    EdgeKind.EXCEPTION.value,
}
TIMED_KINDS = {ElementKind.ACTIVITY.value, ElementKind.APPROVAL.value}
STRUCTURAL = {ElementKind.START.value, ElementKind.END.value}


def main_path(
    elements: list[ElementRecord],
    edges: list[EdgeRecord],
    conditions: dict[str, str] | None = None,
) -> list[ElementRecord]:
    """The usual route from start to end (X5, 2026-10-06, Eric's decision): no exception exit,
    loop back or variation step (`conditions`: a step's lived variation condition, by element
    ID); where the usual route splits, the longest way through it (`exceptions.usual_path`). A
    cycle never loops forever."""
    by_id = {e.id: e for e in elements if e.review_status != ReviewStatus.REJECTED.value}
    found = conditions or {}
    steps = [
        ExceptionStepInput(element_id=e.id, label=e.label, kind=e.kind,
                           condition=found.get(e.id, ""))
        for e in by_id.values()
    ]  # fmt: skip
    lines = [
        ExceptionEdgeInput(from_id=e.from_element_id, to_id=e.to_element_id, kind=e.kind,
                           label=e.label)
        for e in edges
    ]  # fmt: skip
    minutes = {e.id: float((e.work_min or 0) + (e.wait_min or 0)) for e in by_id.values()}
    return [by_id[i] for i in exceptions.usual_path(steps, lines, minutes)]


def lived_conditions(
    claims_of: dict[str, list[str]], records: dict[str, ClaimRecord]
) -> dict[str, str]:
    """Each step's variation condition from its verified lived claims ("on a busy wave")."""
    out: dict[str, str] = {}
    for element_id, ids in claims_of.items():
        for c in ids:
            r = records.get(c)
            text = str(r.payload.get("variation_condition") or "").strip() if r else ""
            if r and r.verification_status == "verified" and r.account_type == "lived" and text:
                out[element_id] = text
                break
    return out


def cycle_time(
    elements: list[ElementRecord],
    edges: list[EdgeRecord],
    conditions: dict[str, str] | None = None,
) -> CycleTime:
    """Work and elapsed minutes along the usual route; activities and approvals without any time
    are counted as incomplete (decisions carry no time of their own)."""
    path = main_path(elements, edges, conditions)
    work = sum(e.work_min or 0 for e in path)
    wait = sum(e.wait_min or 0 for e in path)
    incomplete = sum(
        1 for e in path if e.kind in TIMED_KINDS and e.work_min is None and e.wait_min is None
    )
    return CycleTime(elapsed_min=work + wait, work_min=work, incomplete_steps=incomplete)


def combined_lines(edges: list[EdgeRecord]) -> list[EdgeRecord]:
    """The lines of the one map that shows both views' steps: without the lines the translation
    added for a single view where the other view's steps are left out (provenance I, PRD §3.12.10;
    each view is drawn on its own from V1, 2026-10-01)."""
    return [e for e in edges if not views.added_for_one_view(e.provenance, e.view_membership)]


GRAPH_MEMO = "build_graph_memo"  # session.info key: one read-only request's graphs, built once


def build_graph(
    session: Session, version_id: str, *, every_line: bool = False, view: View | None = None
) -> Graph | None:
    """The version's graph, from the memo when a read-only caller set one on the session (the
    Reality snapshot's gathering reads the same view's graph twice). With a view, `every_line`
    changes nothing, so both forms share one entry."""
    memo = session.info.get(GRAPH_MEMO)
    key = (version_id, view, every_line or view is not None)
    if memo is not None and key in memo:
        return memo[key]  # type: ignore[no-any-return]
    graph = _build_graph(session, version_id, every_line=every_line, view=view)
    if memo is not None:
        memo[key] = graph
    return graph


def coded_keys(elements: Sequence[ElementRecord]) -> list[str]:
    """The stable keys of the steps that carry a code (S-01 …), in process order: start and end
    carry none (DECISIONS 96)."""
    return [e.stable_key for e in elements if e.kind not in (ElementKind.START.value,
                                                             ElementKind.END.value)]  # fmt: skip


def give_step_codes(session: Session, version_id: str) -> None:
    """Give every step of the version its code before a read-only request reads the graph."""
    version = versions_repo.get(session, version_id)
    if version is not None:
        codes_repo.ensure(session, version.engagement_id, codes_repo.STEP,
                          coded_keys(map_repo.elements(session, version_id)))  # fmt: skip


def _loaded[T](session: Session, name: str, version_id: str, load: Callable[[], T]) -> T:
    """A read shared by every graph of one version within a memo'd request (the As done and As
    documented graphs read the same rows, then keep their own view's)."""
    memo = session.info.get(GRAPH_MEMO)
    if memo is None:
        return load()
    key = ("load", name, version_id)
    if key not in memo:
        memo[key] = load()
    return memo[key]  # type: ignore[no-any-return]


def _build_graph(
    session: Session, version_id: str, *, every_line: bool = False, view: View | None = None
) -> Graph | None:
    """The version's graph. Without `every_line` the lines are the combined map's (what the
    layout, lint, quality card, exports and leadership read); the graph endpoint returns every
    line with its view membership. With a view, only that view's steps and lines, and the cycle
    time along that view's main path (§3.12.11)."""
    version = versions_repo.get(session, version_id)
    if version is None:
        return None
    engagement = engagements_repo.get(session, version.engagement_id)
    if engagement is None:
        return None
    terms = redaction.name_replacements(session, engagement.id)

    def hide(text: str) -> str:
        return redaction.hide(text, terms)

    roles = engagements_repo.list_roles(session, engagement.id)
    phases = map_repo.phases(session, version_id)
    # A draft shows Eric's confirmed system trace (R5b); a published version has it frozen in.
    elements, edges = _loaded(session, "applied", version_id, lambda: system_trace.applied(
        session,
        version,
        map_repo.elements(session, version_id),
        map_repo.edges(session, version_id),
    ))  # fmt: skip
    step_codes = codes_repo.ensure(session, engagement.id, codes_repo.STEP, coded_keys(elements))
    # The combined map's cycle time is the As done view's: the time the work takes as done (X5).
    timed_view: View = view or "done"
    timed_elements = [e for e in elements if views.in_view(e.view_membership, timed_view)]
    timed_ids = {e.id for e in timed_elements}
    timed_edges = [
        e for e in edges
        if views.in_view(e.view_membership, timed_view)
        and e.from_element_id in timed_ids and e.to_element_id in timed_ids
    ]  # fmt: skip
    if view is not None:
        elements = [e for e in elements if views.in_view(e.view_membership, view)]
        shown = {e.id for e in elements}
        edges = [
            e
            for e in edges
            if views.in_view(e.view_membership, view)
            and e.from_element_id in shown
            and e.to_element_id in shown
        ]
    elif not every_line:
        edges = combined_lines(edges)
    raci = _loaded(session, "raci", version_id, lambda: map_repo.raci(session, version_id))
    constraints = _loaded(session, "constraints", version_id,
                          lambda: map_repo.constraints(session, version_id))  # fmt: skip
    flags = _loaded(session, "flags", version_id, lambda: map_repo.ai_flags(session, version_id))
    passages = _loaded(session, "evidence", version_id,
                       lambda: map_repo.evidence(session, version_id))  # fmt: skip
    claims_of = _loaded(session, "element_claims", version_id,
                        lambda: map_repo.element_claims(session, version_id))  # fmt: skip
    claim_records = _loaded(session, "claims", version_id, lambda: claims_repo.by_ids(
        session, [c for ids in claims_of.values() for c in ids]))  # fmt: skip
    drafted_from = _loaded(session, "sources", version_id, lambda: sources_repo.get_many(
        session, map_repo.version_source_ids(session, version_id)))  # fmt: skip

    def evidence_for(element_id: str, kind: str) -> list[GraphEvidence]:
        if kind in STRUCTURAL:
            return []  # start and end come from the scope card, not from the sources
        linked = [p for p in passages if p.evidence.element_id == element_id]
        out = [
            GraphEvidence(
                segment_id=p.evidence.segment_id,
                source_id=p.source_id,
                source_kind=p.evidence.source_kind,
                stance=p.evidence.stance,
                anchor=parsing.segment_anchor(
                    fmt=p.source_format,
                    seq=p.seq,
                    page=p.page,
                    section=p.section,
                    text=p.text,
                    start_ms=p.start_ms,
                ),
                verified=p.evidence.verified,
                note=hide(p.evidence.note),
            )
            for p in linked
        ]
        speaking = {p.source_id for p in linked}
        out += [
            GraphEvidence(
                segment_id=None,
                source_id=s.id,
                source_kind=s.kind,
                stance=Stance.SILENT.value,
                anchor="",
                verified=False,
            )
            for s in drafted_from
            if s.id not in speaking
        ]
        return out

    # Process order for reading: start first, end last, the steps as the pipeline made them.
    rank = {ElementKind.START.value: 0, ElementKind.END.value: 2}
    elements = sorted(elements, key=lambda e: rank.get(e.kind, 1))
    graph_elements = []
    coded = set(coded_keys(elements))
    for e in elements:
        flag = next((f for f in flags if f.element_id == e.id), None)
        accounts = translation.account_summary(
            claim_records[c].account_type for c in claims_of.get(e.id, []) if c in claim_records
        )
        graph_elements.append(
            GraphElement(
                id=e.id,
                stable_key=e.stable_key,
                code=step_codes.get(e.stable_key) if e.stable_key in coded else None,
                kind=e.kind,
                label=hide(e.label),
                lane_role_id=e.lane_role_id,
                phase_id=e.phase_id,
                time=GraphTime(work_min=e.work_min, wait_min=e.wait_min, text=e.duration_text),
                complexity=e.complexity,
                kpi=hide(e.kpi),
                decision=GraphDecision(
                    mechanism=e.decision_mechanism,
                    decider_role_id=e.decider_role_id,
                    rule_or_threshold=hide(e.rule_or_threshold),
                    escalation=hide(e.escalation),
                ),
                handoff=GraphHandoff(in_=hide(e.handoff_in), out=hide(e.handoff_out)),
                raci=[
                    GraphRaci(role_id=r.role_id, letter=r.letter, contested=r.contested)
                    for r in raci
                    if r.element_id == e.id
                ],
                provenance=e.provenance,
                r_reference=e.r_reference,
                source_state=e.source_state,
                divergence_types=list(e.divergence_types),
                constraints=[
                    GraphConstraint(
                        text=hide(c.text),
                        provenance=c.provenance,
                        cause_type=c.cause_type,
                        is_key=c.is_key,
                    )
                    for c in constraints
                    if c.element_id == e.id
                ],
                k_risk=hide(e.k_risk),
                ai_flag=GraphAiFlag(
                    component=flag.component,
                    input=hide(flag.input),
                    output=hide(flag.output),
                    handoff=hide(flag.handoff),
                    basis=flag.basis,
                )
                if flag
                else None,
                evidence=evidence_for(e.id, e.kind),
                confidence=e.confidence,
                confidence_breakdown=list(e.confidence_breakdown),
                needs_check=e.needs_check,
                review_status=e.review_status,
                account_summary=accounts,
                practice_described=translation.practice_described(accounts),
                variants=e.variants,
                view_membership=e.view_membership,
                work_type=e.work_type,
                constraint_type=e.constraint_type,
                work_type_basis=list(e.work_type_basis or []),
                work_type_status=e.work_type_status,
                level=e.level,
                parent_element_id=e.parent_element_id,
                paper_decider=GraphPaperDecider(
                    status=e.paper_decider_status,
                    role_id=e.paper_decider_role_id,
                    segment_id=e.paper_decider_segment_id,
                )
                if e.paper_decider_status
                else None,
                system_of_record=GraphSystem(
                    status=e.system_status,
                    role_id=e.system_role_id,
                    other=hide(e.system_other or ""),
                )
                if e.system_status
                else None,
            )
        )

    return Graph(
        version=GraphVersion(id=version.id, label=version.label, state=version.state),
        process=GraphProcess(
            name=hide(engagement.process_name or engagement.name),
            trigger=hide(engagement.trigger),
            end_point=hide(engagement.end_point),
            kpi=hide(engagement.process_kpi),
            cycle_time=cycle_time(
                timed_elements, timed_edges, lived_conditions(claims_of, claim_records)
            ),
            engagement_key=engagement.compass.key if engagement.compass else None,
            pilot_ref=engagement.compass.pilot_ref if engagement.compass else None,
        ),
        roles=[
            GraphRole(
                id=r.id,
                name=r.name,
                is_system=r.is_system,
                lane_order=r.lane_order,
                compass_role_ref=r.compass_role_ref,
            )
            for r in roles
        ],
        phases=[
            GraphPhase(id=p.id, name=hide(p.name), time_window=p.time_window, order=p.sort_order)
            for p in phases
        ],
        elements=graph_elements,
        edges=[
            GraphEdge(
                id=e.id,
                from_=e.from_element_id,
                to=e.to_element_id,
                kind=e.kind,
                label=hide(e.label),
                sequence_basis=e.sequence_basis,
                view_membership=e.view_membership,
                information_payload=hide(e.information_payload)
                if e.information_payload is not None
                else None,
                typical=e.typical,
                provenance=e.provenance,
                data_move=e.data_move,
                data_check=hide(e.data_check),
            )
            for e in edges
        ],
    )


def get_graph(sessions: Sessions, version_id: str, view: View | None = None) -> Result[Graph]:
    """Every line with its view membership; with a view, only that view's steps and lines."""
    with session_scope(sessions) as session:
        graph = build_graph(session, version_id, every_line=True, view=view)
    return Ok(graph) if graph else Err(ErrorKind.NOT_FOUND, VERSION_MISSING)


def get_alignment_matrix(sessions: Sessions, version_id: str) -> Result[list[AlignmentRow]]:
    """How each kind of source stands on each step (API_CONTRACT → Views; PRD §5.4 Matrix)."""
    with session_scope(sessions) as session:
        graph = build_graph(session, version_id)
    if graph is None:
        return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
    return Ok(alignment.alignment_matrix(graph))


def get_layout(
    sessions: Sessions,
    version_id: str,
    view: View | None = None,
    show_other: bool = False,
    *,
    fold: Sequence[str] = (),
    aside: bool = False,
) -> Result[Layout]:
    """Where the UI draws the version's map (PRD §3.9): the combined map, or one view (§3.12.11),
    optionally with the other view's steps ghosted. R0 (DECISIONS 117): `aside` leaves steps with
    no lane off the canvas and lists them in `unplaced`; `fold` draws those phases as one box
    each, listed in `folded`."""
    with session_scope(sessions) as session:
        graph = build_graph(session, version_id, every_line=True)
    if graph is None:
        return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
    if view is None:
        drawn_graph = views.finest_level(views.combined(graph))
    elif not show_other:
        drawn_graph = views.view_graph(graph, view)
    else:
        drawn_graph = views.with_other_view(graph, view)
    unplaced: list[str] = []
    if aside:
        drawn_graph, unplaced = views.set_aside_unplaced(drawn_graph)
    drawn_graph, folded = views.fold_phases(drawn_graph, list(fold))
    drawn = layout.compute_layout(drawn_graph)
    if view is not None and show_other:
        drawn = views.mark_ghosts(drawn, graph, view)
    elif view is not None:
        drawn = drawn.model_copy(update={"view": view})
    return Ok(drawn.model_copy(update={"folded": folded, "unplaced": unplaced}))


def story_types(session: Session, version_id: str) -> set[str] | None:
    """The kinds of story (B.31) the version's interviews told; None without an interview."""
    kinds = {
        source.kind
        for source in sources_repo.get_many(
            session, map_repo.version_source_ids(session, version_id)
        )
    }
    if SourceKind.INTERVIEW_TRANSCRIPT.value not in kinds:
        return None
    return {
        str(r.payload.get("fragment_type", "other"))
        for _, r in claims_repo.verified_rows(session, version_id)
        if r.claim_type == "story"
    }


def lint_graph(every: Graph, stories: set[str] | None = None, traced: set[str] | None = None,
               chosen: dict[str, str] | None = None) -> LintReport:  # fmt: skip
    """The lint rules on the map as one (with its layout), then each view's flow checks
    (§3.12.11), then the sensemaking warnings (work types, stories), from the graph with every
    line. Used for the stored report, the quality card and publishing alike. `traced`: the steps
    the system trace records (R8: evidence for an observed step added from hidden work)."""
    graph = views.combined(every)
    whole = lint.run_lint(graph, layout.compute_layout(graph), traced or set(), chosen)
    per_view = lint.run_view_checks(every)
    sense = lint.run_sensemaking_warnings(graph, stories)
    return LintReport(
        failures=whole.failures + per_view.failures,
        warnings=whole.warnings + per_view.warnings + sense.warnings,
    )


def lint_for(session: Session, version_id: str) -> LintReport | None:
    every = build_graph(session, version_id, every_line=True)
    if every is None:
        return None
    traced = system_trace.traced_steps(session, version_id)
    chosen = {r.id: r.disposition for r in map_repo.elements(session, version_id) if r.disposition}
    return lint_graph(every, story_types(session, version_id), traced, chosen)


def lint_version(sessions: Sessions, version_id: str, *, ask: bool = True) -> Result[LintReport]:
    """Bring the views up to date after a change to the map (deterministic, no AI: new steps and
    lines get their view membership, and each view the lines it needs, with their questions),
    then run the lint rules and store the report on the version."""
    with session_scope(sessions) as session:
        version = versions_repo.get(session, version_id)
        # A published version never changes (constraint 8); only drafts are brought up to date.
        if version is not None and version.state not in FROZEN:
            view_translation.update_views(session, version_id)
            if ask:  # the draft asks after S5, so step questions come first
                view_translation.add_questions(session, version_id)
        report = lint_for(session, version_id)
        if report is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        versions_repo.set_lint_report(session, version_id, report.model_dump(mode="json"))
    return Ok(report)


def get_lint(sessions: Sessions, version_id: str) -> Result[LintReport]:
    """The lint report stored with the version, or a fresh one if none was stored."""
    with session_scope(sessions) as session:
        if versions_repo.get(session, version_id) is None:
            return Err(ErrorKind.NOT_FOUND, VERSION_MISSING)
        stored = versions_repo.lint_report(session, version_id)
    if stored is not None:
        return Ok(LintReport.model_validate(stored))
    return lint_version(sessions, version_id)


def _answer(
    record: ClaimRecord,
    where: dict[str, tuple[str, str | None]],
    bank: QuestionBank | None,
    hide: Callable[[str], str],
) -> AnswerQuote:
    first = record.segment_ids[0] if record.segment_ids else None
    anchor, question_id = where.get(first or "", ("", None))
    question = ""
    if bank is not None and question_id and any(q.id == question_id for q in bank.questions):
        question = bank.question(question_id).wording
    return AnswerQuote(
        quote=hide(record.quote),
        account_type=record.account_type or "unclear",
        account_cue=hide(str(record.payload.get("account_cue", ""))),
        stated_reason=hide(str(record.payload.get("stated_reason", ""))),
        variation_condition=hide(str(record.payload.get("variation_condition", ""))),
        frequency=hide(str(record.payload.get("frequency", ""))),
        source_id=record.source_id,
        segment_id=first,
        anchor=anchor,
        question_id=question_id,
        question=question,
    )


def different_role(session: Session, version_id: str, element_id: str) -> bool:
    """Whether the version's kept Reality snapshot has a Different role (D12) discrepancy on the
    step. Read only: no snapshot (Reality views off, or not worked out yet) means none."""
    stored = snapshots_repo.get(session, version_id)
    codes = stored.payload.get("codes", []) if stored is not None else []
    return any(
        "D12" in (c.get("types") or []) and element_id in (c.get("element_ids") or [])
        for c in codes
        if isinstance(c, dict)
    )


def get_element(sessions: Sessions, element_id: str) -> Result[ElementDetail]:
    """One step as the detail panel shows it: the graph element with role, lane and phase names,
    each evidence card's source name and quote, and the passages behind each RACI entry. Names
    are hidden everywhere (G10); quotes stay in the app and never reach an export."""
    with session_scope(sessions) as session:
        version_id = map_repo.element_version_id(session, element_id)
        version = versions_repo.get(session, version_id) if version_id else None
        graph = build_graph(session, version.id) if version else None
        element = next((e for e in graph.elements if e.id == element_id), None) if graph else None
        if version is None or graph is None or element is None:
            return Err(ErrorKind.NOT_FOUND, ELEMENT_MISSING)
        terms = redaction.name_replacements(session, version.engagement_id)
        passages = map_repo.evidence(session, version.id)
        raci = [r for r in map_repo.raci(session, version.id) if r.element_id == element_id]
        sources = sources_repo.list_for_engagement(session, version.engagement_id)
        names = {s.id: s.filename for s in sources}
        images = map_repo.image_count(session, element_id)
        has_d12 = different_role(session, version.id, element_id)  # §3.20, inside the session
        found = gap_repo.step_findings(session, version.engagement_id, element.stable_key)
        lens = lenses.load(session, version.id, version.engagement_id)
        claim_ids = map_repo.element_claims(session, version.id).get(element_id, [])
        records = claims_repo.by_ids(session, claim_ids)
        interview = [records[c] for c in claim_ids if c in records and records[c].account_type]
        rows = sources_repo.segment_rows(
            session, [r.segment_ids[0] for r in interview if r.segment_ids]
        )
        cue_segments = [
            str(c["segment_ids"][0])
            for c in element.work_type_basis
            if isinstance(c.get("segment_ids"), list) and c["segment_ids"]
        ]
        cue_anchors, _ = lenses.places(session, cue_segments)
        cue_sources = {sid: sources_repo.segment_source(session, sid) or "" for sid in cue_segments}
        # The first passage each answer cites: its anchor and the guide question it answers.
        where = {
            sid: (
                parsing.segment_anchor(fmt=fmt, seq=seg.seq, page=seg.page, section=seg.section,
                                       text=seg.text, start_ms=seg.start_ms),
                seg.question_id,
            )
            for sid, (seg, fmt) in rows.items()
        }  # fmt: skip

    def hide(text: str) -> str:
        return redaction.hide(text, terms)

    loaded = interview_templates.load_bank()
    bank = loaded.value if isinstance(loaded, Ok) else None
    roles = {r.id: r.name for r in graph.roles}
    phases = {p.id: p.name for p in graph.phases}
    linked = [p for p in passages if p.evidence.element_id == element_id]
    # build_graph lists the linked passages first, in this same order, then the silent sources.
    cards = [
        EvidenceCard(
            segment_id=ev.segment_id,
            source_id=ev.source_id,
            source_name=hide(names.get(ev.source_id, "")),
            source_kind=ev.source_kind,
            stance=ev.stance,
            anchor=ev.anchor,
            verified=ev.verified,
            quote=hide(linked[i].evidence.quote) if i < len(linked) else "",
            note=ev.note,
        )
        for i, ev in enumerate(element.evidence)
    ]

    def sources_of(raci_id: str) -> list[RaciSource]:
        return [
            RaciSource(
                source_name=hide(p.source_name),
                source_kind=p.evidence.source_kind,
                anchor=parsing.segment_anchor(fmt=p.source_format, seq=p.seq, page=p.page,
                                              section=p.section, text=p.text,
                                              start_ms=p.start_ms),
            )
            for p in passages
            if p.evidence.raci_id == raci_id
        ]  # fmt: skip

    paper, system = element.paper_decider, element.system_of_record
    fields = element.model_dump(by_alias=False, exclude={"evidence", "raci"})
    return Ok(
        ElementDetail(
            **fields,
            version_id=version.id,
            know_how=lenses.know_how(lens, element.stable_key, element.kind, element.work_type),
            stories=lenses.stories(lens, element.stable_key),
            work_type_cues=[
                WorkTypeCue(
                    quote=hide(str(c.get("quote", ""))),
                    source_id=cue_sources.get(seg, ""),
                    segment_id=seg or None,
                    anchor=cue_anchors.get(seg, ""),
                )
                for c in element.work_type_basis
                for seg in [str((c.get("segment_ids") or [""])[0])]
            ],
            lane_role_name=roles.get(element.lane_role_id or "", ""),
            phase_name=phases.get(element.phase_id or "", ""),
            decider_role_name=roles.get(element.decision.decider_role_id or "", ""),
            raci=[
                RaciDetail(
                    role_id=r.role_id,
                    role_name=roles.get(r.role_id, ""),
                    letter=r.letter,
                    contested=r.contested,
                    sources=sources_of(r.id),
                )
                for r in raci
            ],
            evidence=cards,
            paper_decider_role_name=roles.get(paper.role_id or "", "") if paper else "",
            paper_decider_anchor=next(
                (
                    f"{c.source_name} {c.anchor}".strip()
                    for c in cards
                    if paper and paper.segment_id and c.segment_id == paper.segment_id
                ),
                "",
            ),
            paper_decider_hint=accountability.paper_hint(element, roles, has_d12),
            system_role_name=roles.get(system.role_id or "", "") if system else "",
            image_count=images,
            answers=[_answer(r, where, bank, hide) for r in interview],
            gap_findings=[
                {
                    "id": f.id,
                    "analysis_id": a.id,
                    "mode": a.mode,
                    "title": hide(f.title),
                    "severity": f.severity,
                    "disposition": f.disposition,
                }
                for a, f in found
            ],
        )
    )
