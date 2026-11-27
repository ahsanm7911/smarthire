"""Turn PDF/DOCX bytes into an ordered list of visual text lines with light layout hints."""

import io
import re
from dataclasses import dataclass, field

import pymupdf as fitz
from docx import Document
from docx.oxml.ns import qn

BULLET_CHARS = "•●▪■◦‣∙·►▸➢➤✓✔❖◆○-*–—"
_BULLET_RE = re.compile(rf"^\s*[{re.escape(BULLET_CHARS)}]\s+")
_BULLET_ONLY_RE = re.compile(rf"^\s*[{re.escape(BULLET_CHARS)}]\s*$")
TAB = "\t"  # marks a large horizontal gap (e.g. title ...... dates)


class ExtractionError(Exception):
    pass


@dataclass
class Line:
    text: str
    bold: bool = False
    size: float = 0.0
    x0: float = 0.0
    bullet: bool = False
    heading_style: bool = False  # explicit heading (DOCX heading style)
    meta: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------- PDF


@dataclass
class _Seg:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    bold: bool
    size: float

    @property
    def ymid(self) -> float:
        return (self.y0 + self.y1) / 2


def _page_segments(page) -> list[_Seg]:
    segs: list[_Seg] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            spans = [s for s in line["spans"] if s["text"].strip()]
            if not spans:
                continue
            text = "".join(s["text"] for s in line["spans"]).strip()
            chars = sum(len(s["text"].strip()) for s in spans)
            bold_chars = sum(
                len(s["text"].strip())
                for s in spans
                if (s["flags"] & 16) or "bold" in s["font"].lower()
            )
            x0, y0, x1, y1 = line["bbox"]
            segs.append(
                _Seg(x0, y0, x1, y1, text, bold_chars >= 0.6 * chars, max(s["size"] for s in spans))
            )
    return segs


def _find_gutter(segs: list[_Seg], width: float) -> float | None:
    """Return the x of a column gutter if the page is laid out in two columns."""
    total = sum(len(s.text) for s in segs) or 1
    best: tuple[float, float] | None = None  # (run_length, x)
    run_start = None
    x = width * 0.2
    while x <= width * 0.8:
        crossing = [s for s in segs if s.x0 < x < s.x1]
        left = [s for s in segs if s.x1 <= x]
        right = [s for s in segs if s.x0 >= x]
        ok = False
        if left and right:
            lc, rc = sum(len(s.text) for s in left), sum(len(s.text) for s in right)
            body_top = min(s.y0 for s in left + right)
            # Only a header band (e.g. the name) may span both columns.
            header_only = all(s.y1 <= body_top + 1 for s in crossing)
            ok = lc >= 0.15 * total and rc >= 0.15 * total and header_only
            # Both columns must have several lines, not just a right-aligned date column.
            ok = ok and len({round(s.ymid) for s in left}) >= 5 and len({round(s.ymid) for s in right}) >= 5
            # A real right column has text that starts near the gutter, not only right-aligned dates.
            if ok:
                starts = [s.x0 for s in right]
                ok = (min(starts) - x) < width * 0.08 and sum(1 for s in right if len(s.text) > 25) >= 3
        if ok:
            run_start = x if run_start is None else run_start
        elif run_start is not None:
            run = x - run_start
            if best is None or run > best[0]:
                best = (run, (run_start + x) / 2)
            run_start = None
        x += 2
    if run_start is not None:
        run = x - run_start
        if best is None or run > best[0]:
            best = (run, (run_start + x) / 2)
    return best[1] if best and best[0] >= 4 else None


def _rows(segs: list[_Seg]) -> list[Line]:
    """Group segments that sit on the same baseline into one visual line."""
    out: list[Line] = []
    segs = sorted(segs, key=lambda s: (s.ymid, s.x0))
    groups: list[list[_Seg]] = []
    for s in segs:
        if groups:
            g = groups[-1]
            height = max(1.0, min(s.y1 - s.y0, g[0].y1 - g[0].y0))
            if abs(s.ymid - g[0].ymid) <= height * 0.5:
                g.append(s)
                continue
        groups.append([s])
    for g in groups:
        g.sort(key=lambda s: s.x0)
        parts = [g[0].text]
        for prev, cur in zip(g, g[1:]):
            gap = cur.x0 - prev.x1
            parts.append(TAB if gap > 3 * max(cur.size, 1) else " ")
            parts.append(cur.text)
        text = "".join(parts).strip()
        chars = sum(len(s.text) for s in g)
        bold = sum(len(s.text) for s in g if s.bold) >= 0.6 * chars
        out.append(Line(text=text, bold=bold, size=max(s.size for s in g), x0=g[0].x0))
    return out


