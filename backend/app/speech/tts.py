"""Text-to-speech fallback with ElevenLabs.

Questions are normally read aloud by the candidate's browser (free, instant). Some browsers have no voice for the
interview language, e.g. Chrome has no Urdu voice; then the frontend asks the server for audio, which comes from
here. Only text the server already knows (interview questions, a fixed greeting) is synthesised, so the API key
cannot be used as a general-purpose TTS proxy.

Audio is cached in storage under a hash of (model, voice, language, text): replays, reloads and the same question
in another interview cost no extra ElevenLabs credits.
"""

import hashlib
import logging
import time
from typing import Literal

import httpx

from app.storage import StorageError, get_storage

logger = logging.getLogger("smarthire.tts")

Language = Literal["en", "ur"]
OUTPUT_FORMAT = "mp3_44100_128"
CONTENT_TYPE = "audio/mpeg"
MAX_CHARS = 2000  # questions are far shorter; a guard against runaway credit use

SAMPLE_TEXT: dict[str, str] = {
    "en": "Hello! I'll be your interviewer today. Let's begin when you're ready.",
    "ur": "السلام علیکم! میں آج آپ کا انٹرویو لوں گا۔ جب آپ تیار ہوں تو شروع کرتے ہیں۔",
}


class TTSError(Exception):
    """A user-presentable reason the interviewer's voice is unavailable right now."""


class PaidPlanRequired(TTSError):
    """HTTP 402: e.g. a Voice Library voice on the free plan."""


class ElevenLabsTTS:
    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model: str = "eleven_v4_turbo",
        base_url: str = "https://api.elevenlabs.io",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
        fallback_voice_id: str | None = None,
    ):
        self._key = api_key
        self.voice_id = voice_id  # the voice currently in use (switches to the fallback after a 402)
        self.model = model
        self._base = base_url.rstrip("/")
        fb = (fallback_voice_id or "").strip()
        self._fallback = fb if fb and fb != voice_id else None
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._client.aclose()

    def cache_key(self, text: str, language: Language) -> str:
        h = hashlib.sha256(f"{self.model}|{self.voice_id}|{language}|{text}".encode()).hexdigest()
        return f"tts/{h}.mp3"

    async def speech(self, text: str, language: Language) -> bytes:
        """MP3 audio for `text`, from the cache when it was synthesised before."""
        text = text.strip()
        if not text:
            raise TTSError("There is nothing to read aloud.")
        if len(text) > MAX_CHARS:
            raise TTSError("This text is too long to read aloud.")
        storage = get_storage()
        key = self.cache_key(text, language)
        try:
            if await storage.exists(key):
                return await storage.open(key)
        except StorageError:
            pass  # a broken cache entry is just re-generated
        try:
            audio = await self._synthesize(text, language, self.voice_id)
        except PaidPlanRequired:
            if not self._fallback:
                raise
            logger.warning("ElevenLabs voice %s needs a paid plan; using premade fallback voice %s",
                           self.voice_id, self._fallback)
            self.voice_id, self._fallback = self._fallback, None
            return await self.speech(text, language)  # cache lookup / synthesis with the fallback voice
        try:
            await storage.save(key, audio, CONTENT_TYPE)
        except StorageError:
            logger.warning("Could not cache TTS audio %s", key)
        return audio

    async def _synthesize(self, text: str, language: Language, voice_id: str) -> bytes:
        start = time.perf_counter()
        try:
            r = await self._client.post(
                f"{self._base}/v1/text-to-speech/{voice_id}",
                params={"output_format": OUTPUT_FORMAT},
                json={"text": text, "model_id": self.model, "language_code": language},
                headers={"xi-api-key": self._key, "Accept": CONTENT_TYPE},
            )
        except httpx.TimeoutException:
            raise TTSError("The interviewer's voice took too long to load. Please press Replay.") from None
        except httpx.HTTPError as e:
            logger.warning("ElevenLabs connection error: %s", type(e).__name__)
            raise TTSError("Could not reach the voice service. The question is shown as text.") from None

        if r.status_code >= 400:
            detail = r.text[:300]
            logger.warning("ElevenLabs HTTP %s: %s", r.status_code, detail)
            if r.status_code == 401:
                raise TTSError("The voice service rejected the server's API key.")
            if r.status_code == 402:  # e.g. a Voice Library voice on the free plan, or a paid-only model
                raise PaidPlanRequired("The voice service needs a paid plan for this voice. The question is shown as text.")
            if r.status_code == 429 or "quota" in detail.lower():
                raise TTSError("The voice service is busy or out of credits. The question is shown as text.")
            raise TTSError("The voice service could not read this question aloud.")
        if not r.content or not r.headers.get("content-type", "").startswith("audio/"):
            raise TTSError("The voice service returned no audio.")
        logger.info("ElevenLabs TTS %d chars (%s) in %d ms", len(text), language,
                    int((time.perf_counter() - start) * 1000))
        return r.content


# ----------------------------------------------------------------------------- singleton

_tts: ElevenLabsTTS | None = None
_initialised = False


def get_tts() -> ElevenLabsTTS | None:
    """The configured TTS client, or None when server-side speech is off (no key / voice, or TTS_PROVIDER=none)."""
    global _tts, _initialised
    if not _initialised:
        from app.core.config import get_settings

        s = get_settings()
        if s.tts_provider == "elevenlabs" and s.elevenlabs_api_key and s.elevenlabs_voice_id:
            _tts = ElevenLabsTTS(
                s.elevenlabs_api_key.get_secret_value(), s.elevenlabs_voice_id.strip(), s.elevenlabs_model,
                s.elevenlabs_base_url, s.tts_timeout_s, fallback_voice_id=s.elevenlabs_fallback_voice_id,
            )
        else:
            _tts = None
        _initialised = True
    return _tts


def set_tts(t: ElevenLabsTTS | None) -> None:
    """Override the TTS client (tests)."""
    global _tts, _initialised
    _tts, _initialised = t, True
