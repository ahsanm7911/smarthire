"""Synthetic audio for speech tests (no microphone, no model)."""

import io
import wave

import av
import numpy as np


def tone(seconds: float, rate: int, amplitude: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (amplitude * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)


def make_wav(seconds: float = 2.0, amplitude: float = 0.3, rate: int = 16_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(tone(seconds, rate, amplitude).tobytes())
    return buf.getvalue()


def make_webm(seconds: float = 2.0, amplitude: float = 0.3, samples: np.ndarray | None = None) -> bytes:
    """webm/opus, as Chrome's MediaRecorder produces. `samples`: 48 kHz int16 mono to encode instead of a tone."""
    buf = io.BytesIO()
    with av.open(buf, "w", format="webm") as c:
        s = c.add_stream("libopus", rate=48_000)
        s.layout = "mono"
        pcm = samples if samples is not None else tone(seconds, 48_000, amplitude)
        f = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        f.sample_rate, f.pts = 48_000, 0
        for p in s.encode(f):
            c.mux(p)
        for p in s.encode(None):
            c.mux(p)
    return buf.getvalue()


def speech_sample_webm() -> bytes:
    """The bundled 11 s speech sample (public-domain JFK clip) re-encoded as browser-style webm/opus."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "app" / "speech" / "data" / "jfk.flac"
    with av.open(str(src)) as c:
        res = av.AudioResampler(format="s16", layout="mono", rate=48_000)
        chunks = [o.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for o in res.resample(fr)]
        chunks += [o.to_ndarray().reshape(-1) for o in res.resample(None)]
    return make_webm(samples=np.concatenate(chunks).astype(np.int16))
