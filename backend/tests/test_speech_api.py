"""Voice answers through the interview API (fake transcriber: no model, no network)."""

import os

import httpx
import pytest
from bson import ObjectId

from app.db import mongo
from app.speech.stt import FakeTranscriber, set_transcriber
from app.storage import get_storage
from tests.conftest import register
from tests.speech_utils import make_wav, make_webm, speech_sample_webm
from tests.test_interviews import answer, start

SPOKEN = ("Um, I built the backend with FastAPI and, uh, MongoDB for my final year project, and I wrote tests for "
          "every endpoint so the team could deploy safely.")


@pytest.fixture(autouse=True)
def fake_stt():
    t = FakeTranscriber(SPOKEN)
    set_transcriber(t)
    yield t
    set_transcriber(FakeTranscriber())


async def record(client, iid, idx, data=None):
    files = {"audio": ("answer.webm", data if data is not None else make_webm(3.0), "audio/webm")}
    return await client.post(f"/api/v1/interviews/{iid}/questions/{idx}/speech", files=files)


async def hr_interview(client, n=3, **cfg):
    r = await start(client, type="hr", num_questions=n, **cfg)
    assert r.status_code == 201, r.text
    return r.json()


async def test_voice_answer_end_to_end(auth_client):
    s = await hr_interview(auth_client)
    r = await record(auth_client, s["id"], 0)
    assert r.status_code == 201, r.text
    take = r.json()
    assert take["transcript"] == SPOKEN and take["takes_left"] == 2 and abs(take["duration_s"] - 3.0) < 0.2

    # The candidate fixes one transcription mistake before submitting.
    final = SPOKEN.replace("MongoDB", "Mongo DB")
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                               json={"question_idx": 0, "text": final, "speech_take_id": take["take_id"]})
    assert r.status_code == 200, r.text
    s = r.json()
    a = s["questions"][0]["answer"]
    assert a["mode"] == "voice" and a["text"] == final
    assert a["speech"]["transcript_raw"] == SPOKEN and a["speech"]["edited"] is True
    assert a["speech"]["metrics"] is None  # hidden during the interview

    doc = await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])})
    sp = doc["questions"][0]["answer"]["speech"]
    assert 0 < sp["edit_wer"] < 0.1
    assert sp["metrics"]["hesitation_count"] == 2 and sp["metrics"]["fluency_score"] is not None

    # Recording is kept and playable by the owner.
    r = await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/0/audio")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/webm" and r.content[:4] == b"\x1a\x45\xdf\xa3"

    # Finish by typing; metrics and the session summary appear once the interview is over.
    while s["status"] == "active":
        s = (await answer(auth_client, s["id"], s["current_question"]["idx"], "I enjoy teamwork and learning.")).json()
    assert s["questions"][0]["answer"]["speech"]["metrics"]["word_count"] > 10
    summary = s["speech_summary"]
    assert summary["voice_answers"] == 1 and summary["filler_count"] == 2
    assert summary["transcript_correction_rate"] == pytest.approx(sp["edit_wer"], abs=1e-3)
    assert s["questions"][1]["answer"]["mode"] == "text"


async def test_rerecord_keeps_only_submitted_take(auth_client):
    s = await hr_interview(auth_client)
    takes = [(await record(auth_client, s["id"], 0)).json() for _ in range(3)]
    assert [t["takes_left"] for t in takes] == [2, 1, 0]
    r = await record(auth_client, s["id"], 0)
    assert r.status_code == 409 and "up to 3" in r.json()["detail"]

    db = mongo.get_db()
    keys = [t["audio_key"] for t in await db.speech_takes.find().to_list(None)]
    assert len(keys) == 3 and all([await get_storage().exists(k) for k in keys])

    await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                           json={"question_idx": 0, "text": SPOKEN, "speech_take_id": takes[1]["take_id"]})
    left = await db.speech_takes.find().to_list(None)
    assert [str(t["_id"]) for t in left] == [takes[1]["take_id"]] and left[0]["used"] is True
    assert [await get_storage().exists(k) for k in keys].count(True) == 1


