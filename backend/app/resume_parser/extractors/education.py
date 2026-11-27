import re
from dataclasses import dataclass, field

from app.resume_parser import nlp
from app.resume_parser.dates import find_range, remove_dates
from app.resume_parser.extract_text import Line
from app.resume_parser.lexicon import INSTITUTION_RE, is_place
from app.resume_parser.schemas import Education

DEGREE_RE = re.compile(
    r"(?:(?i:\b(?:bachelor(?:'s|s)?|master(?:'s|s)?|doctor(?:ate)?\s+of|associate\s+degree|"
    r"intermediate|matric(?:ulation)?|high\s+school|diploma|a[- ]levels?|o[- ]levels?)\b)"
    r"|\b(?:Ph\.?\s?D|M\.?Phil|BSc|B\.Sc|B\.S|BSCS|BSSE|BSIT|BSAI|BSDS|BS|BE|B\.E|B\.Tech|BTech|BBA|BCS|"
    r"MBA|MCS|MSc|M\.Sc|MS|M\.S|MSCS|MSSE|M\.Tech|MTech|F\.?Sc|FA|ICS|I\.Com|ICom|HSSC|SSC|DAE|GCSE)\b)"
)
GRADE_RE = re.compile(
    r"(?:C?GPA|CPI)\s*[:\-]?\s*(\d(?:\.\d{1,2})?)\s*(?:/\s*(\d(?:\.\d{1,2})?))?"
    r"|(\d{2,3}(?:\.\d{1,2})?)\s*%"
    r"|\b((?:first|second|third|1st|2nd|3rd)\s+division|grade\s+[A-D][+]?|distinction)\b",
    re.I,
)
_SPLIT = re.compile(r"\t|\s+[—–|]\s+|\s+-\s+")


@dataclass
class _Entry:
    degree_line: Line | None = None
    inst_line: Line | None = None
    others: list[Line] = field(default_factory=list)

    def lines(self) -> list[Line]:
        return [x for x in (self.degree_line, self.inst_line) if x] + self.others


def _grade(text: str) -> str | None:
    m = GRADE_RE.search(text)
    if not m:
        return None
    if m.group(1):
        return f"{m.group(1)}/{m.group(2)}" if m.group(2) else m.group(1)
    if m.group(3):
        return f"{m.group(3)}%"
    return m.group(4).title()


def _clean_part(text: str) -> str:
    text = remove_dates(text)
    text = GRADE_RE.sub("", text)
    text = re.sub(r"\(\s*\)|\bwith\s*$|[,;:]\s*$", "", text).strip(" ,;:-–—|")
    return re.sub(r"\s{2,}", " ", text)


def _institution(text: str) -> str | None:
    for part in _SPLIT.split(text):
        if not INSTITUTION_RE.search(part):
            continue
        # "BS CS, FAST National University, Lahore" → the comma-piece naming the institution
        pieces = [p.strip() for p in _clean_part(part).split(",") if p.strip()]
        for piece in pieces:
            if INSTITUTION_RE.search(piece) and not DEGREE_RE.search(piece):
                return piece
        return pieces[0] if pieces else None
    return None


def _degree_and_field(text: str) -> tuple[str, str | None]:
    parts = [p for p in _SPLIT.split(text) if p.strip()]
    part = next((p for p in parts if DEGREE_RE.search(p)), text)
    # "BS Computer Science, FAST University" → drop the institution tail
    if "," in part:
        head, tail = part.split(",", 1)
        if INSTITUTION_RE.search(tail) or is_place(tail):
            part = head
    degree = _clean_part(part)
    field_ = None
    # "Bachelor of Science in Software Engineering" → field after " in "; else after " of "
    if m := (re.search(r"\bin\s+([A-Z][\w&/().' -]+)$", degree) or re.search(r"\bof\s+([A-Z][\w&/().' -]+)$", degree)):
        field_ = m.group(1).strip()
    elif m := DEGREE_RE.search(degree):
        rest = degree[m.end():].strip(" .()-,")
        rest = re.sub(r"^\(?hons?\.?\)?\s*", "", rest, flags=re.I).strip("() ")
        # "Intermediate (FSc Pre-Engineering)" → "Pre-Engineering"
        if (m2 := DEGREE_RE.match(rest)) and rest[m2.end():].strip():
            rest = rest[m2.end():].strip(" .-")
        field_ = rest or None
    return degree, field_


def extract_education(lines: list[Line]) -> list[Education]:
    entries: list[_Entry] = []
    cur: _Entry | None = None
    for ln in lines:
        if ln.bullet:
            if cur is not None:
                cur.others.append(ln)
            continue
        has_deg = bool(DEGREE_RE.search(ln.text))
        has_inst = bool(INSTITUTION_RE.search(ln.text))
        if has_deg:
            if cur is None or cur.degree_line is not None:
                # Institution listed first and degree second belong to the same entry.
                if cur is not None and cur.degree_line is None:
                    cur.degree_line = ln
                else:
                    cur = _Entry(degree_line=ln)
                    entries.append(cur)
            else:
                cur.degree_line = ln
            if has_inst and cur.inst_line is None:
                cur.inst_line = ln
        elif has_inst:
            if cur is None or cur.inst_line is not None:
                cur = _Entry(inst_line=ln)
                entries.append(cur)
            else:
                cur.inst_line = ln
        elif cur is not None:
            cur.others.append(ln)

    out: list[Education] = []
    for e in entries:
        if e.degree_line is None:
            continue
        degree, field_ = _degree_and_field(e.degree_line.text)
        if not degree:
            continue
        text_all = "\n".join(ln.text for ln in e.lines())
        institution = _institution(e.inst_line.text) if e.inst_line else None
        if institution is None:
            orgs = nlp.entities(text_all, {"ORG"})
            institution = orgs[0] if orgs else None
        rng = None
        for ln in e.lines():
            if rng := find_range(ln.text):
                break
        out.append(
            Education(
                degree=degree[:200],
                field=field_[:200] if field_ else None,
                institution=institution[:200] if institution else None,
                start=rng.start if rng else None,
                end=rng.end if rng else None,
                grade=_grade(text_all),
            )
        )
    return out[:20]
