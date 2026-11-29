"""7-class facial emotion recognition on face crops sent by the browser (DeepFace + OpenCV).

The browser already located the face with MediaPipe, so crops are classified directly (`detector_backend="skip"`):
the server does one small CNN pass per crop, a few milliseconds on CPU. The model weights download to ~/.deepface on
first use.
"""

import asyncio
import base64
import binascii
import logging
import threading
import time
from typing import Protocol

import numpy as np

from app.vision.metrics import EMOTIONS

logger = logging.getLogger("smarthire.vision")


class VisionError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def decode_crop(b64: str, max_bytes: int) -> np.ndarray:
    """base64 JPEG/PNG → BGR image. Rejects anything that isn't a small, valid image."""
    import cv2

    if b64.startswith("data:"):
        b64 = b64.split(",", 1)[-1]
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise VisionError("A face image was not valid base64.") from None
    if len(raw) > max_bytes:
        raise VisionError("A face image is too large.", 413)
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None or min(img.shape[:2]) < 24 or max(img.shape[:2]) > 512:
        raise VisionError("A face image could not be read.")
    return img


class EmotionModel(Protocol):
    name: str

    async def classify(self, crops: list[np.ndarray]) -> list[dict[str, float]]: ...

    def status(self) -> dict: ...


class DeepFaceEmotion:
    name = "deepface"

    def __init__(self, concurrency: int = 1):
        self._sem = asyncio.Semaphore(concurrency)
        self._lock = threading.Lock()
        self._ready = False
        self._error: str | None = None
        self.load_ms: int | None = None

    def load(self) -> None:
        """Import TensorFlow/DeepFace and build the emotion model (slow: run once, in a thread)."""
        with self._lock:
            if self._ready:
                return
            start = time.perf_counter()
            try:
                self._classify_sync([np.full((96, 96, 3), 128, np.uint8)])  # warm-up builds and caches the model
            except Exception as e:  # noqa: BLE001
                self._error = f"{type(e).__name__}: {e}"[:300]
                logger.exception("DeepFace emotion model failed to load")
                raise
            self._ready, self._error = True, None
            self.load_ms = int((time.perf_counter() - start) * 1000)
            logger.info("DeepFace emotion model ready in %d ms", self.load_ms)

    def _classify_sync(self, crops: list[np.ndarray]) -> list[dict[str, float]]:
        from deepface import DeepFace

        out = []
        for img in crops:
            res = DeepFace.analyze(img, actions=["emotion"], detector_backend="skip", enforce_detection=False,
                                   silent=True)
            emo = (res[0] if isinstance(res, list) else res)["emotion"]
            total = sum(float(v) for v in emo.values()) or 1.0
            out.append({e: round(float(emo.get(e, 0.0)) / total, 4) for e in EMOTIONS})
        return out

    async def classify(self, crops: list[np.ndarray]) -> list[dict[str, float]]:
        if not crops:
            return []
        async with self._sem:
            if not self._ready:
                await asyncio.to_thread(self.load)
            return await asyncio.to_thread(self._classify_sync, crops)

    def status(self) -> dict:
        return {"provider": self.name, "loaded": self._ready, "load_ms": self.load_ms, "error": self._error}


class FakeEmotion:
    """Canned distribution (tests / development without TensorFlow)."""

    name = "fake"

    def __init__(self, dist: dict[str, float] | None = None):
        self.dist = dist or {"neutral": 0.6, "happy": 0.25, "fear": 0.1, "sad": 0.05}
        self.calls = 0

    async def classify(self, crops: list[np.ndarray]) -> list[dict[str, float]]:
        self.calls += len(crops)
        return [{e: self.dist.get(e, 0.0) for e in EMOTIONS} for _ in crops]

    def status(self) -> dict:
        return {"provider": self.name, "loaded": True}


# ----------------------------------------------------------------------------- singleton

_model: EmotionModel | None = None
_initialised = False


def get_emotion_model() -> EmotionModel | None:
    """The configured emotion model, or None when facial analysis is off (VISION_PROVIDER=none)."""
    global _model, _initialised
    if not _initialised:
        from app.core.config import get_settings

        s = get_settings()
        if s.vision_provider == "deepface":
            _model = DeepFaceEmotion(s.vision_concurrency)
        elif s.vision_provider == "fake":
            _model = FakeEmotion()
        else:
            _model = None
        _initialised = True
    return _model


def set_emotion_model(m: EmotionModel | None) -> None:
    """Override the emotion model (tests)."""
    global _model, _initialised
    _model, _initialised = m, True


def vision_status() -> dict:
    m = get_emotion_model()
    return m.status() if m else {"provider": "none", "loaded": False}
