"""R2c (DECISIONS 125): in spine mode S4 keeps the common steps' order, the independent check runs
by risk (every decision and approval, a fixed 10% of the rest) and the stage limits are hard."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from fastapi.testclient import TestClient

from app.pipeline import s3b_verify, s4_assemble
from app.services import quality
from tests import fixture_engagement
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.unit.test_spine_draft import spine_draft as spine_draft  # the shared fixture

Draft = tuple[TestClient, str, str, dict[str, str]]


def test_the_main_path_follows_the_common_step_order(spine_draft: Draft) -> None:
    client, _eid, vid, _codes = spine_draft
    graph: dict[str, Any] = client.get(f"/api/versions/{vid}/graph").json()
    by_label = {e["label"]: e["id"] for e in graph["elements"]}
    order = [name for _, steps in fixture_engagement.SPINE for name, _ in steps if name in by_label]
    pairs = {(e["from"], e["to"]) for e in graph["edges"]}
    for earlier, later in pairwise(order):
        assert (by_label[earlier], by_label[later]) in pairs, (earlier, later)
    # S4 was told the order is fixed: the marker leads its data in spine mode only.
    fixed = s4_assemble.blocks_for("", "", [], [], [], {}, fixed_order=True)[0]["text"]
    free = s4_assemble.blocks_for("", "", [], [], [], {})[0]["text"]
    assert isinstance(fixed, str) and fixed.startswith(s4_assemble.ORDER_FIXED)
    assert isinstance(free, str) and s4_assemble.ORDER_FIXED not in free


def test_the_card_counts_the_sample_among_steps_only(spine_draft: Draft, monkeypatch: Any) -> None:
    """Bug (found in R2d): the card drew its 10% from every element, start and end included, so
    it could say "0 of 3 other steps" when S3b had checked one. Make start and end hash lowest."""
    client, _eid, vid, _codes = spine_draft
    real = s3b_verify._sample_key
    monkeypatch.setattr(
        s3b_verify, "_sample_key",
        lambda eid, key: ("0" if not key.startswith("spine:") else "1") + real(eid, key),
    )  # fmt: skip
    card = client.get(f"/api/versions/{vid}/quality-card").json()
    detail = {c["id"]: c for c in card["checks"]}["Q14"]["detail"]
    assert "and 1 of 3 other steps" in detail


def test_the_independent_check_runs_by_risk(spine_draft: Draft) -> None:
    client, _eid, vid, _codes = spine_draft
    rows = client.get("/api/settings/usage", params={"limit": 500}).json()["items"]
    # Three decisions and approvals, and one of the three activities (10%, at least one).
    assert sum(1 for r in rows if r["stage_id"] == "S3b_verify") == 4
    card = client.get(f"/api/versions/{vid}/quality-card").json()
    checks = {c["id"]: c for c in card["checks"]}
    assert checks["Q14"]["detail"] == (
        "Independently checked: every decision and approval (3), and 1 of 3 other steps (a fixed "
        "10% sample)."
    )
    assert checks["Q14"]["hard"] is False
    assert checks["Q13"]["status"] == "pass" and checks["Q13"]["hard"] is True
    assert checks["Q13"]["detail"] == "2 stages, none with more than 6 lanes."
    assert "Only 2 stages locked: an overview reads best with 3 to 7." in card["warnings"]


def test_the_sample_is_fixed_by_the_steps_not_by_the_version() -> None:
    steps = [("activity", f"spine:a{n}") for n in range(25)] + [("decision", "spine:d1")]
    chosen = s3b_verify.checked_by_risk("eng-1", steps)
    assert "spine:d1" in chosen and len(chosen) == 1 + 3  # ceil(25 x 10%) = 3
    assert s3b_verify.checked_by_risk("eng-1", list(reversed(steps))) == chosen
    assert s3b_verify.checked_by_risk("eng-1", [("activity", "spine:a0")]) == {"spine:a0"}
    assert s3b_verify.checked_by_risk("eng-1", []) == set()


def test_stage_limits_block_too_many_lanes_or_stages() -> None:
    phases = [("p1", "Accept & Secure"), ("p2", "Build & Load")]
    crowded = [("p1", f"role-{n}") for n in range(7)] + [("p2", "role-1"), (None, "role-9")]
    assert quality.stage_limits(phases, crowded, ["Accept & Secure", "Build & Load"]) == [
        "At most 6 lanes in a stage: Accept & Secure (7 lanes). Merge lanes, or split the stage."
    ]
    eight = [f"Stage {n}" for n in range(8)]
    assert quality.stage_limits([], [], eight) == [
        "8 stages: at most 7 in the overview. Merge stages."
    ]
    assert quality.stage_limits(phases, crowded[:6], ["Accept & Secure"]) == []


def test_an_engagement_holds_at_most_seven_stages(client: TestClient) -> None:
    eid = client.post("/api/engagements", json={"name": "Export cargo"}).json()["id"]
    for n in range(7):
        made = client.post(f"/api/engagements/{eid}/stages", json={"name": f"Stage {n}"})
        assert made.status_code == 201, made.text
    eighth = client.post(f"/api/engagements/{eid}/stages", json={"name": "Stage 8"})
    assert eighth.status_code == 422
    assert (
        eighth.json()["error"]["message"] == "An engagement holds at most 7 stages: merge stages."
    )


def test_the_workbench_step_file_names_each_steps_stage(spine_draft: Draft) -> None:
    """DECISIONS 131 (W1): on common steps, each row ends with its stage and the stage's place."""
    import csv
    import io

    from app.actions import quality as quality_action
    from app.db import session_scope
    from app.services import exports

    client, _eid, vid, codes = spine_draft
    state = client.app.state  # type: ignore[attr-defined]
    with session_scope(state.sessions) as session:
        graph = quality_action.versions_action.build_graph(session, vid)
        assert graph is not None
        data = quality_action.export_input(state.config, session, vid, graph)
    assert data is not None
    rows = list(csv.DictReader(io.StringIO(exports.render_workbench_csv(data).lstrip("﻿"))))
    spine = enumerate(fixture_engagement.SPINE, 1)
    stage_of = {name: (stage, str(n)) for n, (stage, steps) in spine for name, _ in steps}
    assert rows and all((r["Stage"], r["Stage order"]) == stage_of[r["Step"]] for r in rows)
    assert {r["Step code"] for r in rows} <= set(codes.values())
