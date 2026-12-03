"""The handoffs with the other three apps, on their real files (DECISIONS 130, 131). Fictional
data throughout:
- `tests/fixtures/compass/countries/belmar_compass_handoff.json`: the Capability Compass's own
  current sample packet (with CC1 stages), copied from its `docs/samples/countries/`;
- `tests/fixtures/org_modeling/belmar_return_om1.json`: Org Modeling's real Belmar return file,
  produced by its own code on its fictional org file (OM1 job titles and anchor roles).
A change on either side that breaks reading them fails here first."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.accountability_fixture import build
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.unit.test_compass_role_and_workbench import green_card
from tests.unit.test_countries_start import start_country

OM_FILE = Path(__file__).parents[1] / "fixtures" / "org_modeling" / "belmar_return_om1.json"
WB_STEP = r"^S-\d{1,6}$"  # the Workbench's own check on a step code (pms_step_id, D50)


def test_a_unit_starts_from_the_compass_and_takes_its_lanes_from_org_modeling(
    client: TestClient,
) -> None:
    eid = start_country(client, "belmar").json()["id"]
    stages = client.get(f"/api/engagements/{eid}/spine").json()["stages"]
    assert [(s["compass_ref"], s["name"]) for s in stages] == [
        ("ST-1", "Request and qualify"), ("ST-2", "Price and approve"), ("ST-3", "Offer and sign"),
    ]  # fmt: skip
    client.post(f"/api/engagements/{eid}/roles", json={"name": "Shift supervisor"})
    om: dict[str, Any] = json.loads(OM_FILE.read_text("utf-8"))
    preview = client.post(f"/api/engagements/{eid}/role-families/preview", json={"file": om})
    assert preview.status_code == 200, preview.text
    families = {f["ref"]: f for f in preview.json()["families"]}
    assert preview.json()["country"] == "Belmar"
    assert set(families) == {"RF-01", "RF-02", "RF-03", "RF-04", "RF-05", "RF-06"}
    assert families["RF-02"]["taken"] == [{"title": "Shift Supervisor", "lane": "Shift supervisor"}]
    chosen = [r for r, f in families.items() if f["headcount"] > 0]  # as the dialog ticks them
    applied = client.post(f"/api/engagements/{eid}/role-families",
                          json={"file": om, "refs": chosen}).json()  # fmt: skip
    lanes = {r["name"]: r for r in applied["roles"]}
    assert lanes["Ramp handling"]["aliases"] == ["Ramp Agent"]  # not the shift supervisor
    assert lanes["Load control"]["compass_role_ref"] == "RL-003"  # OM1 anchor role, offered
    assert lanes["Pricing and revenue management"]["compass_role_ref"] == "RL-011"
    assert applied["anchored"] == 2


def test_what_goes_back_to_the_compass_and_on_to_the_workbench(client: TestClient) -> None:
    fx = build(client)
    b = fx.belmar
    back = client.get(f"/api/versions/{b.version_id}/compass-return").json()
    assert (back["format"], back["format_version"], back["source_app"]) == (
        "compass-return", "1.0", "process-map-studio",
    )  # fmt: skip
    assert back["country"] == "Belmar" and back["engagement_key"] == "MERIDIANBE"
    known = {
        "step",
        "discrepancy",
        "intent",
        "knowledge_risk",
        "hypothesis_verdict",
        "variation",
        "sop",
        "process_summary",
    }  # the Compass's kinds for this app
    assert {f["kind"] for f in back["findings"]} <= known
    assert {f["grade"] for f in back["findings"]} <= {"confirmed", "indicated", "hypothesis", ""}
    green_card(b)
    text = client.get(f"/api/versions/{b.version_id}/export/workbench").content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows and all(re.match(WB_STEP, r["Step code"]) for r in rows)
    assert list(rows[0])[-2:] == ["Stage", "Stage order"]
