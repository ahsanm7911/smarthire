import re

from app.resume_parser.dates import find_range, remove_dates
from app.resume_parser.extract_text import Line
from app.resume_parser.extractors.skills import find_skills
from app.resume_parser.schemas import Project

_NAME_SPLIT = re.compile(r"\s*:\s+|\s+[—–]\s+|\s+-\s+")


def _is_header(ln: Line) -> bool:
    """Project titles are short, start with a capital/digit and don't end like a sentence."""
    t = ln.text.strip()
    return (
        not ln.bullet
        and len(t) <= 120
        and not t.endswith(".")
        and (t[:1].isupper() or t[:1].isdigit())
    )


def _year(text: str) -> str | None:
    rng = find_range(text)
    if rng is None:
        return None
    return rng.end or rng.start or None


def _technologies(text: str) -> list[str]:
    seen: list[str] = []
    for entry, _, _ in find_skills(text):
        if entry.name not in seen:
            seen.append(entry.name)
    return seen[:30]


def _build(name: str, year: str | None, desc_lines: list[str], header_rest: str = "") -> Project | None:
    name = remove_dates(name).strip(" :|-–—")
    if not name:
        return None
    desc = " ".join(desc_lines).strip() or None
    return Project(
        name=name[:200],
        year=year,
        description=desc[:3000] if desc else None,
        technologies=_technologies(" ".join([name, header_rest, desc or ""])),
    )


def extract_projects(lines: list[Line]) -> list[Project]:
    if not lines:
        return []
    out: list[Project] = []
    if not any(_is_header(ln) for ln in lines):
        # Every bullet is a project: "Name: what it does" / "Name – description"
        for ln in lines:
            parts = _NAME_SPLIT.split(ln.text, maxsplit=1)
            if len(parts) == 2 and len(parts[0]) <= 80:
                name, desc = parts
            else:
                name, desc = " ".join(ln.text.split()[:6]), ln.text
            if p := _build(name, _year(ln.text), [desc]):
                out.append(p)
        return out[:30]

    # When titles are styled bold, bold is the most reliable signal.
    use_bold = any(ln.bold for ln in lines if _is_header(ln))
    name, year, rest, desc = None, None, "", []
    for ln in lines:
        header = _is_header(ln) and (ln.bold or not use_bold)
        if header and (name is None or desc or find_range(ln.text) or ln.bold):
            if name and (p := _build(name, year, desc, rest)):
                out.append(p)
            parts = [p for p in re.split(r"\t|\s+\|\s+", ln.text) if p.strip()]
            name, rest = parts[0], " ".join(parts[1:])
            year, desc = _year(ln.text), []
            # "Name – short description" on one line
            sub = _NAME_SPLIT.split(name, maxsplit=1)
            if len(sub) == 2 and len(sub[1].split()) > 3:
                name, desc = sub[0], [sub[1]]
        elif name is not None:
            desc.append(ln.text)
    if name and (p := _build(name, year, desc, rest)):
        out.append(p)
    return out[:30]
