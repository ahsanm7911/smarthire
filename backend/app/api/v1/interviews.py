import jwt
from bson import ObjectId
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile, status
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.deps import CurrentUser
from app.core.rate_limit import limiter
from app.core.security import decode_access_token
from app.db.mongo import get_db
from app.interview import engine
from app.interview.engine import InterviewError
from app.models.interview import (
    AnswerIn,
    InterviewCreate,
    InterviewOut,
    InterviewSummaryOut,
    QuestionOut,
    SpeechTakeOut,
    VisionWindowIn,
)
from app.speech import service as speech
from app.speech.audio import AudioError
from app.speech.stt import get_transcriber
from app.speech.tts import CONTENT_TYPE as TTS_CONTENT_TYPE
from app.speech.tts import SAMPLE_TEXT, TTSError, get_tts
from app.storage import StorageError
from app.vision import service as vision
from app.vision.emotion import VisionError, get_emotion_model

router = APIRouter(prefix="/interviews", tags=["interviews"])

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Interview not found")


def _user_key(request: Request) -> str:
    """Rate-limit per user (token rotation must not reset the limit); unauthenticated calls fall back to IP."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            return "user:" + decode_access_token(auth[7:].strip())["sub"]
        except jwt.PyJWTError:
            pass
    return request.client.host if request.client else "anon"


async def _owned(user: dict, interview_id: str) -> dict:
    if not ObjectId.is_valid(interview_id):
        raise _NOT_FOUND
    doc = await get_db().interviews.find_one({"_id": ObjectId(interview_id), "user_id": user["_id"]})
    if doc is None:
        raise _NOT_FOUND
    return doc


def _http(e: InterviewError) -> HTTPException:
    return HTTPException(e.status, str(e))


@router.post("", response_model=InterviewOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().interview_rate_limit, key_func=_user_key)
async def start_interview(request: Request, response: Response, body: InterviewCreate, user: CurrentUser) -> InterviewOut:
    try:
        doc = await engine.start_session(user, body)
    except InterviewError as e:
        raise _http(e)
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Another interview was started at the same time.")
    return InterviewOut.from_doc(doc)


@router.get("", response_model=list[InterviewSummaryOut])
async def list_interviews(user: CurrentUser) -> list[InterviewSummaryOut]:
    cursor = get_db().interviews.find({"user_id": user["_id"]}).sort("created_at", -1).limit(100)
    return [InterviewSummaryOut.from_doc(d) for d in await cursor.to_list(100)]


@router.get("/active", response_model=InterviewOut | None)
async def active_interview(user: CurrentUser) -> InterviewOut | None:
    doc = await get_db().interviews.find_one({"user_id": user["_id"], "status": "active"})
    return InterviewOut.from_doc(doc) if doc else None


@router.get("/speech-config")
async def speech_config(user: CurrentUser) -> dict:
    """Whether spoken answers are available, and the recording limits (declared before /{interview_id})."""
    s = get_settings()
    return {"enabled": get_transcriber() is not None, "max_seconds": s.answer_max_seconds,
            "max_takes": s.max_takes_per_question, "max_mb": s.max_audio_mb, "tts": get_tts() is not None,
            "vision": get_emotion_model() is not None}


async def _speak(text: str, language: str) -> Response:
    tts = get_tts()
    if tts is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Server voice is not configured.")
    try:
        audio = await tts.speech(text, language)  # type: ignore[arg-type]
    except TTSError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    return Response(content=audio, media_type=TTS_CONTENT_TYPE, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/tts-sample")
@limiter.limit(get_settings().tts_rate_limit, key_func=_user_key)
async def tts_sample(request: Request, response: Response, user: CurrentUser,
                     language: Literal["en", "ur"] = "en") -> Response:
    """The interviewer's greeting, for the speaker check before an interview (server voice fallback)."""
    return await _speak(SAMPLE_TEXT[language], language)


@router.get("/{interview_id}", response_model=InterviewOut)
async def get_interview(interview_id: str, user: CurrentUser) -> InterviewOut:
    return InterviewOut.from_doc(await _owned(user, interview_id))


