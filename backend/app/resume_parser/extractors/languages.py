import re

from app.resume_parser.extract_text import Line
from app.resume_parser.lexicon import PROFICIENCY, SPOKEN_LANGUAGES
from app.resume_parser.schemas import Language

_LANG_RE = re.compile(r"\b(" + "|".join(SPOKEN_LANGUAGES) + r")\b", re.I)
_PROF_RE = re.compile(r"\b(" + "|".join(sorted(PROFICIENCY, key=len, reverse=True)) + r")\b", re.I)


def extract_languages(lines: list[Line]) -> list[Language]:
    text = "\n".join(ln.text for ln in lines)
    out: list[Language] = []
    matches = list(_LANG_RE.finditer(text))
    for i, m in enumerate(matches):
        name = m.group(1).title()
        if any(x.name == name for x in out):
            continue
        # Proficiency is whatever follows this language, up to the next language.
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        tail = text[m.end():end]
        prof = _PROF_RE.search(tail.split("\n")[0])
        out.append(Language(name=name, proficiency=prof.group(1).title() if prof else None))
    return out[:15]
