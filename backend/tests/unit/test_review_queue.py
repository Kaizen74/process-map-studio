"""R2d (DECISIONS 126): on common steps, review by exception. One queue of at most 20 items,
ranked by impact; "Confirm the remaining steps" confirms only the steps that raised no item; at
most 15 step questions. API_CONTRACT → GET /versions/{vid}/review-queue. Claude mocked."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.actions import review_queue
from app.db import session_scope
from app.domain.graph import RaciRecord
from app.pipeline import s5_questions
from app.repositories import elements as map_repo
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.unit.test_review_actions import Drafted, drafted
from tests.unit.test_spine_draft import spine_draft as spine_draft  # the shared fixture

__all__ = ["drafted"]

Draft = tuple[TestClient, str, str, dict[str, str]]


def queue(client: TestClient, vid: str) -> dict[str, Any]:
    response = client.get(f"/api/versions/{vid}/review-queue")
    assert response.status_code == 200, response.text
    return response.json()


def plant(client: TestClient, vid: str) -> dict[str, str]:
    """Give three steps something to look at: two accountable roles on a decision, sources that
    disagree on who does an activity, and thin evidence on another. Label → element id."""
    graph = client.get(f"/api/versions/{vid}/graph").json()
    ids = {e["label"]: e["id"] for e in graph["elements"]}
    roles = [r["id"] for r in graph["roles"]]
    sessions = client.app.state.sessions  # type: ignore[attr-defined]
    with session_scope(sessions) as session:
        decision = ids["Deviation in limits?"]
        map_repo.replace_raci(session, decision, [
            RaciRecord(element_id=decision, role_id=roles[0], letter="A"),
            RaciRecord(element_id=decision, role_id=roles[1], letter="A"),
        ])  # fmt: skip
        map_repo.update_element(
            session,
            ids["Return loading report"],
            {"source_state": "contested", "divergence_types": ["ownership"]},
        )
        map_repo.update_element(session, ids["Issue load sheet"], {"confidence": 0.3})
    return ids


def test_the_queue_ranks_what_needs_eric_by_impact(spine_draft: Draft) -> None:
    client, _eid, vid, codes = spine_draft
    found = queue(client, vid)
    # The sample as drafted: the common step with no evidence, then the facts that fit none.
    assert [i["kind"] for i in found["items"]] == ["no_evidence", "candidate"]
    assert found["items"][0]["title"] == "No evidence yet: S-07 Brief the captain (Load and close)"
    assert found["items"][0]["element_id"] is None and found["items"][0]["code"] == "S-07"
    rejected = client.get(f"/api/versions/{vid}/rejected-claims").json()["total"]
    assert found["rejected_claims"] == rejected and found["limit"] == 20

    ids = plant(client, vid)
    found = queue(client, vid)
    assert [(i["kind"], i["element_id"]) for i in found["items"]] == [
        ("decision_rights", ids["Deviation in limits?"]),
        ("role_conflict", ids["Return loading report"]),
        ("no_evidence", None),
        ("candidate", None),
        ("low_confidence", ids["Issue load sheet"]),
    ]
    first = found["items"][0]
    code = codes["Deviation in limits?"]
    assert first["title"] == f"Decision rights unclear: {code} Deviation in limits?"
    assert found["items"][4]["detail"].startswith("Its evidence is thin (confidence 0.30).")
    # Reviewing a step settles its item.
    assert client.post(f"/api/elements/{ids['Issue load sheet']}/confirm").status_code == 200
    assert "low_confidence" not in [i["kind"] for i in queue(client, vid)["items"]]


def test_at_most_the_limit_is_shown_the_most_important_first(
    spine_draft: Draft, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _eid, vid, _codes = spine_draft
    plant(client, vid)
    monkeypatch.setattr(review_queue, "LIMIT", 2)
    found = queue(client, vid)
    assert found["total"] == 5 and found["limit"] == 2
    assert [i["kind"] for i in found["items"]] == ["decision_rights", "role_conflict"]


def test_confirm_the_remaining_leaves_every_step_that_raised_an_item(spine_draft: Draft) -> None:
    client, _eid, vid, _codes = spine_draft
    ids = plant(client, vid)
    review = next(s for s in client.get(f"/api/versions/{vid}/next-steps").json()["steps"]
                  if s["key"] == "review_steps")  # fmt: skip
    # Six steps: three raised an item and two decisions miss an exit (one is both).
    assert review["detail"] == (
        "Deal with the review queue first; then confirm the remaining 2 that raised no item."
    )
    assert review["bulk"] == 2
    # Nothing is confirmed without the button.
    graph = client.get(f"/api/versions/{vid}/graph").json()
    assert {e["review_status"] for e in graph["elements"] if e["kind"] not in ("start", "end")} == {
        "draft"
    }
    result = client.post(f"/api/versions/{vid}/accept-remaining").json()
    assert result["accepted"] == 2
    reasons = {s["element_id"]: s["reason"] for s in result["skipped"]}
    assert reasons[ids["Return loading report"]] == review_queue.HOLD["role_conflict"]
    assert reasons[ids["Issue load sheet"]] == review_queue.HOLD["low_confidence"]
    assert reasons[ids["Deviation in limits?"]].startswith("Fix the map problem first")
    statuses = {e["label"]: e["review_status"]
                for e in client.get(f"/api/versions/{vid}/graph").json()["elements"]}  # fmt: skip
    assert statuses["Draft load plan"] == statuses["Approve load plan"] == "confirmed"
    assert statuses["Issue load sheet"] == "draft" and statuses["Return loading report"] == "draft"


def test_a_draft_not_on_common_steps_has_no_queue(drafted: Drafted) -> None:
    found = queue(drafted.client, drafted.version_id)
    assert found["spine_mode"] is False and found["items"] == [] and found["total"] == 0


def test_an_unknown_version_is_404(spine_draft: Draft) -> None:
    client, *_ = spine_draft
    response = client.get("/api/versions/nope/review-queue")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "That version doesn't exist."


def test_questions_on_common_steps_include_the_missing_step_and_stay_within_15(
    spine_draft: Draft,
) -> None:
    client, _eid, vid, _codes = spine_draft
    asked = client.get(f"/api/versions/{vid}/questions").json()
    steps = [q for q in asked if q["reason"] in s5_questions.SPINE_ORDER]
    assert len(steps) <= s5_questions.SPINE_MAX
    missing = [q for q in asked if q["reason"] == "no_evidence"]
    assert [q["question"] for q in missing] == [
        'No passage read describes "S-07 Brief the captain" (stage Load and close). Is it done in '
        "practice, and who does it?"
    ]
    assert missing[0]["element_id"] is None


def test_the_question_cut_keeps_15_ranked_like_the_queue() -> None:
    reasons = ["low_confidence"] * 10 + ["contested"] * 3 + ["partial_support"] * 4
    steps, missing = s5_questions.spine_cut(reasons, 5)
    # 3 contested, then the 5 common steps with no evidence, then 4 partial, then 3 thin.
    assert missing == 5
    assert steps == [0, 1, 2, 10, 11, 12, 13, 14, 15, 16]
    assert s5_questions.spine_cut(["inferred"] * 20, 0) == (list(range(15)), 0)
    assert s5_questions.spine_cut([], 20) == ([], 15)
