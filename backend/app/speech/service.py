"""Recorded answers ("takes"): store, transcribe, analyse, attach to an answer, clean up.

A take is one recording of the current question. The candidate reviews its transcript and submits it as the answer
(or records again, up to `max_takes_per_question`). Takes that are never submitted are deleted once the question
is answered or the interview ends, so only the submitted recording of each answer is kept.
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from bson import ObjectId

from app.core.config import get_settings
from app.db.mongo import get_db
from app.interview.engine import InterviewError
from app.speech import metrics
from app.speech.audio import AudioError, load_upload
from app.speech.stt import STTError, get_transcriber
from app.storage import get_storage

logger = logging.getLogger("smarthire.speech")


def _current_question(session: dict, question_idx: int) -> dict:
    if session["status"] != "active":
        raise InterviewError("This interview has already finished.", 409)
    qs = session["questions"]
    if question_idx != len(qs) - 1 or qs[question_idx]["answer"] is not None:
        raise InterviewError("That question has already been answered.", 409)
    return qs[question_idx]


async def create_take(user: dict, session: dict, question_idx: int, data: bytes) -> dict:
    s = get_settings()
    _current_question(session, question_idx)
    transcriber = get_transcriber()
    if transcriber is None:
        raise InterviewError("Voice answers are switched off on this server. Please type your answer.", 503)
    db = get_db()
    used = await db.speech_takes.count_documents({"interview_id": session["_id"], "question_idx": question_idx})
    if used >= s.max_takes_per_question:
        raise InterviewError(f"You can record up to {s.max_takes_per_question} takes per question. Submit one of "
                             "them or type your answer.", 409)

    language = session["config"]["language"]
    audio, ext, ctype = await asyncio.to_thread(
        load_upload, data, s.max_audio_mb * 1024 * 1024, s.answer_max_seconds + 5
    )
    try:
        tr = await transcriber.transcribe(audio, language)
    except STTError as e:
        raise InterviewError(str(e), 503) from None
    if not tr.words:
        raise AudioError("We couldn't make out any words. Please speak a little closer to the microphone and "
                         "record again.")

    key = f"audio/{user['_id']}/{session['_id']}/{uuid.uuid4().hex}.{ext}"
    await get_storage().save(key, data, ctype)
    doc = {
        "user_id": user["_id"],
        "interview_id": session["_id"],
        "question_idx": question_idx,
        "audio_key": key,
        "content_type": ctype,
        "size_bytes": len(data),
        "duration_s": tr.duration_s,
        "language": language,
        "stt": tr.engine,
        "transcript": tr.text,
        "words": tr.words_dicts(),
        "metrics": metrics.analyse(tr.words_dicts(), language, tr.duration_s),
        "processing_ms": tr.processing_ms,
        "used": False,
        "created_at": datetime.now(UTC),
    }
    res = await db.speech_takes.insert_one(doc)
    doc["_id"] = res.inserted_id
    doc["takes_left"] = s.max_takes_per_question - used - 1
    return doc


async def speech_for_answer(session: dict, question_idx: int, take_id: str, final_text: str) -> dict:
    """Validate a take for this answer and build the answer's `speech` subdocument (read-only)."""
    take = None
    if ObjectId.is_valid(take_id):
        take = await get_db().speech_takes.find_one({
            "_id": ObjectId(take_id), "interview_id": session["_id"], "user_id": session["user_id"],
            "question_idx": question_idx, "used": False,
        })
    if take is None:
        raise InterviewError("That recording doesn't belong to this question. Please record your answer again.")
    edit_wer = metrics.wer(take["transcript"], final_text, take["language"])
    return {
        "take_id": take["_id"],
        "transcript_raw": take["transcript"],
        "edited": edit_wer > 0,
        "edit_wer": edit_wer,
        "duration_s": take["duration_s"],
        "metrics": take["metrics"],
        "stt": take["stt"],
    }


async def finalise_question(session_id: ObjectId, question_idx: int, used_take_id: ObjectId | None) -> None:
    """After a question is answered/skipped: mark the submitted take used, delete every other take of it."""
    db = get_db()
    if used_take_id is not None:
        await db.speech_takes.update_one({"_id": used_take_id}, {"$set": {"used": True}})
    query = {"interview_id": session_id, "question_idx": question_idx, "_id": {"$ne": used_take_id}}
    await _delete_takes(query)


async def delete_interview_takes(session_id: ObjectId) -> int:
    return await _delete_takes({"interview_id": session_id})


async def delete_unused_takes(session_id: ObjectId) -> int:
    return await _delete_takes({"interview_id": session_id, "used": False})


async def _delete_takes(query: dict) -> int:
    db = get_db()
    storage = get_storage()
    takes = await db.speech_takes.find(query, {"audio_key": 1}).to_list(None)
    for t in takes:
        try:
            await storage.delete(t["audio_key"])
        except Exception:  # noqa: BLE001 - a missing file must not block cleanup of the rest
            logger.warning("Could not delete recording %s", t["audio_key"])
    if takes:
        await db.speech_takes.delete_many({"_id": {"$in": [t["_id"] for t in takes]}})
    return len(takes)


async def answer_audio(session: dict, question_idx: int) -> tuple[bytes, str]:
    qs = session["questions"]
    if not 0 <= question_idx < len(qs):
        raise InterviewError("Question not found.", 404)
    speech = (qs[question_idx].get("answer") or {}).get("speech")
    take = await get_db().speech_takes.find_one({"_id": speech["take_id"]}) if speech else None
    if take is None:
        raise InterviewError("This answer has no recording.", 404)
    return await get_storage().open(take["audio_key"]), take["content_type"]
