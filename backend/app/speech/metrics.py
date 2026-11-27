"""Speech quality metrics for one spoken answer (pure functions, no I/O).

Inputs are Whisper's words with timestamps and probabilities. Outputs feed the Confidence Scoring Engine
(Module 6) and the feedback report (Module 7). Every threshold and weight is defined in this file.
"""

import re
import unicodedata
from collections import Counter

# ----------------------------------------------------------------------------- tunables

PAUSE_S = 0.7  # a gap between words at least this long is a pause
LONG_PAUSE_S = 2.0  # ... and at least this long is a long pause (hesitation, lost train of thought)
MATTR_WINDOW = 50
MIN_WORDS_FOR_SCORE = 5
MIN_SPAN_FOR_PACE_S = 3.0
PACE_BAND = {"en": (110, 160), "ur": (100, 170)}  # comfortable interview pace, words per minute
PACE_ZERO = (60, 220)  # pace score falls linearly to 0 at these rates
VERBAL_FILLER_WEIGHT = 0.5  # "basically", "you know"... cost half as much as "um"/"uh"
FILLER_RATE_ZERO = 12.0  # weighted fillers per 100 words at which the filler score reaches 0
LONG_PAUSES_PER_MIN_ZERO = 6.0
REPETITIONS_PER_100_ZERO = 8.0
CLARITY_RANGE = (0.5, 0.95)  # mean word probability mapped to 0..1
WEIGHTS = {"pace": 0.25, "fillers": 0.30, "pauses": 0.20, "repetitions": 0.10, "clarity": 0.15}

# ----------------------------------------------------------------------------- filler lexicons

_HESITATION_EN = re.compile(r"^(u+m+|u+h+m*|e+r+m*|a+h+|h+m+|m{2,}|e+h+|a+r+g*h*)$")
_HESITATION_UR = re.compile(r"^(ا+م+|ا+ں+|آ+ں+|ہ+م{2,}|ا+و+ں+|ا+ہ+)$")

# (phrase, previous words that make it NOT a filler). Tokens are normalised: lower case, no punctuation ("dont").
_VERBAL_EN: list[tuple[tuple[str, ...], set[str]]] = [
    (("you", "know"), {"do", "did", "if", "dont", "didnt", "would", "to", "may", "might", "you"}),
    (("i", "mean"), {"what", "if"}),
    (("sort", "of"), {"what", "which", "this", "that", "the", "a", "any", "some", "every", "same", "one"}),
    (("kind", "of"), {"what", "which", "this", "that", "the", "a", "any", "some", "every", "same", "one"}),
    (("basically",), set()),
    (("actually",), set()),
    (("literally",), set()),
]
_LIKE_FILLER_PREV = {"and", "so", "but", "um", "uh", "or", "was", "were"}
_VERBAL_UR: list[tuple[tuple[str, ...], set[str]]] = [
    (("یعنی",), set()),
    (("مطلب",), {"کا", "کی", "کے", "اس", "جس"}),  # "اس کا مطلب ہے" = "it means", not a filler
    (("تو", "بس"), set()),
    (("اچھا", "تو"), set()),
    (("ہاں", "تو"), set()),
    (("وہ", "نا"), set()),
]

_STOP_EN = set(
    "a an the and or but so if then than that this these those there here is am are was were be been being have has "
    "had do does did i me my we our you your he she it its they them their to of in on at for with from by as about "
    "into over after before up down out just very really also not no yes can could will would should may might "
    "what which who when where why how all any some more most other such only own same too s t don".split()
)
_STOP_UR = set(
    "اور یا لیکن کہ تو کا کی کے کو میں سے پر نے ہے ہیں تھا تھی تھے ہو ہوں گا گی گے یہ وہ اس ان جو جب کیا کیوں "
    "کیسے بھی ہی نہ نہیں ایک اپنا اپنی اپنے میرا میری میرے ہم آپ مجھے ہمیں".split()
)

_URDU_CHAR = re.compile(r"[؀-ۿ]")


def _norm_token(tok: str) -> str:
    tok = unicodedata.normalize("NFKC", tok).lower()
    return "".join(ch for ch in tok if not unicodedata.category(ch).startswith("P")).strip()


def _ends_with_comma(raw: str) -> bool:
    return raw.rstrip().endswith((",", "،", "...", "…", "-", "—"))


# ----------------------------------------------------------------------------- analysis


