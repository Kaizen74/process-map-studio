"""The R2 live evaluation (DECISIONS 128): the fictional sample on common steps, with the real
Claude model, before the pilot relies on SP_propose v1, S2_fit v1 and S4_assemble v5.

Runs only when Eric asks (`pytest -m live`; the default suite leaves it out). Like
test_live_run.py it uses his key from the OS environment or the local .env file, read only,
handed to a throwaway app (its own data folder); it sends only the fictional sample documents,
never Eric's own data. Cost: one proposal (one call) and one draft on common steps.

The report (labels and counts only) goes to PMS_LIVE_SPINE_REPORT, or the test's temporary
folder, and is printed; the test fails if a check is missed.
"""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import MODEL_PRICES_FILE, SETTING_DEFAULTS, load_config
from app.domain.result import Ok
from app.main import create_app
from app.services import cost, settings_store
from tests import fixture_engagement
from tests.conftest import REAL_ENV_FILE
from tests.live import spine_evaluation as ev
from tests.live.test_live_run import record_format_problems
from tests.uploads import wait_for_jobs

pytestmark = pytest.mark.live

CARRIED = ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_READING_MODEL", "ANTHROPIC_EFFORT",
           "VERIFIER_ENABLED")  # fmt: skip
DOCUMENTS = ["sop_LC-07.docx", "sop_RP-02.docx"]  # what the proposal reads (documents only)
ORDER = [name for _, steps in fixture_engagement.SPINE for name, _ in steps]
NO_EVIDENCE = "Brief the captain"  # no passage of the sample describes it


def settings() -> dict[str, str]:
    from_file = settings_store.read_env(REAL_ENV_FILE)
    saved = from_file.value if isinstance(from_file, Ok) else {}
    return {n: saved.get(n) or os.environ.get(n) or SETTING_DEFAULTS[n] for n in CARRIED}


@pytest.fixture()
def live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    record_format_problems(monkeypatch)
    found = settings()
    if not found["ANTHROPIC_API_KEY"].strip():
        pytest.skip("No Claude API key: add it in Settings (or ANTHROPIC_API_KEY) first.")
    config = load_config({**found, "MOCK_CLAUDE": "0", "PMS_ENV_FILE": str(tmp_path / ".env"),
                          "DATA_DIR": str(tmp_path / "data")})  # fmt: skip
    with TestClient(create_app(config), raise_server_exceptions=False) as client:
        yield client


def propose(client: TestClient) -> ev.Check:
    built = fixture_engagement.build(client, DOCUMENTS)
    eid = built.engagement_id
    stage = {"name": "Plan the load", "starts_when": "Flight scheduled"}
    made = client.post(f"/api/engagements/{eid}/stages", json=stage)
    stage_id = made.json()["stages"][0]["id"]
    asked = {"source_ids": list(built.sources.values()), "checklist": []}
    started = client.post(f"/api/stages/{stage_id}/propose", json=asked)
    assert started.status_code == 202, started.text
    wait_for_jobs(client)
    job = client.get(f"/api/jobs/{started.json()['job_id']}").json()
    if job["status"] != "done":
        return ev.Check("P1", "Claude proposes checked steps", False, f"Failed: {job['error']}")
    return ev.proposal_check(client.get(f"/api/stages/{stage_id}/proposal").json()["proposal"])


def draft_on_common_steps(client: TestClient) -> list[ev.Check]:
    built = fixture_engagement.build(client)
    eid = built.engagement_id
    fixture_engagement.build_spine(client, eid)
    assert client.put(f"/api/engagements/{eid}/role-list",
                      json={"lanes_from_list": True}).status_code == 200  # fmt: skip
    started = client.post(f"/api/engagements/{eid}/draft")
    assert started.status_code == 202, started.text
    wait_for_jobs(client)
    job = client.get(f"/api/jobs/{started.json()['job_id']}").json()
    assert job["status"] == "done", job["error"]
    vid = job["target_id"]
    roles = {r["id"] for r in client.get(f"/api/engagements/{eid}/roles").json()}
    return ev.map_checks(
        client.get(f"/api/versions/{vid}/graph").json(), ORDER, NO_EVIDENCE, roles,
        client.get(f"/api/versions/{vid}/quality-card").json(),
        client.get(f"/api/versions/{vid}/review-queue").json(),
    )  # fmt: skip


def test_live_common_steps_meet_the_r2_checks(live: TestClient, tmp_path: Path) -> None:
    checks = [propose(live), *draft_on_common_steps(live)]
    rows = live.get("/api/settings/usage", params={"limit": 500}).json()["items"]
    prices = cost.read_prices(MODEL_PRICES_FILE.read_text(encoding="utf-8"))
    per_million = prices.value.per_million if isinstance(prices, Ok) else {}
    found = settings()
    models = f"drafting {found['ANTHROPIC_MODEL']}, reading {found['ANTHROPIC_READING_MODEL']}"
    report = ev.render(checks, Counter(r["stage_id"] for r in rows),
                       ev.cost_usd(rows, per_million), models)  # fmt: skip
    path = Path(os.environ.get("PMS_LIVE_SPINE_REPORT", tmp_path / "live-spine-evaluation.md"))
    path.write_text(report, encoding="utf-8")
    print(f"\n{report}\nReport saved to {path}")
    missed = [f"{c.code} {c.name}: {c.detail}" for c in checks if not c.passed]
    assert not missed, "Checks missed:\n" + "\n".join(missed)
