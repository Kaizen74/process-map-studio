"""Two models (R2a; DECISIONS 123): the reading stages (S0, S1, S3, S3b, S3c) use the reading
model and the building stages the drafting model; the run record keeps both."""

from __future__ import annotations

from app.config import AppConfig
from tests import fixture_engagement
from tests.golden.test_golden_baselines import drafted

READING = {"S1_extract_interview", "S1_extract_document", "S1_extract_jd", "S3_calibrate",
           "S3b_verify", "S3c_worktype"}  # fmt: skip
DRAFTING = {"S2_canonicalise", "S4_assemble", "S5_questions"}


def test_each_stage_uses_its_model_and_the_run_record_keeps_both(
    settings_config: AppConfig,
) -> None:
    for client, version_id in drafted(settings_config, fixture_engagement.SOURCES):
        rows = client.get("/api/settings/usage", params={"limit": 500}).json()["items"]
        models = {r["stage_id"]: set() for r in rows}
        for r in rows:
            models[r["stage_id"]].add(r["model"])
        assert {s for s in models if s in READING} >= {"S1_extract_document", "S3_calibrate"}
        for stage in READING & set(models):
            assert models[stage] == {"claude-sonnet-5-5"}, stage
        for stage in DRAFTING & set(models):
            assert models[stage] == {"claude-opus-5-5"}, stage
        check = client.get(f"/api/versions/{version_id}/refresh-check").json()
        assert check["made_with"]["reading_model"] == "claude-sonnet-5-5"
        assert check["changes"] == []
        # Reading with another model is named before a refresh.
        body = {"model": "claude-opus-5-5", "effort": "high", "verifier_enabled": True,
                "reading_model": "claude-haiku-5-5"}  # fmt: skip
        assert client.put("/api/settings/model", json=body).status_code == 200
        check = client.get(f"/api/versions/{version_id}/refresh-check").json()
        assert check["changes"] == [
            "The reading model changed: this draft was read with claude-sonnet-5-5; a refresh "
            "now reads with claude-haiku-5-5."
        ]