async def test_take_must_match_question_and_owner(auth_client, client):
    s = await hr_interview(auth_client)
    take = (await record(auth_client, s["id"], 0)).json()

    # Only the current question can be recorded.
    assert (await record(auth_client, s["id"], 1)).status_code == 409

    # A made-up take id is rejected, and the answer is not consumed.
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                               json={"question_idx": 0, "text": "x" * 10, "speech_take_id": str(ObjectId())})
    assert r.status_code == 422
    assert (await auth_client.get(f"/api/v1/interviews/{s['id']}")).json()["current_question"]["idx"] == 0

    # Another user can't record into or play back this interview.
    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    tok = (await register(other, email="bob@example.com")).json()["access_token"]
    other.headers["Authorization"] = f"Bearer {tok}"
    assert (await record(other, s["id"], 0)).status_code == 404
    assert (await other.get(f"/api/v1/interviews/{s['id']}/questions/0/audio")).status_code == 404

    # A take can't be reused for a later question.
    await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                           json={"question_idx": 0, "text": SPOKEN, "speech_take_id": take["take_id"]})
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                               json={"question_idx": 1, "text": SPOKEN, "speech_take_id": take["take_id"]})
    assert r.status_code == 422
    assert (await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/1/audio")).status_code == 404
    await other.aclose()


@pytest.mark.parametrize("data, status, msg", [
    (b"%PDF-1.4 definitely not audio", 422, "Unsupported"),
    (make_wav(2.0, amplitude=0.0005), 422, "couldn't hear"),
    (make_wav(0.4), 422, "too short"),
])
async def test_bad_recordings(auth_client, data, status, msg):
    s = await hr_interview(auth_client)
    r = await record(auth_client, s["id"], 0, data)
    assert r.status_code == status and msg in r.json()["detail"]
    assert await mongo.get_db().speech_takes.count_documents({}) == 0


async def test_no_words_recognised(auth_client, fake_stt):
    fake_stt.text = ""
    s = await hr_interview(auth_client)
    r = await record(auth_client, s["id"], 0)
    assert r.status_code == 422 and "couldn't make out" in r.json()["detail"]


async def test_stt_unavailable(auth_client, fake_stt):
    s = await hr_interview(auth_client)
    fake_stt.fail = True
    assert (await record(auth_client, s["id"], 0)).status_code == 503
    set_transcriber(None)  # STT_PROVIDER=none
    r = await record(auth_client, s["id"], 0)
    assert r.status_code == 503 and "type your answer" in r.json()["detail"]
    # Typing still works.
    assert (await answer(auth_client, s["id"], 0, "I like building things.")).status_code == 200


async def test_skip_and_end_clean_up_takes(auth_client):
    s = await hr_interview(auth_client)
    await record(auth_client, s["id"], 0)
    await answer(auth_client, s["id"], 0, skipped=True)
    assert await mongo.get_db().speech_takes.count_documents({}) == 0

    await record(auth_client, s["id"], 1)
    await auth_client.post(f"/api/v1/interviews/{s['id']}/end")
    assert await mongo.get_db().speech_takes.count_documents({}) == 0


async def test_new_interview_drops_unsubmitted_takes_of_abandoned_one(auth_client):
    s = await hr_interview(auth_client)
    await record(auth_client, s["id"], 0)
    await hr_interview(auth_client)
    assert await mongo.get_db().speech_takes.count_documents({}) == 0


async def test_delete_interview_removes_recordings(auth_client):
    s = await hr_interview(auth_client)
    take = (await record(auth_client, s["id"], 0)).json()
    await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                           json={"question_idx": 0, "text": SPOKEN, "speech_take_id": take["take_id"]})
    key = (await mongo.get_db().speech_takes.find_one())["audio_key"]
    assert await get_storage().exists(key)

    assert (await auth_client.delete(f"/api/v1/interviews/{s['id']}")).status_code == 204
    assert not await get_storage().exists(key)
    assert await mongo.get_db().speech_takes.count_documents({}) == 0
    assert (await auth_client.get(f"/api/v1/interviews/{s['id']}")).status_code == 404


async def test_urdu_take_uses_interview_language(auth_client, fake_stt):
    seen = {}
    orig = fake_stt.transcribe

    async def spy(audio, language):
        seen["lang"] = language
        return await orig(audio, language)

    fake_stt.transcribe = spy
    s = await hr_interview(auth_client, language="ur")
    assert (await record(auth_client, s["id"], 0)).status_code == 201
    assert seen["lang"] == "ur"


async def test_health_reports_stt(client):
    body = (await client.get("/health")).json()
    assert body["speech_to_text"]["provider"] == "fake"


async def test_speech_config(auth_client):
    body = (await auth_client.get("/api/v1/interviews/speech-config")).json()
    assert body == {"enabled": True, "max_seconds": 180, "max_takes": 3, "max_mb": 10, "tts": False, "vision": True}
    set_transcriber(None)
    assert (await auth_client.get("/api/v1/interviews/speech-config")).json()["enabled"] is False


@pytest.mark.skipif(os.environ.get("RUN_WHISPER_TESTS") != "1", reason="set RUN_WHISPER_TESTS=1 (loads the model)")
async def test_real_whisper_through_the_api(auth_client):
    from app.speech.stt import WhisperTranscriber

    set_transcriber(WhisperTranscriber())
    s = await hr_interview(auth_client)
    r = await record(auth_client, s["id"], 0, speech_sample_webm())
    assert r.status_code == 201, r.text
    take = r.json()
    assert "ask not what your country can do for you" in take["transcript"].lower()
    r = await auth_client.post(f"/api/v1/interviews/{s['id']}/answers",
                               json={"question_idx": 0, "text": take["transcript"], "speech_take_id": take["take_id"]})
    assert r.status_code == 200
    doc = await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])})
    m = doc["questions"][0]["answer"]["speech"]["metrics"]
    print("\nreal take:", take["processing_ms"], "ms;", {k: m[k] for k in ("wpm", "pause_count", "long_pause_count",
                                                                       "clarity", "fluency_score")})
    assert m["word_count"] >= 20 and 80 < m["wpm"] < 200 and m["fluency_score"] is not None
