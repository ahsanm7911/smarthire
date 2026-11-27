"""API tests for resume analysis: profile review/edit, reparse, candidate profile."""

from pathlib import Path

import pytest

from app.db import mongo
from tests.conftest import register
from tests.test_resumes import PDF_BYTES, upload

DUMMY = Path(__file__).resolve().parents[2] / "dummy_resume.pdf"
pytestmark = pytest.mark.skipif(not DUMMY.exists(), reason="dummy_resume.pdf not present")


async def upload_dummy(client) -> dict:
    r = await upload(client, name="ayesha.pdf", data=DUMMY.read_bytes())
    assert r.status_code == 201, r.text
    return r.json()


async def test_upload_analyses_resume(auth_client):
    body = await upload_dummy(auth_client)
    assert body["parse_status"] == "completed"
    assert body["parsed"] is True
    r = await auth_client.get(f"/api/v1/resumes/{body['id']}/profile")
    assert r.status_code == 200
    data = r.json()
    assert data["profile"]["contact"]["name"] == "Ayesha Rahman"
    assert data["parsed_profile"]["meta"]["parser_version"]
    assert "meta" not in data["profile"]
    assert data["profile"] == {k: v for k, v in data["parsed_profile"].items() if k != "meta"}


async def test_failed_parse_keeps_upload(auth_client):
    r = await upload(auth_client)  # tiny PDF with no text
    assert r.status_code == 201
    body = r.json()
    assert body["parse_status"] == "failed"
    assert body["parse_error"]
    listed = (await auth_client.get("/api/v1/resumes")).json()
    assert [x["id"] for x in listed] == [body["id"]]
    # nothing to edit yet
    r = await auth_client.put(f"/api/v1/resumes/{body['id']}/profile", json={})
    assert r.status_code == 409
    assert (await auth_client.get("/api/v1/users/me/candidate-profile")).status_code == 404


async def test_update_profile_normalises_and_recomputes(auth_client):
    rid = (await upload_dummy(auth_client))["id"]
    profile = (await auth_client.get(f"/api/v1/resumes/{rid}/profile")).json()["profile"]
    profile["skills"] = [s for s in profile["skills"] if s["name"] != "Docker"]
    profile["skills"].append({"name": "reactjs", "category": "Whatever"})  # alias of an existing skill → deduped
    profile["skills"].append({"name": "kubernetes", "category": "x"})
    profile["skills"].append({"name": "Prompt Wrangling", "category": ""})
    profile["experience"][0]["title"] = "Backend Engineer Intern"
    profile["total_experience_months"] = 999  # derived: server recomputes it
    r = await auth_client.put(f"/api/v1/resumes/{rid}/profile", json=profile)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["resume"]["profile_edited"] is True
    names = [s["name"] for s in saved["profile"]["skills"]]
    assert "Docker" not in names
    assert names.count("React") == 1
    k8s = next(s for s in saved["profile"]["skills"] if s["name"] == "Kubernetes")
    assert k8s["category"] != "x"
    assert next(s for s in saved["profile"]["skills"] if s["name"] == "Prompt Wrangling")["category"] == "Other"
    assert saved["profile"]["experience"][0]["title"] == "Backend Engineer Intern"
    assert saved["profile"]["total_experience_months"] == 7
    # the parser output is untouched
    assert "Docker" in [s["name"] for s in saved["parsed_profile"]["skills"]]


@pytest.mark.parametrize("bad", [
    {"unknown_field": 1},
    {"skills": [{"name": "x" * 500, "category": "Other"}]},
    {"skills": [{"name": f"s{i}", "category": "Other"} for i in range(500)]},
    {"experience": [{"title": "Dev", "start": "June 2024"}]},  # dates must be YYYY or YYYY-MM
])
async def test_update_profile_validation(auth_client, bad):
    rid = (await upload_dummy(auth_client))["id"]
    r = await auth_client.put(f"/api/v1/resumes/{rid}/profile", json=bad)
    assert r.status_code == 422


async def test_reparse_keeps_edits_unless_reset(auth_client):
    rid = (await upload_dummy(auth_client))["id"]
    profile = (await auth_client.get(f"/api/v1/resumes/{rid}/profile")).json()["profile"]
    profile["summary"] = "My own summary"
    await auth_client.put(f"/api/v1/resumes/{rid}/profile", json=profile)

    r = await auth_client.post(f"/api/v1/resumes/{rid}/reparse")
    assert r.status_code == 200
    assert r.json()["profile"]["summary"] == "My own summary"
    assert r.json()["resume"]["profile_edited"] is True

    r = await auth_client.post(f"/api/v1/resumes/{rid}/reparse?reset=true")
    assert r.json()["profile"]["summary"] != "My own summary"
    assert r.json()["resume"]["profile_edited"] is False


async def test_profile_endpoints_are_owner_only(auth_client, client):
    rid = (await upload_dummy(auth_client))["id"]
    r = await register(client, email="bob@example.com", name="Bob Other")
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"/api/v1/resumes/{rid}/profile", headers=other)).status_code == 404
    assert (await client.put(f"/api/v1/resumes/{rid}/profile", json={}, headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/resumes/{rid}/reparse", headers=other)).status_code == 404
    assert (await client.get("/api/v1/resumes/not-an-id/profile", headers=other)).status_code == 404


async def test_candidate_profile_merges_user_fields(auth_client):
    assert (await auth_client.get("/api/v1/users/me/candidate-profile")).status_code == 404
    r = await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Backend", "experience_level": "fresh_graduate"})
    assert r.status_code == 200, r.text
    rid = (await upload_dummy(auth_client))["id"]
    r = await auth_client.get("/api/v1/users/me/candidate-profile")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["resume_id"] == rid
    assert body["full_name"] == "Alice Test"
    assert body["field_of_interest"] == "Backend"
    assert body["profile"]["contact"]["name"] == "Ayesha Rahman"


async def test_skills_taxonomy(auth_client):
    r = await auth_client.get("/api/v1/resumes/skills-taxonomy")
    assert r.status_code == 200
    items = r.json()
    assert len(items) > 100
    assert {"name": "React", "category": items[[i["name"] for i in items].index("React")]["category"]} in items


async def test_legacy_resume_without_status(auth_client):
    # Documents from before Module 2 have no parse fields and must still list fine.
    await upload(auth_client)
    await mongo.get_db().resumes.update_many({}, {"$unset": {"parse_status": "", "parse_error": ""}})
    listed = (await auth_client.get("/api/v1/resumes")).json()
    assert listed[0]["parse_status"] == "pending"
    assert PDF_BYTES  # imported helper still in use
