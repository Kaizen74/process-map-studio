"""A role list per unit (PRD §3.21, R1d; DECISIONS 121): lanes linked to Org Modeling role
families (RF-nn), imported from the unit's return file or typed; with lanes from the list only, a
draft makes no lane from a phrase, and each unknown phrase is mapped once by Eric."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import AppConfig
from app.domain.result import Ok
from app.main import create_app
from app.services import ai_service
from tests import fixture_engagement
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.uploads import wait_for_jobs

KEY = "sk-ant-api03-" + "x" * 40


def org_file(**extra: Any) -> dict[str, Any]:
    """A fictional Org Modeling unit return file with job titles on its families (OM1)."""

    def family(ref: str, title: str, headcount: int, titles: list[str]) -> dict[str, Any]:
        return {"ref": ref, "kind": "role_family", "title": title, "topic": "role_presence",
                "metrics": {"headcount": headcount, "job_titles": len(titles)}, "titles": titles,
                "grade": "confirmed", "relates_to": []}  # fmt: skip

    return {
        "format": "compass-return", "format_version": "1.0", "source_app": "org-modeling",
        "engagement_key": "MERIDIANBE", "country": "Belmar",
        "findings": [
            family("RF-01", "Load control", 2, ["Load controller", "Load control officer"]),
            family("RF-02", "Ramp handling", 5, ["Ramp agent", "Tan Wei Ming"]),
            family("RF-05", "Cargo acceptance", 0, []),
            {"ref": "SB-1", "kind": "structural_baseline", "title": "Layers", "metrics": {}},
        ],
        **extra,
    }  # fmt: skip


def engagement(client: TestClient) -> str:
    made = client.post("/api/engagements", json={"name": "Export cargo", "country": "Belmar"})
    return str(made.json()["id"])


def test_role_families_are_imported_as_lanes(client: TestClient) -> None:
    eid = engagement(client)
    ramp = client.post(f"/api/engagements/{eid}/roles", json={"name": "Ramp handling"}).json()
    client.post(f"/api/engagements/{eid}/redaction-terms", json={"term": "Tan Wei Ming"})
    preview = client.post(
        f"/api/engagements/{eid}/role-families/preview", json={"file": org_file()}
    )
    assert preview.status_code == 200, preview.text
    found = {f["ref"]: f for f in preview.json()["families"]}
    assert preview.json()["country"] == "Belmar"
    assert set(found) == {"RF-01", "RF-02", "RF-05"}
    assert found["RF-02"]["lane"] == {"role_id": ramp["id"], "name": "Ramp handling", "how": "name"}
    assert found["RF-01"]["lane"] is None
    assert found["RF-02"]["titles"] == ["Ramp agent"]  # a name on the hide list is never shown
    assert client.get(f"/api/engagements/{eid}/role-list").json()["lanes_from_list"] is False

    applied = client.post(f"/api/engagements/{eid}/role-families",
                          json={"file": org_file(), "refs": ["RF-01", "RF-02"]})  # fmt: skip
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert (body["added"], body["linked"]) == (1, 1)
    lanes = {r["name"]: r for r in body["roles"]}
    assert lanes["Load control"]["family_ref"] == "RF-01"
    assert lanes["Load control"]["aliases"] == ["Load controller", "Load control officer"]
    assert lanes["Ramp handling"]["family_ref"] == "RF-02"
    assert lanes["Ramp handling"]["aliases"] == ["Ramp agent"]
    role_list = client.get(f"/api/engagements/{eid}/role-list").json()
    assert role_list["lanes_from_list"] is True and role_list["families_linked"] == 2
    again = client.post(f"/api/engagements/{eid}/role-families/preview", json={"file": org_file()})
    assert {f["ref"]: f["lane"]["how"] for f in again.json()["families"] if f["lane"]} == {
        "RF-01": "family", "RF-02": "family",
    }  # fmt: skip


def test_a_job_title_that_names_another_lane_stays_with_it(client: TestClient) -> None:
    """Cross-app scan (DECISIONS 130, 131): Org Modeling files "Shift Supervisor" under Ramp
    handling. A unit that maps the shift supervisor as a lane of its own keeps it there: the title
    never becomes a second lane's other name, and the preview and the result say so."""
    eid = engagement(client)
    ramp = client.post(f"/api/engagements/{eid}/roles", json={"name": "Ramp handling"}).json()
    client.post(f"/api/engagements/{eid}/roles", json={"name": "Shift supervisor"})
    client.post(
        f"/api/engagements/{eid}/roles", json={"name": "Duty lead", "aliases": ["Load controller"]}
    )
    file = org_file()
    file["findings"][1]["titles"] = ["Ramp agent", "Shift Supervisor"]
    preview = client.post(f"/api/engagements/{eid}/role-families/preview", json={"file": file})
    found = {f["ref"]: f for f in preview.json()["families"]}
    assert found["RF-02"]["taken"] == [{"title": "Shift Supervisor", "lane": "Shift supervisor"}]
    assert found["RF-01"]["taken"] == [{"title": "Load controller", "lane": "Duty lead"}]
    applied = client.post(f"/api/engagements/{eid}/role-families",
                          json={"file": file, "refs": ["RF-01", "RF-02"]}).json()  # fmt: skip
    lanes = {r["name"]: r for r in applied["roles"]}
    assert lanes["Ramp handling"]["id"] == ramp["id"]
    assert lanes["Ramp handling"]["aliases"] == ["Ramp agent"]
    assert (
        lanes["Shift supervisor"]["aliases"] == []
        and lanes["Shift supervisor"]["family_ref"] is None
    )
    assert lanes["Load control"]["aliases"] == ["Load control officer"]  # a new lane, too
    assert applied["taken"] == [
        {"title": "Load controller", "lane": "Duty lead"},
        {"title": "Shift Supervisor", "lane": "Shift supervisor"},
    ]


