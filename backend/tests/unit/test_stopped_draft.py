"""R2e (DECISIONS 127): a draft that stops part-way keeps what it read, and Try again carries on
from the stage that stopped without reading the documents again. API_CONTRACT → Draft. Claude
mocked."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.actions import draft
from app.db import session_scope
from app.domain.result import Err, ErrorKind
from app.pipeline import s1_extract, s4_assemble
from app.repositories import audit
from tests import fixture_engagement
from tests.unit.test_draft_api import client, draft_state, run_draft, with_key

__all__ = ["client"]

FAILED = (
    "Claude's answer for 'Building the map' didn't match the expected format twice. Nothing was "
    "saved. Try again, or use Copy details to report it."
)


def calls(client: TestClient) -> Counter[str]:
    rows = client.get("/api/settings/usage", params={"limit": 500}).json()["items"]
    return Counter(r["stage_id"] for r in rows)


def reading(found: Counter[str]) -> int:
    return sum(n for stage, n in found.items() if stage.startswith(("S0", "S1")))


def fail_building(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s4_assemble, "assemble", lambda *_a, **_k: Err(ErrorKind.AI_FORMAT, FAILED))


def test_a_failure_at_building_keeps_the_reading(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    fail_building(monkeypatch)
    job = run_draft(client, built.engagement_id)
    assert job["status"] == "failed"
    assert job["error"] == (
        "Claude's answer for 'Building the map' didn't match the expected format twice. Try "
        "again, or use Copy details to report it. The facts already read and checked are kept: "
        "Try again carries on from Building the map without reading the documents again."
    )
    state = draft_state(client, built.engagement_id)
    # Nothing half-built is shown: no draft, no listed version; the stopped draft is reported.
    assert state["version"] is None
    stopped = state["stopped"]
    assert stopped["stage"] == "build" and stopped["stage_name"] == "Building the map"
    assert stopped["version_id"] == job["target_id"] and stopped["label"] == "v0.1"
    assert stopped["sources_read"] == len(fixture_engagement.SOURCES)
    assert stopped["claims_kept"] > 0
    assert client.get(f"/api/engagements/{built.engagement_id}/versions").json() == []
    # It can't be reviewed or published.
    refused = client.post(f"/api/versions/{stopped['version_id']}/publish")
    assert refused.status_code == 409


def test_try_again_carries_on_from_the_stage_that_stopped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    with monkeypatch.context() as patch:
        fail_building(patch)
        stopped = run_draft(client, built.engagement_id)
    before = calls(client)
    assert before["S4_assemble"] == 0 and reading(before) > 0

    job = run_draft(client, built.engagement_id)
    assert job["status"] == "done", job
    after = calls(client)
    new = after - before
    # Only Building the map and what follows it called Claude again: no reading, no comparing,
    # no checking.
    assert reading(new) == 0
    assert not {s for s in new if s.startswith(("S2", "S3_", "S3b"))}, new
    assert new["S4_assemble"] > 0
    # The same draft, now complete and shown.
    assert job["target_id"] == stopped["target_id"]
    state = draft_state(client, built.engagement_id)
    assert state["stopped"] is None and state["version"]["id"] == stopped["target_id"]
    assert state["summary"]["steps"] > 0
    listed = client.get(f"/api/engagements/{built.engagement_id}/versions").json()
    assert [v["id"] for v in listed] == [stopped["target_id"]]


def test_a_failure_while_reading_keeps_the_sources_already_read(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    real = s1_extract.extract_source
    order: list[str] = []

    def second_fails(*args: Any, **kwargs: Any) -> Any:
        order.append(kwargs["source_id"])
        if len(order) == 2:
            return Err(ErrorKind.AI_FORMAT, "Claude's answer didn't match. Nothing was saved.")
        return real(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(s1_extract, "extract_source", second_fails)
        job = run_draft(client, built.engagement_id)
    assert job["status"] == "failed"
    stopped = draft_state(client, built.engagement_id)["stopped"]
    assert stopped["stage"] == "extract" and stopped["sources_read"] == 1

    again: list[str] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        again.append(kwargs["source_id"])
        return real(*args, **kwargs)

    monkeypatch.setattr(s1_extract, "extract_source", spy)
    assert run_draft(client, built.engagement_id)["status"] == "done"
    assert order[0] not in again and again[0] == order[1]


def test_nothing_read_means_nothing_kept(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    monkeypatch.setattr(
        s1_extract, "extract_source",
        lambda *_a, **_k: Err(ErrorKind.AI_FORMAT, "Nothing was saved."),
    )  # fmt: skip
    job = run_draft(client, built.engagement_id)
    assert job["status"] == "failed" and job["error"] == "Nothing was saved."
    assert draft_state(client, built.engagement_id)["stopped"] is None


def test_an_unexpected_error_after_reading_says_the_reading_is_kept(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))

    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(s4_assemble, "assemble", boom)
    job = run_draft(client, built.engagement_id)
    assert job["status"] == "failed"
    assert job["error"] == (
        "Something went wrong while drafting the map. Try again, or use Copy details to report "
        "it." + draft.STOPPED_NOTE.format(stage="Building the map")
    )
    assert draft_state(client, built.engagement_id)["stopped"]["stage"] == "build"


def test_deleting_a_stopped_draft_means_the_next_one_reads_again(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    eid = built.engagement_id
    with monkeypatch.context() as patch:
        fail_building(patch)
        stopped = run_draft(client, eid)
    before = calls(client)
    assert client.delete(f"/api/engagements/{eid}/draft/stopped").status_code == 204
    assert draft_state(client, eid)["stopped"] is None
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        rows = audit.list_recent(session, engagement_id=eid)
    assert any(row["action"] == "Deleted stopped draft" for row in rows)
    missing = client.delete(f"/api/engagements/{eid}/draft/stopped")
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "There is no stopped draft."
    job = run_draft(client, eid)
    assert job["status"] == "done" and job["target_id"] != stopped["target_id"]
    assert reading(calls(client) - before) > 0


def test_changed_sources_mean_try_again_starts_over(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = fixture_engagement.build(with_key(client))
    eid = built.engagement_id
    with monkeypatch.context() as patch:
        fail_building(patch)
        stopped = run_draft(client, eid)
    before = calls(client)
    sources = client.get(f"/api/engagements/{eid}/sources").json()
    assert client.delete(f"/api/sources/{sources[0]['id']}").status_code == 204
    job = run_draft(client, eid)
    assert job["status"] == "done" and job["target_id"] != stopped["target_id"]
    assert reading(calls(client) - before) > 0
    assert draft_state(client, eid)["stopped"] is None
