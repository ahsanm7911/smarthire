import asyncio
import logging
import uuid
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import PurePath

from bson import ObjectId

from app.db.mongo import get_db
from app.resume_parser import ParseError, parse_resume
from app.resume_parser.dates import total_months
from app.resume_parser.domains import infer_domains
from app.resume_parser.extractors.skills import canonical
from app.resume_parser.schemas import EditableProfile
from app.storage import get_storage

logger = logging.getLogger("smarthire")

PDF_TYPE = "application/pdf"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ALLOWED = {".pdf": PDF_TYPE, ".docx": DOCX_TYPE}


class ResumeValidationError(Exception):
    pass


def _sniff(data: bytes, ext: str) -> bool:
    """Check real file content (magic bytes), not just the extension."""
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(BytesIO(data)) as z:
                names = set(z.namelist())
            return "[Content_Types].xml" in names and "word/document.xml" in names
        except zipfile.BadZipFile:
            return False
    return False


def _safe_display_name(filename: str) -> str:
    name = PurePath(filename.replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"/\\|?*')
    return name[:150] or "resume"


def validate_resume(filename: str | None, data: bytes, max_bytes: int) -> tuple[str, str]:
    """Returns (extension, content_type) or raises ResumeValidationError."""
    if not filename:
        raise ResumeValidationError("A file name is required.")
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED:
        raise ResumeValidationError("Only PDF and DOCX files are allowed.")
    if len(data) == 0:
        raise ResumeValidationError("The file is empty.")
    if len(data) > max_bytes:
        raise ResumeValidationError(f"File is too large (max {max_bytes // (1024 * 1024)} MB).")
    if not _sniff(data, ext):
        raise ResumeValidationError("File content does not match a valid PDF or DOCX document.")
    return ext, ALLOWED[ext]


async def save_resume(user: dict, filename: str, data: bytes, ext: str, content_type: str) -> dict:
    db = get_db()
    storage_key = f"resumes/{user['_id']}/{uuid.uuid4().hex}{ext}"
    await get_storage().save(storage_key, data, content_type)

    # Only one active resume per user: the newest upload.
    await db.resumes.update_many({"user_id": user["_id"]}, {"$set": {"is_active": False}})
    doc = {
        "user_id": user["_id"],
        "original_filename": _safe_display_name(filename),
        "storage_key": storage_key,
        "content_type": content_type,
        "size": len(data),
        "uploaded_at": datetime.now(UTC),
        "is_active": True,
        "parse_status": "pending",
        "parse_error": None,
        "parsed_at": None,
        "parsed_profile": None,  # raw parser output (with meta)
        "profile": None,  # user-reviewed version used by later modules
        "profile_edited": False,
    }
    result = await db.resumes.insert_one(doc)
    doc["_id"] = result.inserted_id
    return await analyse_resume(doc)


async def analyse_resume(doc: dict, reset_edits: bool = False) -> dict:
    """Run the parser on a stored resume and save the result. Never raises for parse problems."""
    db = get_db()
    ext = PurePath(doc["storage_key"]).suffix.lower()
    changes: dict = {"parsed_at": datetime.now(UTC)}
    try:
        data = await get_storage().open(doc["storage_key"])
        profile = await asyncio.to_thread(parse_resume, data, ext)
    except ParseError as e:
        changes |= {"parse_status": "failed", "parse_error": str(e)}
    except Exception:
        logger.exception("Resume analysis failed for %s", doc["_id"])
        changes |= {"parse_status": "failed", "parse_error": "Unexpected error while analysing the resume."}
    else:
        parsed = profile.model_dump(mode="python")
        changes |= {"parse_status": "completed", "parse_error": None, "parsed_profile": parsed}
        if reset_edits or not doc.get("profile_edited"):
            changes |= {"profile": _editable(parsed), "profile_edited": False}
    await db.resumes.update_one({"_id": doc["_id"]}, {"$set": changes})
    return {**doc, **changes}


def _editable(profile: dict) -> dict:
    return EditableProfile.model_validate({k: v for k, v in profile.items() if k != "meta"}).model_dump()


def _normalise_user_profile(data: EditableProfile) -> dict:
    """Tidy user edits: canonical skill names/categories, no duplicates, derived fields recomputed."""
    skills, seen = [], set()
    for sk in data.skills:
        entry = canonical(sk.name)
        name = entry.name if entry else sk.name
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        skills.append(
            sk.model_copy(update={"name": name, "category": entry.category if entry else (sk.category or "Other")})
        )
    data = data.model_copy(update={"skills": skills})
    months = total_months([(x.start, x.end, x.is_current) for x in data.experience])
    return data.model_copy(
        update={"total_experience_months": months, "domains": infer_domains(skills)}
    ).model_dump()


async def update_profile(resume: dict, data: EditableProfile) -> dict:
    profile = _normalise_user_profile(data)
    await get_db().resumes.update_one(
        {"_id": resume["_id"]}, {"$set": {"profile": profile, "profile_edited": True}}
    )
    return {**resume, "profile": profile, "profile_edited": True}


async def get_candidate_profile(user: dict) -> dict | None:
    """Everything Module 3 needs to personalise questions: reviewed resume profile + user preferences."""
    resume = await get_db().resumes.find_one(
        {"user_id": user["_id"], "is_active": True, "parse_status": "completed"}
    )
    if resume is None or not resume.get("profile"):
        return None
    return {
        "resume_id": str(resume["_id"]),
        "full_name": user["full_name"],
        "field_of_interest": user.get("field_of_interest"),
        "experience_level": user.get("experience_level"),
        "preferred_language": user.get("preferred_language", "en"),
        "profile_edited": resume.get("profile_edited", False),
        "profile": resume["profile"],
    }


async def list_resumes(user: dict) -> list[dict]:
    cursor = get_db().resumes.find({"user_id": user["_id"]}).sort("uploaded_at", -1)
    return await cursor.to_list(length=100)


async def get_owned_resume(user: dict, resume_id: str) -> dict | None:
    """Returns the resume only if it belongs to the user (no info leak otherwise)."""
    if not ObjectId.is_valid(resume_id):
        return None
    return await get_db().resumes.find_one({"_id": ObjectId(resume_id), "user_id": user["_id"]})


async def delete_resume(user: dict, resume: dict) -> None:
    db = get_db()
    await get_storage().delete(resume["storage_key"])
    await db.resumes.delete_one({"_id": resume["_id"]})
    if resume.get("is_active"):
        latest = await db.resumes.find_one({"user_id": user["_id"]}, sort=[("uploaded_at", -1)])
        if latest:
            await db.resumes.update_one({"_id": latest["_id"]}, {"$set": {"is_active": True}})
