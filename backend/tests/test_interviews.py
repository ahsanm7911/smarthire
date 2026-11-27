"""Interview session API with the fake LLM (no network)."""

import json

import pytest
from bson import ObjectId

from app.db import mongo
from app.interview import bank
from app.interview.engine import MAX_FOLLOW_UPS, is_urdu
from app.llm import set_llm
from app.llm.fake import FakeLLM
from app.llm.json_out import extract_json
from tests.conftest import register
from tests.test_resume_analysis import DUMMY, upload_dummy

LONG = "I designed the API layer with FastAPI, wrote PyTest tests and used MongoDB indexes " * 4  # quality 5
MEDIUM = "I used it in my internship for building endpoints and it worked well."  # quality 3
SHORT = "Not sure."  # quality 2 → follow-up


@pytest.fixture(autouse=True)
def fake_llm():
    llm = FakeLLM()
    set_llm(llm)
    yield llm
    set_llm(FakeLLM())


async def start(client, **cfg):
    body = {"type": "technical", "num_questions": 5, **cfg}
    return await client.post("/api/v1/interviews", json=body)


async def answer(client, iid, idx, text=None, skipped=False):
    body = {"question_idx": idx, "skipped": skipped}
    if text is not None:
        body["text"] = text
    return await client.post(f"/api/v1/interviews/{iid}/answers", json=body)


needs_resume = pytest.mark.skipif(not DUMMY.exists(), reason="dummy_resume.pdf not present")


@needs_resume
async def test_full_technical_session_is_personalised(auth_client):
    await upload_dummy(auth_client)
    r = await start(auth_client)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "active" and s["planned"] == 5 and s["generic"] is False and s["ai_generated"]
    q = s["current_question"]
    assert q["idx"] == 0 and q["category"] == "hr"

    seen = []
    while s["status"] == "active":
        q = s["current_question"]
        seen.append(q)
        r = await answer(auth_client, s["id"], q["idx"], MEDIUM)
        assert r.status_code == 200, r.text
        s = r.json()
    assert s["status"] == "completed" and s["answered"] == 5
    tech = [x["text"] for x in seen if x["category"] == "technical"]
    assert len(tech) == 4
    assert any("FastAPI" in t or "MongoDB" in t or "Python" in t for t in tech)  # from the resume
    # assessments become visible after the interview
    assert all(x["assessment"]["quality"] == 3 for x in s["questions"])
    doc = await mongo.get_db().interviews.find_one()
    assert doc["llm_usage"]["calls"] == 6 and doc["resume_id"]  # 1 plan + 1 per answer
    assert await mongo.get_db().question_bank.count_documents({"source": "llm", "active": False}) >= 5


async def test_hr_session_without_resume_is_generic(auth_client):
    r = await start(auth_client, type="hr", num_questions=3)
    assert r.status_code == 201, r.text
    assert r.json()["generic"] is True


async def test_technical_requires_skills(auth_client):
    r = await start(auth_client)
    assert r.status_code == 422
    assert "resume" in r.json()["detail"]
    await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Backend Development"})
    assert (await start(auth_client)).status_code == 201


async def test_follow_ups_and_assessment_hidden_while_active(auth_client):
    await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Backend Development"})
    s = (await start(auth_client, num_questions=8)).json()
    follow = 0
    for _ in range(30):
        if s["status"] != "active":
            break
        assert all(q["assessment"] is None for q in s["questions"])
        q = s["current_question"]
        follow += q["is_follow_up"]
        if q["is_follow_up"]:
            assert q["text"].startswith("Could you give")
        s = (await answer(auth_client, s["id"], q["idx"], SHORT)).json()
    assert s["status"] == "completed"
    assert follow == MAX_FOLLOW_UPS == s["follow_ups"]
    assert len(s["questions"]) == 8 + MAX_FOLLOW_UPS
    # never two follow-ups in a row
    flags = [q["is_follow_up"] for q in s["questions"]]
    assert not any(a and b for a, b in zip(flags, flags[1:]))


