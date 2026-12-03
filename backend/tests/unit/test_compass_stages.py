"""Stages from the Capability Compass (CC1, DECISIONS 131): an engagement started from a hand-off
lists the pilot's stages with their ST-n, so Eric types none; they are copied to another unit
with the same refs; a stage typed on Setup has none. Fictional samples from the Compass."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.services import compass
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.unit.test_compass_handoff import preview
from tests.unit.test_countries_start import packet, start_country

VS01 = [("ST-1", "Request and qualify"), ("ST-2", "Price and approve"), ("ST-3", "Offer and sign")]


def spine(client: TestClient, eid: str) -> dict[str, Any]:
    return dict(client.get(f"/api/engagements/{eid}/spine").json())


def test_the_preview_shows_the_pilots_stages(client: TestClient) -> None:
    found = preview(client, packet("belmar")).json()
    pilot = next(p for p in found["pilots"] if p["ref"] == "VS-01")
    assert [(s["ref"], s["name"], s["order"]) for s in pilot["stages"]] == [
        (ref, name, n) for n, (ref, name) in enumerate(VS01, start=1)
    ]
    assert pilot["stages"][0]["starts_when"].startswith("The customer asks to")


def test_an_engagement_from_a_hand_off_lists_its_stages(client: TestClient) -> None:
    made = start_country(client, "belmar")
    assert made.status_code == 201, made.text
    stages = spine(client, made.json()["id"])["stages"]
    assert [(s["compass_ref"], s["name"]) for s in stages] == VS01
    assert all(s["locked_at"] is None and s["steps"] == [] for s in stages)
    # Eric adds a stage of his own: it has no Compass ref.
    typed = client.post(f"/api/engagements/{made.json()['id']}/stages", json={"name": "Archive"})
    assert typed.json()["stages"][-1]["compass_ref"] is None


def test_the_stages_and_their_refs_are_copied_to_another_unit(client: TestClient) -> None:
    eid = start_country(client, "arden").json()["id"]
    first = spine(client, eid)["stages"][0]["id"]
    for name in ("Log the request", "Qualify the bid"):
        client.post(f"/api/stages/{first}/steps", json={"name": name, "kind": "activity"})
    assert client.post(f"/api/stages/{first}/lock").status_code == 200
    other = client.post(f"/api/engagements/{eid}/another-country", json={"country": "Caldera"})
    assert other.status_code == 201, other.text
    copied = spine(client, other.json()["id"])["stages"]
    assert [(s["compass_ref"], s["name"]) for s in copied] == VS01


def test_bad_stage_entries_are_left_out_and_at_most_seven_are_read() -> None:
    raw = [{"ref": f"ST-{n}", "name": f"Stage {n}", "order": n} for n in range(1, 10)]
    raw += [{"ref": "ST-1", "name": "Again"}, {"ref": "stage one", "name": "Bad ref"},
            {"ref": "ST-20", "name": "  "}]  # fmt: skip
    found = compass.stages_of({"stages": raw}, {})
    assert [s.ref for s in found] == [f"ST-{n}" for n in range(1, 8)]
    # Without pilots[].stages, the Process Map Studio entry's copy is read.
    entry = {"stages": [{"ref": "ST-1", "name": "Only stage", "order": 1}]}
    assert [s.name for s in compass.stages_of({}, entry)] == ["Only stage"]
    assert compass.stages_of({}, {}) == []
