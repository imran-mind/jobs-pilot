"""Render a tailored resume: one Jinja2 HTML template -> PDF (WeasyPrint), and DOCX.

ATS-friendly: single column, standard headings (Summary, Experience, Skills, Education,
Certifications), no tables or images. Contact details come from the profile here and only
here (rule 6: PII is restored only when rendering the final resume).

WeasyPrint needs Pango/HarfBuzz/fontconfig system libraries; see backend/CLAUDE.md.
"""

import io
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.models.profile import Contact
from app.models.tailored_resume import TailoredResume

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
HEADINGS = ("Summary", "Experience", "Skills", "Education", "Certifications")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def month(value: str | None) -> str:
    """'2022-03' -> 'Mar 2022'; '2017' stays '2017'."""
    if not value:
        return ""
    parts = value.split("-")
    if len(parts) >= 2 and parts[1].isdigit() and 1 <= int(parts[1]) <= 12:
        return f"{_MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return parts[0]


def dates(start: str | None, end: str | None, current: str = "Present") -> str:
    left, right = month(start), month(end) or current
    if left and right:
        return f"{left} – {right}"
    return left or right


def contact_line(contact: Contact) -> str:
    parts = [contact.location, contact.email, contact.phone, contact.linkedin_url]
    return " · ".join(p for p in parts if p)


@lru_cache(maxsize=1)
def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(dates=dates, month=month)
    return env


def render_html(resume: TailoredResume, contact: Contact) -> str:
    return (
        _env()
        .get_template("resume.html.j2")
        .render(resume=resume, contact=contact, contact_line=contact_line(contact))
    )


def render_pdf(html: str) -> bytes:
    from weasyprint import HTML  # heavy import, only when rendering

    pdf: bytes = HTML(string=html).write_pdf()
    return pdf


def render_docx(resume: TailoredResume, contact: Contact) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(10.5)
    doc.add_heading(contact.name or "", level=0)
    if resume.headline:
        doc.add_paragraph(resume.headline)
    line = contact_line(contact)
    if line:
        doc.add_paragraph(line)
    if resume.summary:
        doc.add_heading("Summary", level=1)
        doc.add_paragraph(" ".join(s.text for s in resume.summary))
    if resume.experiences:
        doc.add_heading("Experience", level=1)
        for e in resume.experiences:
            doc.add_heading(f"{e.title}, {e.company}", level=2)
            meta = dates(e.start, e.end) + (f" · {e.location}" if e.location else "")
            doc.add_paragraph(meta)
            for b in e.bullets:
                doc.add_paragraph(b.text, style="List Bullet")
    if resume.skills:
        doc.add_heading("Skills", level=1)
        doc.add_paragraph(", ".join(resume.skills))
    if resume.education:
        doc.add_heading("Education", level=1)
        for ed in resume.education:
            text = f"{ed.degree}, {ed.institution}" if ed.degree else ed.institution
            span = dates(ed.start, ed.end, current="")
            doc.add_paragraph(f"{text} · {span}" if span else text)
    if resume.certifications:
        doc.add_heading("Certifications", level=1)
        for c in resume.certifications:
            text = c.name + (f", {c.issuer}" if c.issuer else "")
            doc.add_paragraph(text + (f" · {month(c.date)}" if c.date else ""))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
