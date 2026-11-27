"""Generate fictional resumes with ground truth for evaluating the resume parser.

    uv run python -m eval.generator --n 50 --seed 42 [--out eval/dataset]

Every resume is fictional (names/companies/contacts are made up; emails use example.com).
Each file <id>.pdf|.docx gets a <id>.truth.json describing exactly what was written.
"""

import argparse
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from app.resume_parser.extractors.skills import TAXONOMY_PATH, taxonomy

DEFAULT_OUT = Path(__file__).parent / "dataset"
LAYOUTS = ["classic", "sidebar", "minimal", "docx"]

FIRST = ["Ayesha", "Hamza", "Fatima", "Bilal", "Zainab", "Usman", "Maryam", "Ali", "Hira", "Saad", "Mahnoor",
         "Ahmed", "Sana", "Hassan", "Iqra", "Talha", "Laiba", "Fahad", "Areeba", "Danish", "Noor", "Waleed",
         "Amna", "Shahzaib", "Kinza", "Raza", "Eman", "Haris", "Rida", "Umer"]
LAST = ["Khan", "Ahmed", "Malik", "Raza", "Qureshi", "Butt", "Siddiqui", "Sheikh", "Javed", "Iqbal", "Hussain",
        "Chaudhry", "Abbasi", "Mirza", "Farooq", "Nawaz", "Akhtar", "Saleem", "Anwar", "Rehman"]
CITIES = ["Islamabad", "Rawalpindi", "Lahore", "Karachi", "Peshawar", "Multan", "Faisalabad", "Abbottabad"]
UNIS = ["National University of Modern Languages", "COMSATS University Islamabad", "Bahria University",
        "Air University", "University of the Punjab", "FAST National University", "Riphah International University",
        "NED University of Engineering and Technology", "University of Engineering and Technology Lahore",
        "Quaid-i-Azam University", "International Islamic University Islamabad", "Institute of Business Administration"]
COLLEGES = ["Punjab Group of Colleges", "Fazaia Inter College", "Government College Rawalpindi",
            "Beaconhouse College Campus", "Federal Government College", "Islamabad Model College for Boys"]
FIELDS = ["Computer Science", "Software Engineering", "Information Technology", "Data Science",
          "Computer Engineering", "Electrical Engineering", "Information Systems"]
DEGREE_FORMS = ["Bachelor of Science in {f}", "BS {f}", "BSc (Hons) {f}", "BS in {f}"]
SECONDARY = ["Intermediate (FSc Pre-Engineering)", "Intermediate (ICS)", "A-Levels", "FSc Pre-Engineering",
             "ICS (Computer Science)"]
COMPANIES = ["Nexora Technologies", "BluePeak Solutions", "Arfa Softwares", "Kodex Consulting", "DataNest Labs",
             "CloudMint Pvt Ltd", "Pixelcraft Studios", "Orbit Systems", "Zeta Digital", "Vertex IT Services",
             "Crescent Software House", "Lumen Labs", "Indus Logics", "Skyline Innovations", "Quanta Systems Ltd",
             "Greenleaf Technologies", "Northwind Software", "Saffron Digital Agency"]
