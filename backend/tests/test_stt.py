"""Whisper device/model selection (no model load) and an opt-in real transcription."""

import os

import pytest

from app.speech import stt
from app.speech.audio import decode
from app.speech.stt import STTError, WhisperTranscriber


def fake_loader(fail_on: set[str], seen: list):
    def _try_load(self, engine):
        seen.append(engine)
        if engine["device"] in fail_on:
            raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
        return object()
    return _try_load


@pytest.mark.parametrize("gpu, expected", [
    (False, {"device": "cpu", "model": "small", "compute_type": "int8", "beam_size": 1}),
    (True, {"device": "cuda", "model": "large-v3-turbo", "compute_type": "float16", "beam_size": 5}),
])
def test_auto_settings_follow_the_device(monkeypatch, gpu, expected):
    seen: list = []
    monkeypatch.setattr(stt, "cuda_available", lambda: gpu)
    monkeypatch.setattr(WhisperTranscriber, "_try_load", fake_loader(set(), seen))
    t = WhisperTranscriber()
    t.load()
    assert seen == [expected] and t.status() == {"provider": "whisper", "loaded": True, **expected}


def test_explicit_settings_override_auto(monkeypatch):
    seen: list = []
    monkeypatch.setattr(stt, "cuda_available", lambda: True)
    monkeypatch.setattr(WhisperTranscriber, "_try_load", fake_loader(set(), seen))
    WhisperTranscriber(model="medium", device="cpu", compute_type="int8_float32", beam_size=3).load()
    assert seen == [{"device": "cpu", "model": "medium", "compute_type": "int8_float32", "beam_size": 3}]


def test_broken_gpu_falls_back_to_cpu(monkeypatch):
    seen: list = []
    monkeypatch.setattr(stt, "cuda_available", lambda: True)
    monkeypatch.setattr(WhisperTranscriber, "_try_load", fake_loader({"cuda"}, seen))
    t = WhisperTranscriber()
    t.load()
    assert [e["device"] for e in seen] == ["cuda", "cpu"]
    assert t.status()["device"] == "cpu" and t.status()["model"] == "small"


def test_load_failure_is_reported(monkeypatch):
    monkeypatch.setattr(stt, "cuda_available", lambda: False)
    monkeypatch.setattr(WhisperTranscriber, "_try_load", fake_loader({"cpu"}, []))
    t = WhisperTranscriber()
    with pytest.raises(STTError):
        t.load()
    assert t.status()["loaded"] is False and "libcublas" in t.status()["error"]


@pytest.mark.skipif(os.environ.get("RUN_WHISPER_TESTS") != "1", reason="set RUN_WHISPER_TESTS=1 (loads the model)")
async def test_real_whisper_transcribes_sample():
    sample = os.path.join(os.path.dirname(stt.__file__), "data", "jfk.flac")
    with open(sample, "rb") as f:
        audio = decode(f.read(), 60)
    res = await WhisperTranscriber().transcribe(audio, "en")
    assert "ask not what your country can do for you" in res.text.lower()
    assert res.words and all(0 <= w.start <= w.end for w in res.words)
