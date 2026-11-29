"""Webcam windows: validate, classify the face crops, store the numbers, aggregate per answered question.

Images are never stored: the crops are classified in memory and dropped; only the numbers (counts, emotion
probabilities) are kept in `vision_windows`, and they are deleted with the interview.
"""

import logging
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db.mongo import get_db
from app.interview.engine import InterviewError
from app.vision import metrics
from app.vision.emotion import VisionError, decode_crop, get_emotion_model

logger = logging.getLogger("smarthire.vision")


def _check_current(session: dict, question_idx: int) -> None:
    if session["status"] != "active":
        raise InterviewError("This interview has already finished.", 409)
    qs = session["questions"]
    if question_idx != len(qs) - 1 or qs[question_idx]["answer"] is not None:
        raise InterviewError("That question has already been answered.", 409)


async def add_window(user: dict, session: dict, question_idx: int, window) -> dict:
    """Store one ~2 s window of webcam metrics for the current question. `window` is a VisionWindowIn."""
    s = get_settings()
    _check_current(session, question_idx)
    if not session["config"].get("camera"):
        raise InterviewError("Facial analysis is switched off for this interview.", 409)
    model = get_emotion_model()
    if model is None:
        raise InterviewError("Facial analysis is switched off on this server.", 503)
    if window.face_frames > window.frames or window.eye_contact_frames > window.face_frames:
        raise VisionError("Frame counts are inconsistent.")

    crops = [decode_crop(c, s.vision_max_crop_kb * 1024) for c in window.crops[: s.vision_max_crops]]
    try:
        emotions = await model.classify(crops)
    except Exception:  # noqa: BLE001 - a model failure must not break the interview
        logger.exception("Emotion classification failed")
        emotions = []

    doc = {
        "user_id": user["_id"],
        "interview_id": session["_id"],
        "question_idx": question_idx,
        "duration_s": window.duration_s,
        "frames": window.frames,
        "fps": round(window.frames / window.duration_s, 1),
        "face_frames": window.face_frames,
        "eye_contact_frames": window.eye_contact_frames,
        "blinks": window.blinks,
        "head_motion": window.head_motion,
        "tension": window.tension,
        "emotions": emotions,
        "created_at": datetime.now(UTC),
    }
    await get_db().vision_windows.insert_one(doc)
    return {"accepted": True, "emotion_samples": len(emotions)}


async def question_vision(session_id, question_idx: int) -> dict | None:
    windows = await get_db().vision_windows.find(
        {"interview_id": session_id, "question_idx": question_idx}
    ).sort("created_at", 1).to_list(None)
    return metrics.question_metrics(windows)


async def delete_interview_windows(session_id) -> int:
    res = await get_db().vision_windows.delete_many({"interview_id": session_id})
    return res.deleted_count
