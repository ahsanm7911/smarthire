"""Split resume lines into named sections by detecting headings."""

import re
from dataclasses import dataclass, field

from app.resume_parser.extract_text import Line

SECTION_SYNONYMS: dict[str, list[str]] = {
    "summary": [
        "summary", "professional summary", "career summary", "profile", "professional profile",
        "about", "about me", "objective", "career objective", "personal statement", "overview",
        "career profile", "introduction",
    ],
    "education": [
        "education", "academic background", "academics", "academic qualifications", "qualifications",
        "educational background", "education and training", "academic record", "academic history",
        "educational qualifications", "education & training", "academic details",
    ],
    "experience": [
        "experience", "work experience", "professional experience", "employment", "employment history",
        "work history", "career history", "internships", "internship", "internship experience",
        "relevant experience", "industry experience", "professional background", "experience & internships",
        "work & internships",
    ],
    "skills": [
        "skills", "technical skills", "core skills", "key skills", "core competencies", "competencies",
        "technologies", "technical expertise", "expertise", "skills & tools", "skills and tools",
        "tools & technologies", "tools and technologies", "tech stack", "technical proficiencies",
        "skill set", "skillset", "it skills", "computer skills", "professional skills", "soft skills",
        "skills & abilities", "areas of expertise", "technical summary",
    ],
    "projects": [
        "projects", "academic projects", "personal projects", "key projects", "selected projects",
        "notable projects", "project experience", "projects & research", "university projects",
        "major projects", "side projects", "portfolio",
    ],
    "certifications": [
        "certifications", "certificates", "certification", "licenses & certifications",
        "licenses and certifications", "courses & certifications", "courses and certifications",
        "training & certifications", "certifications & training", "professional certifications",
        "courses", "online courses", "trainings", "training", "professional development",
    ],
    "languages": ["languages", "language skills", "spoken languages", "language proficiency"],
    "other": [
        "achievements", "awards", "honors", "honours", "awards & achievements", "achievements & awards",
        "honors & awards", "activities", "extracurricular activities", "extra-curricular activities",
        "achievements & activities", "leadership", "leadership & activities", "volunteer experience",
        "volunteering", "interests", "hobbies", "hobbies & interests", "references", "publications",
        "research", "co-curricular activities", "memberships", "affiliations", "personal details",
        "personal information", "declaration",
    ],
    "contact": ["contact", "contact information", "contact details", "contact info", "get in touch"],
}

_LOOKUP = {syn: name for name, syns in SECTION_SYNONYMS.items() for syn in syns}


def _key(text: str) -> str:
    t = text.lower().replace(" and ", " & ")
    t = re.sub(r"[^a-z& -]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -&")
    return t


def heading_section(line: Line) -> str | None:
    """Return the section name if this line is a section heading."""
    text = line.text.strip().rstrip(":").strip()
    if not text or "\t" in text or len(text) > 45 or line.bullet:
        return None
    key = _key(text)
    if len(key.split()) > 5:
        return None
    return _LOOKUP.get(key) or _LOOKUP.get(key.replace(" & ", " and "))


_INLINE_RE = re.compile(r"^\s*(?P<head>[A-Za-z &/-]{3,40}?)\s*:\s*(?P<rest>.+)$")


@dataclass
class Sections:
    header: list[Line] = field(default_factory=list)
    by_name: dict[str, list[Line]] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)

    def get(self, name: str) -> list[Line]:
        return self.by_name.get(name, [])

    def text(self, name: str) -> str:
        return "\n".join(ln.text for ln in self.get(name))


def split_sections(lines: list[Line]) -> Sections:
    secs = Sections()
    current: str | None = None
    for ln in lines:
        name = heading_section(ln)
        if name is not None:
            current = name
            secs.by_name.setdefault(name, [])
            if name not in secs.order:
                secs.order.append(name)
            continue
        # "Languages: English, Urdu" outside a skills block → languages section only.
        if current != "skills" and not ln.bullet and (m := _INLINE_RE.match(ln.text)):
            inline = _LOOKUP.get(_key(m.group("head")))
            if inline in ("languages", "skills"):
                secs.by_name.setdefault(inline, []).append(Line(text=m.group("rest"), bullet=False))
                if inline not in secs.order:
                    secs.order.append(inline)
                continue
        if current is None:
            secs.header.append(ln)
        else:
            secs.by_name[current].append(ln)
    return secs
