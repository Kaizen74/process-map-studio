"""Claude proposes the common steps (PRD §3.21, R1c; DECISIONS 120): from one to three documents'
sections marked Read, every step with a quote that passes the grounding checks, nothing added to
the stage until Eric chooses. Runs on the canned answer `SP_propose/default.json` (no key)."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from fastapi.testclient import TestClient

from app.actions import spine_proposal
from app.db import session_scope
from app.domain import ai_schemas
from app.domain.spine import PricePerMillion
from app.pipeline import sp_propose
from app.repositories import ai_calls
from app.repositories import audit as audit_repo
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.uploads import upload, wait_for_jobs

SIN = [
    ("5. ACCEPTANCE", [
        "The shipper books a truck dock slot before arrival.",
        "The acceptance agent weighs the cargo on the dock scale.",
        "If the weight differs by more than 5%, the agent refers the shipment to the supervisor.",
    ]),
    ("Appendix A - Flowchart I", ["Receive cargo at the dock"]),
]  # fmt: skip
LHR = [
    ("4. CARGO ACCEPTANCE", [
        "Trucks must hold a slot booked in advance.",
        "All cargo is weighed at acceptance.",
    ]),
    ("9. LIST OF CHARGES", ["Storage | SGD 10 a day"]),
]  # fmt: skip


def word(sections: list[tuple[str, list[str]]]) -> bytes:
    document = Document()
    for heading, lines in sections:
        document.add_heading(heading, 1)
        for line in lines:
            document.add_paragraph(line)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def setup(client: TestClient) -> tuple[str, str, list[str]]:
    """An engagement with one stage and two documents: (engagement ID, stage ID, source IDs)."""
    made = client.post("/api/engagements", json={"name": "Export cargo", "country": "SIN"})
    eid = made.json()["id"]
    stage = client.post(
        f"/api/engagements/{eid}/stages",
        json={"name": "Accept & Secure", "starts_when": "Cargo arrives at the terminal"},
    )
    stage_id = stage.json()["stages"][0]["id"]
    ids = []
    for name, sections in (("sop_sin.docx", SIN), ("sop_lhr.docx", LHR)):
        uploaded = upload(client, eid, name, word(sections), kind="sop")
        assert uploaded.json()["text_status"] == "ready"
        ids.append(uploaded.upload_body["id"])
    return eid, stage_id, ids


def finished(client: TestClient, job_id: str) -> dict[str, Any]:
    wait_for_jobs(client)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] in {"done", "failed"}, job
    return dict(job)


def test_claude_proposes_checked_steps_and_eric_chooses_which_to_use(client: TestClient) -> None:
    eid, stage_id, (sin, lhr) = setup(client)
    view = client.get(f"/api/stages/{stage_id}/proposal").json()
    assert view["proposal"] is None and view["max_documents"] == 3
    candidates = {d["filename"]: d for d in view["documents"]}
    assert set(candidates) == {"sop_sin.docx", "sop_lhr.docx"}
    assert candidates["sop_sin.docx"]["sections"] == 2 and not candidates["sop_sin.docx"]["linked"]

    # LHR's list of charges is reference only: it isn't sent.
    outline = client.get(f"/api/sources/{lhr}/outline").json()
    charges = next(s for s in outline["sections"] if s["title"] == "9. LIST OF CHARGES")
    client.put(f"/api/sources/{lhr}/outline",
               json={"sections": [{"key": charges["key"], "use": "reference"}]})  # fmt: skip

    started = client.post(
        f"/api/stages/{stage_id}/propose",
        json={"source_ids": [sin, lhr], "checklist": ["RCS", " FOH ", "RCS"]},
    )
    assert started.status_code == 202, started.text
    job = finished(client, started.json()["job_id"])
    assert job["status"] == "done", job
    assert job["message"] == (
        "Claude proposed 4 steps. 3 were left out because they failed the checks (a quote not "
        "found in the documents, a name to hide, or a repeat)."
    )

    proposal = client.get(f"/api/stages/{stage_id}/proposal").json()["proposal"]
    assert [(s["n"], s["name"], s["kind"], s["milestone"]) for s in proposal["steps"]] == [
        (1, "Book a truck dock slot", "activity", ""),
        (2, "Weigh the cargo", "activity", "RCS"),  # Eric's spelling of his checklist item
        (3, "Refer a weight difference", "decision", ""),
        (4, "Receive cargo at the dock", "activity", ""),  # DEP isn't on the checklist
    ]
    first = proposal["steps"][0]["evidence"]
    assert [e["filename"] for e in first] == ["sop_sin.docx", "sop_lhr.docx"]
    assert first[1]["quote"] == "Trucks must hold a slot booked in advance."
    assert proposal["left_out"] == 3
    assert [(c["item"], c["mentioned"]) for c in proposal["checklist"]] == [
        ("RCS", True), ("FOH", False),
    ]  # fmt: skip
    assert proposal["instructions"] == "SP_propose v1"
    assert proposal["documents"] == [
        {"source_id": sin, "filename": "sop_sin.docx"},
        {"source_id": lhr, "filename": "sop_lhr.docx"},
    ]
    # Nothing is added to the stage by Claude.
    assert client.get(f"/api/engagements/{eid}/spine").json()["stages"][0]["steps"] == []

    # One call, recorded against the job (the run record: model and instruction version above).
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        assert ai_calls.usage_for_job(session, job["id"])["calls"] == 1

    used = client.post(f"/api/stages/{stage_id}/proposal/use", json={"steps": [2, 1, 3]})
    assert used.status_code == 200, used.text
    steps = used.json()["stages"][0]["steps"]
    assert [(s["name"], s["milestone"]) for s in steps] == [
        ("Weigh the cargo", "RCS"), ("Book a truck dock slot", ""),
        ("Refer a weight difference", ""),
    ]  # fmt: skip
    again = client.get(f"/api/stages/{stage_id}/proposal").json()["proposal"]
    assert again["used"] == [1, 2, 3]
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        actions = [a["action"] for a in audit_repo.list_recent(session, engagement_id=eid)]
    assert "Asked Claude to propose common steps" in actions
    assert "Used proposed common steps" in actions


def test_what_is_sent_follows_the_sections_read_and_linked(client: TestClient) -> None:
    _, stage_id, (sin, lhr) = setup(client)
    outline = client.get(f"/api/sources/{sin}/outline").json()
    accept = next(s for s in outline["sections"] if s["title"] == "5. ACCEPTANCE")
    saved = client.put(f"/api/sources/{sin}/outline", json={"sections": [
        {"key": accept["key"], "use": "include", "stage_id": stage_id},
    ]})  # fmt: skip
    assert saved.status_code == 200, saved.text
    candidates = {
        d["filename"]: d for d in client.get(f"/api/stages/{stage_id}/proposal").json()["documents"]
    }
    # Only the section linked to this stage, not the flowchart appendix (read but not linked).
    assert candidates["sop_sin.docx"]["sections"] == 1
    assert candidates["sop_sin.docx"]["linked"] is True
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        engagement_id = spine_proposal.spine_repo.stage(session, stage_id)[0]  # type: ignore[index]
        documents = spine_proposal._documents(session, engagement_id, stage_id, [sin, lhr])
    text = sp_propose.blocks_for({"name": "Accept & Secure"}, [], documents)[0]["text"]
    assert isinstance(text, str)
    assert "books a truck dock slot" in text and "Receive cargo at the dock" not in text
    assert 'flowchart="yes"' not in text
    assert "SGD 10 a day" in text  # LHR has no choices: the whole document is read


def test_wrong_requests_are_refused_in_plain_words(client: TestClient) -> None:
    _, stage_id, (sin, lhr) = setup(client)
    url = f"/api/stages/{stage_id}/propose"

    def said(body: dict[str, Any]) -> tuple[int, str]:
        answer = client.post(url, json=body)
        return answer.status_code, answer.json()["error"]["message"]

    assert said({"source_ids": []}) == (422, "Choose one to three documents.")
    assert said({"source_ids": [sin, lhr, "a", "b"]}) == (422, "Choose one to three documents.")
    assert said({"source_ids": ["nope"]}) == (
        422, "That document isn't in this engagement, or can't be read for steps.",
    )  # fmt: skip
    assert said({"source_ids": [sin], "checklist": ["x" * 41]}) == (
        422, "Keep the checklist to 20 items of up to 40 characters.",
    )  # fmt: skip
    use = client.post(f"/api/stages/{stage_id}/proposal/use", json={"steps": [1]})
    assert use.status_code == 404
    assert use.json()["error"]["message"] == "There is no proposal for this stage yet."
    assert client.post("/api/stages/missing/propose", json={"source_ids": [sin]}).status_code == 404
    # A locked stage takes no proposal.
    for name in ("Receive cargo", "Weigh cargo"):
        client.post(f"/api/stages/{stage_id}/steps", json={"name": name})
    assert client.post(f"/api/stages/{stage_id}/lock").status_code == 200
    assert said({"source_ids": [sin]}) == (
        409, "This stage is locked: its steps' codes may already be in other units and apps.",
    )  # fmt: skip


def test_using_steps_respects_the_stage_limit(client: TestClient) -> None:
    _, stage_id, (sin, _) = setup(client)
    started = client.post(f"/api/stages/{stage_id}/propose", json={"source_ids": [sin]})
    assert finished(client, started.json()["job_id"])["status"] == "done"
    for n in range(13):
        client.post(f"/api/stages/{stage_id}/steps", json={"name": f"Step number {n}"})
    url = f"/api/stages/{stage_id}/proposal/use"
    too_many = client.post(url, json={"steps": [1, 2, 3]})
    assert too_many.status_code == 422
    assert too_many.json()["error"]["message"].startswith("A stage holds at most 15 steps")
    assert client.post(url, json={"steps": []}).json()["error"]["message"] == (
        "Choose at least one proposed step."
    )
    assert client.post(url, json={"steps": [9]}).json()["error"]["message"] == (
        "That step isn't in the proposal. Reload the page."
    )
    assert client.post(url, json={"steps": [1, 2]}).status_code == 200


def test_a_step_naming_a_person_or_without_a_found_quote_is_left_out() -> None:
    passage = sp_propose.Passage("d1p1", "seg1", "src1", "¶ 1", "[name] checks the air waybill.")
    documents = [
        sp_propose.Document(
            "d1", "src1", "sop.docx", (sp_propose.Section("1. A", False, (passage,)),)
        )
    ]
    answer = ai_schemas.SPOutput(
        steps=[
            ai_schemas.SPStep(name="Tan Wei Ming checks the air waybill", kind="activity",
                              milestone="", evidence=[ai_schemas.SPEvidence(
                                  ref="d1p1", quote="checks the air waybill")]),
            ai_schemas.SPStep(name="Check the air waybill", kind="activity", milestone="",
                              evidence=[ai_schemas.SPEvidence(
                                  ref="d1p1", quote="checks the air waybill")]),
        ],
        checklist=[],
    )  # fmt: skip
    kept, checklist, left_out = spine_proposal.check(
        answer, documents, {"src1": "sop.docx"}, [], ["Tan Wei Ming"]
    )
    assert [s.name for s in kept] == ["Check the air waybill"]
    assert (checklist, left_out) == ([], 1)


def test_the_price_shown_is_an_upper_bound_from_the_price_list() -> None:
    price = PricePerMillion(input=5.0, output=25.0)
    # 150,000 characters: (2,000 + 45,000) input tokens and 4,000 output tokens.
    assert spine_proposal.estimate_usd(150_000, price) == 0.34
