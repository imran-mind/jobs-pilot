"""Generates the fictional "Ravi Menon" documents used in tests and e2e.

Run: `uv run python tests/fixtures/documents/make_fixtures.py`. Output is committed so tests
don't depend on WeasyPrint versions; rerun only when the persona changes. Not a real person.
"""

from pathlib import Path

from docx import Document
from weasyprint import HTML

OUT = Path(__file__).parent

NAME = "Ravi Menon"
HEADLINE = "Senior Backend Engineer"
CONTACT = (
    "ravi.menon@example.com · +91 98450 12345 · Bangalore, IN · linkedin.com/in/ravi-menon-example"
)
SUMMARY = (
    "Backend engineer with 7 years building high-throughput payment and order systems in Java, "
    "Python and Go. I like owning services end to end, from design to on-call."
)
EXPERIENCE = [
    {
        "title": "SDE III",
        "linkedin_title": "Senior Software Engineer",
        "company": "Flipkart",
        "location": "Bangalore",
        "dates": "Mar 2022 – Present",
        "linkedin_dates": "March 2022 - Present (2 years 10 months)",
        "bullets": [
            "Built idempotent payment-status consumers on Kafka, cutting duplicate refunds by 38%",
            "Led migration of the order service from a monolith to 6 Spring Boot microservices on Kubernetes",
            "Reduced p99 checkout latency from 420 ms to 180 ms with Redis caching and query tuning",
            "Mentored 4 engineers and ran the team's on-call rotation",
        ],
        "skills": "Java, Spring Boot, Kafka, Kubernetes, Redis, PostgreSQL",
    },
    {
        "title": "Software Engineer II",
        "linkedin_title": "Software Engineer II",
        "company": "Razorpay",
        "location": "Bangalore",
        "dates": "Jul 2019 – Feb 2022",
        "linkedin_dates": "July 2019 - February 2022 (2 years 8 months)",
        "bullets": [
            "Designed the settlement reconciliation pipeline in Python processing 2M transactions a day",
            "Built REST and gRPC APIs in Go for merchant payouts",
            "Introduced contract tests that cut integration bugs in releases by 30%",
        ],
        "skills": "Python, Go, gRPC, PostgreSQL, AWS, Docker",
    },
    {
        "title": "Software Engineer",
        "linkedin_title": "Software Engineer",
        "company": "Infosys",
        "location": "Mysore",
        "dates": "Jun 2017 – Jun 2019",
        "linkedin_dates": "June 2017 - June 2019 (2 years 1 month)",
        "bullets": [
            "Maintained Java services for a banking client's loan origination system",
            "Automated deployments with Jenkins and Ansible, cutting release time from 2 days to 4 hours",
        ],
        "skills": "Java, Jenkins, Ansible, Oracle",
    },
]
SKILLS = (
    "Java, Python, Go, Spring Boot, Kafka, Kubernetes, Docker, Redis, PostgreSQL, AWS, gRPC, "
    "Microservices, System Design"
)
EDUCATION = ("National Institute of Technology Calicut", "B.Tech, Computer Science", "2013 – 2017")
CERT = ("AWS Certified Developer – Associate", "Amazon Web Services", "May 2021")

CSS = "body{font-family:sans-serif;font-size:11pt} h1{font-size:18pt} h2{font-size:13pt}"


def resume_html() -> str:
    parts = [
        f"<html><head><style>{CSS}</style></head><body>",
        f"<h1>{NAME}</h1>",
        f"<p>{HEADLINE}</p>",
    ]
    parts += [f"<p>{CONTACT}</p>", "<h2>Summary</h2>", f"<p>{SUMMARY}</p>", "<h2>Experience</h2>"]
    for e in EXPERIENCE:
        parts.append(
            f"<p><b>{e['title']}</b> — {e['company']}, {e['location']}<br>{e['dates']}</p><ul>"
        )
        parts += [f"<li>{b}</li>" for b in e["bullets"]]
        parts.append(f"</ul><p>Tech: {e['skills']}</p>")
    parts += ["<h2>Education</h2>", f"<p>{EDUCATION[1]}, {EDUCATION[0]}, {EDUCATION[2]}</p>"]
    parts += ["<h2>Certifications</h2>", f"<p>{CERT[0]}, {CERT[1]}, {CERT[2]}</p>"]
    parts += ["<h2>Skills</h2>", f"<p>{SKILLS}</p>", "</body></html>"]
    return "\n".join(parts)


def linkedin_html() -> str:
    parts = [f"<html><head><style>{CSS}</style></head><body>"]
    parts += [
        "<h2>Contact</h2>",
        "<p>ravi.menon@example.com</p>",
        "<p>www.linkedin.com/in/ravi-menon-example (LinkedIn)</p>",
    ]
    parts += ["<h2>Top Skills</h2>", "<p>Kafka</p><p>Java</p><p>Distributed Systems</p>"]
    parts += ["<h2>Certifications</h2>", f"<p>{CERT[0]}</p>"]
    parts += [
        f"<h1>{NAME}</h1>",
        "<p>Senior Backend Engineer at Flipkart | Payments | Kafka</p>",
        "<p>Bengaluru, Karnataka, India</p>",
    ]
    parts += ["<h2>Summary</h2>", f"<p>{SUMMARY}</p>", "<h2>Experience</h2>"]
    for e in EXPERIENCE:
        parts.append(
            f"<p><b>{e['company']}</b></p><p>{e['linkedin_title']}</p><p>{e['linkedin_dates']}</p><p>{e['location']}, India</p>"
        )
        parts += [f"<p>{b}</p>" for b in e["bullets"][:2]]
    parts += [
        "<h2>Education</h2>",
        f"<p>{EDUCATION[0]}</p><p>Bachelor of Technology - BTech, Computer Science · (2013 - 2017)</p>",
    ]
    parts.append("</body></html>")
    return "\n".join(parts)


def resume_docx(path: Path) -> None:
    doc = Document()
    doc.add_heading(NAME, 0)
    doc.add_paragraph(HEADLINE)
    doc.add_paragraph(CONTACT)
    doc.add_heading("Summary", 1)
    doc.add_paragraph(SUMMARY)
    doc.add_heading("Experience", 1)
    for e in EXPERIENCE:
        doc.add_paragraph(f"{e['title']} — {e['company']}, {e['location']}")
        doc.add_paragraph(e["dates"])
        for b in e["bullets"]:
            doc.add_paragraph(b, style="List Bullet")
        doc.add_paragraph(f"Tech: {e['skills']}")
    doc.add_heading("Education", 1)
    table = doc.add_table(rows=1, cols=3)
    for cell, value in zip(
        table.rows[0].cells, [EDUCATION[1], EDUCATION[0], EDUCATION[2]], strict=True
    ):
        cell.text = value
    doc.add_heading("Skills", 1)
    doc.add_paragraph(SKILLS)
    doc.save(str(path))


def main() -> None:
    HTML(string=resume_html()).write_pdf(OUT / "ravi_resume.pdf")
    HTML(string=linkedin_html()).write_pdf(OUT / "ravi_linkedin.pdf")
    resume_docx(OUT / "ravi_resume.docx")
    # An "image-only" PDF: a page with no text layer.
    HTML(
        string="<html><body><div style='width:300px;height:200px;background:#000'></div></body></html>"
    ).write_pdf(OUT / "scanned.pdf")
    (OUT / "not_a_pdf.pdf").write_bytes(
        b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" + b"\x00" * 64
    )


if __name__ == "__main__":
    main()