TITLES = {
    "web": ["Frontend Developer", "Full Stack Developer", "Web Developer Intern", "Junior Software Engineer"],
    "backend": ["Backend Developer", "Software Engineer", "Associate Software Engineer", "Backend Developer Intern"],
    "data": ["Data Analyst", "Data Science Intern", "Junior Data Scientist", "Research Assistant"],
    "mobile": ["Mobile App Developer", "Mobile Developer Intern", "Junior Mobile Engineer", "Software Engineer"],
    "devops": ["Cloud Engineer Intern", "Site Reliability Engineer", "Infrastructure Engineer", "Systems Engineer"],
    "qa": ["QA Engineer", "SQA Intern", "Software Test Engineer", "Quality Assurance Analyst"],
}
TRACK_SKILLS = {
    "web": ["JavaScript", "TypeScript", "HTML", "CSS", "React", "Next.js", "Node.js", "Express.js", "MongoDB",
            "Tailwind CSS", "Redux", "Bootstrap", "Git", "REST API", "Jest", "Firebase", "Vue.js", "Angular",
            "PHP", "Laravel", "MySQL"],
    "backend": ["Python", "Java", "Go", "Django", "FastAPI", "Flask", "Spring Boot", "PostgreSQL", "Redis",
                "Docker", "REST API", "GraphQL", "Celery", "RabbitMQ", "Microservices", "PyTest", "JUnit", "AWS",
                "Linux", "Nginx", "SQL"],
    "data": ["Python", "R", "SQL", "Pandas", "NumPy", "Matplotlib", "Seaborn", "scikit-learn", "TensorFlow",
             "PyTorch", "Keras", "Power BI", "Tableau", "Excel", "Jupyter", "NLP", "Computer Vision", "OpenCV",
             "Apache Spark", "Statistics"],
    "mobile": ["Flutter", "Dart", "Kotlin", "Swift", "React Native", "Firebase", "Android", "iOS", "SQLite",
               "REST API", "Git", "Figma", "Jetpack Compose"],
    "devops": ["Docker", "Kubernetes", "AWS", "Azure", "Terraform", "Ansible", "Jenkins", "GitHub Actions",
               "Linux", "Bash", "Nginx", "Python", "CI/CD", "Google Cloud"],
    "qa": ["Selenium", "Cypress", "Playwright", "PyTest", "Jest", "JUnit", "Postman", "Manual Testing",
           "Test Automation", "Jira", "Python", "Java", "SQL", "Git"],
}
SOFT = ["Teamwork", "Problem Solving", "Time Management", "Communication", "Critical Thinking"]
BULLETS = [
    "Developed {n}+ features using {s1} and {s2}, improving page load time by {p}%.",
    "Implemented a reporting module with {s1}, used by {n} internal staff members.",
    "Designed and maintained schemas in {s1}, reducing average query time by {p}%.",
    "Collaborated with a {k}-member group to deliver client projects on schedule.",
    "Automated routine tasks with {s1}, saving around {k} hours per week.",
    "Integrated third-party services into an existing {s1} codebase.",
    "Wrote documentation and onboarding guides for new developers.",
    "Refactored legacy modules to {s1}, cutting bug reports by {p}%.",
]
PROJECTS = ["Smart Attendance System", "Online Bookstore", "Hospital Management Portal", "Weather Forecast App",
            "Expense Tracker", "Real-Time Chat Application", "Job Portal", "Food Delivery App",
            "Student Result Analyzer", "Inventory Tracker", "Fake News Detector", "Crop Disease Classifier",
            "Ride Sharing Prototype", "E-Voting System", "Blood Bank Directory", "Library Management System",
            "Gym Membership Manager", "Tourism Guide Website"]
PROJECT_ACTIONS = ["track their daily progress", "book appointments online", "search and filter records",
                   "receive instant notifications", "manage orders end to end", "view reports and charts"]
CERTS = [("Google Data Analytics Professional Certificate", "Coursera"),
         ("AWS Certified Cloud Practitioner", "Amazon Web Services"),
         ("Meta Front-End Developer", "Coursera"),
         ("Microsoft Azure Fundamentals", "Microsoft"),
         ("IBM Data Science Professional Certificate", "Coursera"),
         ("Python for Everybody", "Coursera"),
         ("Responsive Web Design", "freeCodeCamp"),
         ("CCNA Introduction to Networks", "Cisco"),
         ("Google UX Design Certificate", "Coursera"),
         ("TensorFlow Developer Certificate", "Google"),
         ("Machine Learning Specialization", "Coursera"),
         ("Full Stack Web Development Bootcamp", "Udemy"),
         ("Freelancing Course", "DigiSkills"),
         ("Agentic AI and Cloud Native Program", "PIAIC")]
LANGS = [("English", ["Fluent", "Professional", "Advanced"]), ("Urdu", ["Native"]),
         ("Punjabi", ["Conversational", "Native"]), ("Pashto", ["Native", "Basic"]), ("Arabic", ["Basic"]),
         ("Sindhi", ["Native"]), ("German", ["Basic"])]
