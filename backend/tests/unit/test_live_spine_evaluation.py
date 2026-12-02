"""The R2 live evaluation's scorer (DECISIONS 128), run offline on the mocked spine draft: every
check passes on the canned run, and each one fails when what it guards is broken."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests import fixture_engagement
from tests.live import spine_evaluation as ev
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.unit.test_spine_draft import spine_draft as spine_draft  # the shared fixture

Draft = tuple[TestClient, str, str, dict[str, str]]
ORDER = [name for _, steps in fixture_engagement.SPINE for name, _ in steps]


def scored(
    client: TestClient, eid: str, vid: str, graph: dict[str, Any] | None = None
) -> list[ev.Check]:
    graph = graph or client.get(f"/api/versions/{vid}/graph").json()
    roles = {r["id"] for r in client.get(f"/api/engagements/{eid}/roles").json()}
    card = client.get(f"/api/versions/{vid}/quality-card").json()
    queue = client.get(f"/api/versions/{vid}/review-queue").json()
    return ev.map_checks(graph, ORDER, "Brief the captain", roles, card, queue)


def test_the_mocked_draft_passes_every_map_check(spine_draft: Draft) -> None:
    client, eid, vid, _codes = spine_draft
    checks = scored(client, eid, vid)
    assert [(c.code, c.passed) for c in checks] == [
        ("F1", True), ("F2", True), ("F3", True), ("F4", True), ("F5", True), ("F6", True),
    ]  # fmt: skip
    report = ev.render(checks, {"S2_fit": 1}, 0.0, "mock")
    assert "| F3 The main path follows the common step order | pass |" in report


def test_each_check_fails_when_what_it_guards_is_broken(spine_draft: Draft) -> None:
    client, eid, vid, _codes = spine_draft
    graph: dict[str, Any] = client.get(f"/api/versions/{vid}/graph").json()
    steps = [e for e in graph["elements"] if e["kind"] in ev.STEPS]
    broken = {
        **graph,
        "elements": [
            *[{**e, "lane_role_id": None} if e is steps[0] else e for e in graph["elements"]],
            {"id": "x", "kind": "activity", "label": "Invented step", "code": None},
            {"id": "y", "kind": "activity", "label": "Brief the captain", "code": "S-07",
             "lane_role_id": steps[1]["lane_role_id"]},
        ],
        "edges": [e for e in graph["edges"] if e["from"] != steps[0]["id"]],
    }  # fmt: skip
    failed = {c.code for c in scored(client, eid, vid, broken) if not c.passed}
    assert failed == {"F1", "F2", "F3", "F4"}


def test_the_proposal_check() -> None:
    step = {"name": "Weigh the cargo", "evidence": [{"quote": "Cargo is weighed."}]}
    assert ev.proposal_check({"steps": [step] * 3, "left_out": 1}).passed
    assert not ev.proposal_check({"steps": [step] * 2}).passed
    assert not ev.proposal_check(
        {"steps": [step, step, {"name": "Ask Priya", "evidence": [{"quote": "q"}]}]}
    ).passed
    assert not ev.proposal_check({"steps": [step, step, {"name": "Load", "evidence": []}]}).passed


def test_the_cost_is_an_upper_bound_at_the_standard_prices() -> None:
    rows = [
        {"model": "m", "input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_tokens": 0}
    ]
    assert ev.cost_usd(rows, {"m": (2.0, 10.0)}) == 3.0
