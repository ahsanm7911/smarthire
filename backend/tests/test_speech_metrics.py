"""Speech metrics: fillers, pace, pauses, vocabulary, fluency score, WER."""

import pytest

from app.speech.metrics import analyse, count_repetitions, detect_fillers, mattr, normalise_for_wer, summarise, wer


def words(text: str, spw: float = 0.4, gaps: dict[int, float] | None = None, prob: float = 0.9) -> list[dict]:
    """Evenly timed words; gaps={i: seconds} inserts extra silence before word i."""
    out, t = [], 0.0
    for i, w in enumerate(text.split()):
        t += (gaps or {}).get(i, 0.0)
        out.append({"w": w, "start": round(t, 2), "end": round(t + spw * 0.8, 2), "prob": prob})
        t += spw
    return out


def fillers(text: str, lang: str = "en") -> list[str]:
    raw = text.split()
    hes, verbal = detect_fillers(raw, lang)
    return sorted([raw[i].strip(",.،").lower() for i in hes] + [p for _, _, p in verbal])


@pytest.mark.parametrize("text, expected", [
    ("Um, I built it with, uh, FastAPI.", ["uh", "um"]),
    ("Ummm I think erm it works hmm", ["erm", "hmm", "ummm"]),
    ("So, you know, it was basically fine.", ["basically", "you know"]),
    ("Do you know React? I mean, yes.", ["i mean"]),  # "do you know" is a real question
    ("What kind of tests? It was kind of slow.", ["kind of"]),
    ("Like, I like Python and like, React.", ["like", "like"]),  # the verb "like" is not a filler
    ("I like Python a lot.", []),
    ("It is just like a queue.", []),
    ("I am an umpire and a hummingbird fan", []),  # words that merely start like fillers
])
def test_english_fillers(text, expected):
    assert fillers(text) == expected


def test_urdu_fillers_and_code_switching():
    text = "اممم، یعنی میں نے اس کا مطلب ہے کہ basically ہاں تو React استعمال کیا"
    assert sorted(fillers(text, "ur")) == sorted(["basically", "ہاں تو", "یعنی", "اممم"])
    assert fillers("میں ہم سب کے ساتھ کام کرتا ہوں", "ur") == []  # "ہم" (we) is not "ہمم"


def test_repetitions():
    assert count_repetitions("i i think i was i was there".split()) == 2
    assert count_repetitions("i think it works".split()) == 0


def test_mattr():
    assert mattr([]) is None
    assert mattr(["a", "b", "a", "b"]) == 0.5  # short answer: plain TTR
    varied = [f"w{i}" for i in range(120)]
    repetitive = ["api", "data", "test"] * 40
    assert mattr(varied) == 1.0 and mattr(repetitive) < 0.1


def test_pace_and_pauses():
    m = analyse(words("one two three four five six seven eight nine ten", spw=0.4,
                      gaps={5: 2.5, 8: 1.0}), "en", 8.0)
    assert m["word_count"] == 10
    assert m["pause_count"] == 2 and m["long_pause_count"] == 1 and m["longest_pause_s"] >= 2.5
    span = m["speaking_s"]
    assert m["wpm"] == pytest.approx(10 / span * 60, rel=0.01)


def test_hesitations_are_not_counted_as_words():
    m = analyse(words("um uh I built the API um"), "en", 3.0)
    assert m["word_count"] == 4 and m["hesitation_count"] == 3 and m["filler_count"] == 3


def test_fluency_score_orders_answers_sensibly():
    clean = "I designed the REST API with FastAPI and wrote integration tests for every endpoint we shipped"
    messy = "um I I designed the uh the um API you know with uh basically FastAPI and um like tests um yeah"
    good = analyse(words(clean, spw=0.42), "en", 8)
    bad = analyse(words(messy, spw=0.42, gaps={6: 3.0, 12: 2.5}), "en", 12)
    assert 0 <= bad["fluency_score"] < good["fluency_score"] <= 100
    assert good["fluency_score"] >= 85
    assert set(good["fluency_components"]) == {"pace", "fillers", "pauses", "repetitions", "clarity"}


def test_fluency_penalises_pace_outside_band():
    text = " ".join(["word"] * 30)
    normal = analyse(words(text, spw=0.45), "en", 15)["fluency_components"]["pace"]  # ~133 wpm
    slow = analyse(words(text, spw=1.5), "en", 45)["fluency_components"]["pace"]  # ~40 wpm
    fast = analyse(words(text, spw=0.25), "en", 8)["fluency_components"]["pace"]  # ~240 wpm
    assert normal == 100 and slow == 0 and fast == 0


def test_too_little_speech_has_no_score():
    m = analyse(words("yes I did"), "en", 2)
    assert m["fluency_score"] is None and m["wpm"] is None
    assert analyse([], "en", 1.5)["word_count"] == 0


def test_summarise():
    def q(metrics, edit_wer=0.1, mode="voice"):
        return {"answer": {"mode": mode, "speech": {"metrics": metrics, "edit_wer": edit_wer}}}

    a = analyse(words("I designed the REST API with FastAPI and wrote integration tests um"), "en", 6)
    b = analyse(words("we deployed it on AWS using Docker and GitHub Actions uh you know"), "en", 6)
    summary = summarise([q(a), q(b, 0.3), {"answer": {"mode": "text", "speech": None}}, {"answer": None}])
    assert summary["voice_answers"] == 2
    assert summary["filler_count"] == a["filler_count"] + b["filler_count"] == 3
    assert summary["transcript_correction_rate"] == 0.2
    assert summarise([{"answer": {"mode": "text"}}]) is None


def test_wer():
    assert wer("Hello, world!", "hello world") == 0.0
    assert wer("the cat sat on the mat", "the cat sat on a mat") == pytest.approx(1 / 6, abs=1e-3)
    assert wer("", "") == 0.0 and wer("", "noise") == 1.0
    # Urdu: Arabic letter variants, diacritics and punctuation are folded
    assert wer("میں نے کام کیا۔", "ميں نے کام کيا", "ur") == 0.0
    assert normalise_for_wer("مَیں نے ۲۴ گھنٹے", "ur") == "میں نے 24 گھنٹے"