@router.get("/{interview_id}/questions", response_model=list[QuestionOut])
async def interview_questions(interview_id: str, user: CurrentUser) -> list[QuestionOut]:
    """Ordered questions asked so far (hand-off for voice delivery in Module 4)."""
    return InterviewOut.from_doc(await _owned(user, interview_id)).questions


@router.post("/{interview_id}/answers", response_model=InterviewOut)
async def answer(interview_id: str, body: AnswerIn, user: CurrentUser) -> InterviewOut:
    doc = await _owned(user, interview_id)
    try:
        doc = await engine.submit_answer(doc, body.question_idx, body.text, body.skipped, body.speech_take_id)
    except InterviewError as e:
        raise _http(e)
    return InterviewOut.from_doc(doc)


@router.post("/{interview_id}/end", response_model=InterviewOut)
async def end_interview(interview_id: str, user: CurrentUser) -> InterviewOut:
    doc = await _owned(user, interview_id)
    try:
        doc = await engine.end_session(doc)
    except InterviewError as e:
        raise _http(e)
    return InterviewOut.from_doc(doc)


# ----------------------------------------------------------------------------- voice answers (Module 4)


@router.post("/{interview_id}/questions/{question_idx}/speech", response_model=SpeechTakeOut,
             status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().speech_rate_limit, key_func=_user_key)
async def record_answer(request: Request, response: Response, interview_id: str, question_idx: int,
                        audio: UploadFile, user: CurrentUser) -> SpeechTakeOut:
    """Upload a recorded answer for the current question → transcript to review before submitting it."""
    doc = await _owned(user, interview_id)
    max_bytes = get_settings().max_audio_mb * 1024 * 1024
    data = await audio.read(max_bytes + 1)  # never read more than the limit into memory
    try:
        take = await speech.create_take(user, doc, question_idx, data)
    except InterviewError as e:
        raise _http(e)
    except AudioError as e:
        raise HTTPException(e.status, str(e))
    return SpeechTakeOut(take_id=str(take["_id"]), transcript=take["transcript"], duration_s=take["duration_s"],
                         processing_ms=take["processing_ms"], takes_left=take["takes_left"])


@router.post("/{interview_id}/questions/{question_idx}/vision", status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().vision_rate_limit, key_func=_user_key)
async def vision_window(request: Request, response: Response, interview_id: str, question_idx: int,
                        body: VisionWindowIn, user: CurrentUser) -> dict:
    """~2 s of webcam metrics + face crops for the current question (facial analysis, Module 5)."""
    doc = await _owned(user, interview_id)
    try:
        return await vision.add_window(user, doc, question_idx, body)
    except InterviewError as e:
        raise _http(e)
    except VisionError as e:
        raise HTTPException(e.status, str(e))


@router.get("/{interview_id}/questions/{question_idx}/tts")
@limiter.limit(get_settings().tts_rate_limit, key_func=_user_key)
async def question_tts(request: Request, response: Response, interview_id: str, question_idx: int,
                       user: CurrentUser) -> Response:
    """A question read aloud by the server voice (for browsers without a voice for the interview language)."""
    doc = await _owned(user, interview_id)
    qs = doc["questions"]
    if not 0 <= question_idx < len(qs):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    return await _speak(qs[question_idx]["text"], doc["config"]["language"])


@router.get("/{interview_id}/questions/{question_idx}/audio")
async def answer_audio(interview_id: str, question_idx: int, user: CurrentUser) -> Response:
    """The recording submitted as the answer to a question (owner only)."""
    doc = await _owned(user, interview_id)
    try:
        data, content_type = await speech.answer_audio(doc, question_idx)
    except InterviewError as e:
        raise _http(e)
    except StorageError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recording not found")
    return Response(content=data, media_type=content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.delete("/{interview_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_interview(interview_id: str, user: CurrentUser) -> Response:
    """Delete an interview with all its recordings."""
    doc = await _owned(user, interview_id)
    await speech.delete_interview_takes(doc["_id"])
    await vision.delete_interview_windows(doc["_id"])
    await get_db().interviews.delete_one({"_id": doc["_id"], "user_id": user["_id"]})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
