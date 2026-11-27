"""Measure resume-parser accuracy against ground truth.

    uv run python -m eval.evaluate [--dataset eval/dataset] [--report eval/report.md]

The dataset folder holds resumes (<id>.pdf / <id>.docx) next to <id>.truth.json files.
Real resumes can be added the same way (hand-written truth JSON); see eval/README.md.
"""

import argparse
import json
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from rapidfuzz import fuzz

from app.resume_parser import ParseError, parse_resume

DEFAULT_DATASET = Path(__file__).parent / "dataset"
DEFAULT_REPORT = Path(__file__).parent / "report.md"
FUZZ = 85  # string similarity threshold (0-100)
FIELDS = ["contact", "skills", "education", "experience", "projects", "certifications", "languages"]


def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").lower().strip(" .,;:"))


def similar(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    a, b = norm(a), norm(b)
    return a == b or fuzz.ratio(a, b) >= FUZZ


@dataclass
class PRF:
    tp: int = 0
    pred: int = 0
    gold: int = 0

    def add(self, other: "PRF") -> None:
        self.tp += other.tp
        self.pred += other.pred
        self.gold += other.gold

    @property
    def precision(self) -> float:
        return self.tp / self.pred if self.pred else (1.0 if not self.gold else 0.0)

    @property
    def recall(self) -> float:
        return self.tp / self.gold if self.gold else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


def match_lists(pred: list, gold: list, same) -> tuple[PRF, list, list]:
    """Greedy one-to-one matching. Returns scores plus unmatched predictions / gold items."""
    used, tp, missed = set(), 0, []
    for g in gold:
        hit = next((i for i, p in enumerate(pred) if i not in used and same(p, g)), None)
        if hit is None:
            missed.append(g)
        else:
            used.add(hit)
            tp += 1
    extra = [p for i, p in enumerate(pred) if i not in used]
    return PRF(tp, len(pred), len(gold)), missed, extra


@dataclass
class FileResult:
    id: str
    layout: str
    scores: dict[str, PRF] = field(default_factory=dict)
    errors: dict[str, dict] = field(default_factory=dict)
    failed: str | None = None

    @property
    def overall(self) -> float:
        return statistics.mean(s.f1 for s in self.scores.values()) if self.scores else 0.0


def evaluate_file(path: Path, truth: dict) -> FileResult:
    res = FileResult(truth.get("id", path.stem), truth.get("layout", "real"))
    try:
        prof = parse_resume(path.read_bytes(), path.suffix)
    except ParseError as e:
        res.failed = str(e)
        for f in FIELDS:
            res.scores[f] = PRF(0, 0, 1)
        return res

    # Contact: 4 single-value fields scored as a mini list
    t, c = truth["contact"], prof.contact
    contact_ok = {
        "name": similar(c.name, t.get("name")),
        "email": norm(c.email) == norm(t.get("email")),
        "phone": re.sub(r"\D", "", c.phone or "") == re.sub(r"\D", "", t.get("phone") or "x"),
        "location": bool(c.location) and (similar(c.location, t.get("location"))
                                          or norm(t.get("location", "")).startswith(norm(c.location))),
    }
    gold_n = sum(1 for k in contact_ok if t.get(k))
    res.scores["contact"] = PRF(sum(contact_ok[k] for k in contact_ok if t.get(k)),
                                sum(1 for k in contact_ok if getattr(c, k)), gold_n)
    if not all(contact_ok[k] for k in contact_ok if t.get(k)):
        res.errors["contact"] = {"expected": t, "got": c.model_dump(exclude={"links"})}

    def record(name, pred, gold, same):
        score, missed, extra = match_lists(pred, gold, same)
        res.scores[name] = score
        if missed or extra:
            res.errors[name] = {"missed": missed, "extra": extra}

    record("skills", [s.name.lower() for s in prof.skills], [s.lower() for s in truth["skills"]], lambda p, g: p == g)
    record("education", [e.model_dump(include={"degree", "institution"}) for e in prof.education], truth["education"],
           lambda p, g: similar(p["degree"], g["degree"])
           and (not g.get("institution") or similar(p["institution"], g["institution"])))
    record("experience", [e.model_dump(include={"title", "company"}) for e in prof.experience], truth["experience"],
           lambda p, g: similar(p["title"], g["title"]) and similar(p["company"], g["company"]))
    record("projects", [p.name for p in prof.projects], truth["projects"], similar)
    record("certifications", [c.model_dump(include={"name", "issuer"}) for c in prof.certifications],
           truth["certifications"], lambda p, g: similar(p["name"], g["name"]))
    record("languages", [lang.name.lower() for lang in prof.languages], [x.lower() for x in truth["languages"]],
           lambda p, g: p == g)
    return res


def load_dataset(folder: Path) -> list[tuple[Path, dict]]:
    items = []
    for truth_path in sorted(folder.rglob("*.truth.json")):
        stem = truth_path.name.removesuffix(".truth.json")
        doc = next((truth_path.with_name(stem + ext) for ext in (".pdf", ".docx")
                    if truth_path.with_name(stem + ext).exists()), None)
        if doc is not None:
            items.append((doc, json.loads(truth_path.read_text())))
    return items


def summarise(results: list[FileResult]) -> tuple[dict[str, PRF], float]:
    totals = {f: PRF() for f in FIELDS}
    for r in results:
        for f, s in r.scores.items():
            totals[f].add(s)
    overall = statistics.mean(totals[f].f1 for f in FIELDS)
    return totals, overall


def write_report(results: list[FileResult], path: Path) -> str:
    totals, overall = summarise(results)
    by_layout = defaultdict(list)
    for r in results:
        by_layout[r.layout].append(r)
    lines = [
        "# Resume Parser Evaluation",
        "",
        f"- Resumes evaluated: **{len(results)}** (failed to parse: {sum(1 for r in results if r.failed)})",
        f"- **Overall accuracy (macro-F1 across fields): {overall:.1%}**",
        f"- Fuzzy match threshold: {FUZZ}/100",
        "",
        "## Per field",
        "",
        "| Field | Precision | Recall | F1 | Correct / Gold |",
        "|---|---|---|---|---|",
    ]
    for f in FIELDS:
        t = totals[f]
        lines.append(f"| {f} | {t.precision:.1%} | {t.recall:.1%} | {t.f1:.1%} | {t.tp} / {t.gold} |")
    lines += ["", "## Per layout", "", "| Layout | Files | Overall F1 |", "|---|---|---|"]
    for layout, rs in sorted(by_layout.items()):
        _, ov = summarise(rs)
        lines.append(f"| {layout} | {len(rs)} | {ov:.1%} |")
    worst = sorted(results, key=lambda r: r.overall)[:5]
    lines += ["", "## Lowest-scoring files", ""]
    for r in worst:
        lines.append(f"### {r.id} ({r.layout}): {r.overall:.1%}")
        if r.failed:
            lines.append(f"- Parse failed: {r.failed}")
        for f, err in r.errors.items():
            lines.append(f"- **{f}**: `{json.dumps(err, default=str)[:400]}`")
        lines.append("")
    text = "\n".join(lines) + "\n"
    path.write_text(text)
    return text


def run(dataset: Path, report: Path) -> float:
    items = load_dataset(dataset)
    if not items:
        raise SystemExit(f"No resumes with .truth.json found in {dataset}. Run: uv run python -m eval.generator")
    results = [evaluate_file(p, t) for p, t in items]
    text = write_report(results, report)
    print(text.split("## Lowest")[0])
    print(f"Full report: {report}")
    return summarise(results)[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    ap.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = ap.parse_args()
    run(args.dataset, args.report)


if __name__ == "__main__":
    main()
