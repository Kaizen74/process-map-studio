"""Spine mode (PRD §3.21, R2b; DECISIONS 122, 124): with locked stages, a draft fits its checked
claims to the common steps: their names, kinds and codes; stages as phases; lanes only from the
role list; a step without evidence listed, not drawn; claims that fit nothing kept as candidates."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import AppConfig
from app.main import create_app
from tests import fixture_engagement
from tests.uploads import wait_for_jobs

KEY = "sk-ant-api03-" + "s" * 40
DOCUMENTS = ["sop_LC-07.docx", "sop_RP-02.docx", "jd_load_control_lead.docx",
             "jd_load_controller.docx"]  # fmt: skip


@pytest.fixture
def spine_draft(
    settings_config: AppConfig,
) -> Iterator[tuple[TestClient, str, str, dict[str, str]]]:
    with TestClient(create_app(settings_config)) as client:
        assert client.put("/api/settings/key", json={"anthropic_api_key": KEY}).status_code == 200
        built = fixture_engagement.build(client, DOCUMENTS)
        codes = fixture_engagement.build_spine(client, built.engagement_id)
        job_id = client.post(f"/api/engagements/{built.engagement_id}/draft").json()["job_id"]
        wait_for_jobs(client)
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "done", job
        yield client, built.engagement_id, job["target_id"], codes


def test_the_map_is_the_common_steps_with_evidence(
    spine_draft: tuple[TestClient, str, str, dict[str, str]],
) -> None:
    client, eid, vid, codes = spine_draft
    graph: dict[str, Any] = client.get(f"/api/versions/{vid}/graph").json()
    steps = [e for e in graph["elements"] if e["kind"] not in ("start", "end")]
    # Each step is a common step, under its own name, kind and code; no step is invented.
    assert {e["label"]: e["code"] for e in steps} == {
        name: codes[name] for name, _ in fixture_engagement.SPINE[0][1]
    } | {
        name: codes[name]
        for name, _ in fixture_engagement.SPINE[1][1]
        if name != "Brief the captain"
    }
    kinds = {name: kind for _, stage in fixture_engagement.SPINE for name, kind in stage}
    assert all(e["kind"] == kinds[e["label"]] for e in steps)
    # The stages are the phases, in order, each holding its own steps.
    phases = {p["id"]: p["name"] for p in graph["phases"]}
    assert [p["name"] for p in graph["phases"]] == [
        "Plan the load", "Load and close",
    ]  # fmt: skip
    first = {name for name, _ in fixture_engagement.SPINE[0][1]}
    assert all((phases[e["phase_id"]] == "Plan the load") == (e["label"] in first) for e in steps)
    # Every step has a lane, and every lane is on the role list (no lane made from a phrase).
    roles = {r["id"]: r["name"] for r in client.get(f"/api/engagements/{eid}/roles").json()}
    assert set(roles.values()) == {name for name, _ in fixture_engagement.ROLES}
    assert all(e["lane_role_id"] in roles for e in steps)
    assert len({e["lane_role_id"] for e in steps}) <= 6


def test_no_evidence_yet_and_facts_that_fit_no_step(
    spine_draft: tuple[TestClient, str, str, dict[str, str]],
) -> None:
    client, _eid, vid, codes = spine_draft
    view = client.get(f"/api/versions/{vid}/common-steps").json()
    assert view["spine_mode"] is True and view["no_evidence"] == 1
    missing = [s for st in view["stages"] for s in st["steps"] if not s["on_map"]]
    assert [(s["code"], s["name"]) for s in missing] == [
        (codes["Brief the captain"], "Brief the captain")
    ]
    # The Load control lead's job description fits no step: one group, its source and section.
    [group] = view["candidates"]
    assert group["status"] == "open" and group["source"] == "jd_load_control_lead.docx"
    assert [c["text"] for c in group["claims"]] == [
        "The Load Control Lead is accountable for approval of load plans and for load control "
        "compliance."
    ]
    # Detail of a step: its facts become that step's evidence.
    approve = next(
        s for st in view["stages"] for s in st["steps"] if s["name"] == "Approve load plan"
    )
    body = {"action": "detail", "element_id": approve["element_id"]}
    decided = client.put(f"/api/spine-candidates/{group['id']}", json=body)
    assert decided.status_code == 200, decided.text
    assert decided.json()["candidates"][0]["resolution"] == "Detail of Approve load plan."
    again = client.put(f"/api/spine-candidates/{group['id']}", json={"action": "out"})
    assert again.status_code == 409


def test_a_candidate_can_become_a_new_common_step_or_out_of_scope(
    spine_draft: tuple[TestClient, str, str, dict[str, str]],
) -> None:
    client, eid, vid, _ = spine_draft
    view = client.get(f"/api/versions/{vid}/common-steps").json()
    [group] = view["candidates"]
    stage = view["stages"][1]
    url = f"/api/spine-candidates/{group['id']}"
    refused = client.put(url, json={"action": "new_step", "stage_id": "nope", "name": "x"})
    assert refused.json()["error"]["message"] == "Choose the stage the new common step belongs to."
    made = client.put(url, json={"action": "new_step", "stage_id": stage["id"],
                                 "name": "Check load control compliance"})  # fmt: skip
    assert made.status_code == 200, made.text
    assert made.json()["candidates"][0]["resolution"] == (
        "New common step S-08 Check load control compliance: drawn at the next refresh."
    )
    spine = client.get(f"/api/engagements/{eid}/spine").json()
    assert spine["stages"][1]["steps"][-1]["code"] == "S-08"


def test_without_a_locked_stage_drafts_are_unchanged(settings_config: AppConfig) -> None:
    with TestClient(create_app(settings_config)) as client:
        assert client.put("/api/settings/key", json={"anthropic_api_key": KEY}).status_code == 200
        built = fixture_engagement.build(client, DOCUMENTS)
        job_id = client.post(f"/api/engagements/{built.engagement_id}/draft").json()["job_id"]
        wait_for_jobs(client)
        vid = client.get(f"/api/jobs/{job_id}").json()["target_id"]
        view = client.get(f"/api/versions/{vid}/common-steps").json()
        assert view == {"spine_mode": False, "stages": [], "no_evidence": 0, "candidates": []}
        rows = client.get("/api/settings/usage", params={"limit": 500}).json()["items"]
        assert "S2_canonicalise" in {r["stage_id"] for r in rows}
        assert "S2_fit" not in {r["stage_id"] for r in rows}
