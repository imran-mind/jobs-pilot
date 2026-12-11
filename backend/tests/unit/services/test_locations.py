import pytest

from app.services.locations import country_in_region, normalize_location

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "label", "kind", "code"),
    [
        ("Bengaluru", "Bangalore", "city", "IN"),
        ("bangalore, IN", "Bangalore", "city", "IN"),
        ("Remote", "Remote · global", "remote_global", None),
        ("Remote · global", "Remote · global", "remote_global", None),
        ("Remote Europe", "Remote · EU", "remote_region", None),
        ("Remote India", "Remote · India", "remote_region", "IN"),
        ("Germany", "Germany", "country", "DE"),
        ("Smalltown", "Smalltown", "city", None),
    ],
)
def test_normalize_location(raw: str, label: str, kind: str, code: str | None) -> None:
    loc = normalize_location(raw)
    assert (loc.label, loc.kind, loc.country_code) == (label, kind, code)


def test_regions() -> None:
    assert country_in_region("DE", "EU")
    assert not country_in_region("US", "EU")
    assert country_in_region("GB", "EMEA")
