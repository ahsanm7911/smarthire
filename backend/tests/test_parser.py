"""Unit tests for the resume parser (no database or HTTP)."""

import io
from datetime import date
from pathlib import Path

import pymupdf as fitz
import pytest
from docx import Document

from app.resume_parser import ParseError, parse_resume
from app.resume_parser.dates import find_range, normalize_date, remove_dates, total_months
from app.resume_parser.extract_text import Line, extract_lines
from app.resume_parser.extractors.certifications import parse_cert
from app.resume_parser.extractors.contact import _email, _phone
from app.resume_parser.extractors.education import extract_education
from app.resume_parser.extractors.experience import extract_experience
from app.resume_parser.extractors.skills import canonical, extract_skills, find_skills
from app.resume_parser.sections import heading_section, split_sections

DUMMY = Path(__file__).resolve().parents[2] / "dummy_resume.pdf"


def L(text: str, **kw) -> Line:  # noqa: N802
    return Line(text=text, **kw)


# ----------------------------------------------------------------------------- dates


@pytest.mark.parametrize(
    "raw, expected",
    [("Jun 2025", "2025-06"), ("June, 2025", "2025-06"), ("Sept. 2023", "2023-09"), ("06/2023", "2023-06"),
     ("2024-11", "2024-11"), ("Jun '25", "2025-06"), ("2022", "2022"), ("hello", None)],
)
def test_normalize_date(raw, expected):
    assert normalize_date(raw) == expected


def test_find_range_with_present():
    r = find_range("Backend Developer   Jan 2024 – Present")
    assert (r.start, r.end, r.is_current) == ("2024-01", None, True)


def test_find_range_numeric_and_years():
    r = find_range("09/2021 to 06/2022")
    assert (r.start, r.end) == ("2021-09", "2022-06")
    r = find_range("2022 - 2026")
    assert (r.start, r.end, r.is_current) == ("2022", "2026", False)


def test_expected_graduation():
    assert find_range("BS Computer Science (Expected 2026)").end == "2026"


def test_remove_dates_cleans_punctuation():
    assert remove_dates("Responsive Web Design (freeCodeCamp, 2023)") == "Responsive Web Design (freeCodeCamp)"
    assert remove_dates("Data Analyst | Mar 2023 - Jun 2024") == "Data Analyst"


def test_total_months_merges_overlaps():
    ranges = [("2024-01", "2024-06", False), ("2024-04", "2024-09", False), ("2025-06", "2025-08", False)]
    assert total_months(ranges) == 9 + 3
    assert total_months([("2025-01", None, True)], today=date(2025, 12, 15)) == 12
    assert total_months([(None, "2024", False)]) == 0  # no start → unknown, not counted


# ----------------------------------------------------------------------------- sections


def test_heading_synonyms():
    assert heading_section(L("WORK EXPERIENCE", bold=True)) == "experience"
    assert heading_section(L("Academic Background")) == "education"
    assert heading_section(L("Technical Skills:")) == "skills"
    assert heading_section(L("Licenses & Certifications")) == "certifications"
    # A sentence that merely mentions a heading word isn't a heading
    assert heading_section(L("I gained experience building REST APIs for clients.")) is None


def test_split_sections():
    secs = split_sections([L("Jane Doe"), L("Skills", bold=True), L("Python, Docker"),
                           L("Education", bold=True), L("BS Computer Science")])
    assert [ln.text for ln in secs.header] == ["Jane Doe"]
    assert [ln.text for ln in secs.get("skills")] == ["Python, Docker"]
    assert "education" in secs.order


# ----------------------------------------------------------------------------- contact


@pytest.mark.parametrize("text, expected", [
    ("Call +92 300 1234567 anytime", "+92 300 1234567"),
    ("Phone: 0333-1234567", "0333-1234567"),
    ("+1 (415) 555-0134", "+1 (415) 555-0134"),
])
def test_phone_formats(text, expected):
    assert _phone(text) == expected


def test_phone_ignores_date_ranges():
    assert _phone("2019 - 2023") is None
    assert _phone("Jan 2022 – 2023 | GPA 3.5") is None


