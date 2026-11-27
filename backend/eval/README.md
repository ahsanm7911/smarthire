# Resume parser evaluation

```bash
cd backend
uv run python -m eval.generator --n 50 --seed 42   # 50 fictional resumes + ground truth → eval/dataset/
uv run python -m eval.evaluate                      # precision / recall / F1 per field → eval/report.md
```

- Four layouts: classic single column, two-column sidebar, minimal (no rules, dash bullets), DOCX with a skills table.
  Headings, date formats, skill aliases and certification styles are randomised.
- Scoring: skills and languages are exact set matches after canonicalisation. Names, titles, companies,
  degrees and institutions use fuzzy matching (rapidfuzz ratio ≥ 85). Contact has 4 fields per resume.
- **Overall accuracy** = mean F1 over the 7 fields (contact, skills, education, experience, projects,
  certifications, languages).

## Adding real resumes

Put files under `eval/real/` (git-ignored, they contain personal data) with a hand-written
`<name>.truth.json` next to each one, using the same shape as the generated truth files:

```json
{"id": "real_01", "layout": "real",
 "contact": {"name": "...", "email": "...", "phone": "...", "location": "..."},
 "skills": ["Python", "React"], "education": [{"degree": "...", "institution": "..."}],
 "experience": [{"title": "...", "company": "..."}], "projects": ["..."],
 "certifications": [{"name": "...", "issuer": "..."}], "languages": ["English", "Urdu"]}
```

Then run `uv run python -m eval.evaluate --dataset eval/real`.

Note: the synthetic set is produced by the same team that wrote the parser, so it measures
robustness to layout/format variation, not real-world accuracy. Report real-resume results separately.
