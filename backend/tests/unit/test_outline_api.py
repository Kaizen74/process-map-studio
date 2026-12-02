"""What to read in a document (PRD §3.21, R1b; DECISIONS 119): a document's outline, Eric's
choice per section, and a draft that reads only the sections marked Read."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from fastapi.testclient import TestClient

from app.actions import draft_cost
from app.db import session_scope
from app.domain.result import Ok
from app.pipeline import s1_extract
from tests.unit.test_compass_handoff import client as client  # the shared fixture
from tests.uploads import upload

SECTIONS = [
    ("1. ABBREVIATIONS", ["TDSB: truck dock slot booking."]),
    ("2. ACCEPTANCE", ["The acceptance agent checks the air waybill.", "Cargo is weighed."]),
    ("3. LIST OF PERMIT CODES", ["P01 | Dangerous goods", "P02 | Live animals"]),
    ("Appendix A - Flowchart I", ["Receive cargo", "Weigh cargo"]),
]


def sop(hidden: str = "") -> bytes:
    document = Document()
    document.add_paragraph("Export SOP, issued by the Cargo Services Manager")
    for heading, lines in SECTIONS:
        document.add_heading(heading.replace("ACCEPTANCE", f"ACCEPTANCE {hidden}".strip()), 1)
        for line in lines:
            document.add_paragraph(line)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def engagement(client: TestClient) -> str:
    made = client.post("/api/engagements", json={"name": "Export cargo — SIN", "country": "SIN"})
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def document(client: TestClient, eid: str, content: bytes | None = None) -> str:
    uploaded = upload(client, eid, "sop_export.docx", content or sop(), kind="sop")
    assert uploaded.status_code == 201, uploaded.upload_body
    assert uploaded.json()["text_status"] == "ready"
    return str(uploaded.upload_body["id"])


def by_title(outline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["title"]: s for s in outline["sections"]}


def test_a_document_is_shown_as_its_outline_with_suggestions(client: TestClient) -> None:
    eid = engagement(client)
    sid = document(client, eid)
    found = client.get(f"/api/sources/{sid}/outline")
    assert found.status_code == 200, found.text
    outline = found.json()
    assert outline["chosen"] is False
    assert [s["title"] for s in outline["sections"]] == [
        "Before the first section", "1. ABBREVIATIONS", "2. ACCEPTANCE",
        "3. LIST OF PERMIT CODES", "Appendix A - Flowchart I",
    ]  # fmt: skip
    sections = by_title(outline)
    assert [s["kind"] for s in outline["sections"]] == [
        "front", "section", "section", "section", "appendix",
    ]  # fmt: skip
    assert {t: s["suggested"] for t, s in sections.items()} == {
        "Before the first section": "out", "1. ABBREVIATIONS": "out", "2. ACCEPTANCE": "include",
        "3. LIST OF PERMIT CODES": "reference", "Appendix A - Flowchart I": "include",
    }  # fmt: skip
    assert sections["Appendix A - Flowchart I"]["flowchart"] is True
    assert sections["2. ACCEPTANCE"]["flowchart"] is False
    assert sections["2. ACCEPTANCE"]["passages"] == 3  # the heading and its two lines
    assert sections["2. ACCEPTANCE"]["page_from"] is None  # a Word file has no pages
    assert all(s["use"] == "include" for s in outline["sections"])  # read whole until chosen
    totals = outline["totals"]
    assert (totals["sections"], totals["read"], totals["out"]) == (5, 5, 0)
    assert totals["characters_read"] == totals["characters"]
    # The section ID is never the heading itself.
    assert all(s["key"] != s["title"] and len(s["key"]) == 12 for s in outline["sections"])


def test_choices_are_saved_and_a_draft_reads_only_the_sections_marked_read(
    client: TestClient,
) -> None:
    eid = engagement(client)
    sid = document(client, eid)
    stage = client.post(f"/api/engagements/{eid}/stages", json={"name": "Accept & Secure"})
    stage_id = stage.json()["stages"][0]["id"]
    sections = by_title(client.get(f"/api/sources/{sid}/outline").json())
    before = draft_cost.estimate(client.app.state.config, client.app.state.sessions, eid)  # type: ignore[attr-defined]
    body = {"sections": [
        {"key": sections["Before the first section"]["key"], "use": "out"},
        {"key": sections["1. ABBREVIATIONS"]["key"], "use": "out", "stage_id": stage_id},
        {"key": sections["2. ACCEPTANCE"]["key"], "use": "include", "stage_id": stage_id},
        {"key": sections["3. LIST OF PERMIT CODES"]["key"], "use": "reference"},
    ]}  # fmt: skip
    saved = client.put(f"/api/sources/{sid}/outline", json=body)
    assert saved.status_code == 200, saved.text
    outline = saved.json()
    assert outline["chosen"] is True
    chosen = by_title(outline)
    assert chosen["2. ACCEPTANCE"]["stage_id"] == stage_id
    assert chosen["1. ABBREVIATIONS"]["stage_id"] is None  # a stage only on a section read
    assert chosen["Appendix A - Flowchart I"]["use"] == "include"  # not in the body: read
    totals = outline["totals"]
    assert (totals["read"], totals["reference"], totals["out"]) == (2, 1, 2)
    assert totals["characters_read"] < totals["characters"]

    # What a draft sends: only the sections marked Read.
    with session_scope(client.app.state.sessions) as session:  # type: ignore[attr-defined]
        prepared = s1_extract.prepare(session, sid)
    assert isinstance(prepared, Ok)
    texts = [s.text for s in prepared.value.segments]
    assert "The acceptance agent checks the air waybill." in texts
    assert "Receive cargo" in texts
    assert not any("P01" in t or "TDSB" in t or "issued by" in t for t in texts)

    # The estimate counts only those, and the passages left out don't count as uncited.
    after = draft_cost.estimate(client.app.state.config, client.app.state.sessions, eid)  # type: ignore[attr-defined]
    assert isinstance(before, Ok) and isinstance(after, Ok)
    assert after.value.characters == totals["characters_read"] < before.value.characters
    passages = client.get(f"/api/sources/{sid}/segments").json()["segments"]
    not_read = {p["text"] for p in passages if p["not_read"]}
    assert "P01 | Dangerous goods" in not_read and "Cargo is weighed." not in not_read

    # Clearing the choices reads the whole document again.
    cleared = client.put(f"/api/sources/{sid}/outline", json={"sections": []}).json()
    assert cleared["chosen"] is False
    assert cleared["totals"]["read"] == 5


def test_wrong_choices_are_refused_in_plain_words(client: TestClient) -> None:
    eid = engagement(client)
    sid = document(client, eid)
    sections = client.get(f"/api/sources/{sid}/outline").json()["sections"]
    url = f"/api/sources/{sid}/outline"

    def said(body: dict[str, Any]) -> tuple[str, str]:
        answer = client.put(url, json=body)
        assert answer.status_code == 422, answer.text
        error = answer.json()["error"]
        return error["details"]["field"], error["message"]

    key = sections[2]["key"]
    assert said({"sections": [{"key": key, "use": "skim"}]}) == (
        "use", "Choose Read, Reference only or Leave out.",
    )  # fmt: skip
    assert said({"sections": [{"key": "000000000000", "use": "out"}]}) == (
        "key", "That section isn't in this document any more. Reload the outline.",
    )  # fmt: skip
    assert said({"sections": [{"key": key, "use": "include", "stage_id": "nope"}]}) == (
        "stage_id", "That stage isn't in this engagement.",
    )  # fmt: skip
    every = [{"key": s["key"], "use": "out"} for s in sections]
    assert said({"sections": every}) == (
        "sections",
        "Mark at least one section Read, or clear the choices to read the whole document.",
    )
    assert client.get("/api/sources/missing/outline").status_code == 404


def test_an_interview_has_no_outline_and_a_hidden_name_never_shows(client: TestClient) -> None:
    eid = engagement(client)
    transcript = upload(client, eid, "interview_transcript.txt")
    assert transcript.status_code == 201
    transcript.json()
    answer = client.get(f"/api/sources/{transcript.upload_body['id']}/outline")
    assert answer.status_code == 409
    assert answer.json()["error"]["message"] == (
        "An interview is read whole: choosing sections is for documents."
    )
    added = client.post(f"/api/engagements/{eid}/redaction-terms", json={"term": "Tan Wei Ming"})
    assert added.status_code in (200, 201), added.text
    sid = document(client, eid, sop(hidden="BY TAN WEI MING"))
    text = client.get(f"/api/sources/{sid}/outline").text
    assert "Tan Wei Ming" not in text and "TAN WEI MING" not in text


def test_a_flowchart_page_read_box_by_box_flags_its_section(client: TestClient) -> None:
    eid = engagement(client)
    uploaded = upload(client, eid, "process_flow_diagram.pdf", kind="sop")
    assert uploaded.json()["text_status"] == "ready"
    outline = client.get(f"/api/sources/{uploaded.upload_body['id']}/outline").json()
    assert any(s["flowchart"] for s in outline["sections"])
    assert all(s["page_from"] is not None for s in outline["sections"])