HEADINGS = {
    "summary": ["Professional Summary", "Summary", "Profile", "Career Objective", "About Me"],
    "education": ["Education", "Academic Background", "Academic Qualifications", "Education & Training"],
    "experience": ["Experience", "Work Experience", "Professional Experience", "Employment History"],
    "skills": ["Technical Skills", "Skills", "Core Competencies", "Skills & Tools", "Tech Stack"],
    "projects": ["Projects", "Academic Projects", "Key Projects", "Personal Projects"],
    "certifications": ["Certifications", "Licenses & Certifications", "Certificates", "Courses & Certifications"],
    "languages": ["Languages", "Language Proficiency"],
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FULL_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December"]


# ----------------------------------------------------------------------------- model


@dataclass
class Job:
    title: str
    company: str
    city: str
    start: tuple[int, int]
    end: tuple[int, int] | None  # None = present
    bullets: list[str]


@dataclass
class Resume:
    id: str
    layout: str
    name: str
    email: str
    phone: str
    location: str
    linkedin: str
    headline: str
    summary: str
    skill_groups: list[tuple[str, list[str]]]  # rendered strings per group
    education: list[dict]
    jobs: list[Job]
    projects: list[dict]
    certs: list[tuple[str, str, int]]
    languages: list[tuple[str, str]]
    headings: dict[str, str]
    truth_skills: set[str] = field(default_factory=set)


class Builder:
    def __init__(self, rng: random.Random):
        self.r = rng
        self.tax = taxonomy()
        self.raw = {s["n"]: s for s in json.loads(TAXONOMY_PATH.read_text())["skills"]}
        self.ambiguous = {n for n, s in self.raw.items() if n in s.get("x", [])}

    def aliases(self, name: str) -> list[str]:
        item = self.raw[name]
        amb = set(item.get("x", []))
        return [a for a in [item["n"], *item.get("a", [])] if a not in amb]

    def render_in_skills(self, name: str) -> str:
        # In the skills section any form is fine, mostly the canonical one.
        if self.r.random() < 0.75:
            return name
        return self.r.choice(self.aliases(name) or [name])

    def render_in_text(self, name: str) -> str | None:
        """Form usable in prose; ambiguous names need an unambiguous alias."""
        forms = self.aliases(name)
        if name in self.ambiguous:
            forms = [f for f in forms if f != name]
        return self.r.choice(forms) if forms else None

    def date(self, ym: tuple[int, int], style: int) -> str:
        y, m = ym
        return [f"{MONTHS[m - 1]} {y}", f"{FULL_MONTHS[m - 1]} {y}", f"{m:02d}/{y}", f"{MONTHS[m - 1]}. {y}"][style]

    def build(self, idx: int, layout: str) -> Resume:
        r = self.r
        first, last = r.choice(FIRST), r.choice(LAST)
        name = f"{first} {last}"
        track = r.choice(list(TRACK_SKILLS))
        pool = TRACK_SKILLS[track][:]
        r.shuffle(pool)
        skills = pool[: r.randint(9, 14)]
        if r.random() < 0.5:
            skills += r.sample(SOFT, 2)
        truth = set(skills)

        # Skills grouped by taxonomy category, rendered with occasional aliases
        groups: dict[str, list[str]] = {}
        for s in skills:
            cat = self.tax.entries[s].category if s in self.tax.entries else "Other"
            groups.setdefault(cat, []).append(self.render_in_skills(s))
        skill_groups = list(groups.items())

        def text_skill(exclude=()):
            choices = [s for s in skills if s not in exclude and self.render_in_text(s)]
            s = r.choice(choices)
            return s, self.render_in_text(s)

        # Experience: 1-3 jobs, newest first
        jobs: list[Job] = []
        year, month = 2026, r.randint(1, 6)
        for j in range(r.randint(1, 3)):
            dur = r.randint(3, 24)
            end = None if j == 0 and r.random() < 0.4 else (year, month)
            start_idx = year * 12 + month - 1 - dur
            start = (start_idx // 12, start_idx % 12 + 1)
            bullets = []
            for tpl in r.sample(BULLETS, r.randint(2, 4)):
                s1, f1 = text_skill()
                s2, f2 = text_skill(exclude=(s1,))
                if "{s1}" in tpl:
                    truth.add(s1)
                if "{s2}" in tpl:
                    truth.add(s2)
                bullets.append(tpl.format(s1=f1, s2=f2, n=r.randint(3, 40), p=r.randint(10, 60), k=r.randint(3, 9)))
            jobs.append(Job(r.choice(TITLES[track]), r.choice(COMPANIES), r.choice(CITIES), start, end, bullets))
            gap = r.randint(1, 6)
            idx_prev = start_idx - gap
            year, month = idx_prev // 12, idx_prev % 12 + 1
        # unique companies
        seen = set()
        for jb in jobs:
            while jb.company in seen:
                jb.company = r.choice(COMPANIES)
            seen.add(jb.company)

        # Education
        grad = r.randint(2022, 2026)
        field_ = r.choice(FIELDS)
        edu = [{
            "degree": r.choice(DEGREE_FORMS).format(f=field_),
            "institution": r.choice(UNIS),
            "start": grad - 4, "end": grad,
            "grade": f"CGPA: {r.uniform(2.6, 3.9):.2f}/4.00" if r.random() < 0.7 else None,
        }]
        if r.random() < 0.7:
            edu.append({"degree": r.choice(SECONDARY), "institution": r.choice(COLLEGES), "start": grad - 6,
                        "end": grad - 4, "grade": f"{r.randint(70, 95)}%" if r.random() < 0.6 else None})

        # Projects
        projects = []
        for pname in r.sample(PROJECTS, r.randint(2, 3)):
            used = r.sample([s for s in skills if self.render_in_text(s)], k=min(3, len(skills)))
            truth.update(used)
            forms = [self.render_in_text(s) for s in used]
            projects.append({
                "name": pname,
                "year": r.randint(2022, 2026),
                "desc": f"A web-based application built with {', '.join(forms[:-1])} and {forms[-1]} that lets users "
                        f"{r.choice(PROJECT_ACTIONS)}.",
            })

        certs = [(n, i, r.randint(2022, 2026)) for n, i in r.sample(CERTS, r.randint(1, 3))]
        langs = [("English", r.choice(LANGS[0][1])), ("Urdu", "Native")]
        for ln, levels in r.sample(LANGS[2:], r.randint(0, 2)):
            langs.append((ln, r.choice(levels)))

        s_a, f_a = text_skill()
        s_b, f_b = text_skill(exclude=(s_a,))
        truth.update({s_a, s_b})
        summary = (f"Motivated {field_.lower()} graduate with practical experience in {f_a} and {f_b}. "
                   f"Looking for an entry-level role where I can grow and contribute to real products.")
        city = r.choice(CITIES)
        phone = r.choice([f"+92 3{r.randint(0, 4)}{r.randint(0, 9)} {r.randint(1000000, 9999999)}",
                          f"03{r.randint(0, 4)}{r.randint(0, 9)}-{r.randint(1000000, 9999999)}",
                          f"+92-3{r.randint(0, 4)}{r.randint(0, 9)}-{r.randint(1000000, 9999999)}"])
        handle = f"{first}-{last}-{r.randint(10, 99)}".lower()
        return Resume(
            id=f"{idx:03d}_{layout}", layout=layout, name=name,
            email=f"{first}.{last}{r.randint(1, 99)}@example.com".lower(), phone=phone,
            location=r.choice([f"{city}, Pakistan", city]), linkedin=f"linkedin.com/in/{handle}",
            headline=r.choice(TITLES[track]), summary=summary, skill_groups=skill_groups, education=edu,
            jobs=jobs, projects=projects, certs=certs, languages=langs,
            headings={k: r.choice(v) for k, v in HEADINGS.items()}, truth_skills=truth,
        )


# ----------------------------------------------------------------------------- rendering helpers


def job_dates(b: Builder, job: Job, style: int) -> str:
    end = "Present" if job.end is None else b.date(job.end, style)
    sep = b.r.choice([" – ", " - ", " to "])
    return f"{b.date(job.start, style)}{sep}{end}"


def cert_line(name: str, issuer: str, year: int, style: int) -> str:
    return [f"{name} — {issuer} ({year})", f"{name} | {issuer} | {year}", f"{name}, {issuer}, {year}",
            f"{name} ({issuer}, {year})"][style]


def skills_lines(res: Resume) -> list[str]:
    return [f"{cat}: {', '.join(items)}" for cat, items in res.skill_groups]


# ----------------------------------------------------------------------------- PDF layouts

ACCENT = colors.HexColor("#1f41b5")


def _styles(base=9.2):
    return {
        "name": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=19, leading=23, alignment=TA_CENTER),
        "center": ParagraphStyle("c", fontName="Helvetica", fontSize=9, leading=12, alignment=TA_CENTER),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=ACCENT,
                            spaceBefore=6, spaceAfter=1),
        "body": ParagraphStyle("b", fontName="Helvetica", fontSize=base, leading=base * 1.3),
        "bold": ParagraphStyle("bb", fontName="Helvetica-Bold", fontSize=base, leading=base * 1.3),
        "right": ParagraphStyle("r", fontName="Helvetica", fontSize=base, leading=base * 1.3, alignment=2),
        "ital": ParagraphStyle("i", fontName="Helvetica-Oblique", fontSize=base, leading=base * 1.3),
    }


