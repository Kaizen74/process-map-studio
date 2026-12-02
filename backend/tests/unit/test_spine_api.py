"""Stages and common steps (PRD §3.21, R1a; DECISIONS 116, 118): the common step list of each
stage, agreed and locked once, given S-nn codes from the engagement's register, and copied with
the same codes to another unit."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.db import session_scope
from app.repositories import audit as audit_repo
from app.repositories import codes
from tests.unit.test_compass_handoff import client as client  # the shared fixture


def engagement(client: TestClient, name: str = "Export cargo — SIN") -> str:
    made = client.post("/api/engagements", json={"name": name, "country": "SIN"})
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def stage(spine: dict[str, Any], name: str) -> dict[str, Any]:
    return next(s for s in spine["stages"] if s["name"] == name)


def add_steps(client: TestClient, sid: str, names: list[str]) -> dict[str, Any]:
    spine: dict[str, Any] = {}
    for name in names:
        made = client.post(f"/api/stages/{sid}/steps", json={"name": name})
        assert made.status_code == 201, made.text
        spine = made.json()
    return spine


def test_stages_are_added_ordered_renamed_and_removed(client: TestClient) -> None:
    eid = engagement(client)
    assert client.get(f"/api/engagements/{eid}/spine").json() == {
        "stages": [], "max_steps": 15, "codes_from": 1,
    }  # fmt: skip
    for name in ("Accept & Secure", "Build & Load", "Store, Release & Extend"):
        made = client.post(f"/api/engagements/{eid}/stages", json={"name": f"  {name} "})
        assert made.status_code == 201, made.text
    spine = made.json()
    assert [(s["name"], s["order"]) for s in spine["stages"]] == [
        ("Accept & Secure", 1), ("Build & Load", 2), ("Store, Release & Extend", 3),
    ]  # fmt: skip
    last = stage(spine, "Store, Release & Extend")["id"]
    moved = client.patch(f"/api/stages/{last}", json={"order": 1, "starts_when": "Cargo stored"})
    assert moved.json()["stages"][0]["name"] == "Store, Release & Extend"
    assert stage(moved.json(), "Store, Release & Extend")["starts_when"] == "Cargo stored"
    same = client.post(f"/api/engagements/{eid}/stages", json={"name": "build & load"})
    assert same.status_code == 422
    assert same.json()["error"]["message"] == "There is already a stage called build & load."
    assert client.post(f"/api/engagements/{eid}/stages", json={"name": " "}).status_code == 422
    gone = client.delete(f"/api/stages/{last}")
    assert [s["order"] for s in gone.json()["stages"]] == [1, 2]
    assert client.delete(f"/api/stages/{last}").status_code == 404


def test_steps_are_edited_freely_until_the_lock_which_gives_codes_in_order(
    client: TestClient,
) -> None:
    eid = engagement(client)
    sid = client.post(f"/api/engagements/{eid}/stages", json={"name": "Accept & Secure"}).json()[
        "stages"][0]["id"]  # fmt: skip
    spine = add_steps(client, sid, ["Book truck-dock slot", "Check AWB and documents",
                                    "Weigh the shipment"])  # fmt: skip
    steps = stage(spine, "Accept & Secure")["steps"]
    assert [(s["name"], s["code"], s["order"]) for s in steps] == [
        ("Book truck-dock slot", None, 1), ("Check AWB and documents", None, 2),
        ("Weigh the shipment", None, 3),
    ]  # fmt: skip
    first, second, third = (s["id"] for s in steps)
    # Before the lock: insert after a step, retype, reorder, remove.
    inserted = client.post(
        f"/api/stages/{sid}/steps",
        json={"name": "Special cargo?", "kind": "decision", "after_id": second},
    )
    assert [s["name"] for s in stage(inserted.json(), "Accept & Secure")["steps"]] == [
        "Book truck-dock slot", "Check AWB and documents", "Special cargo?", "Weigh the shipment",
    ]  # fmt: skip
    client.patch(f"/api/spine-steps/{third}", json={"order": 1, "milestone": "RCS"})
    removed = client.delete(f"/api/spine-steps/{first}").json()
    assert [(s["name"], s["milestone"]) for s in stage(removed, "Accept & Secure")["steps"]] == [
        ("Weigh the shipment", "RCS"), ("Check AWB and documents", ""), ("Special cargo?", ""),
    ]  # fmt: skip
    bad = client.post(f"/api/stages/{sid}/steps", json={"name": "Check", "kind": "task"})
    assert bad.status_code == 422 and bad.json()["error"]["details"]["field"] == "kind"
    early = client.post(f"/api/stages/{sid}/steps", json={"name": "Only here", "local": True})
    assert early.status_code == 409
    # The lock gives codes in order and is recorded.
    locked = client.post(f"/api/stages/{sid}/lock")
    assert locked.status_code == 200, locked.text
    after = stage(locked.json(), "Accept & Secure")
    assert after["locked_at"] and [s["code"] for s in after["steps"]] == ["S-01", "S-02", "S-03"]
    assert locked.json()["codes_from"] == 4
    assert client.post(f"/api/stages/{sid}/lock").status_code == 409
    # After the lock: rename and milestone only; additions take the next code.
    weigh = after["steps"][0]["id"]
    assert (
        client.patch(f"/api/spine-steps/{weigh}", json={"name": "Weigh and count"}).status_code
        == 200
    )
    assert client.patch(f"/api/spine-steps/{weigh}", json={"kind": "decision"}).status_code == 409
    assert client.patch(f"/api/spine-steps/{weigh}", json={"order": 3}).status_code == 409
    assert client.delete(f"/api/spine-steps/{weigh}").status_code == 409
    assert client.delete(f"/api/stages/{sid}").status_code == 409
    common = client.post(f"/api/stages/{sid}/steps", json={"name": "Screen cargo"}).json()
    local = client.post(f"/api/stages/{sid}/steps",
                        json={"name": "Escort valuables", "local": True}).json()  # fmt: skip
    steps = stage(local, "Accept & Secure")["steps"]
    assert [(s["code"], s["local_to"]) for s in steps[-2:]] == [("S-04", ""), ("S-05", "SIN")]
    assert stage(common, "Accept & Secure")["steps"][-1]["code"] == "S-04"
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        audit = [a["action"] for a in audit_repo.list_recent(session, engagement_id=eid)]
    assert {"Added stage", "Added common step", "Locked stage", "Edited common step",
            "Removed common step"} <= set(audit)  # fmt: skip


def test_a_stage_needs_two_steps_to_lock_and_holds_at_most_fifteen(client: TestClient) -> None:
    eid = engagement(client)
    sid = client.post(f"/api/engagements/{eid}/stages", json={"name": "Build & Load"}).json()[
        "stages"][0]["id"]  # fmt: skip
    add_steps(client, sid, ["Plan the build"])
    too_few = client.post(f"/api/stages/{sid}/lock")
    assert too_few.status_code == 422 and too_few.json()["error"]["details"]["field"] == "steps"
    add_steps(client, sid, [f"Step {i}" for i in range(2, 16)])
    sixteenth = client.post(f"/api/stages/{sid}/steps", json={"name": "One too many"})
    assert sixteenth.status_code == 422
    assert sixteenth.json()["error"]["message"].startswith("A stage holds at most 15 steps")


def test_names_to_hide_are_refused_in_stages_and_steps(client: TestClient) -> None:
    eid = engagement(client)
    client.post(f"/api/engagements/{eid}/redaction-terms",
                json={"term": "Priya Nair", "replacement": "the load controller"})  # fmt: skip
    refused = client.post(f"/api/engagements/{eid}/stages", json={"name": "Priya Nair's checks"})
    assert refused.status_code == 422
    assert refused.json()["error"]["message"] == "Name the work, not the person."
    sid = client.post(f"/api/engagements/{eid}/stages", json={"name": "Checks"}).json()[
        "stages"][0]["id"]  # fmt: skip
    step = client.post(f"/api/stages/{sid}/steps", json={"name": "Ask Priya Nair"})
    assert step.status_code == 422


def test_codes_continue_after_those_a_draft_already_gave(client: TestClient) -> None:
    eid = engagement(client)
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        codes.ensure(session, eid, codes.STEP, [f"old-{i}" for i in range(126)])
    spine = client.get(f"/api/engagements/{eid}/spine").json()
    assert spine["codes_from"] == 127
    sid = client.post(f"/api/engagements/{eid}/stages", json={"name": "Accept"}).json()[
        "stages"][0]["id"]  # fmt: skip
    add_steps(client, sid, ["One", "Two"])
    locked = client.post(f"/api/stages/{sid}/lock").json()
    assert [s["code"] for s in stage(locked, "Accept")["steps"]] == ["S-127", "S-128"]


def test_another_unit_starts_from_a_locked_spine_with_the_same_codes(client: TestClient) -> None:
    eid = engagement(client)
    url = f"/api/engagements/{eid}/another-country"
    assert client.post(url, json={"country": "LHR"}).status_code == 409  # nothing to start from
    sid = client.post(f"/api/engagements/{eid}/stages", json={"name": "Accept & Secure"}).json()[
        "stages"][0]["id"]  # fmt: skip
    add_steps(client, sid, ["Book slot", "Check documents", "Weigh"])
    client.post(f"/api/stages/{sid}/lock")
    client.post(f"/api/stages/{sid}/steps", json={"name": "Escort valuables", "local": True})
    client.post(f"/api/engagements/{eid}/stages", json={"name": "Build & Load"})  # not locked
    made = client.post(url, json={"country": "LHR"})
    assert made.status_code == 201, made.text
    other = client.get(f"/api/engagements/{made.json()['id']}/spine").json()
    accept = stage(other, "Accept & Secure")
    assert accept["locked_at"]
    assert [(s["name"], s["code"], s["local_to"]) for s in accept["steps"]] == [
        ("Book slot", "S-01", ""), ("Check documents", "S-02", ""), ("Weigh", "S-03", ""),
        ("Escort valuables", "S-04", "SIN"),
    ]  # fmt: skip
    assert stage(other, "Build & Load")["locked_at"] is None
    assert other["codes_from"] == 5  # the copied codes are taken in the new unit's register too
