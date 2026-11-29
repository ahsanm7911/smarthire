"""Facial analysis through the interview API (fake emotion model: no TensorFlow, no network)."""

import base64
import io

import pytest
from bson import ObjectId
from PIL import Image

from app.db import mongo
from app.vision.emotion import FakeEmotion, set_emotion_model
from tests.conftest import register
from tests.test_interviews import answer, start


def jpeg_b64(size=96) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (size, size), (180, 140, 120)).save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


CROP = jpeg_b64()


def window(**kw):
    return {"duration_s": 2.0, "frames": 40, "face_frames": 38, "eye_contact_frames": 30, "blinks": 1,
            "head_motion": 3.0, "tension": 0.1, "crops": [CROP, CROP], **kw}


@pytest.fixture(autouse=True)
def fake_model():
    m = FakeEmotion()
    set_emotion_model(m)
    yield m
    set_emotion_model(FakeEmotion())


async def post(client, iid, idx, body):
    return await client.post(f"/api/v1/interviews/{iid}/questions/{idx}/vision", json=body)


async def cam_interview(client, camera=True, n=3):
    r = await start(client, type="hr", num_questions=n, camera=camera)
    assert r.status_code == 201, r.text
    return r.json()


async def test_vision_end_to_end(auth_client, fake_model):
    cfg = (await auth_client.get("/api/v1/interviews/speech-config")).json()
    assert cfg["vision"] is True

    s = await cam_interview(auth_client)
    for _ in range(3):
        r = await post(auth_client, s["id"], 0, window())
        assert r.status_code == 201, r.text
        assert r.json() == {"accepted": True, "emotion_samples": 2}
    assert fake_model.calls == 6

    # No images are stored, only numbers.
    w = await mongo.get_db().vision_windows.find_one({"interview_id": ObjectId(s["id"])})
    assert "crops" not in w and len(w["emotions"]) == 2

    s = (await answer(auth_client, s["id"], 0, "I like working in teams.")).json()
    assert s["questions"][0]["answer"]["vision"] is None  # hidden while the interview is active
    doc = await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])})
    v = doc["questions"][0]["answer"]["vision"]
    assert v["duration_s"] == 6.0 and v["eye_contact_ratio"] == round(90 / 114, 3)
    assert v["dominant_emotion"] == "neutral" and v["stress"] is not None

    while s["status"] == "active":
        s = (await answer(auth_client, s["id"], s["current_question"]["idx"], "Learning every day.")).json()
    assert s["questions"][0]["answer"]["vision"]["eye_contact_ratio"] == v["eye_contact_ratio"]
    assert s["vision_summary"]["questions_analysed"] == 1
    assert s["questions"][1]["answer"]["vision"] is None  # no windows were sent for question 2

    # Deleting the interview removes its windows.
    assert (await auth_client.delete(f"/api/v1/interviews/{s['id']}")).status_code == 204
    assert await mongo.get_db().vision_windows.count_documents({"interview_id": ObjectId(s["id"])}) == 0


async def test_camera_off_rejected(auth_client):
    s = await cam_interview(auth_client, camera=False)
    r = await post(auth_client, s["id"], 0, window())
    assert r.status_code == 409
    s = (await answer(auth_client, s["id"], 0, "Fine.")).json()
    doc = await mongo.get_db().interviews.find_one({"_id": ObjectId(s["id"])})
    assert doc["questions"][0]["answer"]["vision"] is None


async def test_wrong_question_and_finished(auth_client):
    s = await cam_interview(auth_client)
    assert (await post(auth_client, s["id"], 1, window())).status_code == 409
    await auth_client.post(f"/api/v1/interviews/{s['id']}/end")
    assert (await post(auth_client, s["id"], 0, window())).status_code == 409


async def test_validation(auth_client):
    s = await cam_interview(auth_client)
    assert (await post(auth_client, s["id"], 0, window(face_frames=50))).status_code == 422  # face > frames
    assert (await post(auth_client, s["id"], 0, window(crops=["not-base64!!"]))).status_code == 422
    assert (await post(auth_client, s["id"], 0, window(crops=[base64.b64encode(b"x" * 100).decode()]))).status_code == 422
    big = base64.b64encode(b"\xff" * 50_000).decode()
    assert (await post(auth_client, s["id"], 0, window(crops=[big]))).status_code == 413
    assert (await post(auth_client, s["id"], 0, window(duration_s=60))).status_code == 422
    assert (await post(auth_client, s["id"], 0, window(extra=1))).status_code == 422
    # A window without crops is fine (e.g. face not visible): numbers only.
    assert (await post(auth_client, s["id"], 0, window(crops=[], face_frames=0, eye_contact_frames=0))).status_code == 201


async def test_other_user_cannot_post(auth_client, client):
    s = await cam_interview(auth_client)
    other = await register(client, email="bob@example.com", name="Bob Test")
    r = await client.post(f"/api/v1/interviews/{s['id']}/questions/0/vision", json=window(),
                          headers={"Authorization": f"Bearer {other.json()['access_token']}"})
    assert r.status_code == 404


async def test_vision_disabled(auth_client):
    set_emotion_model(None)
    assert (await auth_client.get("/api/v1/interviews/speech-config")).json()["vision"] is False
    s = await cam_interview(auth_client)
    assert (await post(auth_client, s["id"], 0, window())).status_code == 503