def _bullets(items, st, indent=10):
    return ListFlowable([ListItem(Paragraph(esc(i), st["body"]), leftIndent=indent) for i in items],
                        bulletType="bullet", bulletFontSize=7, leftIndent=indent, spaceAfter=2)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _two(left, right, st, widths=(128 * mm, 46 * mm)):
    t = Table([[Paragraph(esc(left), st["bold"]), Paragraph(esc(right), st["right"])]], colWidths=list(widths))
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return t


def render_classic(b: Builder, res: Resume, path: Path) -> None:
    st = _styles()
    ds = b.r.randint(0, 3)
    H = lambda key: [Paragraph(esc(res.headings[key].upper()), st["h"]),  # noqa: E731
                     HRFlowable(width="100%", thickness=0.7, color=ACCENT, spaceAfter=3)]
    story = [Paragraph(esc(res.name), st["name"]),
             Paragraph(esc(res.headline), st["center"]),
             Paragraph(esc(f"{res.location} | {res.email} | {res.phone} | {res.linkedin}"), st["center"]),
             *H("summary"), Paragraph(esc(res.summary), st["body"]),
             *H("experience")]
    for jb in res.jobs:
        story.append(_two(f"{jb.title} — {jb.company}", job_dates(b, jb, ds), st))
        story.append(Paragraph(esc(f"{jb.city}, Pakistan"), st["ital"]))
        story.append(_bullets(jb.bullets, st))
    story += H("education")
    for e in res.education:
        story.append(_two(e["degree"], f"{e['start']} – {e['end']}", st))
        line = e["institution"] + (f", {b.r.choice(CITIES)}" if b.r.random() < 0.5 else "")
        if e["grade"]:
            line += f" — {e['grade']}"
        story.append(Paragraph(esc(line), st["body"]))
    story += H("skills")
    story.append(_bullets(skills_lines(res), st))
    story += H("projects")
    for p in res.projects:
        story.append(_two(p["name"], str(p["year"]), st))
        story.append(_bullets([p["desc"]], st))
    story += H("certifications")
    cs = b.r.randint(0, 3)
    story.append(_bullets([cert_line(n, i, y, cs) for n, i, y in res.certs], st))
    story += H("languages")
    story.append(Paragraph(esc(" | ".join(f"{n} ({lvl})" for n, lvl in res.languages)), st["body"]))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=12 * mm,
                      bottomMargin=10 * mm).build(story)


