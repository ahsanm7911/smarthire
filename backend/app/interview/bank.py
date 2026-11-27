"""Question bank in MongoDB: curated seed questions (fallback) + saved LLM-generated questions."""

import hashlib
import json
import re
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from pymongo import UpdateOne

from app.db.mongo import get_db
from app.interview.schemas import Category, Difficulty, Language

SEED_PATH = Path(__file__).parent / "data" / "seed_questions.json"
_LEVEL = {"e": "easy", "m": "medium", "h": "hard"}


def text_hash(text: str) -> str:
    norm = re.sub(r"[^\w]+", " ", text.lower(), flags=re.U).strip()
    return hashlib.sha256(norm.encode()).hexdigest()[:32]


@lru_cache
def seed_items() -> list[dict]:
    raw = json.loads(SEED_PATH.read_text(encoding="utf-8"))["questions"]
    return [
        {
            "text": {"en": q["en"], "ur": q["ur"]},
            "category": q["c"],
            "domain": q["d"],
            "difficulty": _LEVEL[q["l"]],
            "tags": [],
            "source": "seed",
            "active": True,
            "hash": text_hash(q["en"]),
        }
        for q in raw
    ]


async def seed(force: bool = False) -> int:
    """Upsert the curated questions. Idempotent; returns the number of new questions."""
    db = get_db()
    if not force and await db.question_bank.count_documents({"source": "seed"}, limit=1):
        return 0
    now = datetime.now(UTC)
    ops = [
        UpdateOne(
            {"hash": q["hash"]},
            {"$set": {k: v for k, v in q.items() if k != "hash"},
             "$setOnInsert": {"hash": q["hash"], "times_served": 0, "created_at": now}},
            upsert=True,
        )
        for q in seed_items()
    ]
    res = await db.question_bank.bulk_write(ops, ordered=False)
    return res.upserted_count


async def pick(
    category: Category,
    domain: str | None,
    difficulty: Difficulty,
    language: Language,
    exclude: set[str] | None = None,
) -> dict | None:
    """A random active question, relaxing filters step by step: exact → any difficulty → general domain → any."""
    db = get_db()
    exclude_ids = list(exclude or [])
    base = {"category": category, "active": True, f"text.{language}": {"$exists": True, "$ne": ""}}
    if exclude_ids:
        base["hash"] = {"$nin": exclude_ids}
    attempts = []
    if domain:
        attempts += [{"domain": domain, "difficulty": difficulty}, {"domain": domain}]
    attempts += [{"domain": None, "difficulty": difficulty}, {"domain": None}, {}]
    for extra in attempts:
        cursor = await db.question_bank.aggregate([{"$match": {**base, **extra}}, {"$sample": {"size": 1}}])
        docs = await cursor.to_list(1)
        if docs:
            doc = docs[0]
            await db.question_bank.update_one({"_id": doc["_id"]}, {"$inc": {"times_served": 1}})
            return doc
    return None


async def save_generated(items: list[dict], language: Language) -> None:
    """Store LLM questions for analytics/admin review (inactive until approved in Module 8)."""
    if not items:
        return
    now = datetime.now(UTC)
    ops = [
        UpdateOne(
            {"hash": text_hash(q["text"])},
            {"$setOnInsert": {
                "hash": text_hash(q["text"]), "text": {language: q["text"]}, "category": q["category"],
                "domain": q.get("domain"), "difficulty": q["difficulty"], "tags": [t for t in [q.get("anchor")] if t],
                "source": "llm", "active": False, "times_served": 0, "created_at": now,
            }},
            upsert=True,
        )
        for q in items
    ]
    await get_db().question_bank.bulk_write(ops, ordered=False)
