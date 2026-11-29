"""Facial metrics aggregation and the stress estimate (pure functions)."""

from app.vision import metrics as m

CALM = {"neutral": 0.8, "happy": 0.2}
TENSE = {"fear": 0.5, "sad": 0.3, "neutral": 0.2}


def win(frames=40, face=40, eye=30, blinks=1, duration=2.0, motion=2.0, tension=0.1, emotions=(CALM,)):
    return {"duration_s": duration, "frames": frames, "face_frames": face, "eye_contact_frames": eye,
            "blinks": blinks, "head_motion": motion, "tension": tension,
            "emotions": [{e: d.get(e, 0.0) for e in m.EMOTIONS} for d in emotions]}


def test_question_metrics_basic():
    q = m.question_metrics([win() for _ in range(5)])  # 10 s, 20 fps, face always visible, 75% eye contact
    assert q["duration_s"] == 10.0 and q["avg_fps"] == 20.0
    assert q["face_present_ratio"] == 1.0 and q["eye_contact_ratio"] == 0.75
    assert q["blinks_per_min"] == 30.0  # 5 blinks in 10 s
    assert q["dominant_emotion"] == "neutral" and q["emotion_samples"] == 5
    assert abs(sum(q["emotions"].values()) - 1) < 1e-3
    assert q["stress"]["level"] in ("low", "moderate", "high")


def test_no_frames_or_no_face():
    assert m.question_metrics([]) is None
    assert m.question_metrics([win(frames=0, face=0, eye=0, blinks=0)]) is None
    q = m.question_metrics([win(face=0, eye=0, blinks=0, emotions=())])
    assert q["face_present_ratio"] == 0 and q["eye_contact_ratio"] is None
    assert q["stress"] is None and q["blinks_per_min"] is None  # not enough visible face time


def test_stress_increases_with_cues():
    calm = m.question_metrics([win(blinks=0, motion=1, tension=0.05) for _ in range(5)])["stress"]
    tense = m.question_metrics([win(blinks=2, motion=25, tension=0.5, emotions=(TENSE,)) for _ in range(5)])["stress"]
    assert calm["score"] < 20 and calm["level"] == "low"
    assert tense["score"] > 70 and tense["level"] == "high"
    assert set(tense["cues"]) == {"negative_emotion", "blink_rate", "tension", "head_motion"}


def test_stress_without_emotions_uses_other_cues():
    s = m.stress_estimate(None, 40, 0.5, 30)
    assert s["score"] == 100 and "negative_emotion" not in s["cues"]
    assert m.stress_estimate(None, None, None, None) is None


def _answered(idx, vision, skipped=False):
    return {"idx": idx, "answer": {"skipped": skipped, "vision": vision}}


def test_summary():
    a = m.question_metrics([win() for _ in range(5)])
    b = m.question_metrics([win(eye=10, emotions=(TENSE,)) for _ in range(5)])
    s = m.summarise([_answered(0, a), _answered(1, b), _answered(2, a, skipped=True), {"idx": 3, "answer": None}])
    assert s["questions_analysed"] == 2 and s["camera_seconds"] == 20.0
    assert s["eye_contact_ratio"] == round((0.75 + 0.25) / 2, 3)
    assert [t["idx"] for t in s["timeline"]] == [0, 1]
    assert s["avg_stress"] is not None and s["stress_level"]
    assert m.summarise([_answered(0, None)]) is None
