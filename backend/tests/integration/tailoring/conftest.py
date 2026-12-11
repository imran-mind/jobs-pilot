from bson import ObjectId

from app.core.clock import Clock
from app.db.client import Db
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.job import JDAnalysis, NormalizedJob, SkillRef
from app.models.match import Match, MatchBreakdown
from tests.helpers import ravi_profile_content


def _ref(name: str) -> SkillRef:
    return SkillRef(name=name, canonical=name.lower())


NORTHWIND = JDAnalysis(
    seniority="senior",
    min_years=6,
    must_have_skills=[_ref("Java"), _ref("Kafka"), _ref("PostgreSQL")],
    nice_to_have_skills=[_ref("Kubernetes"), _ref("AWS")],
    domain=["payments"],
    responsibilities=["Build the payments ledger", "Own payment status pipelines on call"],
)


async def seed_match(db: Db, clock: Clock, user_id: ObjectId) -> ObjectId:
    """Ravi's profile, one analysed job and a match for it. Returns the match id."""
    await ProfileRepository(db, clock).save_new_version(
        user_id, await ravi_profile_content(), "test", None
    )
    jobs = JobRepository(db, clock)
    job, _ = await jobs.upsert_from_source(
        NormalizedJob(
            source="fixtures",
            source_job_id=f"tailor-{user_id}",
            url="https://jobs.example.com/northwind/1",
            apply_url="https://jobs.example.com/northwind/1/apply",
            title="Senior Backend Engineer, Payments",
            title_normalized="senior backend engineer payments",
            company="Northwind Pay",
            company_normalized="northwind pay",
            description_text="Build the payments ledger with Java and Kafka.",
        )
    )
    await jobs.set_analysis(job.oid, NORTHWIND)
    match = await MatchRepository(db, clock).upsert_scored(
        Match(
            user_id=user_id,
            job_id=job.oid,
            profile_version=1,
            score=92,
            breakdown=MatchBreakdown(skills=95, seniority=100, domain=100, semantic=70),
        )
    )
    return match.oid
