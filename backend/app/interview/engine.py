"""Interview session engine: planning, adaptive turns, follow-ups and question-bank fallback."""

import logging
import re
from datetime import UTC, datetime

from app.db.mongo import get_db
from app.interview import bank
from app.interview.difficulty import DifficultyState
from app.interview.profile_brief import build_brief
from app.interview.prompts import plan_messages, slot_categories, turn_messages
from app.interview.schemas import InterviewConfig, PlanOut, TurnOut
from app.llm import LLMError, get_llm
from app.llm.json_out import complete_json
from app.services import resume_service

logger = logging.getLogger("smarthire.interview")

MAX_FOLLOW_UPS = 3
FOLLOW_UP_MAX_QUALITY = 3  # a follow-up is only asked when the answer was rated at or below this
_URDU = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_WORD = re.compile(r"[^\W\d_]+", re.U)


class InterviewError(Exception):
    """A request the engine refuses (maps to 4xx)."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def is_urdu(text: str) -> bool:
    """Written in Urdu script. English technical terms are fine, Roman Urdu is not:
    at least 2 words and 30% of all words must be in Urdu script."""
    words = _WORD.findall(text)
    urdu = sum(1 for w in words if _URDU.search(w))
    return urdu >= 2 and urdu / len(words) >= 0.3


def _lang_problem(texts: list[str | None], language: str) -> str | None:
    if language != "ur":
        return None
    bad = [t for t in texts if t and not is_urdu(t)]
    return "questions must be written in Urdu script" if bad else None


def _now() -> datetime:
    return datetime.now(UTC)


def _usage(results, failed: bool = False) -> dict:
    inc = {"llm_usage.calls": len(results), "llm_usage.credits": sum(r.credits for r in results),
           "llm_usage.latency_ms": sum(r.latency_ms for r in results)}
    if failed:
        inc["llm_usage.failures"] = 1
    return inc


def _question(idx: int, slot: int, text: str, plan_item: dict, difficulty: str, source: str,
              is_follow_up: bool = False, parent_idx: int | None = None) -> dict:
    return {
        "idx": idx, "slot": slot, "text": text, "category": plan_item["category"],
        "domain": plan_item.get("domain"), "topic": plan_item.get("topic"), "difficulty": difficulty,
        "source": source, "is_follow_up": is_follow_up, "parent_idx": parent_idx,
        "asked_at": _now(), "answer": None, "assessment": None,
    }


# ----------------------------------------------------------------------------- start


def _slots(config: InterviewConfig, brief: dict) -> list[dict]:
    domains = [d for d in brief.get("domains") or [] if d] or [None]
    slots, t = [], 0
    for cat in slot_categories(config.type, config.num_questions):
        domain = None
        if cat == "technical":
            domain = domains[t % len(domains)]
            t += 1
        slots.append({"category": cat, "domain": domain})
    return slots


async def _bank_plan(slots: list[dict], config: InterviewConfig) -> list[dict]:
    plan, used = [], set()
    for s in slots:
        q = await bank.pick(s["category"], s["domain"], config.start_difficulty, config.language, used)
        if q is None:
            raise InterviewError("No questions are available right now. Please try again later.", 503)
        used.add(q["hash"])
        plan.append({**s, "topic": s["domain"] or s["category"], "anchor": None,
                     "planned": q["text"][config.language], "difficulty": q["difficulty"], "source": "bank"})
    return plan


async def start_session(user: dict, config: InterviewConfig) -> dict:
    db = get_db()
    candidate = await resume_service.get_candidate_profile(user)
    brief = build_brief(candidate, user)
    if config.type in ("technical", "mixed") and not brief.get("domains"):
        raise InterviewError(
            "Technical questions need your skills: upload and analyse a resume, or set a field of interest "
            "in your profile."
        )
    slots = _slots(config, brief)

    usage: dict = {"llm_usage.calls": 0}
    plan: list[dict] | None = None
    llm = get_llm()
    if llm is not None:
        def check(out: PlanOut):
            if len(out.slots) != len(slots):
                return f"expected exactly {len(slots)} slots, got {len(out.slots)}"
            return _lang_problem([s.question for s in out.slots], config.language)

        try:
            out, results = await complete_json(
                llm, plan_messages(brief, slots, config.start_difficulty, config.language), PlanOut, check=check
            )
            usage = _usage(results)
            plan = [
                {**s, "topic": o.topic, "anchor": o.anchor, "planned": o.question,
                 "difficulty": config.start_difficulty, "source": "llm"}
                for s, o in zip(slots, out.slots, strict=True)
            ]
        except LLMError as e:
            logger.warning("Interview plan generation failed (%s); using the question bank", e.kind)
            usage = {"llm_usage.calls": 1, "llm_usage.failures": 1}
    if plan is None:
        plan = await _bank_plan(slots, config)

    state = DifficultyState.start(config.start_difficulty, config.difficulty_mode == "adaptive")
    first = _question(0, 0, plan[0]["planned"], plan[0], plan[0]["difficulty"], plan[0]["source"])
    now = _now()
    doc = {
        "user_id": user["_id"],
        "resume_id": candidate["resume_id"] if candidate else None,
        "status": "active",
        "config": config.model_dump(),
        "generic": candidate is None,
        "brief": brief,
        "plan": plan,
        "slot_cursor": 0,
        "questions": [first],
        "difficulty": state.to_doc(),
        "follow_ups": 0,
        "llm_usage": {"calls": 0, "failures": 0, "credits": 0.0, "latency_ms": 0},
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
    }
    for k, v in usage.items():
        doc["llm_usage"][k.split(".")[1]] = v

    # Starting a new interview abandons any unfinished one (and drops its unsubmitted recordings).
    from app.speech import service as speech

    stale = await db.interviews.find({"user_id": user["_id"], "status": "active"}, {"_id": 1}).to_list(None)
    await db.interviews.update_many(
        {"user_id": user["_id"], "status": "active"}, {"$set": {"status": "abandoned", "updated_at": now}}
    )
    for old in stale:
        await speech.delete_unused_takes(old["_id"])
    res = await db.interviews.insert_one(doc)
    doc["_id"] = res.inserted_id
    if plan[0]["source"] == "llm":
        await bank.save_generated(
            [{"text": p["planned"], "category": p["category"], "domain": p.get("domain"),
              "difficulty": p["difficulty"], "anchor": p.get("anchor")} for p in plan],
            config.language,
        )
    return doc


# ----------------------------------------------------------------------------- answers


async def submit_answer(session: dict, question_idx: int, text: str | None, skipped: bool,
                        speech_take_id: str | None = None) -> dict:
    from app.speech import service as speech  # local import: the speech service imports this module
    from app.vision import service as vision

    db = get_db()
    if session["status"] != "active":
        raise InterviewError("This interview has already finished.", 409)
    questions = session["questions"]
    if question_idx != len(questions) - 1 or questions[question_idx]["answer"] is not None:
        raise InterviewError("That question has already been answered.", 409)

    # A spoken answer: the reviewed transcript is the answer text; the take carries the speech metrics.
    speech_doc = None
    if speech_take_id and not skipped:
        speech_doc = await speech.speech_for_answer(session, question_idx, speech_take_id, text or "")

    now = _now()
    current = questions[question_idx]
    asked = current["asked_at"]
    asked = asked if asked.tzinfo else asked.replace(tzinfo=UTC)
    answer = {"text": None if skipped else text, "skipped": skipped, "submitted_at": now,
              "response_seconds": min(int((now - asked).total_seconds()), 86_400),
              "mode": "voice" if speech_doc else "text", "speech": speech_doc,
              "vision": await vision.question_vision(session["_id"], question_idx)
              if session["config"].get("camera") else None}
    # Atomic claim of the question: a double submit gets 409 instead of a second LLM call.
    res = await db.interviews.update_one(
        {"_id": session["_id"], "status": "active", f"questions.{question_idx}.answer": None},
        {"$set": {f"questions.{question_idx}.answer": answer, "updated_at": now}},
    )
    if res.modified_count == 0:
        raise InterviewError("That question has already been answered.", 409)
    current["answer"] = answer
    await speech.finalise_question(session["_id"], question_idx, speech_doc["take_id"] if speech_doc else None)

    config = InterviewConfig(**session["config"])
    plan = session["plan"]
    state = DifficultyState.from_doc(session["difficulty"])
    next_slot_i = session["slot_cursor"] + 1
    has_next = next_slot_i < len(plan)
    follow_up_allowed = not current["is_follow_up"] and session["follow_ups"] < MAX_FOLLOW_UPS

    turn: TurnOut | None = None
    inc: dict = {}
    llm = get_llm()
    if llm is not None and not skipped:
        transcript = [{"question": q["text"], "answer": (q["answer"] or {}).get("text") or "(skipped)"}
                      for q in questions[:-1]]
        nxt = None
        if has_next:
            p = plan[next_slot_i]
            nxt = {"category": p["category"], "domain": p.get("domain"), "planned_topic": p.get("topic"),
                   "planned_question": p["planned"]}

        def check(out: TurnOut):
            # A missing next_question is not worth a repair round-trip: the planned question is used instead.
            texts = [out.follow_up] + ([out.next_question.easier, out.next_question.same, out.next_question.harder]
                                       if out.next_question else [])
            return _lang_problem(texts, config.language)

        try:
            turn, results = await complete_json(
                llm,
                turn_messages(session["brief"], transcript, current, text or "", nxt, follow_up_allowed,
                              state.name, config.language),
                TurnOut,
                check=check,
            )
            inc = _usage(results)
        except LLMError as e:
            logger.warning("Interview turn failed (%s); continuing with planned questions", e.kind)
            inc = {"llm_usage.calls": 1, "llm_usage.failures": 1}

    quality = turn.assessment.quality if turn else (None if skipped else 3)
    direction = state.update(quality)
    sets: dict = {"difficulty": state.to_doc(), "updated_at": _now()}
    if turn:
        sets[f"questions.{question_idx}.assessment"] = turn.assessment.model_dump()

    new_q = None
    if turn and turn.follow_up and follow_up_allowed and turn.assessment.quality <= FOLLOW_UP_MAX_QUALITY:
        slot_item = plan[current["slot"]]
        new_q = _question(question_idx + 1, current["slot"], turn.follow_up, slot_item, state.name, "llm",
                          is_follow_up=True, parent_idx=current["idx"] if not current["is_follow_up"] else
                          current["parent_idx"])
        inc["follow_ups"] = 1
    elif has_next:
        p = plan[next_slot_i]
        if turn and turn.next_question:
            text_next = getattr(turn.next_question, direction)
            new_q = _question(question_idx + 1, next_slot_i, text_next, p, state.name, "llm")
        else:
            new_q = _question(question_idx + 1, next_slot_i, p["planned"], p, p["difficulty"], p["source"])
        sets["slot_cursor"] = next_slot_i

    if new_q is not None:
        # Setting index == current length appends; the filter makes concurrent writers fail instead of clobbering.
        sets[f"questions.{question_idx + 1}"] = new_q
    else:
        sets |= {"status": "completed", "completed_at": _now()}
    update: dict = {"$set": sets}
    if inc:
        update["$inc"] = inc
    await db.interviews.update_one(
        {"_id": session["_id"], "status": "active", f"questions.{question_idx + 1}": {"$exists": False}}, update
    )
    if new_q is not None and new_q["source"] == "llm":
        await bank.save_generated(
            [{"text": new_q["text"], "category": new_q["category"], "domain": new_q["domain"],
              "difficulty": new_q["difficulty"]}],
            config.language,
        )
    return await db.interviews.find_one({"_id": session["_id"]})


async def end_session(session: dict) -> dict:
    from app.speech import service as speech

    db = get_db()
    if session["status"] != "active":
        raise InterviewError("This interview has already finished.", 409)
    answered = any(q["answer"] and not q["answer"]["skipped"] for q in session["questions"])
    await db.interviews.update_one(
        {"_id": session["_id"], "status": "active"},
        {"$set": {"status": "completed" if answered else "abandoned", "completed_at": _now(),
                  "ended_early": True, "updated_at": _now()}},
    )
    await speech.delete_unused_takes(session["_id"])  # recordings of the unanswered question
    return await db.interviews.find_one({"_id": session["_id"]})