def extract_pdf(data: bytes) -> list[Line]:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as e:  # corrupt file
        raise ExtractionError("Could not open the PDF file.") from e
    lines: list[Line] = []
    with doc:
        if doc.needs_pass:
            raise ExtractionError("The PDF is password protected.")
        for page in doc:
            segs = _page_segments(page)
            if not segs:
                continue
            gutter = _find_gutter(segs, page.rect.width)
            if gutter is None:
                lines.extend(_rows(segs))
                continue
            left = [s for s in segs if s.x1 <= gutter]
            right = [s for s in segs if s.x0 >= gutter]
            header = [s for s in segs if s.x0 < gutter < s.x1]
            lines.extend(_rows(header))
            lines.extend(_rows(left))
            lines.extend(_rows(right))
    return lines


# ----------------------------------------------------------------------------- DOCX


def _para_line(p) -> Line | None:
    text = p.text.strip()
    if not text:
        return None
    style = (p.style.name or "").lower() if p.style is not None else ""
    runs = [r for r in p.runs if r.text.strip()]
    run_chars = sum(len(r.text.strip()) for r in runs) or 1
    style_bold = bool(p.style is not None and p.style.font is not None and p.style.font.bold)
    bold_chars = sum(len(r.text.strip()) for r in runs if r.bold or (r.bold is None and style_bold))
    pPr = p._p.pPr
    numbered = pPr is not None and pPr.find(qn("w:numPr")) is not None
    return Line(
        text=text.replace("\u000b", " "),
        bold=bold_chars >= 0.6 * run_chars,
        bullet=numbered or "list" in style,
        heading_style=style.startswith("heading") or style == "title",
    )


def extract_docx(data: bytes) -> list[Line]:
    try:
        doc = Document(io.BytesIO(data))
    except Exception as e:
        raise ExtractionError("Could not open the DOCX file.") from e
    lines: list[Line] = []
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    def walk_table(table: Table) -> None:
        for row in table.rows:
            # python-docx repeats merged cells; de-duplicate by identity.
            cells, seen = [], set()
            for c in row.cells:
                if id(c._tc) not in seen:
                    seen.add(id(c._tc))
                    cells.append(c)
            multi = any(len([p for p in c.paragraphs if p.text.strip()]) > 1 or c.tables for c in cells)
            if multi:
                for c in cells:  # column-wise (e.g. sidebar layouts)
                    for p in c.paragraphs:
                        if (ln := _para_line(p)) is not None:
                            lines.append(ln)
                    for t in c.tables:
                        walk_table(t)
            else:
                parts = [_para_line(p) for c in cells for p in c.paragraphs]
                parts = [p for p in parts if p is not None]
                if parts:
                    first = parts[0]
                    lines.append(
                        Line(
                            text=TAB.join(p.text for p in parts),
                            bold=first.bold,
                            bullet=first.bullet,
                            heading_style=first.heading_style and len(parts) == 1,
                        )
                    )

    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            if (ln := _para_line(Paragraph(child, doc))) is not None:
                lines.append(ln)
        elif child.tag == qn("w:tbl"):
            walk_table(Table(child, doc))
    return lines


# ----------------------------------------------------------------------------- common


def _merge_bullets(lines: list[Line]) -> list[Line]:
    """Detect bullet markers, drop bullet-only lines and join wrapped bullet text."""
    out: list[Line] = []
    pending_bullet = False
    for ln in lines:
        if _BULLET_ONLY_RE.match(ln.text):
            pending_bullet = True
            continue
        m = _BULLET_RE.match(ln.text)
        # A leading "-" is only a bullet if followed by text (not a date like "- 2024").
        if m:
            ln.text = ln.text[m.end():].strip()
            ln.bullet = True
            ln.meta["text_x0"] = ln.x0 + 8
            ln.meta["text_marker"] = True  # marker typed inline, so wrapped lines may start at the same x
        if pending_bullet:
            ln.bullet = True
            pending_bullet = False
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.bullet
            and not ln.bullet
            and ln.x0 > 0
            and abs(ln.x0 - prev.x0) < 2
            and prev.meta.get("text_marker")
            and not ln.bold
            and (ln.text[:1].islower() or not re.search(r"[.!?;:]$", prev.text))
            and TAB not in ln.text
        ):
            # "- Weather app: lets users check ...\nforecasts" (text-dash bullets, no hanging indent)
            prev.text = f"{prev.text} {ln.text}"
            continue
        if (
            prev is not None
            and prev.bullet
            and not ln.bullet
            and not ln.bold
            and ln.x0 > 0
            and ln.x0 >= prev.meta.get("text_x0", prev.x0) - 1.5
            and ln.x0 > prev.x0 + 1
            and TAB not in ln.text
        ):
            prev.text = f"{prev.text} {ln.text}"
            continue
        if ln.bullet and "text_x0" not in ln.meta:
            ln.meta["text_x0"] = ln.x0
        out.append(ln)
    return out


def extract_lines(data: bytes, ext: str) -> list[Line]:
    ext = ext.lower()
    if ext == ".pdf":
        lines = extract_pdf(data)
    elif ext == ".docx":
        lines = extract_docx(data)
    else:
        raise ExtractionError(f"Unsupported file type: {ext}")
    from app.resume_parser.normalize import normalize_text

    for ln in lines:
        ln.text = normalize_text(ln.text)
    lines = [ln for ln in lines if ln.text.strip()]
    return _merge_bullets(lines)