async def test_adaptive_difficulty_goes_up(auth_client):
    await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Backend Development"})
    s = (await start(auth_client, num_questions=6, start_difficulty="easy")).json()
    levels = []
    while s["status"] == "active":
        q = s["current_question"]
        levels.append(q["difficulty"])
        s = (await answer(auth_client, s["id"], q["idx"], LONG)).json()
    assert levels[0] == "easy" and "hard" in levels
    assert levels == sorted(levels, key=["easy", "medium", "hard"].index)


async def test_fixed_difficulty_stays(auth_client):
    await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Backend Development"})
    s = (await start(auth_client, num_questions=4, difficulty_mode="fixed", start_difficulty="hard")).json()
    while s["status"] == "active":
        q = s["current_question"]
        assert q["difficulty"] == "hard"
        s = (await answer(auth_client, s["id"], q["idx"], LONG)).json()


async def test_double_submit_and_wrong_index(auth_client):
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    assert (await answer(auth_client, s["id"], 0, MEDIUM)).status_code == 200
    r = await answer(auth_client, s["id"], 0, MEDIUM)
    assert r.status_code == 409
    assert (await answer(auth_client, s["id"], 5, MEDIUM)).status_code == 409


async def test_skip_and_end_early(auth_client):
    s = (await start(auth_client, type="behavioural", num_questions=5)).json()
    s = (await answer(auth_client, s["id"], 0, skipped=True)).json()
    assert s["questions"][0]["answer"]["skipped"] is True
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/end")
    assert r.json()["status"] == "abandoned"  # nothing actually answered
    assert (await answer(auth_client, s["id"], 1, MEDIUM)).status_code == 409

    s = (await start(auth_client, type="behavioural", num_questions=5)).json()
    s = (await answer(auth_client, s["id"], 0, MEDIUM)).json()
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/end")
    assert r.json()["status"] == "completed"
    assert (await auth_client.post(f"/api/v1/interviews/{s['id']}/end")).status_code == 409


async def test_new_session_abandons_active(auth_client):
    a = (await start(auth_client, type="hr", num_questions=3)).json()
    b = (await start(auth_client, type="hr", num_questions=3)).json()
    assert (await auth_client.get(f"/api/v1/interviews/{a['id']}")).json()["status"] == "abandoned"
    active = (await auth_client.get("/api/v1/interviews/active")).json()
    assert active["id"] == b["id"]
    listed = (await auth_client.get("/api/v1/interviews")).json()
    assert [x["id"] for x in listed] == [b["id"], a["id"]]


async def test_owner_only(auth_client, client):
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    r = await register(client, email="mallory@example.com", name="Mallory Other")
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    for method, path in [("get", ""), ("get", "/questions"), ("post", "/end")]:
        resp = await getattr(client, method)(f"/api/v1/interviews/{s['id']}{path}", headers=other)
        assert resp.status_code == 404
    r = await client.post(f"/api/v1/interviews/{s['id']}/answers", json={"question_idx": 0, "text": "hi"},
                          headers=other)
    assert r.status_code == 404
    assert (await client.get("/api/v1/interviews/zzz", headers=other)).status_code == 404


@pytest.mark.parametrize("body", [
    {"type": "poetry"}, {"num_questions": 2}, {"num_questions": 16}, {"language": "fr"}, {"surprise": True},
])
async def test_config_validation(auth_client, body):
    assert (await auth_client.post("/api/v1/interviews", json={"type": "hr", **body})).status_code == 422


async def test_answer_validation(auth_client):
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    assert (await answer(auth_client, s["id"], 0)).status_code == 422  # neither text nor skipped
    assert (await answer(auth_client, s["id"], 0, "x" * 4001)).status_code == 422
    assert (await answer(auth_client, s["id"], 0, "   ")).status_code == 422


async def test_llm_down_falls_back_to_bank(auth_client, fake_llm):
    fake_llm.fail = True
    await auth_client.patch("/api/v1/users/me", json={"field_of_interest": "Databases"})
    s = (await start(auth_client, num_questions=5)).json()
    assert s["ai_generated"] is False
    texts = []
    while s["status"] == "active":
        q = s["current_question"]
        assert q["source"] == "bank"
        texts.append(q["text"])
        s = (await answer(auth_client, s["id"], q["idx"], MEDIUM)).json()
    assert len(set(texts)) == 5  # no repeats
    assert s["status"] == "completed"
    doc = await mongo.get_db().interviews.find_one({"status": "completed"})
    assert doc["llm_usage"]["failures"] == 6
    assert all(p["domain"] in (None, "Databases") for p in doc["plan"] if p["category"] == "technical")


