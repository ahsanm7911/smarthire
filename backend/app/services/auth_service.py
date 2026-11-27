from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    dummy_verify,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.db.mongo import get_db
from app.models.user import RegisterRequest


class AuthError(Exception):
    """Generic auth failure; message is safe to show to the client."""


class EmailTakenError(Exception):
    pass


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    user: dict


async def register_user(data: RegisterRequest, role: str = "candidate") -> dict:
    now = datetime.now(UTC)
    doc = {
        "email": data.email,
        "password_hash": hash_password(data.password),
        "full_name": data.full_name,
        "role": role,
        "phone": None,
        "field_of_interest": None,
        "experience_level": None,
        "preferred_language": "en",
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await get_db().users.insert_one(doc)
    except DuplicateKeyError as e:
        raise EmailTakenError from e
    doc["_id"] = result.inserted_id
    return doc


async def authenticate(email: str, password: str) -> dict:
    user = await get_db().users.find_one({"email": email})
    if user is None:
        dummy_verify(password)  # equalise timing so account existence isn't leaked
        raise AuthError("Invalid email or password")
    if not verify_password(password, user["password_hash"]):
        raise AuthError("Invalid email or password")
    return user


async def issue_tokens(user: dict) -> IssuedTokens:
    s = get_settings()
    refresh = new_refresh_token()
    await get_db().refresh_tokens.insert_one(
        {
            "token_hash": hash_token(refresh),
            "user_id": user["_id"],
            "revoked": False,
            "created_at": datetime.now(UTC),
            "expires_at": datetime.now(UTC) + timedelta(days=s.refresh_token_ttl_days),
        }
    )
    access = create_access_token(str(user["_id"]), user["role"])
    return IssuedTokens(access_token=access, refresh_token=refresh, user=user)


async def rotate_refresh_token(refresh_token: str) -> IssuedTokens:
    db = get_db()
    token_hash = hash_token(refresh_token)
    now = datetime.now(UTC)

    # Atomically claim the token so two concurrent refreshes can't both succeed.
    claimed = await db.refresh_tokens.find_one_and_update(
        {"token_hash": token_hash, "revoked": False, "expires_at": {"$gt": now}},
        {"$set": {"revoked": True, "revoked_at": now}},
    )
    if claimed is None:
        existing = await db.refresh_tokens.find_one({"token_hash": token_hash})
        if existing is not None and existing.get("revoked"):
            # Reuse of a rotated token: likely stolen. Kill every session for this user.
            await revoke_all_for_user(existing["user_id"])
        raise AuthError("Session expired, please log in again")

    user = await db.users.find_one({"_id": claimed["user_id"]})
    if user is None:
        raise AuthError("Session expired, please log in again")
    return await issue_tokens(user)


async def revoke_refresh_token(refresh_token: str) -> None:
    await get_db().refresh_tokens.update_one(
        {"token_hash": hash_token(refresh_token)},
        {"$set": {"revoked": True, "revoked_at": datetime.now(UTC)}},
    )


async def revoke_all_for_user(user_id: ObjectId) -> None:
    await get_db().refresh_tokens.update_many(
        {"user_id": user_id, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": datetime.now(UTC)}},
    )
