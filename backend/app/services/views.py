"""The two views of one map (PRD §3.12.11): As done and As documented. Pure; no database.

A step or line belongs to a view by its view membership (B.35); a map drafted before v1.10 has
none, and everything on it is in both views. A line is in a view only if both its ends are.
"""

from __future__ import annotations

from collections import Counter

from app.domain.enums import ElementKind
from app.domain.graph import Graph, GraphEdge
from app.domain.layout import Layout, LayoutFold
from app.domain.sensemaking import View

VIEWS: tuple[View, ...] = ("done", "documented")
NAMES: dict[View, str] = {"done": "As done", "documented": "As documented"}


def in_view(membership: str | None, view: View) -> bool:
    return membership in (None, "both") or membership == f"{view}_only"


def added_by_translation(provenance: str, membership: str | None) -> bool:
    """A line the translation added (provenance I): worked out again on every update."""
    return provenance == "I" and membership is not None


def added_for_one_view(provenance: str, membership: str | None) -> bool:
    """A line the translation added where one view leaves out the other view's steps (a stitched
    line, which both views draw, is not one of them)."""
    return provenance == "I" and membership in ("done_only", "documented_only")


def combined(graph: Graph) -> Graph:
    """The one map that shows both views' steps (until each view is drawn on its own): every
    line except those added for a single view, so nothing is counted twice."""
    edges = [e for e in graph.edges if not added_for_one_view(e.provenance, e.view_membership)]
    return graph.model_copy(update={"edges": edges})


def with_other_view(graph: Graph, view: View) -> Graph:
    """For "Show the other view": every step of both views, the combined map's lines and the
    lines this view adds (its "not described" connectors and stated-order lines)."""
    edges = [
        e
        for e in graph.edges
        if not added_for_one_view(e.provenance, e.view_membership)
        or in_view(e.view_membership, view)
    ]
    return finest_level(graph.model_copy(update={"edges": edges}))


def mark_ghosts(layout: Layout, graph: Graph, view: View) -> Layout:
    """The steps and lines only in the other view, marked to be drawn ghosted (no new marker)."""
    other_steps = {e.id for e in graph.elements if not in_view(e.view_membership, view)}
    other_lines = {
        e.id
        for e in graph.edges
        if not in_view(e.view_membership, view) or e.from_ in other_steps or e.to in other_steps
    }
    return layout.model_copy(update={
        "view": view,
        "nodes": [n.model_copy(update={"ghost": n.id in other_steps}) for n in layout.nodes],
        "edges": [e.model_copy(update={"ghost": e.id in other_lines}) for e in layout.edges],
    })  # fmt: skip


def view_graph(graph: Graph, view: View) -> Graph:
    """The graph as one view draws it: its steps and the lines between them, at the finest
    level (§3.9 rule 10)."""
    elements = [e for e in graph.elements if in_view(e.view_membership, view)]
    ids = {e.id for e in elements}
    edges = [
        e
        for e in graph.edges
        if in_view(e.view_membership, view) and e.from_ in ids and e.to in ids
    ]
    return finest_level(graph.model_copy(update={"elements": elements, "edges": edges}))


def finest_level(graph: Graph) -> Graph:
    """Rule 10 of §3.9 (K2): a landscape activity with practice steps under it is not drawn; its
    lines go to the practice steps where its own flow starts and come from those where it ends.
    A landscape activity without practice steps stays as a normal activity."""
    present = {e.id for e in graph.elements}
    children: dict[str, list[str]] = {}
    for e in graph.elements:
        if e.parent_element_id in present:
            children.setdefault(e.parent_element_id, []).append(e.id)
    hidden = {p for p in children if any(x.id == p and x.level == "landscape"
                                         for x in graph.elements)}  # fmt: skip
    if not hidden:
        return graph
    kept_edges: list[GraphEdge] = []
    seen = {(e.from_, e.to, e.kind) for e in graph.edges if e.from_ not in hidden
            and e.to not in hidden}  # fmt: skip
    for edge in graph.edges:
        if edge.from_ not in hidden and edge.to not in hidden:
            kept_edges.append(edge)
            continue
        sources = _ends(graph, edge.from_, children, hidden, start=False)
        targets = _ends(graph, edge.to, children, hidden, start=True)
        for a in sources:
            for b in targets:
                key = (a, b, edge.kind)
                if a != b and key not in seen:
                    seen.add(key)
                    kept_edges.append(edge.model_copy(update={"id": f"{edge.id}:{a}:{b}",
                                                              "from_": a, "to": b}))  # fmt: skip
    elements = [e for e in graph.elements if e.id not in hidden]
    return graph.model_copy(update={"elements": elements, "edges": kept_edges})


