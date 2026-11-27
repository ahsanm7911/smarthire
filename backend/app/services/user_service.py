from datetime import UTC, datetime

from bson import ObjectId
from pymongo import ReturnDocument

from app.core.security import hash_password, verify_password
from app.db.mongo import get_db
from app.models.user import UserUpdate
from app.services.auth_service import AuthError, revoke_all_for_user


async def get_user_by_id(user_id: str) -> dict | None:
    if not ObjectId.is_valid(user_id):
        return None
    return await get_db().users.find_one({"_id": ObjectId(user_id)})


async def update_profile(user: dict, data: UserUpdate) -> dict:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        return user
    changes["updated_at"] = datetime.now(UTC)
    return await get_db().users.find_one_and_update(
        {"_id": user["_id"]}, {"$set": changes}, return_document=ReturnDocument.AFTER
    )


async def change_password(user: dict, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user["password_hash"]):
        raise AuthError("Current password is incorrect")
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(new_password), "updated_at": datetime.now(UTC)}},
    )
    # Log out every other session after a password change.
    await revoke_all_for_user(user["_id"])
