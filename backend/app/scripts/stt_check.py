"""Check speech recognition on this machine: detected device, chosen model, and a timed transcription.

    uv run python -m app.scripts.stt_check              # bundled 11 s English sample
    uv run python -m app.scripts.stt_check my.webm ur   # your own recording, in Urdu

Run this first on a new machine (e.g. after `uv sync --extra gpu` on the GPU box).
"""

import asyncio
import sys
import time
from pathlib import Path

from app.core.config import get_settings
from app.speech.audio import decode
from app.speech.stt import STTError, WhisperTranscriber, cuda_available

SAMPLE = Path(__file__).resolve().parents[1] / "speech" / "data" / "jfk.flac"


async def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLE
    lang = sys.argv[2] if len(sys.argv) > 2 else "en"
    s = get_settings()
    print(f"CUDA GPU visible to CTranslate2: {cuda_available()}")
    print(f"Requested: model={s.whisper_model} device={s.whisper_device} compute={s.whisper_compute_type} "
          f"beam={s.whisper_beam_size}")
    t = WhisperTranscriber(s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_beam_size,
                           download_root=str(s.whisper_model_dir) if s.whisper_model_dir else None)
    t0 = time.perf_counter()
    try:
        await asyncio.to_thread(t.load)
    except STTError as e:
        print(f"FAILED to load Whisper: {e} ({t.status().get('error')})")
        return 1
    print(f"Loaded in {time.perf_counter() - t0:.1f}s (first run downloads the model): {t.status()}")
    audio = decode(path.read_bytes(), max_seconds=3600)
    res = await t.transcribe(audio, lang)
    rtf = res.processing_ms / 1000 / res.duration_s
    print(f"\nAudio: {res.duration_s:.1f}s  ·  transcribed in {res.processing_ms / 1000:.1f}s  ·  real-time factor "
          f"{rtf:.2f} (lower is faster; 0.5 = twice as fast as real time)")
    print(f"Transcript: {res.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