def test_wrong_files_and_codes_are_refused_in_plain_words(client: TestClient) -> None:
    eid = engagement(client)
    url = f"/api/engagements/{eid}/role-families"

    def said(path: str, body: dict[str, Any]) -> str:
        answer = client.post(path, json=body)
        assert answer.status_code == 422, answer.text
        return str(answer.json()["error"]["message"])

    assert said(f"{url}/preview", {"file": {**org_file(), "source_app": "compass"}}) == (
        "That isn't an Org Modeling return file (compass-return 1.x from org-modeling)."
    )
    assert said(f"{url}/preview", {"file": {**org_file(), "findings": []}}) == (
        "The file has no role families."
    )
    assert said(url, {"file": org_file(), "refs": []}) == "Choose at least one role family."
    assert said(url, {"file": org_file(), "refs": ["RF-09"]}) == "RF-09 isn't in the file."

    one = client.post(f"/api/engagements/{eid}/roles", json={"name": "Ramp"}).json()
    two = client.post(f"/api/engagements/{eid}/roles", json={"name": "Load control"}).json()
    assert (
        client.patch(f"/api/roles/{one['id']}", json={"family_ref": "rf-02"}).json()["family_ref"]
        == "RF-02"
    )
    taken = client.patch(f"/api/roles/{two['id']}", json={"family_ref": "RF-02"})
    assert taken.json()["error"]["message"] == "Another lane already is RF-02 (Ramp)."
    bad = client.patch(f"/api/roles/{two['id']}", json={"family_ref": "family 2"})
    assert bad.json()["error"]["message"] == (
        "Type a role family code such as RF-03, or leave it empty."
    )
    cleared = client.patch(f"/api/roles/{one['id']}", json={"family_ref": None})
    assert cleared.json()["family_ref"] is None


def test_another_unit_keeps_the_family_codes_and_the_switch(client: TestClient) -> None:
    eid = engagement(client)
    client.post(f"/api/engagements/{eid}/role-families",
                json={"file": org_file(), "refs": ["RF-01"]})  # fmt: skip
    stage = client.post(f"/api/engagements/{eid}/stages", json={"name": "Accept & Secure"})
    sid = stage.json()["stages"][0]["id"]
    for name in ("Receive cargo", "Weigh cargo"):
        client.post(f"/api/stages/{sid}/steps", json={"name": name})
    assert client.post(f"/api/stages/{sid}/lock").status_code == 200
    made = client.post(f"/api/engagements/{eid}/another-country", json={"country": "Arden"})
    assert made.status_code == 201, made.text
    other = made.json()["id"]
    lanes = client.get(f"/api/engagements/{other}/roles").json()
    assert [(r["name"], r["family_ref"]) for r in lanes] == [("Load control", "RF-01")]
    assert client.get(f"/api/engagements/{other}/role-list").json()["lanes_from_list"] is True


