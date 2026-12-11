import io
import json
import os
import time
from pathlib import Path

import pdfplumber
import pytest
from docx import Document

from app.agents.tailoring.schemas import RewriteOutput, TailoredResume
from app.models.profile import Profile
from app.services import resume_render, tailoring
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit

FIXTURE = Path("tests/fixtures/llm/tailoring.rewrite/default.json")
SNAPSHOT = Path("tests/fixtures/snapshots/resume.html")


@pytest.fixture
async def ravi() -> Profile:
    return await ravi_profile()


@pytest.fixture
def resume(ravi: Profile) -> TailoredResume:
    return tailoring.assemble(ravi, RewriteOutput.model_validate(json.loads(FIXTURE.read_text())))


def test_dates() -> None:
    assert resume_render.dates("2022-03", None) == "Mar 2022 – Present"
    assert resume_render.dates("2019-07", "2022-02") == "Jul 2019 – Feb 2022"
    assert resume_render.dates("2013-01", "2017-01", current="") == "Jan 2013 – Jan 2017"
    assert resume_render.month("2017") == "2017"


def test_html_snapshot(resume: TailoredResume, ravi: Profile) -> None:
    html = resume_render.render_html(resume, ravi.contact)
    if os.environ.get("UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(html)
    assert html == SNAPSHOT.read_text(), "run with UPDATE_SNAPSHOTS=1 if the change is intended"
    assert "<table" not in html and "<img" not in html  # ATS-friendly


def test_docx_has_headings_and_bullets_in_order(resume: TailoredResume, ravi: Profile) -> None:
    doc = Document(io.BytesIO(resume_render.render_docx(resume, ravi.contact)))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == list(resume_render.HEADINGS)
    bullets = [p.text for p in doc.paragraphs if p.style.name == "List Bullet"]
    expected = [b.text for e in resume.experiences for b in e.bullets]
    assert bullets == expected
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Ravi Menon" in text and "ravi.menon@example.com" in text  # contact restored here
    assert "SDE III, Flipkart" in text and "Mar 2022 – Present · Bangalore" in text
    assert not doc.tables and not doc.inline_shapes


def test_pdf_text_and_speed(resume: TailoredResume, ravi: Profile) -> None:
    html = resume_render.render_html(resume, ravi.contact)
    started = time.perf_counter()
    pdf = resume_render.render_pdf(html)
    elapsed = time.perf_counter() - started
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        text = "\n".join(page.extract_text() or "" for page in doc.pages)
        pages = len(doc.pages)
    for line in ("Ravi Menon", "EXPERIENCE", "SDE III, Flipkart", "SKILLS", "EDUCATION"):
        assert line in text
    assert "cutting duplicate refunds by 38%" in text
    assert pages <= 2
    assert elapsed < 3, f"PDF took {elapsed:.2f}s"