def render_sidebar(b: Builder, res: Resume, path: Path) -> None:
    st = _styles(8.8)
    side_h = ParagraphStyle("sh", parent=st["h"], fontSize=10, textColor=colors.white, spaceBefore=8)
    side_b = ParagraphStyle("sb", parent=st["body"], textColor=colors.white)
    ds = b.r.randint(0, 3)
    left = [Paragraph("CONTACT", side_h), Paragraph(esc(res.email), side_b), Paragraph(esc(res.phone), side_b),
            Paragraph(esc(res.location), side_b), Paragraph(esc(res.linkedin), side_b),
            Paragraph(esc(res.headings["skills"].upper()), side_h)]
    for cat, items in res.skill_groups:
        left.append(Paragraph(esc(", ".join(items)), side_b))
        left.append(Spacer(1, 2))
    left.append(Paragraph(esc(res.headings["languages"].upper()), side_h))
    for n, lvl in res.languages:
        left.append(Paragraph(esc(f"{n} – {lvl}"), side_b))
    left.append(Paragraph(esc(res.headings["certifications"].upper()), side_h))
    left.append(ListFlowable([ListItem(Paragraph(esc(f"{n} ({i}, {y})"), side_b), leftIndent=8)
                              for n, i, y in res.certs], bulletType="bullet", bulletFontSize=6, leftIndent=8,
                             bulletColor=colors.white))
    H = lambda key: Paragraph(esc(res.headings[key].upper()), st["h"])  # noqa: E731
    right = [H("summary"), Paragraph(esc(res.summary), st["body"]), H("experience")]
    for jb in res.jobs:
        right.append(_two(jb.title, job_dates(b, jb, ds), st, widths=(78 * mm, 42 * mm)))
        right.append(Paragraph(esc(f"{jb.company}, {jb.city}"), st["ital"]))
        right.append(_bullets(jb.bullets, st, indent=8))
    right.append(H("projects"))
    for p in res.projects:
        right.append(Paragraph(esc(f"{p['name']} ({p['year']})"), st["bold"]))
        right.append(Paragraph(esc(p["desc"]), st["body"]))
        right.append(Spacer(1, 3))
    right.append(H("education"))
    for e in res.education:
        right.append(_two(e["degree"], f"{e['start']} - {e['end']}", st, widths=(90 * mm, 30 * mm)))
        right.append(Paragraph(esc(e["institution"] + (f" | {e['grade']}" if e["grade"] else "")), st["body"]))
    head = [Paragraph(esc(res.name), ParagraphStyle("n2", parent=st["name"], alignment=0)),
            Paragraph(esc(res.headline), ParagraphStyle("t2", parent=st["body"], textColor=ACCENT, fontSize=11)),
            Spacer(1, 6)]
    body = Table([[left, right]], colWidths=[54 * mm, 124 * mm])
    body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#1e293b")),
                              ("LEFTPADDING", (0, 0), (0, 0), 8), ("RIGHTPADDING", (0, 0), (0, 0), 8),
                              ("LEFTPADDING", (1, 0), (1, 0), 12)]))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm,
                      bottomMargin=10 * mm).build(head + [body])


