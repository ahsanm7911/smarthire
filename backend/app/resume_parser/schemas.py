"""Structured candidate profile produced by the resume parser.

`EditableProfile` is what users may change (validated strictly on PUT);
`CandidateProfile` adds parser metadata that only the server writes.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Medium = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]
# "YYYY" or "YYYY-MM"
DateStr = Annotated[str, StringConstraints(pattern=r"^\d{4}(-(0[1-9]|1[0-2]))?$")]

SectionName = Literal[
    "header", "summary", "education", "experience", "skills", "projects",
    "certifications", "languages", "other", "user",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Contact(_Model):
    name: Short | None = None
    email: Short | None = None
    phone: Short | None = None
    location: Short | None = None
    links: list[Short] = Field(default_factory=list, max_length=10)


class Skill(_Model):
    name: Short
    category: Short = "Other"
    sections: list[SectionName] = Field(default_factory=list, max_length=10)
    mentions: int = Field(default=0, ge=0, le=1000)
    source: Literal["parser", "user"] = "parser"


class Education(_Model):
    degree: Short
    field: Short | None = None
    institution: Short | None = None
    start: DateStr | None = None
    end: DateStr | None = None
    grade: Short | None = None


class Experience(_Model):
    title: Short | None = None
    company: Short | None = None
    location: Short | None = None
    start: DateStr | None = None
    end: DateStr | None = None
    is_current: bool = False
    highlights: list[Medium] = Field(default_factory=list, max_length=20)


class Project(_Model):
    name: Short
    year: DateStr | None = None
    description: Long | None = None
    technologies: list[Short] = Field(default_factory=list, max_length=30)


class Certification(_Model):
    name: Short
    issuer: Short | None = None
    year: DateStr | None = None


class Language(_Model):
    name: Short
    proficiency: Short | None = None


class EditableProfile(_Model):
    contact: Contact = Field(default_factory=Contact)
    summary: Long | None = None
    skills: list[Skill] = Field(default_factory=list, max_length=200)
    education: list[Education] = Field(default_factory=list, max_length=20)
    experience: list[Experience] = Field(default_factory=list, max_length=30)
    projects: list[Project] = Field(default_factory=list, max_length=30)
    certifications: list[Certification] = Field(default_factory=list, max_length=30)
    languages: list[Language] = Field(default_factory=list, max_length=15)
    total_experience_months: int = Field(default=0, ge=0, le=1200)
    domains: list[Short] = Field(default_factory=list, max_length=15)


class ParseMeta(_Model):
    parser_version: str
    parsed_at: datetime
    char_count: int
    sections_found: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    ner_enabled: bool = False


class CandidateProfile(EditableProfile):
    meta: ParseMeta