@pytest.fixture
def strict_draft(
    settings_config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, str, str]]:
    """The sample drafted with lanes from the list only, where the canned S2 answer names the
    Captain's lane "the captain": not a lane's name or other name, so it must wait for Eric."""
    original = ai_service.call_claude

    def renamed(conn: Any, call: Any) -> Any:
        result = original(conn, call)
        if call.stage_id == "S2_canonicalise" and isinstance(result, Ok):
            for step in result.value.data.get("steps", []):
                if step.get("lane_role") == "Captain":
                    step["lane_role"] = "the captain"
        return result

    monkeypatch.setattr(ai_service, "call_claude", renamed)
    with TestClient(create_app(settings_config)) as client:
        assert client.put("/api/settings/key", json={"anthropic_api_key": KEY}).status_code == 200
        built = fixture_engagement.build(client, fixture_engagement.SOURCES)
        eid = built.engagement_id
        on = client.put(f"/api/engagements/{eid}/role-list", json={"lanes_from_list": True})
        assert on.status_code == 200, on.text
        job_id = client.post(f"/api/engagements/{eid}/draft").json()["job_id"]
        wait_for_jobs(client)
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "done", job
        yield client, eid, job["target_id"]


def test_a_phrase_waits_for_eric_and_is_mapped_once(
    strict_draft: tuple[TestClient, str, str],
) -> None:
    client, eid, version_id = strict_draft
    roles = {r["name"]: r for r in client.get(f"/api/engagements/{eid}/roles").json()}
    assert set(roles) == {"Load controller", "Load control lead", "Ramp", "Airline ops", "Captain"}

    graph = client.get(f"/api/versions/{version_id}/graph").json()
    deviation = next(e for e in graph["elements"] if e["label"] == "Approve deviation")
    assert deviation["lane_role_id"] is None  # no lane made from the phrase

    phrases = client.get(f"/api/engagements/{eid}/role-list").json()["phrases"]
    assert [(p["phrase"], p["status"], p["waiting"]) for p in phrases] == [
        ("the captain", "open", 1),
    ]  # fmt: skip
    refused = client.put(f"/api/role-phrases/{phrases[0]['id']}", json={})
    assert refused.json()["error"]["message"] == "Choose a lane, or dismiss the phrase."
    mapped = client.put(
        f"/api/role-phrases/{phrases[0]['id']}", json={"role_id": roles["Captain"]["id"]}
    )
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["placed"] == 1
    assert [(p["status"], p["role_id"], p["waiting"]) for p in mapped.json()["phrases"]] == [
        ("mapped", roles["Captain"]["id"], 0),
    ]  # fmt: skip
    captain = client.get(f"/api/engagements/{eid}/roles").json()
    assert next(r for r in captain if r["name"] == "Captain")["aliases"] == ["the captain"]
    graph = client.get(f"/api/versions/{version_id}/graph").json()
    deviation = next(e for e in graph["elements"] if e["label"] == "Approve deviation")
    assert deviation["lane_role_id"] == roles["Captain"]["id"]


def test_a_phrase_can_be_dismissed(strict_draft: tuple[TestClient, str, str]) -> None:
    client, eid, _ = strict_draft
    phrase = client.get(f"/api/engagements/{eid}/role-list").json()["phrases"][0]
    gone = client.put(f"/api/role-phrases/{phrase['id']}", json={"dismiss": True})
    assert gone.status_code == 200, gone.text
    assert gone.json()["phrases"] == []
    assert client.put("/api/role-phrases/missing", json={"dismiss": True}).status_code == 404


def test_a_lane_takes_its_compass_role_from_org_modeling_when_it_is_clear(
    client: TestClient,
) -> None:
    """DECISIONS 131: Org Modeling's anchor roles (OM1) give a lane its Compass role, only when the
    family names exactly one, the hand-off offers it and the lane has none of its own."""
    from tests.unit.test_countries_start import start_country

    eid = start_country(client, "belmar").json()["id"]
    file = org_file()
    file["findings"][0]["anchor_refs"] = ["RL-003"]  # Load control: one, offered
    file["findings"][1]["anchor_refs"] = ["RL-001", "RL-004"]  # Ramp handling: two
    file["findings"][2]["anchor_refs"] = ["RL-999"]  # Cargo acceptance: not in the hand-off
    applied = client.post(f"/api/engagements/{eid}/role-families",
                          json={"file": file, "refs": ["RF-01", "RF-02", "RF-05"]})  # fmt: skip
    assert applied.status_code == 200, applied.text
    lanes = {r["name"]: r for r in applied.json()["roles"]}
    assert applied.json()["anchored"] == 1
    assert lanes["Load control"]["compass_role_ref"] == "RL-003"
    assert lanes["Ramp handling"]["compass_role_ref"] is None
    assert lanes["Cargo acceptance"]["compass_role_ref"] is None