def render_minimal(b: Builder, res: Resume, path: Path) -> None:
    st = _styles(9.5)
    plain_h = ParagraphStyle("ph", parent=st["bold"], fontSize=10.5, spaceBefore=8, spaceAfter=2)
    ds = b.r.randint(0, 3)
    H = lambda key: Paragraph(esc(res.headings[key] + ":"), plain_h)  # noqa: E731

    def dash(items):
        return [Paragraph(esc(f"- {i}"), ParagraphStyle("d", parent=st["body"], leftIndent=8)) for i in items]

    story = [Paragraph(esc(res.name.upper()), ParagraphStyle("n3", parent=st["name"], alignment=0, fontSize=16)),
             Paragraph(esc(f"{res.email} | {res.phone} | {res.location}"), st["body"]),
             Paragraph(esc(res.linkedin), st["body"]),
             H("summary"), Paragraph(esc(res.summary), st["body"]), H("skills")]
    story += [Paragraph(esc(", ".join(items)), st["body"]) for _, items in res.skill_groups]
    story.append(H("experience"))
    for jb in res.jobs:
        story.append(Paragraph(esc(f"{jb.title} at {jb.company} | {jb.city} | {job_dates(b, jb, ds)}"), st["bold"]))
        story += dash(jb.bullets)
    story.append(H("education"))
    for e in res.education:
        line = f"{e['degree']}, {e['institution']}, {e['start']} - {e['end']}"
        story.append(Paragraph(esc(line + (f", {e['grade']}" if e["grade"] else "")), st["body"]))
    story.append(H("projects"))
    for p in res.projects:
        story += dash([f"{p['name']}: {p['desc']}"])
    story.append(H("certifications"))
    cs = b.r.randint(0, 3)
    story += dash([cert_line(n, i, y, cs) for n, i, y in res.certs])
    story.append(H("languages"))
    story.append(Paragraph(esc(", ".join(f"{n} ({lvl})" for n, lvl in res.languages)), st["body"]))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=15 * mm,
                      bottomMargin=12 * mm).build(story)


