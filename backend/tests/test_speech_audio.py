"""Validation and decoding of uploaded recordings."""

import pytest

from app.speech.audio import AudioError, load_upload, sniff
from tests.speech_utils import make_wav, make_webm

MB = 1024 * 1024


def test_webm_from_browser_decodes_to_16k_mono():
    audio, ext, ctype = load_upload(make_webm(2.0), 10 * MB, 185)
    assert (ext, ctype) == ("webm", "audio/webm")
    assert abs(audio.size / 16_000 - 2.0) < 0.1 and audio.dtype.name == "float32"
    assert 0.2 < abs(audio).max() <= 1.0


@pytest.mark.parametrize("head, ext", [
    (b"\x1a\x45\xdf\xa3" + b"\0" * 8, "webm"),
    (b"OggS" + b"\0" * 8, "ogg"),
    (b"\0\0\0\x20ftypM4A ", "m4a"),
    (b"RIFF\0\0\0\0WAVE", "wav"),
])
def test_sniff_by_magic_bytes(head, ext):
    assert sniff(head)[0] == ext


@pytest.mark.parametrize("data", [b"%PDF-1.7 not audio at all", b"MZ\x90\0" * 10, b"short"])
def test_rejects_non_audio(data):
    with pytest.raises(AudioError, match="Unsupported"):
        load_upload(data, 10 * MB, 185)


def test_rejects_corrupt_audio():
    data = make_webm(2.0)
    with pytest.raises(AudioError, match="could not be read|empty"):
        load_upload(data[:60] + b"\xff" * 400, 10 * MB, 185)


def test_size_limit():
    with pytest.raises(AudioError) as e:
        load_upload(make_wav(2.0), 1000, 185)
    assert e.value.status == 413


def test_too_long_stops_decoding():
    with pytest.raises(AudioError, match="too long"):
        load_upload(make_wav(5.0), 10 * MB, 3)


def test_too_short_and_silent():
    with pytest.raises(AudioError, match="too short"):
        load_upload(make_wav(0.5), 10 * MB, 185)
    with pytest.raises(AudioError, match="couldn't hear"):
        load_upload(make_wav(2.0, amplitude=0.0005), 10 * MB, 185)


def test_empty():
    with pytest.raises(AudioError, match="empty"):
        load_upload(b"", 10 * MB, 185)
