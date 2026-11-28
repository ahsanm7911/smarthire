"""ElevenLabs TTS fallback: client behaviour (mock transport, no network) and the interview audio endpoints."""

import json

import httpx
import pytest

from app.speech.tts import SAMPLE_TEXT, ElevenLabsTTS, TTSError, set_tts
from tests.conftest import register
from tests.test_interviews import start

MP3 = b"ID3\x04\x00fake-mp3-bytes"


class Recorder:
    """A mock ElevenLabs API that records every request."""

    def __init__(self, status: int = 200, body: bytes = MP3, content_type: str = "audio/mpeg"):
        self.requests: list[httpx.Request] = []
        self.status, self.body, self.content_type = status, body, content_type

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, content=self.body, headers={"content-type": self.content_type})


def make_tts(rec: Recorder, voice: str = "voice123") -> ElevenLabsTTS:
    return ElevenLabsTTS("test-key", voice, "eleven_v4_turbo", "https://api.elevenlabs.test",
                         transport=httpx.MockTransport(rec))


@pytest.fixture
def mock_tts():
    rec = Recorder()
    set_tts(make_tts(rec))
    yield rec
    set_tts(None)


# ----------------------------------------------------------------------------- client


async def test_request_shape_and_cache():
    rec = Recorder()
    tts = make_tts(rec, voice="shape-voice")
    text = "آپ اپنے بارے میں کچھ بتائیں۔"
    assert await tts.speech(text, "ur") == MP3
    req = rec.requests[0]
    assert req.method == "POST"
    assert req.url.path == "/v1/text-to-speech/shape-voice"
    assert req.url.params["output_format"] == "mp3_44100_128"
    assert req.headers["xi-api-key"] == "test-key"
    assert json.loads(req.content) == {"text": text, "model_id": "eleven_v4_turbo", "language_code": "ur"}

    # Second call (e.g. Replay) comes from storage: no new request, no extra credits.
    assert await tts.speech(text, "ur") == MP3
    assert len(rec.requests) == 1
    # A different language/text is a different cache entry.
    await tts.speech(text, "en")
    assert len(rec.requests) == 2


@pytest.mark.parametrize("status,body,needle", [
    (401, b'{"detail":"invalid key"}', "API key"),
    (402, b'{"detail":{"code":"paid_plan_required"}}', "paid plan"),
    (429, b'{"detail":"too many"}', "out of credits"),
    (500, b"oops", "could not read"),
])
async def test_errors_are_friendly(status, body, needle):
    tts = make_tts(Recorder(status, body, "application/json"), voice=f"err-{status}")
    with pytest.raises(TTSError, match=needle):
        await tts.speech("Tell me about yourself.", "en")


async def test_non_audio_response_rejected():
    tts = make_tts(Recorder(200, b"{}", "application/json"), voice="non-audio")
    with pytest.raises(TTSError):
        await tts.speech("Hello", "en")


async def test_empty_and_overlong_text_never_billed():
    rec = Recorder()
    tts = make_tts(rec, voice="guard")
    with pytest.raises(TTSError):
        await tts.speech("   ", "en")
    with pytest.raises(TTSError):
        await tts.speech("x" * 5000, "en")
    assert rec.requests == []


# ----------------------------------------------------------------------------- API


async def test_question_tts_endpoint(auth_client, mock_tts):
    cfg = (await auth_client.get("/api/v1/interviews/speech-config")).json()
    assert cfg["tts"] is True

    s = (await start(auth_client, type="hr", num_questions=3, language="ur")).json()
    r = await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/0/tts")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "audio/mpeg" and r.content == MP3
    sent = json.loads(mock_tts.requests[-1].content)
    assert sent["text"] == s["questions"][0]["text"] and sent["language_code"] == "ur"

    # Only questions that exist can be spoken.
    r = await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/5/tts")
    assert r.status_code == 404


async def test_question_tts_is_owner_only(auth_client, client, mock_tts):
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    other = await register(client, email="bob@example.com", name="Bob Test")
    r = await client.get(f"/api/v1/interviews/{s['id']}/questions/0/tts",
                         headers={"Authorization": f"Bearer {other.json()['access_token']}"})
    assert r.status_code == 404


async def test_sample_endpoint(auth_client, mock_tts):
    r = await auth_client.get("/api/v1/interviews/tts-sample", params={"language": "ur"})
    assert r.status_code == 200 and r.content == MP3
    assert json.loads(mock_tts.requests[-1].content)["text"] == SAMPLE_TEXT["ur"]
    r = await auth_client.get("/api/v1/interviews/tts-sample", params={"language": "fr"})
    assert r.status_code == 422


async def test_upstream_failure_is_503(auth_client):
    set_tts(make_tts(Recorder(402, b'{"detail":"paid_plan_required"}', "application/json"), voice="fail-api"))
    try:
        s = (await start(auth_client, type="hr", num_questions=3)).json()
        r = await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/0/tts")
        assert r.status_code == 503 and "paid plan" in r.json()["detail"]
    finally:
        set_tts(None)


async def test_disabled_without_key(auth_client):
    set_tts(None)
    assert (await auth_client.get("/api/v1/interviews/speech-config")).json()["tts"] is False
    s = (await start(auth_client, type="hr", num_questions=3)).json()
    assert (await auth_client.get(f"/api/v1/interviews/{s['id']}/questions/0/tts")).status_code == 503
    assert (await auth_client.get("/api/v1/interviews/tts-sample")).status_code == 503


# ----------------------------------------------------------------------------- paid-plan voice fallback


class PaidVoiceApi:
    """402 for the library voice, audio for the premade one."""

    def __init__(self, library: str):
        self.library, self.paths = library, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path.endswith(self.library):
            return httpx.Response(402, json={"detail": {"code": "paid_plan_required"}})
        return httpx.Response(200, content=MP3, headers={"content-type": "audio/mpeg"})


async def test_paid_voice_falls_back_to_premade():
    api = PaidVoiceApi("library-voice")
    tts = ElevenLabsTTS("k", "library-voice", base_url="https://api.elevenlabs.test",
                        transport=httpx.MockTransport(api), fallback_voice_id="premade-voice")
    assert await tts.speech("Tell me about yourself.", "en") == MP3
    assert api.paths == ["/v1/text-to-speech/library-voice", "/v1/text-to-speech/premade-voice"]
    assert tts.voice_id == "premade-voice"

    # Later questions go straight to the fallback voice (no repeated 402 round trip).
    await tts.speech("Why do you want this job?", "en")
    assert api.paths[-1] == "/v1/text-to-speech/premade-voice" and len(api.paths) == 3


async def test_paid_voice_without_fallback_is_friendly_error():
    api = PaidVoiceApi("library-only")
    tts = ElevenLabsTTS("k", "library-only", base_url="https://api.elevenlabs.test",
                        transport=httpx.MockTransport(api), fallback_voice_id="")
    with pytest.raises(TTSError, match="paid plan"):
        await tts.speech("Hello there", "en")
    assert len(api.paths) == 1
