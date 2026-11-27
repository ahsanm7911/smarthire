from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings

_client: AsyncMongoClient | None = None


async def connect() -> None:
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncMongoClient(s.mongodb_uri, tz_aware=True, uuidRepresentation="standard")
        await ensure_indexes()


async def close() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


def get_client() -> AsyncMongoClient:
    if _client is None:
        raise RuntimeError("MongoDB client not initialised")
    return _client


def get_db() -> AsyncDatabase:
    return get_client()[get_settings().mongodb_db]


async def ensure_indexes() -> None:
    db = get_db()
    await db.users.create_index([("email", ASCENDING)], unique=True)
    await db.resumes.create_index([("user_id", ASCENDING), ("uploaded_at", ASCENDING)])
    await db.refresh_tokens.create_index([("token_hash", ASCENDING)], unique=True)
    await db.refresh_tokens.create_index([("user_id", ASCENDING)])
    # TTL index: Mongo removes expired refresh tokens automatically.
    await db.refresh_tokens.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    # Interviews: history listing + at most one active session per user.
    await db.interviews.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    await db.interviews.create_index(
        [("user_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"status": "active"},
        name="one_active_interview_per_user",
    )
    await db.speech_takes.create_index([("interview_id", ASCENDING), ("question_idx", ASCENDING)])
    await db.speech_takes.create_index([("user_id", ASCENDING)])
    await db.question_bank.create_index([("hash", ASCENDING)], unique=True)
    await db.question_bank.create_index(
        [("category", ASCENDING), ("domain", ASCENDING), ("difficulty", ASCENDING), ("active", ASCENDING)]
    )


async def ping() -> bool:
    try:
        await get_client().admin.command("ping")
        return True
    except Exception:
        return False
