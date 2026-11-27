"""Compress a candidate profile into a short brief for prompts (keeps token use and cost low)."""

_USED = {"experience", "projects"}


def _cut(s: str | None, n: int) -> str | None:
    if not s:
        return None
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def build_brief(candidate: dict | None, user: dict) -> dict:
    """`candidate` is resume_service.get_candidate_profile(user) or None (no analysed resume)."""
    brief: dict = {
        "experience_level": user.get("experience_level"),
        "field_of_interest": user.get("field_of_interest"),
        "has_resume": candidate is not None,
    }
    if candidate is None:
        brief["domains"] = [user["field_of_interest"]] if user.get("field_of_interest") else []
        return brief

    p = candidate["profile"]
    skills = p.get("skills", [])
    used = [s for s in skills if _USED & set(s.get("sections") or []) or s.get("source") == "user"]
    used.sort(key=lambda s: -(s.get("mentions") or 0))
    listed = [s for s in skills if s not in used]
    brief.update(
        {
            "domains": p.get("domains", [])[:6],
            "skills_used_in_work": [s["name"] for s in used[:12]],
            "other_skills": [s["name"] for s in listed[:10]],
            "total_experience_months": p.get("total_experience_months", 0),
            "experience": [
                {"title": e.get("title"), "company": e.get("company"),
                 "highlights": [_cut(h, 140) for h in (e.get("highlights") or [])[:2]]}
                for e in p.get("experience", [])[:4]
            ],
            "projects": [
                {"name": pr.get("name"), "technologies": (pr.get("technologies") or [])[:6],
                 "description": _cut(pr.get("description"), 200)}
                for pr in p.get("projects", [])[:4]
            ],
            "education": [
                {"degree": e.get("degree"), "field": e.get("field")} for e in p.get("education", [])[:2]
            ],
            "summary": _cut(p.get("summary"), 300),
        }
    )
    return brief


def anchors(brief: dict) -> list[str]:
    """Names the questions can be personalised around (used by the eval and the fake LLM)."""
    out = list(brief.get("skills_used_in_work", [])) + [p["name"] for p in brief.get("projects", []) if p.get("name")]
    return out or list(brief.get("other_skills", []))
