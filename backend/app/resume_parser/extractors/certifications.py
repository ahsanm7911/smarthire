import re

from app.resume_parser.dates import SINGLE_RE, normalize_date, remove_dates
from app.resume_parser.extract_text import Line
from app.resume_parser.lexicon import ISSUERS
from app.resume_parser.schemas import Certification

_SPLIT = re.compile(r"\s+[—–|-]\s+|\s*\|\s*|\t|,\s+|\s+by\s+|\s*\(\s*(?=[A-Za-z])")
_ISSUER_RES = [(i, re.compile(rf"(?<![\w.]){re.escape(i)}(?![\w])", re.I)) for i in ISSUERS]


def _known_issuer(text: str) -> str | None:
    for name, rx in _ISSUER_RES:
        if rx.search(text):
            return name
    return None


def parse_cert(text: str) -> Certification | None:
    year = None
    if m := SINGLE_RE.search(text):
        year = normalize_date(m.group("d"))
    clean = remove_dates(text)
    clean = re.sub(r"^(?:certified|certificate)\s*[:\-]\s*", "", clean, flags=re.I).strip(" .;:")
    if not clean:
        return None
    parts = [p.strip(" ()[].;:") for p in _SPLIT.split(clean) if p and p.strip(" ()[].;:")]
    name, issuer = clean, None
    if len(parts) >= 2:
        last = re.sub(r"^issued\s+by\s+", "", parts[-1], flags=re.I)
        if _known_issuer(last) or len(last.split()) <= 4:
            name, issuer = " ".join(parts[:-1]) if len(parts) > 2 else parts[0], last
    if issuer is None:
        issuer = _known_issuer(name)
    name = re.sub(r"\s*\(\s*\)\s*$", "", name).strip(" -–—,")
    if len(name) < 3:
        return None
    return Certification(name=name[:200], issuer=issuer[:200] if issuer else None, year=year)


def extract_certifications(lines: list[Line]) -> list[Certification]:
    out: list[Certification] = []
    merged: list[str] = []
    for ln in lines:
        # A lowercase start without a bullet is a wrapped continuation of the previous item.
        if merged and not ln.bullet and ln.text[:1].islower():
            merged[-1] += " " + ln.text
        else:
            merged.append(ln.text)
    for text in merged:
        if c := parse_cert(text):
            out.append(c)
    return out[:30]
