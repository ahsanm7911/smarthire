"""Speech-to-text with local faster-whisper.

The same code runs on a CPU-only laptop and on a CUDA GPU machine: with the "auto" settings the device is
detected at load time and the model / precision / beam size follow it (CPU → small, int8, beam 1;
CUDA → large-v3-turbo, float16, beam 5). If CUDA is present but unusable (e.g. cuDNN/cuBLAS missing), the
model falls back to CPU with a warning instead of failing interviews.
"""

import asyncio
import logging
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Literal, Protocol

import numpy as np

logger = logging.getLogger("smarthire.stt")

SAMPLE_RATE = 16_000
Language = Literal["en", "ur"]

# Whisper tends to "clean up" disfluencies. Priming it with a disfluent prompt makes it keep fillers, which the
# fluency metrics need. (Prompts are style hints only; they are never part of the transcript.)
DISFLUENT_PROMPT: dict[str, str] = {
    "en": "Umm, let me think, uh... so, like, I mean, I was, uh, working on the, um, backend.",
    "ur": "اممم، میرا خیال ہے کہ، یعنی، ہاں تو، میں نے، اں، backend پر کام کیا۔",
}

AUTO = {
    "cpu": {"model": "small", "compute_type": "int8", "beam_size": 1},
    "cuda": {"model": "large-v3-turbo", "compute_type": "float16", "beam_size": 5},
}


@dataclass
class Word:
    w: str
    start: float
    end: float
    prob: float


@dataclass
class Transcript:
    text: str
    words: list[Word]
    language: str
    duration_s: float
    processing_ms: int
    engine: dict = field(default_factory=dict)  # {"model", "device", "compute_type", "beam_size"}

    def words_dicts(self) -> list[dict]:
        return [asdict(w) for w in self.words]


class STTError(Exception):
    """Transcription unavailable (model failed to load / run). Maps to 503."""


class Transcriber(Protocol):
    async def transcribe(self, audio: np.ndarray, language: Language) -> Transcript: ...

    def status(self) -> dict: ...


_dll_dirs: list = []  # keep the add_dll_directory handles alive for the life of the process


def _register_cuda_dlls() -> None:
    """On Windows, make the pip-installed CUDA libraries (`--extra gpu`) loadable by CTranslate2.

    Linux finds them through LD_LIBRARY_PATH (set by ./start); Windows ignores that and, since Python 3.8, PATH
    too, so the nvidia/*/bin folders must be registered explicitly. No-op elsewhere or without the gpu extra.
    """
    if sys.platform != "win32" or _dll_dirs:
        return
    try:
        import nvidia
    except ImportError:
        return
    for root in nvidia.__path__:
        for pkg in ("cublas", "cudnn", "cuda_nvrtc"):
            path = os.path.join(root, pkg, "bin")
            if os.path.isdir(path):
                _dll_dirs.append(os.add_dll_directory(path))
                # CTranslate2 loads cuBLAS/cuDNN with a plain LoadLibrary, which still honours PATH.
                os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")


def cuda_available() -> bool:
    _register_cuda_dlls()
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001 - any import/driver problem means "no usable GPU"
        return False


