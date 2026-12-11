"""Generates `fixture_jobs.json` (JOB_SOURCES=fixtures, used by e2e) and the matching fake
LLM analyses in `tests/fixtures/llm/job_analysis.analyze/`. All companies are fictional.

Run: uv run python tests/fixtures/sources/make_fixture_jobs.py
"""

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
LLM_DIR = HERE.parent / "llm" / "job_analysis.analyze"


def job(
    jid: str,
    title: str,
    company: str,
    location: str,
    days_ago: float,
    marker: str,
    body: str,
    analysis: dict[str, Any],
    *,
    salary: str | None = None,
    source: str = "fixtures",
    about: str | None = None,
    size: str | None = None,
    industry: str | None = None,
) -> dict[str, Any]:
    return {
        "id": jid,
        "source": source,
        "title": title,
        "company": company,
        "location": location,
        "posted_days_ago": days_ago,
        "salary": salary,
        "url": f"https://jobs.example.com/{jid}",
        "company_info": {
            "about": about,
            "size": size,
            "industry": industry,
            "website": f"https://{company.lower().replace(' ', '')}.example.com"
            if company
            else None,
        },
        "description_html": f"<p>{marker} {body}</p>",
        "_analysis": {"_match": marker, **analysis},
    }


def a(
    seniority: str | None,
    years: float | None,
    must: list[str],
    nice: list[str],
    domain: list[str],
    resp: list[str],
    mode: str,
    visa: bool | None = None,
) -> dict[str, Any]:
    return {
        "seniority": seniority,
        "min_years": years,
        "must_have_skills": must,
        "nice_to_have_skills": nice,
        "domain": domain,
        "responsibilities": resp,
        "work_mode": mode,
        "visa_sponsorship": visa,
        "salary": None,
    }


PAYMENTS_BODY = (
    "We move money for 20 million merchants. You will design and run the payment ledger "
    "services.</p><h3>What you'll do</h3><ul><li>Build Java and Spring Boot services on Kafka"
    "</li><li>Run them on Kubernetes</li><li>Own reliability of the ledger</li></ul>"
    "<h3>You have</h3><ul><li>6+ years building backend systems</li><li>Java, Kafka, "
    "PostgreSQL</li><li>Nice to have: Redis, AWS</li></ul><p>Hybrid, 3 days a week in our "
    "Bangalore office."
)
PAYMENTS = a(
    "senior",
    6,
    ["Java", "Spring Boot", "Kafka", "PostgreSQL"],
    ["Redis", "AWS", "Kubernetes"],
    ["payments", "fintech"],
    ["Design and run payment ledger services", "Own reliability of the ledger"],
    "hybrid",
)