def test_email():
    assert _email("Contact: jane.doe+cv@example.com | x") == "jane.doe+cv@example.com"
    assert _email("no email here") is None


# ----------------------------------------------------------------------------- skills


def test_skill_aliases_normalise():
    names = {e.name for e, _, _ in find_skills("Built with ReactJS, Postgres and node.js on k8s")}
    assert {"React", "PostgreSQL", "Node.js", "Kubernetes"} <= names
    assert canonical("reactjs").name == "React"
    assert canonical("not-a-real-skill") is None


def test_ambiguous_skills_only_in_skills_section():
    # "Go" / "R" / "C" in prose are words, not languages
    prose = {e.name for e, _, _ in find_skills("I like to go running. R and C grades are fine.")}
    assert not prose & {"Go", "R", "C"}
    strict = {e.name for e, _, _ in find_skills("Languages: Go, R, C, Python", strict=True)}
    assert {"Go", "R", "C", "Python"} <= strict


def test_extract_skills_tracks_sections_and_unknowns():
    secs = split_sections([
        L("Skills", bold=True), L("Frontend: React, Tailwind CSS, Zustandly"),
        L("Experience", bold=True), L("Software Engineer, Acme Ltd   Jan 2024 - Present"),
        L("Built dashboards in React.js", bullet=True),
    ])
    skills = {s.name: s for s in extract_skills(secs)}
    assert set(skills["React"].sections) == {"skills", "experience"}
    assert skills["React"].mentions == 2
    assert "Frontend" not in skills  # category label, not a skill
    assert skills["Zustandly"].category == "Other"  # kept even if unknown


# ----------------------------------------------------------------------------- education / experience / certs


def test_education_degree_field_grade():
    edu = extract_education([
        L("Bachelor of Science in Computer Science\t2021 – 2025", bold=True),
        L("COMSATS University Islamabad — CGPA: 3.62/4.00"),
        L("Intermediate (FSc Pre-Engineering)\t2019 – 2021", bold=True),
        L("Punjab Group of Colleges — 88%"),
    ])
    assert len(edu) == 2
    assert edu[0].field == "Computer Science"
    assert edu[0].institution == "COMSATS University Islamabad"
    assert (edu[0].start, edu[0].end, edu[0].grade) == ("2021", "2025", "3.62/4.00")
    assert edu[1].grade == "88%"


def test_experience_entries_and_months():
    items, months = extract_experience([
        L("Backend Developer — Nexora Technologies\tJun 2025 – Aug 2025", bold=True),
        L("Lahore, Pakistan"),
        L("Built REST APIs with FastAPI.", bullet=True),
        L("Data Analyst Intern, Orbit Systems\tJan 2024 - Mar 2024", bold=True),
        L("Cleaned datasets with Pandas.", bullet=True),
    ])
    assert [(e.title, e.company) for e in items] == [
        ("Backend Developer", "Nexora Technologies"), ("Data Analyst Intern", "Orbit Systems")]
    assert items[0].location == "Lahore, Pakistan"
    assert items[0].highlights == ["Built REST APIs with FastAPI."]
    assert months == 3 + 3


def test_certification_issuer_and_year():
    c = parse_cert("AWS Certified Cloud Practitioner — Amazon Web Services (2024)")
    assert (c.name, c.issuer, c.year) == ("AWS Certified Cloud Practitioner", "Amazon Web Services", "2024")
    c = parse_cert("Responsive Web Design, freeCodeCamp, 2023")
    assert (c.name, c.issuer) == ("Responsive Web Design", "freeCodeCamp")


# ----------------------------------------------------------------------------- full documents


def _pdf(lines: list[str]) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 50
    for text in lines:
        bold = text.isupper()
        page.insert_text((50, y), text, fontsize=11 if bold else 10, fontname="hebo" if bold else "helv")
        y += 16
    return doc.tobytes()


SAMPLE = [
    "Jane Example", "jane.example@example.com | +92 321 7654321 | Lahore, Pakistan",
    "SKILLS", "Python, Django, PostgreSQL, Docker, Git",
    "EXPERIENCE", "Software Engineer — Orbit Systems    Feb 2024 - Present",
    "- Built REST APIs with Django and PostgreSQL.",
    "EDUCATION", "BS Computer Science    2020 - 2024", "FAST National University",
    "LANGUAGES", "English (Fluent), Urdu (Native)",
    "Extra filler line so the document has enough text to count as a real resume.",
]


