from unittest import mock

import pytest

from app.auth.otp import code_matches, generate_code, hash_code

pytestmark = pytest.mark.unit


def test_code_is_always_six_digits_including_leading_zeros() -> None:
    with mock.patch("app.auth.otp.secrets.randbelow", return_value=42):
        assert generate_code() == "000042"
    for _ in range(200):
        c = generate_code()
        assert len(c) == 6 and c.isdigit()


def test_stored_value_is_not_the_code() -> None:
    h = hash_code("secret", "ravi.menon@example.com", "123456")
    assert "123456" not in h and len(h) == 64
    assert code_matches("secret", "ravi.menon@example.com", "123456", h)
    assert not code_matches("secret", "ravi.menon@example.com", "123457", h)
    assert not code_matches("other", "ravi.menon@example.com", "123456", h)


def test_test_router_is_not_mounted_outside_test_env() -> None:
    from app.main import create_app
    from tests.conftest import make_settings

    for env in ("production", "development"):
        app = create_app(make_settings(env=env), connect_db=False)
        paths = set(app.openapi()["paths"])
        assert "/api/v1/test/login" not in paths
    app = create_app(make_settings(env="test"), connect_db=False)
    assert "/api/v1/test/login" in app.openapi()["paths"]


def test_no_oauth_or_magic_link_routes_exist() -> None:
    from app.main import create_app
    from tests.conftest import make_settings

    app = create_app(make_settings(), connect_db=False)
    paths = " ".join(app.openapi()["paths"]).lower()
    for word in ("google", "oauth", "magic", "password"):
        assert word not in paths
