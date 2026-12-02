"""R0 viewer (DECISIONS 117): phases drawn folded, and steps with no lane set aside in a list.

Both are worked out by the backend (constraint 20: the UI never computes layout) and only when
the Review screen asks for them; without the parameters the layout is exactly as before."""

from __future__ import annotations

from typing import Any

from app.domain.graph import Graph
from app.services import views
from tests.unit.test_review_actions import Drafted, drafted

__all__ = ["drafted"]


def layout(d: Drafted, **params: str) -> dict[str, Any]:
    response = d.client.get(f"/api/versions/{d.version_id}/layout", params=params)
    assert response.status_code == 200, response.text
    return dict(response.json())


def graph(d: Drafted) -> Graph:
    response = d.client.get(f"/api/versions/{d.version_id}/graph")
    assert response.status_code == 200, response.text
    return Graph.model_validate(response.json())


def test_without_the_new_parameters_nothing_changes(drafted: Drafted) -> None:
    plain = layout(drafted)
    assert plain["folded"] == [] and plain["unplaced"] == []
    again = layout(drafted, fold="", aside="false")
    assert again == plain


def test_a_folded_phase_is_one_box_and_its_lines_join_the_box(drafted: Drafted) -> None:
    g = graph(drafted)
    phase = g.phases[0]
    members = {e.id for e in g.elements if e.phase_id == phase.id and e.kind in views.STEP_KINDS}
    assert len(members) >= 2
    folded = layout(drafted, fold=phase.id)
    node = f"phase:{phase.id}"
    assert folded["folded"] == [
        {"node_id": node, "phase_id": phase.id, "label": phase.name, "step_count": len(members)}
    ]
    drawn = {n["id"] for n in folded["nodes"]}
    assert node in drawn and not drawn & members
    ends = [(e["id"], p) for e in folded["edges"] for p in (e["points"][0], e["points"][-1])]
    assert ends  # lines are still drawn
    whole = layout(drafted)
    assert len(folded["nodes"]) == len(whole["nodes"]) - len(members) + 1
    assert folded["canvas"]["w"] < whole["canvas"]["w"]  # the map is narrower


def test_focus_is_every_other_phase_folded(drafted: Drafted) -> None:
    g = graph(drafted)
    others = [p.id for p in g.phases[1:]]
    focus = layout(drafted, fold=",".join(others))
    assert [f["phase_id"] for f in focus["folded"]] == others
    first = {e.id for e in g.elements if e.phase_id == g.phases[0].id}
    assert first <= {n["id"] for n in focus["nodes"]}


def test_unknown_or_repeated_phases_are_ignored(drafted: Drafted) -> None:
    g = graph(drafted)
    assert layout(drafted, fold="nope")["folded"] == []
    twice = layout(drafted, fold=f"{g.phases[0].id},{g.phases[0].id}")
    assert len(twice["folded"]) == 1


def test_a_step_with_no_lane_is_listed_and_its_lines_are_bridged(drafted: Drafted) -> None:
    g = graph(drafted)
    by_label = {e.label: e for e in g.elements}
    middle = by_label["Approve load plan"]
    into = [e for e in g.edges if e.to == middle.id]
    out = [e for e in g.edges if e.from_ == middle.id]
    lost = g.model_copy(
        update={"elements": [e.model_copy(update={"lane_role_id": None}) if e.id == middle.id
                             else e for e in g.elements]}
    )  # fmt: skip
    drawn, aside = views.set_aside_unplaced(lost)
    assert aside == [middle.id]
    assert middle.id not in {e.id for e in drawn.elements}
    assert all(middle.id not in (e.from_, e.to) for e in drawn.edges)
    pairs = {(e.from_, e.to, e.kind) for e in drawn.edges}
    for a in into:
        for b in out:
            if a.from_ != b.to:
                assert (a.from_, b.to, a.kind) in pairs  # the line into it keeps its kind
    # A role that is no longer on the map counts as no lane too.
    gone_role = g.model_copy(update={"roles": [r for r in g.roles if r.id != middle.lane_role_id]})
    assert middle.id in views.set_aside_unplaced(gone_role)[1]


def test_the_review_screen_asks_for_steps_set_aside(drafted: Drafted) -> None:
    """The sample has a lane for every step, so nothing is set aside and nothing moves."""
    asked = layout(drafted, aside="true")
    assert asked["unplaced"] == []
    assert asked["nodes"] == layout(drafted)["nodes"]


def test_two_steps_in_a_row_with_no_lane_are_bridged_as_one_gap(drafted: Drafted) -> None:
    g = graph(drafted)
    by_label = {e.label: e for e in g.elements}
    a, b = by_label["Draft load plan"], by_label["Approve load plan"]
    before = {e.from_ for e in g.edges if e.to == a.id} - {b.id}
    after = {e.to for e in g.edges if e.from_ == b.id} - {a.id}
    lost = g.model_copy(
        update={"elements": [e.model_copy(update={"lane_role_id": None}) if e.id in (a.id, b.id)
                             else e for e in g.elements]}
    )  # fmt: skip
    drawn, aside = views.set_aside_unplaced(lost)
    assert set(aside) == {a.id, b.id}
    pairs = {(e.from_, e.to) for e in drawn.edges}
    assert any((p, q) in pairs for p in before for q in after)