async def test_garbage_output_falls_back(auth_client, fake_llm):
    fake_llm.garbage = True
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    assert s["current_question"]["source"] == "bank"


async def test_llm_fails_mid_session_uses_planned_questions(auth_client, fake_llm):
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    planned = (await mongo.get_db().interviews.find_one())["plan"]
    fake_llm.fail = True
    s = (await answer(auth_client, s["id"], 0, MEDIUM)).json()
    assert s["current_question"]["text"] == planned[1]["planned"]
    assert s["current_question"]["source"] == "llm"  # planned by the LLM at the start


class _Rewrite(FakeLLM):
    """FakeLLM whose turn replies are edited, to mimic a real model's mistakes."""

    def __init__(self, edit):
        super().__init__()
        self.edit = edit

    async def complete(self, messages, **kw):
        res = await super().complete(messages, **kw)
        data = extract_json(res.text)
        if "assessment" in data:
            self.edit(data)
            res.text = json.dumps(data)
        return res


async def test_follow_up_dropped_for_good_answer(auth_client):
    # An over-eager model probing a 5/5 answer: the engine moves on instead.
    set_llm(_Rewrite(lambda d: d.update(follow_up="Could you tell me more about that?")))
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    s = (await answer(auth_client, s["id"], 0, LONG)).json()
    assert s["current_question"]["is_follow_up"] is False and s["current_question"]["idx"] == 1


async def test_missing_next_question_uses_plan(auth_client):
    set_llm(_Rewrite(lambda d: d.pop("next_question", None)))
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    planned = (await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])}))["plan"]
    s = (await answer(auth_client, s["id"], 0, MEDIUM)).json()
    assert s["current_question"]["text"] == planned[1]["planned"]
    doc = await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])})
    assert doc["questions"][0]["assessment"]["quality"] == 3  # the assessment is kept
    assert doc["llm_usage"]["failures"] == 0


async def test_urdu_session(auth_client):
    s = (await start(auth_client, type="hr", num_questions=3, language="ur")).json()
    while s["status"] == "active":
        assert is_urdu(s["current_question"]["text"])
        s = (await answer(auth_client, s["id"], s["current_question"]["idx"], "میں نے بہت محنت کی۔")).json()

    set_llm(None)  # no LLM at all → Urdu from the bank
    s = (await start(auth_client, type="behavioural", num_questions=3, language="ur")).json()
    assert s["current_question"]["source"] == "bank" and is_urdu(s["current_question"]["text"])


async def test_bank_seed_is_complete_and_idempotent(client):
    items = bank.seed_items()
    assert len(items) >= 120
    assert all(q["text"]["en"] and is_urdu(q["text"]["ur"]) for q in items)
    domains = {q["domain"] for q in items if q["category"] == "technical" and q["domain"]}
    assert len(domains) >= 5
    for d in domains:
        assert {q["difficulty"] for q in items if q["domain"] == d} == {"easy", "medium", "hard"}
    db = mongo.get_db()
    before = await db.question_bank.count_documents({"source": "seed"})
    assert await bank.seed(force=True) == 0
    assert await db.question_bank.count_documents({"source": "seed"}) == before == len(items)


async def test_bank_pick_filters(client):
    q = await bank.pick("technical", "Databases", "hard", "ur")
    assert q["domain"] == "Databases" and q["difficulty"] == "hard"
    q2 = await bank.pick("technical", "Blockchain", "easy", "en")  # no such domain → general
    assert q2["domain"] is None and q2["category"] == "technical"
    hard_db = [x["hash"] for x in bank.seed_items() if x["domain"] == "Databases"]
    q3 = await bank.pick("technical", "Databases", "hard", "en", set(hard_db))
    assert q3["domain"] != "Databases"
