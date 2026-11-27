"""Evaluate generated interview questions (validity, personalisation, domain coverage, Urdu, cost).

    uv run python -m eval.questions --provider fake --n 6          # offline, free
    uv run python -m eval.questions --provider kie --n 5            # real kie.ai calls (spends credits)

Profiles come from the Module 2 synthetic resume generator, parsed with the real parser. For each profile a
mixed English interview and an HR/behavioural Urdu interview are planned, then two answer turns are simulated
(one strong, one vague) to exercise adaptivity and follow-ups. No database is needed.
"""

import argparse
import asyncio
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

from rapidfuzz import fuzz

from app.core.config import get_settings
from app.interview.engine import FOLLOW_UP_MAX_QUALITY, is_urdu
from app.interview.profile_brief import anchors, build_brief
from app.interview.prompts import plan_messages, slot_categories, turn_messages
from app.interview.schemas import PlanOut, TurnOut
from app.llm import LLMError
from app.llm.fake import FakeLLM
from app.llm.json_out import complete_json
from app.resume_parser import parse_resume
from eval.generator import generate

REPORT = Path(__file__).parent / "questions_report.md"
# The strong answer is paired with a fixed question it fully answers, so "no follow-up" is the right call; the vague
# answer goes to the session's first technical question (or its second question), where a follow-up is right.
STRONG_Q = "Why did you choose software engineering, and what kind of role are you looking for in your first job?"
STRONG = ("I chose software engineering because I enjoy turning messy real-world problems into tools people use. In my "
          "final-year project I led a team of three, owned the backend and deployment, and we shipped on time after I "
          "re-planned our sprints when a teammate fell ill. I want a role where I keep learning from senior engineers "
          "while taking real ownership of features, measuring their impact and improving them.")
VAGUE = "I am not really sure, I think it depends."


def make_llm(provider: str):
    if provider == "fake":
        return FakeLLM()
    from app.llm.kie import KieClient

    s = get_settings()
    if not s.kie_api_key:
        raise SystemExit("KIE_API_KEY is not set in backend/.env")
    return KieClient(s.kie_api_key.get_secret_value().strip(), s.kie_model, s.kie_base_url,
                     timeout=s.llm_timeout_s, retries=s.llm_retries, budget=s.llm_budget_s)


def profiles(n: int, seed: int) -> list[dict]:
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for path in generate(n, seed=seed, out=Path(tmp)):
            prof = parse_resume(path.read_bytes(), path.suffix)
            out.append({"resume_id": path.stem, "profile": prof.model_dump(mode="json")})
    return out


async def run_session(llm, brief: dict, interview_type: str, language: str, n: int, stats: dict, samples: list):
    domains = brief.get("domains") or [None]
    slots, t = [], 0
    for cat in slot_categories(interview_type, n):
        d = None
        if cat == "technical":
            d, t = domains[t % len(domains)], t + 1
        slots.append({"category": cat, "domain": d})

    def check(out: PlanOut):
        if len(out.slots) != len(slots):
            return f"expected {len(slots)} slots"
        if language == "ur" and not all(is_urdu(s.question) for s in out.slots):
            return "not Urdu"
        return None

    stats["plans"] += 1
    t0 = time.perf_counter()
    try:
        plan, results = await complete_json(llm, plan_messages(brief, slots, "medium", language), PlanOut, check=check)
    except LLMError as e:
        stats["plan_failures"] += 1
        stats["errors"][f"{e.kind}: {e}"] += 1
        return
    stats["latency"].append(time.perf_counter() - t0)
    stats["credits"] += sum(r.credits for r in results)
    stats["repairs"] += len(results) - 1

    texts = [s.question for s in plan.slots]
    names = [a.lower() for a in anchors(brief)]
    for slot, q in zip(slots, plan.slots, strict=True):
        stats["questions"] += 1
        if language == "ur":
            stats["urdu_ok"] += is_urdu(q.question)
            stats["urdu_total"] += 1
        if slot["category"] == "technical":
            stats["tech"] += 1
            stats["personalised"] += any(nm in q.question.lower() for nm in names)
            if slot["domain"]:
                stats["domains"].add(slot["domain"])
    stats["duplicates"] += sum(
        1 for i, a in enumerate(texts) for b in texts[i + 1:] if fuzz.token_set_ratio(a, b) >= 90
    )
    samples.append((interview_type, language, brief.get("domains"), texts))

    # Two simulated turns: strong answer (no follow-up expected), vague answer (follow-up expected)
    vague_i = next((i for i, sl in enumerate(slots) if sl["category"] == "technical"), 1)
    cases = [(STRONG_Q, "hr", 0, STRONG, False), (texts[vague_i], slots[vague_i]["category"], vague_i, VAGUE, True)]
    transcript = []
    for q_text, q_cat, i, answer, expect_follow in cases:
        if i + 1 >= len(slots):
            break
        cur = {"text": q_text, "category": q_cat}
        nxt = {**slots[i + 1], "planned_topic": plan.slots[i + 1].topic, "planned_question": texts[i + 1]}
        stats["turns"] += 1
        t0 = time.perf_counter()
        try:
            turn, results = await complete_json(
                llm, turn_messages(brief, transcript, cur, answer, nxt, True, "medium", language), TurnOut)
        except LLMError as e:
            stats["turn_failures"] += 1
            stats["errors"][f"{e.kind}: {e}"] += 1
            continue
        stats["latency"].append(time.perf_counter() - t0)
        stats["credits"] += sum(r.credits for r in results)
        stats["next_missing"] += turn.next_question is None
        stats["quality_strong" if not expect_follow else "quality_vague"].append(turn.assessment.quality)
        # What the candidate sees: the engine drops follow-ups on answers rated above FOLLOW_UP_MAX_QUALITY.
        asked = bool(turn.follow_up) and turn.assessment.quality <= FOLLOW_UP_MAX_QUALITY
        stats["follow_up_raw"] += bool(turn.follow_up) and turn.assessment.quality > FOLLOW_UP_MAX_QUALITY
        stats["follow_up_correct"] += asked == expect_follow
        turn = turn.model_copy(update={"follow_up": turn.follow_up if asked else None})
        key = "vague" if expect_follow else "strong"
        stats[f"fu_{key}_n"] += 1
        stats[f"fu_{key}_asked"] += bool(turn.follow_up)
        if len(stats["turn_samples"]) < 6:
            stats["turn_samples"].append((key, language, cur["text"], turn.assessment.quality, turn.assessment.note,
                                          turn.follow_up))
        transcript.append({"question": q_text, "answer": answer})