def _ends(
    graph: Graph, element_id: str, children: dict[str, list[str]], hidden: set[str], *, start: bool
) -> list[str]:
    """The element itself, or for a hidden landscape activity its practice steps where its flow
    starts (no line in from a sibling) or ends (no line out to a sibling)."""
    if element_id not in hidden:
        return [element_id]
    family = set(children[element_id])
    inside = [e for e in graph.edges if e.from_ in family and e.to in family]
    if start:
        ends = [c for c in children[element_id] if not any(e.to == c for e in inside)]
    else:
        ends = [c for c in children[element_id] if not any(e.from_ == c for e in inside)]
    return ends or children[element_id][:1]


# --- R0 viewer (DECISIONS 117): folded phases and steps still to place --------------------------

STEP_KINDS = {ElementKind.ACTIVITY.value, ElementKind.DECISION.value, ElementKind.APPROVAL.value}
FOLD_PREFIX = "phase:"


def set_aside_unplaced(graph: Graph) -> tuple[Graph, list[str]]:
    """Steps with no lane (no role, or a role no longer on the map) are left off the canvas and
    listed instead; each line through one is bridged, keeping the line into it (so a decision's
    labelled exit stays labelled). Returns the graph to draw and the IDs set aside, in order."""
    roles = {r.id for r in graph.roles}
    aside = [e.id for e in graph.elements if e.kind in STEP_KINDS and e.lane_role_id not in roles]
    if not aside:
        return graph, []
    edges = list(graph.edges)
    for x in aside:
        into = [e for e in edges if e.to == x and e.from_ != x]
        out = [e for e in edges if e.from_ == x and e.to != x]
        edges = [e for e in edges if e.from_ != x and e.to != x]
        seen = {(e.from_, e.to, e.kind) for e in edges}
        for a in into:
            for b in out:
                key = (a.from_, b.to, a.kind)
                if a.from_ == b.to or key in seen:
                    continue
                seen.add(key)
                edges.append(a.model_copy(update={"id": f"{a.id}~{b.id}", "to": b.to}))
    gone = set(aside)
    elements = [e for e in graph.elements if e.id not in gone]
    return graph.model_copy(update={"elements": elements, "edges": edges}), aside


def fold_phases(graph: Graph, phase_ids: list[str]) -> tuple[Graph, list[LayoutFold]]:
    """Each named phase drawn as one box in the lane where most of its steps sit (the first such
    lane on a tie), at its first step's place; lines into or out of the phase join the box and
    lines inside it are not drawn. Unknown or empty phases are ignored."""
    names = {p.id: p.name for p in graph.phases}
    elements = list(graph.elements)
    edges = list(graph.edges)
    folds: list[LayoutFold] = []
    for phase_id in dict.fromkeys(phase_ids):
        members = [e for e in elements if e.phase_id == phase_id and e.kind in STEP_KINDS]
        if phase_id not in names or not members:
            continue
        lanes = Counter(e.lane_role_id for e in members)
        lane = max(lanes, key=lambda r: (lanes[r], -[e.lane_role_id for e in members].index(r)))
        node = FOLD_PREFIX + phase_id
        count = len(members)
        box = members[0].model_copy(
            update={"id": node, "code": None, "kind": ElementKind.ACTIVITY.value,
                    "label": names[phase_id], "lane_role_id": lane}
        )  # fmt: skip
        inside = {e.id for e in members}
        first = elements.index(members[0])
        elements = (
            [e for e in elements[:first] if e.id not in inside]
            + [box]
            + [e for e in elements[first:] if e.id not in inside]
        )
        joined: list[GraphEdge] = []
        seen: set[tuple[str, str, str]] = set()
        for e in edges:
            a = node if e.from_ in inside else e.from_
            b = node if e.to in inside else e.to
            if a == b or (a, b, e.kind) in seen:
                continue
            seen.add((a, b, e.kind))
            changed = a != e.from_ or b != e.to
            joined.append(e.model_copy(update={"id": f"{e.id}@{phase_id}", "from_": a, "to": b})
                          if changed else e)  # fmt: skip
        edges = joined
        folds.append(LayoutFold(node_id=node, phase_id=phase_id, label=names[phase_id],
                                step_count=count))  # fmt: skip
    return graph.model_copy(update={"elements": elements, "edges": edges}), folds
