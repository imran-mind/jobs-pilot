"""Matching calibration harness (`make eval-matching`).

Scores every labelled (profile, job) case and reports precision / recall at the 60, 75 and
90 bars plus a confusion table. Hard filters are not part of this: each case is a job that
already passed the user's filters, and the label says whether the user would want it.

Modes:
- deterministic (default): `scoring.score_job` with a neutral semantic score, no API keys.
- full (`--full`, or `pytest -m llm_eval`): adds the live `llm_assess` adjustment.

Usage:
    uv run python -m tests.evals.matching.harness [--full] [--summary FILE]
"""

import argparse
import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.config import Settings, get_settings
from app.models.job import JDAnalysis, Job
from app.models.profile import Profile
from app.services import scoring
from tests.conftest import FIXED_NOW
from tests.helpers import ravi_profile

HERE = Path(__file__).parent
LABELLED = HERE / "labelled.jsonl"
BARS = (60, 75, 90)


@dataclass
class Case:
    id: str
    profile: str
    label: str  # "good" | "bad"
    title: str
    company: str
    region: str
    analysis: JDAnalysis


@dataclass
class Scored:
    case: Case
    base: int
    adjustment: int = 0

    @property
    def score(self) -> int:
        return scoring.finalize_score(self.base, self.adjustment, is_stale=False)


@dataclass
class Metrics:
    bar: int
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None


def load_cases(path: Path = LABELLED) -> list[Case]:
    cases = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        job = raw["job"]
        cases.append(
            Case(
                id=raw["id"],
                profile=raw["profile"],
                label=raw["label"],
                title=job["title"],
                company=job["company"],
                region=job["region"],
                analysis=JDAnalysis.model_validate(job["analysis"]),
            )
        )
    return cases


async def load_profiles() -> dict[str, Profile]:
    """Fixture personas a case can name. Add a persona here when the set needs one."""
    return {"ravi": await ravi_profile()}


def weights(settings: Settings) -> scoring.Weights:
    return scoring.Weights(
        skills=settings.match_weight_skills,
        seniority=settings.match_weight_seniority,
        domain=settings.match_weight_domain,
        semantic=settings.match_weight_semantic,
    )


def score_deterministic(
    cases: list[Case], profiles: dict[str, Profile], settings: Settings
) -> list[Scored]:
    w = weights(settings)
    today = FIXED_NOW.date()
    out = []
    for c in cases:
        base, _, _ = scoring.score_job(profiles[c.profile], c.analysis, None, w, today)
        out.append(Scored(c, base))
    return out


async def add_llm_adjustments(
    scored: list[Scored], profiles: dict[str, Profile], settings: Settings
) -> None:  # pragma: no cover - live LLM, opt-in only
    """Full mode: run the real `llm_assess` node over each case and keep its adjustment."""
    from app.agents.deps import Deps
    from app.agents.matching import nodes
    from app.core.clock import FixedClock
    from app.email.base import FakeEmailSender

    deps = Deps(
        db=None,  # type: ignore[arg-type]  # llm_assess never touches the database
        settings=settings,
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
    )
    by_profile: dict[str, list[Scored]] = {}
    for s in scored:
        by_profile.setdefault(s.case.profile, []).append(s)
    for key, items in by_profile.items():
        profile = profiles[key]
        shortlist: list[dict[str, Any]] = []
        for s in items:
            job = Job(
                _id=ObjectId(),
                source="fixtures",
                source_job_id=s.case.id,
                url="",
                apply_url="",
                title=s.case.title,
                title_normalized="",
                company=s.case.company,
                company_normalized=s.case.company.lower(),
                analysis=s.case.analysis,
            )
            reqs = scoring.requirement_statuses(profile, s.case.analysis)
            shortlist.append(
                {
                    "job": nodes.compact(job),
                    "base": s.base,
                    "requirements": [r.model_dump() for r in reqs],
                }
            )
        state: Any = {"profile": profile.model_dump(mode="json"), "shortlist": shortlist}
        result = await nodes.llm_assess(state, {"metadata": {"graph": "eval"}}, deps)
        for s, entry in zip(items, result["shortlist"], strict=True):
            s.adjustment = int(entry.get("adjustment", 0))


def metrics(scored: list[Scored], bar: int) -> Metrics:
    tp = fp = fn = tn = 0
    for s in scored:
        predicted = s.score >= bar
        good = s.case.label == "good"
        if predicted and good:
            tp += 1
        elif predicted:
            fp += 1
        elif good:
            fn += 1
        else:
            tn += 1
    return Metrics(bar, tp, fp, fn, tn)


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0%}"


def report(scored: list[Scored], mode: str) -> str:
    good = sum(1 for s in scored if s.case.label == "good")
    lines = [
        f"### Matching eval ({mode})",
        "",
        f"{len(scored)} labelled cases: {good} good, {len(scored) - good} bad.",
        "",
        "| Bar | Precision | Recall | TP | FP | FN | TN |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for bar in BARS:
        m = metrics(scored, bar)
        counts = f"{m.tp} | {m.fp} | {m.fn} | {m.tn}"
        lines.append(f"| {bar} | {_pct(m.precision)} | {_pct(m.recall)} | {counts} |")
    misses = [
        s
        for s in scored
        if (s.score >= 75) != (s.case.label == "good")  # wrong at the default bar
    ]
    if misses:
        lines += ["", "Wrong at the default 75 bar:", ""]
        lines += [
            f"- `{s.case.id}` {s.case.title} ({s.case.label}) scored {s.score}"
            for s in sorted(misses, key=lambda s: s.case.id)
        ]
    return "\n".join(lines) + "\n"


async def run(full: bool = False, settings: Settings | None = None) -> tuple[list[Scored], str]:
    settings = settings or get_settings()
    profiles = await load_profiles()
    scored = score_deterministic(load_cases(), profiles, settings)
    if full:
        await add_llm_adjustments(scored, profiles, settings)
    return scored, report(scored, "full, live LLM" if full else "deterministic")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="add live LLM adjustments")
    parser.add_argument("--summary", type=Path, help="also append the report to this file")
    args = parser.parse_args()
    _, text = asyncio.run(run(full=args.full))
    print(text)
    if args.summary:
        with args.summary.open("a") as f:
            f.write(text)


if __name__ == "__main__":
    main()
