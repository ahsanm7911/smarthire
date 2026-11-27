"""Infer the candidate's technical domains from their skills (used by Module 3)."""

from collections import Counter

from app.resume_parser.extractors.skills import taxonomy
from app.resume_parser.schemas import Skill

_EVIDENCE = {"experience", "projects"}


def infer_domains(skills: list[Skill], limit: int = 6) -> list[str]:
    tax = taxonomy()
    scores: Counter[str] = Counter()
    for sk in skills:
        entry = tax.entries.get(sk.name)
        if entry is None:
            continue
        # Skills actually used in experience/projects count double.
        weight = 2 if _EVIDENCE & set(sk.sections) else 1
        for d in entry.domains:
            scores[d] += weight
    return [d for d, s in scores.most_common() if s >= 3][:limit]
