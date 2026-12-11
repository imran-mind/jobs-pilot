from datetime import UTC, datetime

from bson import ObjectId

from app.cli.usage import format_report
from app.services.usage import build_usage, month_start


def test_month_start_uses_the_users_timezone() -> None:
    now = datetime(2026, 11, 30, 19, 0, tzinfo=UTC)  # already 1 Dec in India
    start = month_start(now, "Asia/Kolkata")
    assert (start.year, start.month, start.day, start.hour) == (2026, 12, 1, 0)
    assert start.astimezone(UTC) == datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
    assert month_start(now, "UTC").month == 11


def test_build_usage_rolls_models_into_graphs() -> None:
    rows = [
        {
            "_id": {"graph": "matching", "model": "a"},
            "calls": 2,
            "input_tokens": 10,
            "output_tokens": 1,
            "cost_usd": 0.1,
        },
        {
            "_id": {"graph": "tailoring", "model": "b"},
            "calls": 1,
            "input_tokens": 5,
            "output_tokens": 5,
            "cost_usd": 0.2,
        },
        {
            "_id": {"graph": "matching", "model": "b"},
            "calls": 1,
            "input_tokens": 1,
            "output_tokens": 1,
            "cost_usd": 0.15,
        },
    ]
    out = build_usage("month", datetime(2026, 12, 1, tzinfo=UTC), rows)
    assert [g.graph for g in out.by_graph] == ["matching", "tailoring"]
    assert out.by_graph[0].calls == 3 and out.by_graph[0].cost_usd == 0.25
    assert (out.calls, out.input_tokens, out.output_tokens) == (4, 16, 7)
    assert out.cost_usd == 0.45


def test_empty_usage_is_zero() -> None:
    out = build_usage("month", datetime(2026, 12, 1, tzinfo=UTC), [])
    assert out.cost_usd == 0 and out.by_graph == []


def test_report_format_lists_users_and_total() -> None:
    uid = ObjectId()
    rows = [
        {"_id": uid, "calls": 3, "input_tokens": 12000, "output_tokens": 800, "cost_usd": 0.456}
    ]
    text = format_report(rows, {uid: "ravi.menon@example.com"}, 7)
    assert "last 7 days" in text
    assert "ravi.menon@example.com" in text and "12,000/800" in text and "$0.46" in text
    assert text.splitlines()[-1].endswith("$0.46")
