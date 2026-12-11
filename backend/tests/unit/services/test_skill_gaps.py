from datetime import UTC, date, datetime

from app.services.skill_gaps import JobSkills, gap_message, skill_gaps, week_start


def job(*names: str) -> JobSkills:
    return JobSkills(tuple((n, n.lower()) for n in names))


PROFILE = {"java", "kafka", "postgresql", "kubernetes"}


def test_frequency_math_ranks_missing_skills_by_count() -> None:
    jobs = [
        job("Java", "Kafka", "Cassandra", "Terraform"),
        job("Java", "Cassandra", "gRPC"),
        job("Kafka", "Cassandra", "Terraform"),
        job("Java", "PostgreSQL"),
        job("Go", "Kubernetes"),
    ]
    gaps = skill_gaps(jobs, PROFILE)
    assert [(g.skill, g.count, g.share) for g in gaps] == [
        ("Cassandra", 3, 0.6),
        ("Terraform", 2, 0.4),
    ]
    assert gaps[0].message == (
        "Cassandra appears in 60% of jobs you liked and isn't on your profile."
    )
    # Skills already on the profile never show up, however common.
    assert all(g.canonical not in PROFILE for g in gaps)


def test_thresholds_and_no_double_counting_within_a_job() -> None:
    # Too few jobs: say nothing.
    assert skill_gaps([job("Rust"), job("Rust")], set()) == []
    # One job mentioning a skill twice counts once; a single mention is not a pattern.
    jobs = [job("Rust", "Rust"), job("Go"), job("Go"), job("Python")]
    assert [g.skill for g in skill_gaps(jobs, set())] == ["Go"]
    # Below 30% share is noise even with 2 mentions.
    many = [job("Scala"), job("Scala")] + [job("Java")] * 6
    assert [g.skill for g in skill_gaps(many, {"java"})] == []


def test_top_three_and_display_name_is_the_most_common_spelling() -> None:
    jobs = [
        JobSkills((("k8s", "kubernetes"), ("Go", "go"), ("AWS", "aws"), ("Rust", "rust"))),
        JobSkills((("Kubernetes", "kubernetes"), ("Go", "go"), ("AWS", "aws"), ("Rust", "rust"))),
        JobSkills((("Kubernetes", "kubernetes"), ("Go", "go"), ("AWS", "aws"))),
    ]
    gaps = skill_gaps(jobs, set())
    assert len(gaps) == 3
    assert gaps[0].skill in {"Kubernetes", "Go", "AWS"} and gaps[0].count == 3
    assert next(g for g in gaps if g.canonical == "kubernetes").skill == "Kubernetes"


def test_week_start_is_monday_in_the_users_timezone() -> None:
    # Sunday 20:00 UTC is already Monday 01:30 in India.
    sunday_night = datetime(2026, 12, 13, 20, 0, tzinfo=UTC)
    assert week_start(sunday_night, "Asia/Kolkata") == date(2026, 12, 14)
    assert week_start(sunday_night, "America/New_York") == date(2026, 12, 7)
    assert (
        gap_message("Go", 0.5) == "Go appears in 50% of jobs you liked and isn't on your profile."
    )