class WhisperTranscriber:
    def __init__(self, model: str = "auto", device: str = "auto", compute_type: str = "auto",
                 beam_size: int | str = "auto", concurrency: int = 1, download_root: str | None = None):
        self._req = {"model": model, "device": device, "compute_type": compute_type, "beam_size": beam_size}
        self._download_root = download_root
        self._model = None
        self._engine: dict = {}
        self._load_lock = threading.Lock()
        self._load_error: str | None = None
        self._sem = asyncio.Semaphore(concurrency)

    # ----------------------------------------------------------------------------- loading

    def _resolve(self, device: str) -> dict:
        auto = AUTO[device]
        r = self._req
        return {
            "device": device,
            "model": auto["model"] if r["model"] == "auto" else r["model"],
            "compute_type": auto["compute_type"] if r["compute_type"] == "auto" else r["compute_type"],
            "beam_size": auto["beam_size"] if r["beam_size"] == "auto" else int(r["beam_size"]),
        }

    def _try_load(self, engine: dict):
        _register_cuda_dlls()
        from faster_whisper import WhisperModel

        model = WhisperModel(engine["model"], device=engine["device"], compute_type=engine["compute_type"],
                             download_root=self._download_root)
        # Missing CUDA libraries only surface on the first forward pass, so run one now (1 s of silence, no VAD).
        list(model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="en", beam_size=1,
                              vad_filter=False)[0])
        return model

    def load(self) -> None:
        """Load the model (blocking; idempotent). Called lazily or from a startup thread."""
        if self._model is not None:
            return
        with self._load_lock:
            if self._model is not None:
                return
            wanted = self._req["device"]
            device = ("cuda" if cuda_available() else "cpu") if wanted == "auto" else wanted
            engine = self._resolve(device)
            t0 = time.perf_counter()
            try:
                self._model = self._try_load(engine)
            except Exception as e:  # noqa: BLE001
                if device != "cuda":
                    self._load_error = f"{type(e).__name__}: {e}"[:300]
                    logger.error("Whisper failed to load on CPU: %s", self._load_error)
                    raise STTError("Speech recognition is unavailable right now.") from e
                logger.warning(
                    "Whisper could not use the GPU (%s: %s). Falling back to CPU; install the CUDA 12 cuBLAS/cuDNN 9 "
                    "libraries (`uv sync --extra gpu`) to use it.", type(e).__name__, str(e)[:200])
                engine = self._resolve("cpu")
                try:
                    self._model = self._try_load(engine)
                except Exception as e2:  # noqa: BLE001
                    self._load_error = f"{type(e2).__name__}: {e2}"[:300]
                    raise STTError("Speech recognition is unavailable right now.") from e2
            self._engine = engine
            self._load_error = None
            logger.info("Whisper ready: %s on %s (%s, beam %d) in %.1fs", engine["model"], engine["device"],
                        engine["compute_type"], engine["beam_size"], time.perf_counter() - t0)

    # ----------------------------------------------------------------------------- transcription

    def _transcribe_sync(self, audio: np.ndarray, language: Language) -> Transcript:
        self.load()
        t0 = time.perf_counter()
        segments, _info = self._model.transcribe(
            audio,
            language=language,
            beam_size=self._engine["beam_size"],
            word_timestamps=True,
            vad_filter=True,  # timestamps are mapped back to the original timeline, so pauses are preserved
            condition_on_previous_text=False,
            initial_prompt=DISFLUENT_PROMPT.get(language),
        )
        words: list[Word] = []
        texts: list[str] = []
        for seg in segments:
            texts.append(seg.text.strip())
            for w in seg.words or []:
                if w.word.strip():
                    words.append(Word(w.word.strip(), round(w.start, 2), round(w.end, 2), round(w.probability, 3)))
        return Transcript(
            text=" ".join(t for t in texts if t).strip(),
            words=words,
            language=language,
            duration_s=round(len(audio) / SAMPLE_RATE, 2),
            processing_ms=int((time.perf_counter() - t0) * 1000),
            engine=dict(self._engine),
        )

    async def transcribe(self, audio: np.ndarray, language: Language) -> Transcript:
        async with self._sem:
            try:
                return await asyncio.to_thread(self._transcribe_sync, audio, language)
            except STTError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.exception("Whisper transcription failed")
                raise STTError("Speech recognition failed. Please try again or type your answer.") from e

    def status(self) -> dict:
        return {"provider": "whisper", "loaded": self._model is not None, **self._engine,
                **({"requested": self._req} if self._model is None else {}),
                **({"error": self._load_error} if self._load_error else {})}


class FakeTranscriber:
    """Deterministic stand-in: returns `text` with evenly spaced word timings (tests, STT_PROVIDER=fake)."""

    def __init__(self, text: str = "Um, I built the backend with FastAPI and, uh, MongoDB for my final year project.",
                 seconds_per_word: float = 0.4, fail: bool = False):
        self.text = text
        self.spw = seconds_per_word
        self.fail = fail
        self.calls = 0

    async def transcribe(self, audio: np.ndarray, language: Language) -> Transcript:
        self.calls += 1
        if self.fail:
            raise STTError("Speech recognition is unavailable right now.")
        words, t = [], 0.3
        for tok in self.text.split():
            words.append(Word(tok, round(t, 2), round(t + self.spw * 0.8, 2), 0.9))
            t += self.spw
        return Transcript(self.text, words, language, round(len(audio) / SAMPLE_RATE, 2), 5,
                          {"model": "fake", "device": "cpu", "compute_type": "none", "beam_size": 0})

    def status(self) -> dict:
        return {"provider": "fake", "loaded": True}


# ----------------------------------------------------------------------------- singleton

_transcriber: Transcriber | None = None
_initialised = False


def get_transcriber() -> Transcriber | None:
    """The configured transcriber, or None when voice answers are switched off (STT_PROVIDER=none)."""
    global _transcriber, _initialised
    if not _initialised:
        from app.core.config import get_settings

        s = get_settings()
        if s.stt_provider == "fake":
            _transcriber = FakeTranscriber()
        elif s.stt_provider == "whisper":
            _transcriber = WhisperTranscriber(
                s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_beam_size,
                s.whisper_concurrency, str(s.whisper_model_dir) if s.whisper_model_dir else None,
            )
        else:
            _transcriber = None
        _initialised = True
    return _transcriber


def set_transcriber(t: Transcriber | None) -> None:
    """Override the transcriber (tests)."""
    global _transcriber, _initialised
    _transcriber, _initialised = t, True


def stt_status() -> dict:
    t = get_transcriber()
    return t.status() if t else {"provider": "none", "loaded": False}
