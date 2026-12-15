from fastapi.testclient import TestClient

from app.main import create_app


def test_liveness():
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_with_database():
    client = TestClient(create_app())
    response = client.get("/api/health/ready")
    assert response.status_code == 200


def test_security_headers_and_request_id():
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]


def test_malicious_request_id_is_replaced():
    client = TestClient(create_app())
    response = client.get("/api/health", headers={"X-Request-ID": "abc\ninjected"})
    assert response.headers["X-Request-ID"].isalnum()


def test_unknown_route_returns_404():
    client = TestClient(create_app())
    assert client.get("/api/does-not-exist").status_code == 404


def test_info_requires_login_and_shows_version(client, db):
    from app import __version__
    from app.models import Role
    from tests import factories as f

    assert client.get("/api/info").status_code == 401
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "anna")
    assert client.get("/api/info").json() == {
        "name": "VAMIREO.erp",
        "version": __version__,
        "license": "GPL-3.0-or-later",
    }


def test_version_comes_from_version_file():
    """HL-003: Die Version steht nur in ``VERSION`` – pyproject.toml führt keine eigene."""
    import tomllib
    from pathlib import Path

    from app import __version__

    root = Path(__file__).resolve().parents[2]
    assert (root / "VERSION").read_text("utf-8").strip() == __version__
    assert (
        tomllib.loads((root / "backend" / "pyproject.toml").read_text())["project"]["version"]
        == "0"
    )
