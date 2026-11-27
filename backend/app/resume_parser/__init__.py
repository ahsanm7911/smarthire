"""SmartHire resume parser (Module 2).

    profile = parse_resume(file_bytes, ".pdf")

Pure and web-independent: no database or HTTP code, so it can be unit-tested and
evaluated on its own (see backend/eval/).
"""

from datetime import UTC, datetime

from app.resume_parser import nlp
from app.resume_parser.domains import infer_domains
from app.resume_parser.extract_text import ExtractionError, extract_lines
from app.resume_parser.extractors.certifications import extract_certifications
from app.resume_parser.extractors.contact import extract_contact
from app.resume_parser.extractors.education import extract_education
from app.resume_parser.extractors.experience import extract_experience
from app.resume_parser.extractors.languages import extract_languages
from app.resume_parser.extractors.projects import extract_projects
from app.resume_parser.extractors.skills import extract_skills
from app.resume_parser.schemas import CandidateProfile, ParseMeta
from app.resume_parser.sections import Sections, split_sections

PARSER_VERSION = "1.0.0"
MIN_TEXT_CHARS = 100


class ParseError(Exception):
    """Raised when a resume can't be analysed. The message is safe to show users."""


def parse_resume(data: bytes, ext: str) -> CandidateProfile:
    try:
        lines = extract_lines(data, ext)
    except ExtractionError as e:
        raise ParseError(str(e)) from e

    char_count = sum(len(ln.text) for ln in lines)
    if char_count < MIN_TEXT_CHARS:
        raise ParseError(
            "No readable text was found. Scanned or image-only resumes are not supported; "
            "please upload a text-based PDF or DOCX."
        )

    secs = split_sections(lines)
    warnings: list[str] = []
    if not secs.order:
        # No recognisable headings: scan everything as if it were one big section.
        warnings.append("No section headings were recognised; results may be incomplete.")
        secs = Sections(header=lines[:6], by_name={"skills": lines, "experience": lines})

    for name, label in [("skills", "skills"), ("education", "education"), ("experience", "work experience")]:
        if name not in secs.by_name:
            warnings.append(f"No {label} section was found.")

    skills = extract_skills(secs)
    experience, months = extract_experience(secs.get("experience"))
    summary = " ".join(ln.text for ln in secs.get("summary")).strip() or None

    return CandidateProfile(
        contact=extract_contact(secs, lines),
        summary=summary[:3000] if summary else None,
        skills=skills,
        education=extract_education(secs.get("education")),
        experience=experience,
        projects=extract_projects(secs.get("projects")),
        certifications=extract_certifications(secs.get("certifications")),
        languages=extract_languages(secs.get("languages")),
        total_experience_months=months,
        domains=infer_domains(skills),
        meta=ParseMeta(
            parser_version=PARSER_VERSION,
            parsed_at=datetime.now(UTC),
            char_count=char_count,
            sections_found=secs.order,
            warnings=warnings,
            ner_enabled=nlp.ner_available(),
        ),
    )


__all__ = ["PARSER_VERSION", "ParseError", "parse_resume"]
