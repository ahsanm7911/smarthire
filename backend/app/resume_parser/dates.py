"""Date and date-range parsing for resume text.

Dates are normalised to "YYYY-MM" (month known) or "YYYY" (year only).
"""

import re
from dataclasses import dataclass
from datetime import date

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_YEAR = r"(?:19[5-9]\d|20[0-4]\d)"
_YEAR_SHORT = r"(?:'\d{2})"
# One date: "Jun 2025", "June, 2025", "Jun '25", "06/2025", "6-2025", "2025-06", "2025"
_DATE = (
    rf"(?:{_MONTH},?\s*(?:{_YEAR}|{_YEAR_SHORT})"
    rf"|(?:0?[1-9]|1[0-2])\s*[/\-.]\s*{_YEAR}"
    rf"|{_YEAR}\s*[/\-.]\s*(?:0[1-9]|1[0-2])(?!\d)"
    rf"|{_YEAR})"
)
_PRESENT = r"(?:present|current(?:ly)?|now|ongoing|till\s+date|to\s+date|today)"
_SEP = r"\s*(?:-|–|—|to|until|till|→|~)\s*"

RANGE_RE = re.compile(rf"(?<![\w/])(?P<start>{_DATE}){_SEP}(?P<end>{_DATE}|{_PRESENT})(?![\w/])", re.I)
SINGLE_RE = re.compile(rf"(?<![\w/])(?P<d>{_DATE})(?![\w/])", re.I)
PRESENT_RE = re.compile(rf"^{_PRESENT}$", re.I)
# "(Expected 2026)", "Expected: June 2026", "Graduating 2026"
EXPECTED_RE = re.compile(rf"(?:expected|graduating|anticipated)[:\s]*(?P<d>{_DATE})", re.I)


@dataclass
class DateRange:
    start: str | None = None
    end: str | None = None
    is_current: bool = False
    span: tuple[int, int] = (0, 0)  # position in the source text


def normalize_date(raw: str) -> str | None:
    s = raw.strip().lower().rstrip(".")
    if m := re.fullmatch(rf"({_MONTH}),?\s*({_YEAR}|{_YEAR_SHORT})", s, re.I):
        key = m.group(1).rstrip(".").lower()
        month = MONTHS.get(key) or MONTHS[key[:3]]
        year = m.group(2)
        year = int("20" + year[1:]) if year.startswith("'") else int(year)
        return f"{year:04d}-{month:02d}"
    if m := re.fullmatch(rf"(0?[1-9]|1[0-2])\s*[/\-.]\s*({_YEAR})", s):
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    if m := re.fullmatch(rf"({_YEAR})\s*[/\-.]\s*(0[1-9]|1[0-2])", s):
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    if re.fullmatch(_YEAR, s):
        return s
    return None


def find_range(text: str) -> DateRange | None:
    """First date range in the text, else a single date (treated as an end date)."""
    if m := RANGE_RE.search(text):
        end_raw = m.group("end")
        current = bool(PRESENT_RE.match(end_raw.strip()))
        return DateRange(
            start=normalize_date(m.group("start")),
            end=None if current else normalize_date(end_raw),
            is_current=current,
            span=m.span(),
        )
    if m := EXPECTED_RE.search(text):
        return DateRange(end=normalize_date(m.group("d")), span=m.span())
    if m := SINGLE_RE.search(text):
        return DateRange(end=normalize_date(m.group("d")), span=m.span("d"))
    return None


def remove_dates(text: str) -> str:
    """Strip date ranges / single dates and the punctuation left behind."""
    text = RANGE_RE.sub(" ", text)
    text = EXPECTED_RE.sub(" ", text)
    text = SINGLE_RE.sub(" ", text)
    text = re.sub(r",\s*\)", ")", text)
    text = re.sub(r"\(\s*,\s*", "(", text)
    text = re.sub(r"\(\s*\)|\[\s*\]", " ", text)
    text = re.sub(r"\s*[|,–—-]\s*$", "", text.strip())
    text = re.sub(r"^\s*[|,–—-]\s*", "", text)
    return re.sub(r"[ ]{2,}", " ", text).strip(" \t|,")


def _to_ym(d: str, is_end: bool) -> tuple[int, int]:
    if len(d) == 4:
        return int(d), 12 if is_end else 1
    y, m = d.split("-")
    return int(y), int(m)


def month_index(d: str | None, is_end: bool, today: date | None = None) -> int | None:
    if d is None:
        if not is_end:
            return None
        t = today or date.today()
        return t.year * 12 + t.month
    y, m = _to_ym(d, is_end)
    return y * 12 + m


def total_months(ranges: list[tuple[str | None, str | None, bool]], today: date | None = None) -> int:
    """Total months covered by (start, end, is_current) ranges; overlaps counted once."""
    intervals = []
    for start, end, current in ranges:
        s = month_index(start, False)
        e = month_index(None if current else end, True, today) if (end or current) else None
        if s is None or e is None or e < s:
            continue
        intervals.append((s, e))
    intervals.sort()
    total, cur_s, cur_e = 0, None, None
    for s, e in intervals:
        if cur_e is None or s > cur_e + 1:
            if cur_e is not None:
                total += cur_e - cur_s + 1
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s + 1
    return total
