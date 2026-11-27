from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.resume_parser.schemas import CandidateProfile, EditableProfile

ParseStatus = Literal["pending", "completed", "failed"]


class ResumeOut(BaseModel):
    id: str
    original_filename: str
    content_type: str
    size: int
    uploaded_at: datetime
    is_active: bool
    parsed: bool
    parse_status: ParseStatus
    parse_error: str | None = None
    profile_edited: bool = False

    @classmethod
    def from_doc(cls, doc: dict) -> "ResumeOut":
        return cls(
            id=str(doc["_id"]),
            original_filename=doc["original_filename"],
            content_type=doc["content_type"],
            size=doc["size"],
            uploaded_at=doc["uploaded_at"],
            is_active=doc.get("is_active", False),
            parsed=doc.get("parse_status") == "completed",
            # Resumes uploaded before Module 2 have no status yet.
            parse_status=doc.get("parse_status", "pending"),
            parse_error=doc.get("parse_error"),
            profile_edited=doc.get("profile_edited", False),
        )


class ResumeProfileOut(BaseModel):
    resume: ResumeOut
    profile: EditableProfile | None
    parsed_profile: CandidateProfile | None

    @classmethod
    def from_doc(cls, doc: dict) -> "ResumeProfileOut":
        return cls(
            resume=ResumeOut.from_doc(doc),
            profile=doc.get("profile"),
            parsed_profile=doc.get("parsed_profile"),
        )


class CandidateProfileOut(BaseModel):
    resume_id: str
    full_name: str
    field_of_interest: str | None
    experience_level: str | None
    preferred_language: str
    profile_edited: bool
    profile: EditableProfile


class TaxonomySkill(BaseModel):
    name: str
    category: str