def test_parse_pdf_end_to_end():
    p = parse_resume(_pdf(SAMPLE), ".pdf")
    assert p.contact.name == "Jane Example"
    assert p.contact.email == "jane.example@example.com"
    assert {"Python", "Django", "PostgreSQL", "Docker", "Git"} <= {s.name for s in p.skills}
    assert p.experience[0].company == "Orbit Systems" and p.experience[0].is_current
    assert p.education[0].institution == "FAST National University"
    assert [lang.name for lang in p.languages] == ["English", "Urdu"]
    assert p.meta.char_count > 100


def test_parse_docx_end_to_end():
    d = Document()
    d.add_paragraph("Jane Example", style="Title")
    d.add_paragraph("jane.example@example.com • 0321-7654321 • Karachi")
    d.add_heading("Technical Skills", level=1)
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "Backend"
    t.rows[0].cells[1].text = "FastAPI, MongoDB, Redis"
    d.add_heading("Projects", level=1)
    p = d.add_paragraph()
    p.add_run("Expense Tracker | 2024").bold = True
    d.add_paragraph("A budgeting web app built with FastAPI and MongoDB for students to track spending.")
    buf = io.BytesIO()
    d.save(buf)
    prof = parse_resume(buf.getvalue(), ".docx")
    assert prof.contact.location == "Karachi"
    assert {"FastAPI", "MongoDB", "Redis"} <= {s.name for s in prof.skills}
    assert "Backend" not in {s.name for s in prof.skills}
    assert prof.projects[0].name == "Expense Tracker"
    assert prof.projects[0].year == "2024"
    assert set(prof.projects[0].technologies) == {"FastAPI", "MongoDB"}


def test_scanned_or_empty_pdf_fails_cleanly():
    doc = fitz.open()
    doc.new_page()  # no text layer, like a scanned image
    with pytest.raises(ParseError, match="(?i)scanned"):
        parse_resume(doc.tobytes(), ".pdf")


def test_corrupt_file_fails_cleanly():
    with pytest.raises(ParseError):
        parse_resume(b"%PDF-1.4 garbage", ".pdf")
    with pytest.raises(Exception):
        extract_lines(b"not a docx", ".docx")


# ----------------------------------------------------------------------------- golden


@pytest.mark.skipif(not DUMMY.exists(), reason="dummy_resume.pdf not present")
def test_golden_dummy_resume():
    p = parse_resume(DUMMY.read_bytes(), ".pdf")
    assert p.contact.name == "Ayesha Rahman"
    assert p.contact.email == "ayesha.rahman@example.com"
    names = {s.name for s in p.skills}
    assert {"Python", "FastAPI", "React", "MongoDB", "Docker"} <= names
    assert [(e.title, e.company) for e in p.experience] == [
        ("Backend Developer Intern", "TechNova Solutions (fictional)"),
        ("Teaching Assistant", "NUML, Department of Software Engineering"),
    ]
    assert p.total_experience_months == 7
    edu = p.education[0]
    assert (edu.field, edu.start, edu.end, edu.grade) == ("Software Engineering", "2022", "2026", "3.45/4.00")
    assert len(p.projects) == 3
    assert [c.issuer for c in p.certifications] == ["Coursera", "AWS", "Coursera"]  # AWS inferred from the name
    assert [lang.name for lang in p.languages] == ["English", "Urdu", "Punjabi"]
    assert p.domains


# ----------------------------------------------------------------------------- eval smoke


def test_eval_smoke(tmp_path):
    """Generate a few synthetic resumes and require ≥90% overall accuracy."""
    from eval.evaluate import evaluate_file, load_dataset, summarise
    from eval.generator import generate

    generate(8, seed=123, out=tmp_path)
    results = [evaluate_file(p, t) for p, t in load_dataset(tmp_path)]
    _, overall = summarise(results)
    assert overall >= 0.90, overall
