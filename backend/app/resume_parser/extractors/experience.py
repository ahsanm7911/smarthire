import re
from dataclasses import dataclass, field

from app.resume_parser import nlp
from app.resume_parser.dates import DateRange, find_range, remove_dates, total_months
from app.resume_parser.extract_text import Line
from app.resume_parser.lexicon import ORG_WORDS, TITLE_WORDS, is_place, words
from app.resume_parser.schemas import Experience

_STRONG_SPLIT = re.compile(r"\t|\s+[—–|@·•]\s+|\s+-\s+|\s+at\s+|\s*\|\s*")


@dataclass
class _Entry:
    headers: list[Line] = field(default_factory=list)
    highlights: list[str] = field(default_factory=list)
    rng: DateRange | None = None


def _is_description(ln: Line) -> bool:
    t = ln.text.strip()
    return len(t) > 90 or (t.endswith(".") and len(t.split()) > 6)


def split_entries(lines: list[Line]) -> list[_Entry]:
    entries: list[_Entry] = []
    cur: _Entry | None = None
    for ln in lines:
        if ln.bullet or (cur is not None and cur.headers and _is_description(ln)):
            if cur is None:
                cur = _Entry()
                entries.append(cur)
            cur.highlights.append(ln.text)
            continue
        rng = find_range(ln.text)
        if cur is None or cur.highlights or (rng and cur.rng) or len(cur.headers) >= 3:
            cur = _Entry()
            entries.append(cur)
        cur.headers.append(ln)
        if rng and cur.rng is None:
            cur.rng = rng
    return entries


def _org_score(part: str) -> int:
    ws = words(part)
    score = 2 * len(ws & ORG_WORDS)
    if re.search(r"\b[A-Z]{2,}\b", part):
        score += 1
    return score


def _is_title(part: str) -> bool:
    return bool(words(part) & TITLE_WORDS)


def _strip(p: str) -> str:
    """Trim punctuation but keep balanced parentheses like "Acme (Pvt) Ltd"."""
    p = p.strip(" ,;:")
    while p.startswith("(") and p.count("(") > p.count(")"):
        p = p[1:].strip()
    while p.endswith(")") and p.count(")") > p.count("("):
        p = p[:-1].strip()
    if p.endswith("(") or p.startswith(")"):
        p = p.strip("()").strip()
    return p.strip(" ,;:")


def _parts(headers: list[Line]) -> list[str]:
    parts: list[str] = []
    for ln in headers:
        for p in _STRONG_SPLIT.split(ln.text):
            p = _strip(remove_dates(p))
            if p:
                parts.append(p)
    # "Nexora Technologies, Lahore, Pakistan" → company + separate location part
    split_parts: list[str] = []
    for p in parts:
        pieces = [x.strip() for x in p.split(",")]
        if all(is_place(x) for x in pieces):  # "Lahore, Pakistan" is one location
            split_parts.append(p)
            continue
        loc: list[str] = []
        while len(pieces) > 1 and is_place(pieces[-1]):
            loc.insert(0, pieces.pop())
        split_parts.append(", ".join(pieces))
        if loc:
            split_parts.append(", ".join(loc))
    parts = split_parts
    # "Data Analyst, Systems Ltd" → split on the comma when nothing else separated title/company
    if len(parts) == 1 and "," in parts[0] and not is_place(parts[0]):
        head, tail = parts[0].split(",", 1)
        if not is_place(tail):
            parts = [head.strip(), tail.strip()]
    return parts


def parse_entry(e: _Entry) -> Experience | None:
    parts = _parts(e.headers)
    location = next((p for p in parts if is_place(p)), None)
    rest = [p for p in parts if p != location]
    title = next((p for p in rest if _is_title(p)), None)
    others = [p for p in rest if p != title]
    company = None
    if others:
        scored = sorted(others, key=lambda p: -_org_score(p))
        company = scored[0] if _org_score(scored[0]) > 0 else others[0]
        if title is None and len(others) >= 2:
            # No job-title keyword: the first remaining part is most likely the title.
            title = others[0] if others[0] != company else others[1]
    if company is None:
        orgs = nlp.entities(" ".join(h.text for h in e.headers), {"ORG"})
        company = orgs[0] if orgs else None
    if title is None and company is None:
        return None
    rng = e.rng
    return Experience(
        title=title[:200] if title else None,
        company=company[:200] if company else None,
        location=location,
        start=rng.start if rng else None,
        end=rng.end if rng else None,
        is_current=rng.is_current if rng else False,
        highlights=[h[:500] for h in e.highlights[:20]],
    )


def extract_experience(lines: list[Line]) -> tuple[list[Experience], int]:
    items = [x for e in split_entries(lines) if (x := parse_entry(e)) is not None][:30]
    months = total_months([(x.start, x.end, x.is_current) for x in items])
    return items, months
