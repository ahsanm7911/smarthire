import asyncio
import logging
import sys
from contextlib import asynccontextmanager

# On Windows, stdout/stderr default to the ANSI code page (cp1252) when piped (e.g. by ./start), and libraries
# that print emoji (DeepFace's logger) then crash with UnicodeEncodeError. Always write UTF-8.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower().replace("-", "") != "utf8":
        _stream.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.db import mongo
from app.interview import bank
from app.llm import llm_status
from app.resume_parser.extractors.skills import taxonomy
from app.resume_parser.nlp import warmup
from app.speech.stt import WhisperTranscriber, get_transcriber, stt_status
from app.speech.tts import get_tts
from app.vision.emotion import DeepFaceEmotion, get_emotion_model, vision_status

logger = logging.getLogger("smarthire")


def warm_up_parser() -> None:
    taxonomy()
    warmup()


def _preload_stt() -> asyncio.Task | None:
    """Load Whisper in the background so the first spoken answer isn't slow (and the model downloads early)."""
    t = get_transcriber()
    if not isinstance(t, WhisperTranscriber) or not get_settings().whisper_preload:
        return None

    async def run():
        try:
            await asyncio.to_thread(t.load)
        except Exception:  # noqa: BLE001 - logged by the transcriber; voice answers report it when used
            pass

    return asyncio.create_task(run())


def _preload_vision() -> asyncio.Task | None:
    """Load TensorFlow + the DeepFace emotion model in the background (and download its weights early)."""
    m = get_emotion_model()
    if not isinstance(m, DeepFaceEmotion) or not get_settings().vision_preload:
        return None

    async def run():
        try:
            await asyncio.to_thread(m.load)
        except Exception:  # noqa: BLE001 - logged by the model; windows are still stored without emotions
            pass

    return asyncio.create_task(run())


@asynccontextmanager
async def lifespan(app: FastAPI):
    await mongo.connect()
    # Load the NLP model and skills taxonomy up front so the first upload isn't slow.
    await asyncio.to_thread(warm_up_parser)
    # Curated interview questions (fallback when the LLM is unavailable); no-op once seeded.
    if added := await bank.seed():
        logger.info("Seeded %d interview questions", added)
    logger.info("Interview LLM: %s", llm_status())
    tts = get_tts()
    logger.info("TTS fallback: %s", f"elevenlabs ({tts.model})" if tts else "off (browser voices only)")
    preloads = [t for t in (_preload_stt(), _preload_vision()) if t is not None]
    yield
    for t in preloads:
        if not t.done():
            t.cancel()
    if tts is not None:
        await tts.aclose()
    await mongo.close()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if s.environment == "production" else "/docs",
        redoc_url=None,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Log details server-side, never leak stack traces to clients.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=()")
        if s.environment == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(api_router)

    @app.get("/health", tags=["health"])
    async def health() -> dict:
        db_ok = await mongo.ping()
        return {"status": "ok" if db_ok else "degraded", "database": db_ok, "speech_to_text": stt_status(),
                "facial_analysis": vision_status()}

    return app


app = create_app()