def detect_fillers(raw_words: list[str], language: str) -> tuple[list[int], list[tuple[int, int, str]]]:
    """→ (indices of hesitation words, [(start, end_exclusive, phrase)] verbal fillers).

    English verbal fillers are checked for Urdu too, because Pakistani candidates code-switch."""
    norm = [_norm_token(w) for w in raw_words]
    hes_re = _HESITATION_UR if language == "ur" else _HESITATION_EN
    hesitations = [i for i, w in enumerate(norm) if w and (hes_re.match(w) or _HESITATION_EN.match(w))]
    hes_set = set(hesitations)

    lexicon = _VERBAL_EN + (_VERBAL_UR if language == "ur" else [])
    verbal: list[tuple[int, int, str]] = []
    taken: set[int] = set(hes_set)
    i = 0
    while i < len(norm):
        matched = False
        for phrase, not_after in lexicon:
            n = len(phrase)
            if tuple(norm[i:i + n]) == phrase and not taken.intersection(range(i, i + n)):
                prev = norm[i - 1] if i > 0 else ""
                if prev not in not_after:
                    verbal.append((i, i + n, " ".join(phrase)))
                    taken.update(range(i, i + n))
                    i += n
                    matched = True
                    break
        if matched:
            continue
        if norm[i] == "like" and i not in taken:
            prev_raw = raw_words[i - 1] if i > 0 else ""
            sentence_start = i == 0 or prev_raw.rstrip().endswith((".", "?", "!"))
            if (sentence_start or _ends_with_comma(raw_words[i]) or _ends_with_comma(prev_raw)
                    or norm[i - 1] in _LIKE_FILLER_PREV or (i - 1) in hes_set):
                verbal.append((i, i + 1, "like"))
                taken.add(i)
        i += 1
    return hesitations, verbal


def count_repetitions(norm: list[str]) -> int:
    """Immediate repeats of a word ("I I think") or of a two-word phrase ("I was I was")."""
    reps, i = 0, 1
    while i < len(norm):
        if norm[i] and norm[i] == norm[i - 1]:
            reps += 1
            i += 1
            continue
        if i >= 3 and norm[i - 1:i + 1] == norm[i - 3:i - 1] and norm[i]:
            reps += 1
        i += 1
    return reps


def mattr(tokens: list[str], window: int = MATTR_WINDOW) -> float | None:
    """Moving-average type-token ratio: vocabulary variety that, unlike plain TTR, doesn't drop for longer answers.
    Answers shorter than the window fall back to plain TTR."""
    if not tokens:
        return None
    if len(tokens) <= window:
        return len(set(tokens)) / len(tokens)
    counts = Counter(tokens[:window])
    total = len(counts)
    for i in range(window, len(tokens)):
        out, inc = tokens[i - window], tokens[i]
        counts[out] -= 1
        if counts[out] == 0:
            del counts[out]
        counts[inc] += 1
        total += len(counts)
    return total / (len(tokens) - window + 1) / window  # mean TTR over all windows


def _linear(x: float, zero: float) -> float:
    return max(0.0, min(1.0, 1 - x / zero))


def pace_score(wpm: float, language: str) -> float:
    lo, hi = PACE_BAND.get(language, PACE_BAND["en"])
    if lo <= wpm <= hi:
        return 1.0
    if wpm < lo:
        return max(0.0, (wpm - PACE_ZERO[0]) / (lo - PACE_ZERO[0]))
    return max(0.0, (PACE_ZERO[1] - wpm) / (PACE_ZERO[1] - hi))


