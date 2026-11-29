"""Facial / behavioural metrics from webcam windows (Module 5). Pure functions, no I/O.

The browser runs MediaPipe Face Landmarker on every frame (≥15 fps) and sends one *window* every ~2 s with
frame counts (face visible, eye contact), blinks, head motion and facial tension, plus a few face crops. The server
classifies the crops into 7 emotions with DeepFace. This module turns a question's windows into answer-level
metrics and the session summary (input to Module 6, Confidence Scoring).

The stress value is a transparent, weighted *estimate* from visible cues — not a clinical or physiological measure.
"""

EMOTIONS = ("angry", "disgust", "fear", "happy", "sad", "surprise", "neutral")
NEGATIVE = ("angry", "disgust", "fear", "sad")

# Adults blink ~15–20 times a minute at rest; blink rate rises with stress / cognitive load.
BLINK_BASELINE_PER_MIN = 17.0
BLINK_HIGH_PER_MIN = 35.0
MIN_FACE_SECONDS = 3.0  # less visible face time than this → no stress estimate

# Weights of the stress cues (renormalised over the cues that are available).
STRESS_WEIGHTS = {"negative_emotion": 0.35, "blink_rate": 0.25, "tension": 0.25, "head_motion": 0.15}


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _r(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(x, nd)


def mean_emotions(samples: list[dict[str, float]]) -> dict[str, float] | None:
    """Average probability per emotion over the face crops (each sample sums to ~1)."""
    if not samples:
        return None
    totals = {e: 0.0 for e in EMOTIONS}
    for s in samples:
        for e in EMOTIONS:
            totals[e] += float(s.get(e, 0.0))
    norm = sum(totals.values()) or 1.0
    return {e: round(v / norm, 4) for e, v in totals.items()}


def stress_estimate(emotions: dict[str, float] | None, blink_rate: float | None, tension: float | None,
                    head_motion: float | None) -> dict | None:
    """0–100 stress estimate from visible cues, with the contribution of each cue (0–1)."""
    cues: dict[str, float] = {}
    if emotions:
        neg = sum(emotions.get(e, 0.0) for e in NEGATIVE)
        cues["negative_emotion"] = _clamp01(neg / 0.5)  # half of the time looking negative = maximal
    if blink_rate is not None:
        cues["blink_rate"] = _clamp01((blink_rate - BLINK_BASELINE_PER_MIN) / (BLINK_HIGH_PER_MIN - BLINK_BASELINE_PER_MIN))
    if tension is not None:
        cues["tension"] = _clamp01((tension - 0.15) / 0.35)  # brow lowering + lip pressing blendshapes, 0–1
    if head_motion is not None:
        cues["head_motion"] = _clamp01((head_motion - 5.0) / 20.0)  # degrees per second of head movement
    if not cues:
        return None
    wsum = sum(STRESS_WEIGHTS[k] for k in cues)
    score = sum(STRESS_WEIGHTS[k] * v for k, v in cues.items()) / wsum * 100
    return {"score": round(score), "level": "low" if score < 35 else "moderate" if score < 60 else "high",
            "cues": {k: round(v, 2) for k, v in cues.items()}}


def question_metrics(windows: list[dict]) -> dict | None:
    """Aggregate a question's windows. None when the camera saw nothing for this question."""
    frames = sum(w["frames"] for w in windows)
    if not windows or frames == 0:
        return None
    duration = sum(w["duration_s"] for w in windows)
    face_frames = sum(w["face_frames"] for w in windows)
    eye_frames = sum(w["eye_contact_frames"] for w in windows)
    face_ratio = face_frames / frames
    face_seconds = duration * face_ratio

    def face_weighted(key: str) -> float | None:
        pairs = [(w[key], w["face_frames"]) for w in windows if w.get(key) is not None and w["face_frames"]]
        weight = sum(n for _, n in pairs)
        return sum(v * n for v, n in pairs) / weight if weight else None

    blinks = sum(w["blinks"] for w in windows)
    blink_rate = blinks / (face_seconds / 60) if face_seconds >= MIN_FACE_SECONDS else None
    tension = face_weighted("tension")
    head_motion = face_weighted("head_motion")
    samples = [s for w in windows for s in w.get("emotions", [])]
    emotions = mean_emotions(samples)
    stress = (stress_estimate(emotions, blink_rate, tension, head_motion)
              if face_seconds >= MIN_FACE_SECONDS else None)
    return {
        "duration_s": round(duration, 1),
        "frames": frames,
        "avg_fps": round(frames / duration, 1) if duration else None,
        "face_present_ratio": _r(face_ratio),
        "eye_contact_ratio": _r(eye_frames / face_frames) if face_frames else None,
        "blinks_per_min": _r(blink_rate, 1),
        "head_motion_deg_s": _r(head_motion, 1),
        "tension": _r(tension),
        "emotion_samples": len(samples),
        "emotions": emotions,
        "dominant_emotion": max(emotions, key=emotions.get) if emotions else None,
        "stress": stress,
    }


def summarise(questions: list[dict]) -> dict | None:
    """Session-level facial summary over answered questions (hand-off to Module 6). None without camera data."""
    items = [(q["idx"], q["answer"]["vision"]) for q in questions
             if q.get("answer") and not q["answer"].get("skipped") and q["answer"].get("vision")]
    if not items:
        return None
    ms = [m for _, m in items]
    frames = sum(m["frames"] for m in ms)
    duration = sum(m["duration_s"] for m in ms)

    def weighted(key: str, weight_key: str = "frames") -> float | None:
        pairs = [(m[key], m[weight_key]) for m in ms if m.get(key) is not None and m.get(weight_key)]
        w = sum(n for _, n in pairs)
        return sum(v * n for v, n in pairs) / w if w else None

    emo_pairs = [(m["emotions"], m["emotion_samples"]) for m in ms if m.get("emotions")]
    emotions = None
    if emo_pairs:
        n = sum(c for _, c in emo_pairs)
        emotions = {e: round(sum(d[e] * c for d, c in emo_pairs) / n, 4) for e in EMOTIONS}
    stresses = [(m["stress"]["score"], m["duration_s"]) for m in ms if m.get("stress")]
    stress = round(sum(s * d for s, d in stresses) / sum(d for _, d in stresses)) if stresses else None
    return {
        "questions_analysed": len(ms),
        "camera_seconds": round(duration, 1),
        "avg_fps": round(frames / duration, 1) if duration else None,
        "face_present_ratio": _r(weighted("face_present_ratio")),
        "eye_contact_ratio": _r(weighted("eye_contact_ratio")),
        "blinks_per_min": _r(weighted("blinks_per_min", "duration_s"), 1),
        "emotions": emotions,
        "dominant_emotion": max(emotions, key=emotions.get) if emotions else None,
        "avg_stress": stress,
        "stress_level": None if stress is None else "low" if stress < 35 else "moderate" if stress < 60 else "high",
        "timeline": [{"idx": idx, "eye_contact_ratio": m.get("eye_contact_ratio"),
                      "stress": m["stress"]["score"] if m.get("stress") else None,
                      "dominant_emotion": m.get("dominant_emotion")} for idx, m in items],
    }