# ----------------------------------------------------------------------------- DOCX layout


def render_docx(b: Builder, res: Resume, path: Path) -> None:
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10)
    doc.add_paragraph(res.name, style="Title")
    doc.add_paragraph(f"{res.headline}")
    doc.add_paragraph(f"{res.email} • {res.phone} • {res.location} • {res.linkedin}")
    ds = b.r.randint(0, 3)

    def H(key):
        doc.add_heading(res.headings[key], level=1)

    H("summary")
    doc.add_paragraph(res.summary)
    H("skills")
    t = doc.add_table(rows=0, cols=2)
    for cat, items in res.skill_groups:
        row = t.add_row().cells
        row[0].text = cat
        row[1].text = ", ".join(items)
    H("experience")
    for jb in res.jobs:
        t = doc.add_table(rows=1, cols=2)
        t.rows[0].cells[0].text = f"{jb.company}, {jb.city}"
        t.rows[0].cells[1].text = job_dates(b, jb, ds)
        p = doc.add_paragraph()
        p.add_run(jb.title).italic = True
        for bl in jb.bullets:
            doc.add_paragraph(bl, style="List Bullet")
    H("education")
    for e in res.education:
        p = doc.add_paragraph()
        p.add_run(e["degree"]).bold = True
        doc.add_paragraph(f"{e['institution']} ({e['start']} – {e['end']})" + (f" — {e['grade']}" if e["grade"] else ""))
    H("projects")
    for pr in res.projects:
        p = doc.add_paragraph()
        p.add_run(f"{pr['name']} | {pr['year']}").bold = True
        doc.add_paragraph(pr["desc"])
    H("certifications")
    cs = b.r.randint(0, 3)
    for n, i, y in res.certs:
        doc.add_paragraph(cert_line(n, i, y, cs), style="List Bullet")
    H("languages")
    doc.add_paragraph(", ".join(f"{n} ({lvl})" for n, lvl in res.languages))
    doc.save(str(path))


RENDERERS = {"classic": render_classic, "sidebar": render_sidebar, "minimal": render_minimal, "docx": render_docx}


def truth_json(res: Resume) -> dict:
    return {
        "id": res.id,
        "layout": res.layout,
        "contact": {"name": res.name, "email": res.email, "phone": res.phone, "location": res.location},
        "skills": sorted(res.truth_skills),
        "education": [{"degree": e["degree"], "institution": e["institution"]} for e in res.education],
        "experience": [{"title": j.title, "company": j.company} for j in res.jobs],
        "projects": [p["name"] for p in res.projects],
        "certifications": [{"name": n, "issuer": i} for n, i, _ in res.certs],
        "languages": [n for n, _ in res.languages],
    }


def generate(n: int, seed: int, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    b = Builder(random.Random(seed))
    files = []
    for i in range(n):
        layout = LAYOUTS[i % len(LAYOUTS)]
        res = b.build(i + 1, layout)
        ext = ".docx" if layout == "docx" else ".pdf"
        path = out / f"{res.id}{ext}"
        RENDERERS[layout](b, res, path)
        (out / f"{res.id}.truth.json").write_text(json.dumps(truth_json(res), indent=2))
        files.append(path)
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    files = generate(args.n, args.seed, args.out)
    print(f"Generated {len(files)} resumes in {args.out}")


if __name__ == "__main__":
    main()