def analyse(words: list[dict], language: str, duration_s: float) -> dict:
    """Metrics for one answer. `words`: [{"w", "start", "end", "prob"}] in order."""
    raw = [w["w"] for w in words]
    norm = [_norm_token(w) for w in raw]
    hes, verbal = detect_fillers(raw, language)
    hes_set = set(hes)
    filler_idx = hes_set | {i for s, e, _ in verbal for i in range(s, e)}
    spoken = [i for i, t in enumerate(norm) if t and i not in hes_set]  # hesitations aren't words
    n_words = len(spoken)

    # Pace and pauses from timestamps
    span = (words[-1]["end"] - words[0]["start"]) if words else 0.0
    wpm = round(n_words / span * 60, 1) if span >= MIN_SPAN_FOR_PACE_S and n_words else None
    gaps = [max(0.0, words[i]["start"] - words[i - 1]["end"]) for i in range(1, len(words))]
    pauses = [g for g in gaps if g >= PAUSE_S]
    long_pauses = [g for g in pauses if g >= LONG_PAUSE_S]
    minutes = span / 60 if span > 0 else 0

    content = [norm[i] for i in spoken if i not in filler_idx]
    stop = _STOP_UR | _STOP_EN if language == "ur" else _STOP_EN
    content_words = [t for t in content if t not in stop]
    reps = count_repetitions([norm[i] for i in spoken])
    filler_counts = Counter([norm[i] for i in hes] + [p for _, _, p in verbal])
    weighted_fillers = len(hes) + VERBAL_FILLER_WEIGHT * len(verbal)
    probs = [w["prob"] for w in words if w.get("prob") is not None]
    clarity = sum(probs) / len(probs) if probs else None

    m = {
        "word_count": n_words,
        "duration_s": round(duration_s, 1),
        "speaking_s": round(span, 1),
        "wpm": wpm,
        "filler_count": len(hes) + len(verbal),
        "hesitation_count": len(hes),
        "verbal_filler_count": len(verbal),
        "fillers_per_100_words": round((len(hes) + len(verbal)) / n_words * 100, 1) if n_words else None,
        "top_fillers": [{"filler": f, "count": c} for f, c in filler_counts.most_common(5)],
        "repetitions": reps,
        "pause_count": len(pauses),
        "long_pause_count": len(long_pauses),
        "longest_pause_s": round(max(gaps), 1) if gaps else 0.0,
        "pause_time_ratio": round(sum(pauses) / span, 3) if span > 0 else None,
        "vocabulary_richness": round(v, 3) if (v := mattr(content)) is not None else None,
        "content_word_ratio": round(len(content_words) / len(content), 3) if content else None,
        "clarity": round(clarity * 100, 1) if clarity is not None else None,  # pronunciation proxy, 0-100
        "fluency_score": None,
        "fluency_components": None,
    }
    if n_words >= MIN_WORDS_FOR_SCORE:
        comp: dict[str, float] = {
            "fillers": _linear(weighted_fillers / n_words * 100, FILLER_RATE_ZERO),
            "repetitions": _linear(reps / n_words * 100, REPETITIONS_PER_100_ZERO),
        }
        if wpm is not None:
            comp["pace"] = pace_score(wpm, language)
        if minutes > 0:
            comp["pauses"] = _linear(len(long_pauses) / max(minutes, 0.25), LONG_PAUSES_PER_MIN_ZERO)
        if clarity is not None:
            lo, hi = CLARITY_RANGE
            comp["clarity"] = max(0.0, min(1.0, (clarity - lo) / (hi - lo)))
        total_w = sum(WEIGHTS[k] for k in comp)
        m["fluency_score"] = round(sum(WEIGHTS[k] * v for k, v in comp.items()) / total_w * 100)
        m["fluency_components"] = {k: round(v * 100) for k, v in comp.items()}
    return m


def summarise(questions: list[dict]) -> dict | None:
    """Session-level speech summary over the voice answers (hand-off to Module 6). None if none were spoken."""
    ms = [q["answer"]["speech"]["metrics"] | {"edit_wer": q["answer"]["speech"].get("edit_wer")}
          for q in questions
          if q.get("answer") and q["answer"].get("mode") == "voice" and q["answer"].get("speech")]
    if not ms:
        return None

    def avg(key):
        vals = [m[key] for m in ms if m.get(key) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    words = sum(m["word_count"] for m in ms)
    fillers = sum(m["filler_count"] for m in ms)
    edit = [m["edit_wer"] for m in ms if m.get("edit_wer") is not None]
    return {
        "voice_answers": len(ms),
        "speaking_seconds": round(sum(m["speaking_s"] for m in ms), 1),
        "word_count": words,
        "avg_fluency_score": avg("fluency_score"),
        "avg_wpm": avg("wpm"),
        "filler_count": fillers,
        "fillers_per_100_words": round(fillers / words * 100, 1) if words else None,
        "long_pause_count": sum(m["long_pause_count"] for m in ms),
        "avg_vocabulary_richness": round(sum(v) / len(v), 3) if (v := [m["vocabulary_richness"] for m in ms
                                                                         if m.get("vocabulary_richness")]) else None,
        "avg_clarity": avg("clarity"),
        # Share of words the candidate corrected in the transcript review: a real-usage estimate of Whisper's WER.
        "transcript_correction_rate": round(sum(edit) / len(edit), 3) if edit else None,
    }


# ----------------------------------------------------------------------------- WER

_UR_FOLD = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ة": "ہ", "ۀ": "ۂ", "ـ": None,
                          **{chr(0x06F0 + d): str(d) for d in range(10)},
                          **{chr(0x0660 + d): str(d) for d in range(10)}})


def normalise_for_wer(text: str, language: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    if language == "ur" or _URDU_CHAR.search(text):
        text = text.translate(_UR_FOLD)
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat == "Mn":  # Arabic-script diacritics (zabar, zer, pesh...)
            continue
        out.append(" " if cat.startswith("P") or cat.startswith("S") else ch)
    return " ".join("".join(out).split())


def wer(reference: str, hypothesis: str, language: str = "en") -> float:
    import jiwer

    ref, hyp = normalise_for_wer(reference, language), normalise_for_wer(hypothesis, language)
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(float(jiwer.wer(ref, hyp)), 4)