JOBS = [
    job(
        "fx-1001",
        "Senior Backend Engineer, Payments",
        "Northwind Pay",
        "Bengaluru, Karnataka, India (Hybrid)",
        0.5,
        "Northwind Pay is hiring.",
        PAYMENTS_BODY,
        PAYMENTS,
        salary="₹40–55 LPA",
        about="Northwind Pay builds payment rails for small merchants in India.",
        size="1001-5000",
        industry="Fintech",
    ),
    job(
        "fx-1002",
        "Senior Software Engineer, Platform",
        "Lumen Commerce",
        "Remote - India",
        1,
        "Lumen Commerce platform team.",
        "Build the internal developer platform.<ul><li>Go and gRPC services</li><li>Kubernetes "
        "operators</li><li>AWS infrastructure as code</li></ul><p>5+ years experience. Fully remote "
        "within India.",
        a(
            "senior",
            5,
            ["Go", "Kubernetes", "gRPC"],
            ["AWS", "Docker", "Terraform"],
            ["e-commerce", "developer platform"],
            ["Build the internal developer platform", "Write Kubernetes operators"],
            "remote",
        ),
        salary="₹35–45 LPA",
        about="Lumen Commerce powers storefronts for D2C brands.",
        size="201-1000",
        industry="E-commerce",
    ),
    job(
        "fx-1003",
        "Staff Backend Engineer",
        "Orbit Logistics",
        "Bangalore",
        2,
        "Orbit Logistics routes 2M parcels a day.",
        "Lead the design of our routing engine.<ul><li>10+ years building distributed systems"
        "</li><li>Java, Kafka, Cassandra</li><li>Mentor a team of 8</li></ul><p>On-site in Bangalore.",
        a(
            "staff",
            10,
            ["Java", "Kafka", "Cassandra", "Distributed Systems"],
            ["Kubernetes"],
            ["logistics"],
            ["Lead the routing engine design", "Mentor engineers"],
            "onsite",
        ),
        size="1001-5000",
        industry="Logistics",
    ),
    job(
        "fx-1004",
        "Backend Engineer (Python)",
        "Quill Health",
        "Remote",
        1,
        "Quill Health builds clinic software.",
        "Work across our Python APIs.<ul><li>Python, FastAPI, PostgreSQL</li><li>AWS</li>"
        "<li>4+ years</li></ul><p>Remote anywhere, async-first team.",
        a(
            "mid",
            4,
            ["Python", "PostgreSQL", "AWS"],
            ["FastAPI", "Docker"],
            ["healthcare"],
            ["Build and maintain Python APIs"],
            "remote",
        ),
        salary="$120,000 - $150,000 a year",
        size="51-200",
        industry="Healthcare",
    ),
    job(
        "fx-1005",
        "Senior Java Developer",
        "Tessera Bank",
        "Pune, Maharashtra, India",
        1,
        "Tessera Bank core banking.",
        "Maintain core banking services in Java and Oracle. On-site in Pune, 5 days a week.",
        a(
            "senior",
            6,
            ["Java", "Oracle", "Spring Boot"],
            [],
            ["banking"],
            ["Maintain core banking services"],
            "onsite",
        ),
        size="5000+",
        industry="Banking",
    ),
    job(
        "fx-1006",
        "Senior Frontend Engineer",
        "Pixelcraft",
        "Bangalore (Hybrid)",
        0.5,
        "Pixelcraft design tools.",
        "Build our editor in React and TypeScript. 5+ years of frontend experience.",
        a(
            "senior",
            5,
            ["React", "TypeScript", "CSS"],
            ["Next.js"],
            ["design tools"],
            ["Build the editor UI"],
            "hybrid",
        ),
        size="51-200",
        industry="Software",
    ),
    job(
        "fx-1007",
        "Data Engineer",
        "Riverstone Analytics",
        "Hyderabad (Hybrid)",
        3,
        "Riverstone Analytics data platform.",
        "Build pipelines with Spark and Airflow on AWS. 3+ years.",
        a(
            "mid",
            3,
            ["Spark", "Airflow", "Python"],
            ["AWS"],
            ["analytics"],
            ["Build data pipelines"],
            "hybrid",
        ),
        size="201-1000",
        industry="Analytics",
    ),
    job(
        "fx-1008",
        "Senior Backend Engineer",
        "Kestrel Cloud",
        "Berlin, Germany",
        2,
        "Kestrel Cloud storage team.",
        "Build our object storage in Go and Java. We sponsor visas and relocation. On-site in "
        "Berlin. 6+ years.",
        a(
            "senior",
            6,
            ["Go", "Java", "Distributed Systems"],
            ["Kubernetes"],
            ["cloud infrastructure"],
            ["Build object storage services"],
            "onsite",
            True,
        ),
        salary="€75k - €90k",
        size="201-1000",
        industry="Cloud",
    ),
    # Same job as fx-1001 seen through an aggregator: must dedupe to the direct copy.
    job(
        "fx-2001",
        "Sr. Backend Engineer, Payments",
        "Northwind Pay Pvt. Ltd.",
        "Bengaluru, Karnataka",
        0.4,
        "Northwind Pay is hiring.",
        PAYMENTS_BODY,
        PAYMENTS,
        salary="₹40–55 LPA",
        source="adzuna",
    ),
    job(
        "fx-3001",
        "Work From Home Data Entry",
        "",
        "Remote",
        0.2,
        "Earn from home today.",
        "Earn ₹50,000 per week. Pay a small registration fee to start. Contact us on WhatsApp "
        "only: +91 90000 00000.",
        a(None, None, ["Data Entry"], [], [], ["Data entry"], "remote"),
    ),
    job(
        "fx-3002",
        "Senior Platform Engineer",
        "Granite Systems",
        "Bangalore",
        45,
        "Granite Systems platform.",
        "Kubernetes, Go and AWS. 6+ years. Hybrid in Bangalore.",
        a(
            "senior",
            6,
            ["Kubernetes", "Go", "AWS"],
            [],
            ["infrastructure"],
            ["Run the platform"],
            "hybrid",
        ),
    ),
    job(
        "fx-1009",
        "Engineering Manager, Payments",
        "Northwind Pay",
        "Bangalore",
        1,
        "Northwind Pay engineering leadership.",
        "Lead two backend teams. 10+ years, 3+ managing.",
        a(
            "manager",
            10,
            ["People Management", "Java"],
            [],
            ["payments"],
            ["Lead two backend teams"],
            "onsite",
        ),
        size="1001-5000",
        industry="Fintech",
    ),
]


def main() -> None:
    LLM_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for j in JOBS:
        analysis = j.pop("_analysis")
        out.append(j)
        if j["id"] != "fx-2001":  # the duplicate shares fx-1001's analysis
            (LLM_DIR / f"{j['id']}.json").write_text(json.dumps(analysis, indent=2) + "\n")
    (HERE / "fixture_jobs.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    default = {
        "seniority": None,
        "min_years": None,
        "must_have_skills": [],
        "nice_to_have_skills": [],
        "domain": [],
        "responsibilities": [],
        "work_mode": "unknown",
        "visa_sponsorship": None,
        "salary": None,
    }
    (LLM_DIR / "default.json").write_text(json.dumps(default, indent=2) + "\n")


if __name__ == "__main__":
    main()
