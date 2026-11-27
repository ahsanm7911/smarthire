"""Skill extraction from a curated taxonomy (data/skills.json).

Regex matching (not spaCy tokens) is used deliberately: tech names such as
"C++", "C#", ".NET", "Node.js" and "CI/CD" tokenise poorly.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.resume_parser.schemas import Skill
from app.resume_parser.sections import Sections

TAXONOMY_PATH = Path(__file__).resolve().parents[1] / "data" / "skills.json"
# Sections scanned for skills. Certifications/other are excluded so that certificate
# titles ("Google Data Analytics ...") don't inflate the skill list.
SCANNED = ["skills", "experience", "projects", "summary", "education"]
_B_BEFORE = r"(?<![A-Za-z0-9+#.])"
_B_AFTER = r"(?![A-Za-z0-9+#]|\.[A-Za-z0-9])"


@dataclass(frozen=True)
class TaxEntry:
    name: str
    category: str
    domains: tuple[str, ...]


@dataclass
class Taxonomy:
    entries: dict[str, TaxEntry]  # canonical name -> entry
    general_re: re.Pattern
    general_map: dict[str, TaxEntry]  # lower-cased alias -> entry
    strict_re: re.Pattern
    strict_map: dict[str, TaxEntry]  # exact alias -> entry


def _alias_pattern(alias: str) -> str:
    return r"\s+".join(re.escape(p) for p in alias.split())


@lru_cache(maxsize=1)
def taxonomy() -> Taxonomy:
    raw = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))["skills"]
    entries: dict[str, TaxEntry] = {}
    general: dict[str, TaxEntry] = {}
    strict: dict[str, TaxEntry] = {}
    for item in raw:
        entry = TaxEntry(item["n"], item["c"], tuple(item.get("d", [])))
        entries[entry.name] = entry
        ambiguous = set(item.get("x", []))
        for alias in [item["n"], *item.get("a", [])]:
            if alias in ambiguous:
                continue
            general.setdefault(alias.lower(), entry)
        for alias in ambiguous:
            strict.setdefault(alias, entry)

    def build(aliases, flags):
        alts = sorted(aliases, key=len, reverse=True)
        return re.compile(_B_BEFORE + "(" + "|".join(_alias_pattern(a) for a in alts) + ")" + _B_AFTER, flags)

    return Taxonomy(entries, build(general, re.I), general, build(strict, 0), strict)


def _norm_key(s: str) -> str:
    return re.sub(r"\s+", " ", s).lower()


def find_skills(text: str, strict: bool = False) -> list[tuple[TaxEntry, int, int]]:
    """All taxonomy matches in text as (entry, start, end). `strict` also enables ambiguous forms."""
    tax = taxonomy()
    hits = [(tax.general_map[_norm_key(m.group(1))], m.start(1), m.end(1)) for m in tax.general_re.finditer(text)]
    if strict:
        taken = [(s, e) for _, s, e in hits]
        for m in tax.strict_re.finditer(text):
            if not any(s <= m.start(1) < e for s, e in taken):
                hits.append((tax.strict_map[m.group(1)], m.start(1), m.end(1)))
    return sorted(hits, key=lambda h: h[1])


def canonical(name: str) -> TaxEntry | None:
    """Look up a user-typed skill name in the taxonomy."""
    tax = taxonomy()
    key = _norm_key(name.strip())
    return tax.general_map.get(key) or tax.strict_map.get(name.strip()) or tax.entries.get(name.strip())


_LABEL_RE = re.compile(r"^[^:]{1,40}:\s*")
_FILLER = {
    "and", "etc", "others", "basic", "basics", "intermediate", "advanced", "expert", "beginner",
    "proficient", "familiar", "knowledge", "of", "with", "in", "skills", "tools", "languages", "other",
    "frameworks", "libraries", "concepts", "platforms", "databases", "technologies", "programming",
}


def _unknown_skills(line: str, spans: list[tuple[int, int]]) -> list[str]:
    """Items listed in the skills section that aren't in the taxonomy."""
    chars = list(line)
    for s, e in spans:
        chars[s:e] = [" "] * (e - s)
    rest = "".join(chars)
    rest = _LABEL_RE.sub("", rest) if _LABEL_RE.match(line) else rest
    out = []
    for item in re.split(r"[,;|•·/\t()]+|\s{2,}", rest):
        item = item.strip(" .-:&")
        words = item.split()
        if not item or len(item) > 30 or not 1 <= len(words) <= 3:
            continue
        if not re.search(r"[A-Za-z]", item) or all(w.lower() in _FILLER for w in words):
            continue
        if re.search(r"\d{3,}|%|\b(year|month)s?\b", item, re.I):
            continue
        if words[0][0].islower() and len(words) > 1:
            continue  # sentence fragments
        out.append(item)
    return out


# "Cloud & DevOps: Docker, AWS" or a table row "Frontend<TAB>React, Vue" — the label is a category, not a skill.
_CATEGORY_LABEL_RE = re.compile(r"^\s*[^:\t,]{1,40}?(?::|\t)\s*(?=\S)")


def _strip_label(text: str) -> str:
    m = _CATEGORY_LABEL_RE.match(text)
    if m and len(m.group(0).split()) <= 5:
        return text[m.end():]
    return text


def _rejoin_wrapped(texts: list[str]) -> list[str]:
    """Narrow columns wrap "Jetpack Compose" as "...Jetpack" / "Compose...": rejoin such splits."""
    out: list[str] = []
    for t in texts:
        if out and not re.search(r"[,;|•·:.]\s*$", out[-1]):
            last, first = out[-1].split()[-1:], t.split()[:1]
            if last and first:
                probe = f"{last[0]} {first[0]}"
                if any(s == 0 and e == len(probe) for _, s, e in find_skills(probe)):
                    out[-1] = f"{out[-1]} {t}"
                    continue
        out.append(t)
    return out


def extract_skills(secs: Sections) -> list[Skill]:
    found: dict[str, Skill] = {}
    order: list[str] = []
    for section in SCANNED:
        texts = [_strip_label(ln.text) if section == "skills" else ln.text for ln in secs.get(section)]
        for text in _rejoin_wrapped(texts):
            hits = find_skills(text, strict=section == "skills")
            for entry, _, _ in hits:
                sk = found.get(entry.name)
                if sk is None:
                    sk = found[entry.name] = Skill(name=entry.name, category=entry.category)
                    order.append(entry.name)
                sk.mentions += 1
                if section not in sk.sections:
                    sk.sections.append(section)
            if section == "skills":
                for name in _unknown_skills(text, [(s, e) for _, s, e in hits]):
                    key = name.lower()
                    if key in (k.lower() for k in found) or len(order) >= 150:
                        continue
                    found[name] = Skill(name=name, category="Other", sections=["skills"], mentions=1)
                    order.append(name)
    return [found[n] for n in order][:150]
