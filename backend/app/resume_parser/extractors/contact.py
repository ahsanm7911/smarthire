import re

from app.resume_parser import nlp
from app.resume_parser.dates import RANGE_RE
from app.resume_parser.extract_text import Line
from app.resume_parser.lexicon import CITIES, COUNTRIES, TITLE_WORDS, has_place
from app.resume_parser.schemas import Contact
from app.resume_parser.sections import Sections, heading_section

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{7,}\d(?![\w])")
LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com/(?:in|pub)/[\w\-%.]+|github\.com/[\w\-.]+|gitlab\.com/[\w\-.]+"
    r"|behance\.net/[\w\-.]+|kaggle\.com/[\w\-.]+|medium\.com/@?[\w\-.]+|dribbble\.com/[\w\-.]+"
    r"|leetcode\.com/(?:u/)?[\w\-.]+|stackoverflow\.com/users/[\w\-./]+)"
    r"|https?://[^\s|,;<>\"']+",
    re.I,
)
_LABEL = re.compile(r"^(?:address|location|city|based in|residence|lives in)\s*[:\-]\s*", re.I)
_NAME_TOKEN = re.compile(r"^[A-Z][A-Za-z'\-.]*$|^[A-Z]{2,}$")
_NOT_NAME = {"resume", "curriculum", "vitae", "cv", "profile", "contact", "portfolio"}


def _email(text: str) -> str | None:
    # Narrow columns can wrap the end of an address onto the next line ("…@example.co" / "m").
    text = re.sub(r"(@[\w.-]+)\n([a-z]{1,4})\b(?!\S)", r"\1\2", text)
    m = EMAIL_RE.search(text)
    return m.group(0) if m else None


def _phone(text: str) -> str | None:
    for m in PHONE_RE.finditer(text):
        cand = m.group(0).strip()
        digits = re.sub(r"\D", "", cand)
        if not 10 <= len(digits) <= 15 or RANGE_RE.search(cand):
            continue
        if re.fullmatch(r"(19|20)\d{2}\D+(19|20)\d{2}", cand):
            continue
        return re.sub(r"\s+", " ", cand)
    return None


def _links(text: str) -> list[str]:
    out = []
    for m in LINK_RE.finditer(text):
        link = m.group(0).rstrip(".,);")
        if "@" in link or link.lower() in (x.lower() for x in out):
            continue
        out.append(link)
    return out[:10]


def _looks_like_name(text: str) -> bool:
    text = text.strip()
    if not 3 <= len(text) <= 50 or re.search(r"[\d@|:/]", text):
        return False
    tokens = text.split()
    if not 2 <= len(tokens) <= 5:
        return False
    lows = {t.lower().strip(".,") for t in tokens}
    if lows & (TITLE_WORDS | _NOT_NAME) or has_place(text):
        return False
    return all(_NAME_TOKEN.match(t) for t in tokens)


def _name(header: list[Line], all_lines: list[Line]) -> str | None:
    candidates = header[:6] + all_lines[:3]
    for ln in candidates:
        if heading_section(ln) is not None:
            continue
        first = ln.text.split("\t")[0].strip()
        if _looks_like_name(first):
            return first.title() if first.isupper() else first
    people = nlp.entities("\n".join(ln.text for ln in candidates), {"PERSON"})
    return people[0] if people else None


def _location(lines: list[Line]) -> str | None:
    for ln in lines:
        for seg in re.split(r"\s*[|•·;\t]\s*|\s{3,}", ln.text):
            seg = _LABEL.sub("", seg.strip())
            if not seg or "@" in seg or re.search(r"\d{5,}|https?:|\.com", seg) or len(seg) > 60:
                continue
            low = seg.lower()
            if any(re.search(rf"\b{re.escape(c)}\b", low) for c in CITIES | COUNTRIES) and len(seg.split()) <= 6:
                return seg.strip(" ,")
    places = nlp.entities("\n".join(ln.text for ln in lines), {"GPE"})
    return places[0] if places else None


def extract_contact(secs: Sections, all_lines: list[Line]) -> Contact:
    full = "\n".join(ln.text for ln in all_lines)
    header_and_contact = secs.header + secs.get("contact")
    head_text = "\n".join(ln.text for ln in header_and_contact)
    return Contact(
        name=_name(secs.header, all_lines),
        email=_email(head_text) or _email(full),
        phone=_phone(head_text) or _phone(full),
        location=_location(header_and_contact[:12]),
        links=_links(head_text) or _links(full),
    )