async def main_async(provider: str, n: int, seed: int, questions: int) -> None:
    llm = make_llm(provider)
    stats = {"plans": 0, "plan_failures": 0, "repairs": 0, "questions": 0, "tech": 0, "personalised": 0,
             "domains": set(), "duplicates": 0, "urdu_ok": 0, "urdu_total": 0, "turns": 0, "turn_failures": 0,
             "follow_up_correct": 0, "fu_strong_n": 0, "fu_strong_asked": 0,
             "fu_vague_n": 0, "fu_vague_asked": 0, "turn_samples": [], "next_missing": 0, "follow_up_raw": 0, "quality_strong": [], "quality_vague": [], "latency": [], "credits": 0.0,
             "errors": Counter()}
    samples: list = []
    user = {"experience_level": "fresh_graduate"}
    for cand in profiles(n, seed):
        brief = build_brief(cand, user)
        await run_session(llm, brief, "mixed", "en", questions, stats, samples)
        await run_session(llm, brief, "technical", "en", questions, stats, samples)
        await run_session(llm, brief, "behavioural", "ur", max(4, questions // 2), stats, samples)
    write_report(provider, n, stats, samples)


def pct(a, b):
    return f"{a / b:.0%}" if b else "n/a"


def write_report(provider: str, n: int, s: dict, samples: list) -> None:
    turns_ok = s["turns"] - s["turn_failures"]
    lines = [
        "# Interview Question Generation Evaluation", "",
        f"- Provider: **{provider}** ({get_settings().kie_model if provider == 'kie' else 'offline fake'})",
        f"- Candidate profiles: {n} (synthetic resumes parsed by the Module 2 parser)",
        f"- Sessions planned: {s['plans']}, failed after repair: {s['plan_failures']} "
        f"(**valid output: {pct(s['plans'] - s['plan_failures'], s['plans'])}**), repairs needed: {s['repairs']}",
        f"- Questions generated: {s['questions']}",
        f"- **Personalised technical questions** (mention the candidate's own skill/project): "
        f"{pct(s['personalised'], s['tech'])} of {s['tech']}",
        f"- **Technical domains covered:** {len(s['domains'])} — {', '.join(sorted(s['domains']))}",
        f"- Near-duplicate question pairs within a session: {s['duplicates']}",
        f"- Urdu questions in Urdu script: {pct(s['urdu_ok'], s['urdu_total'])} of {s['urdu_total']}",
        f"- Adaptive turns: {s['turns']}, failed: {s['turn_failures']}; follow-up decision as expected: "
        f"{pct(s['follow_up_correct'], turns_ok)} (follow-up asked after strong answer: "
        f"{s['fu_strong_asked']}/{s['fu_strong_n']}, after vague answer: {s['fu_vague_asked']}/{s['fu_vague_n']})",
        f"- Follow-ups the model wrote on a 4-5 rated answer (dropped by the engine): {s['follow_up_raw']}; "
        f"turns without a next question (planned question used): {s['next_missing']}",
        f"- Mean answer rating: strong answer {statistics.mean(s['quality_strong']):.1f}/5, vague answer "
        f"{statistics.mean(s['quality_vague']):.1f}/5" if s["quality_strong"] and s["quality_vague"] else
        "- Answer ratings: n/a",
        f"- Latency per call: median {statistics.median(s['latency']):.1f}s, max {max(s['latency']):.1f}s"
        if s["latency"] else "- Latency: n/a",
        f"- Credits used: {s['credits']:.2f}",
        f"- Errors: {dict(s['errors']) or 'none'}",
        "",
    ]
    lines += ["## Sample turns", ""]
    for key, lang, q, quality, note, fu in s["turn_samples"]:
        lines += [f"- **{key} answer** ({lang}) to: {q}", f"  - rated {quality}/5: {note}",
                  f"  - follow-up: {fu or '—'}"]
    lines += ["", "## Sample sessions (for manual relevance review)", ""]
    for itype, lang, domains, texts in samples[:6]:
        lines.append(f"### {itype} · {lang} · domains: {', '.join(domains or []) or '—'}")
        lines += [f"{i}. {t}" for i, t in enumerate(texts, 1)] + [""]
    text = "\n".join(lines) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    print(text.split("## Sample")[0])
    print(f"Full report: {REPORT}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--provider", choices=["fake", "kie"], default="fake")
    ap.add_argument("--n", type=int, default=6, help="number of candidate profiles")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--questions", type=int, default=8)
    args = ap.parse_args()
    asyncio.run(main_async(args.provider, args.n, args.seed, args.questions))


if __name__ == "__main__":
    main()
