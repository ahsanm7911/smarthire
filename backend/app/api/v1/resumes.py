from urllib.parse import quote

from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.deps import CurrentUser
from app.models.resume import ResumeOut, ResumeProfileOut, TaxonomySkill
from app.resume_parser.extractors.skills import taxonomy
from app.resume_parser.schemas import EditableProfile
from app.services import resume_service
from app.services.resume_service import ResumeValidationError
from app.storage import StorageError, get_storage

router = APIRouter(prefix="/resumes", tags=["resumes"])

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found")


@router.post("", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(file: UploadFile, user: CurrentUser) -> ResumeOut:
    max_bytes = get_settings().max_resume_bytes
    # Read at most max+1 bytes so an oversized upload can't exhaust memory.
    data = await file.read(max_bytes + 1)
    try:
        ext, content_type = resume_service.validate_resume(file.filename, data, max_bytes)
    except ResumeValidationError as e:
        code = (
            status.HTTP_413_CONTENT_TOO_LARGE
            if len(data) > max_bytes
            else status.HTTP_422_UNPROCESSABLE_CONTENT
        )
        raise HTTPException(code, str(e))
    doc = await resume_service.save_resume(user, file.filename, data, ext, content_type)
    return ResumeOut.from_doc(doc)


@router.get("", response_model=list[ResumeOut])
async def list_resumes(user: CurrentUser) -> list[ResumeOut]:
    return [ResumeOut.from_doc(d) for d in await resume_service.list_resumes(user)]


@router.get("/skills-taxonomy", response_model=list[TaxonomySkill])
async def skills_taxonomy(user: CurrentUser, response: Response) -> list[TaxonomySkill]:
    """Known skills, for autocomplete when users add skills to their profile."""
    response.headers["Cache-Control"] = "private, max-age=3600"
    entries = taxonomy().entries.values()
    return [TaxonomySkill(name=e.name, category=e.category) for e in sorted(entries, key=lambda e: e.name.lower())]


async def _owned(user: dict, resume_id: str) -> dict:
    doc = await resume_service.get_owned_resume(user, resume_id)
    if doc is None:
        raise _NOT_FOUND
    return doc


@router.get("/{resume_id}/profile", response_model=ResumeProfileOut)
async def get_profile(resume_id: str, user: CurrentUser) -> ResumeProfileOut:
    return ResumeProfileOut.from_doc(await _owned(user, resume_id))


@router.put("/{resume_id}/profile", response_model=ResumeProfileOut)
async def update_profile(resume_id: str, body: EditableProfile, user: CurrentUser) -> ResumeProfileOut:
    doc = await _owned(user, resume_id)
    if doc.get("parse_status") != "completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "This resume has not been analysed yet.")
    return ResumeProfileOut.from_doc(await resume_service.update_profile(doc, body))


@router.post("/{resume_id}/reparse", response_model=ResumeProfileOut)
async def reparse(resume_id: str, user: CurrentUser, reset: bool = False) -> ResumeProfileOut:
    """Analyse again. Keeps the user's edits unless `reset=true`."""
    doc = await _owned(user, resume_id)
    return ResumeProfileOut.from_doc(await resume_service.analyse_resume(doc, reset_edits=reset))


@router.get("/{resume_id}/file")
async def download_resume(resume_id: str, user: CurrentUser) -> Response:
    doc = await resume_service.get_owned_resume(user, resume_id)
    if doc is None:
        raise _NOT_FOUND
    try:
        data = await get_storage().open(doc["storage_key"])
    except StorageError:
        raise _NOT_FOUND
    filename = quote(doc["original_filename"])
    return Response(
        content=data,
        media_type=doc["content_type"],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(resume_id: str, user: CurrentUser) -> Response:
    doc = await resume_service.get_owned_resume(user, resume_id)
    if doc is None:
        raise _NOT_FOUND
    await resume_service.delete_resume(user, doc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
