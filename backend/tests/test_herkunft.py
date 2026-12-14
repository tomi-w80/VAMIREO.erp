"""Herkunftsprüfung für ändernde Anfragen (HL-505)."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.origin import origin_of
from app.main import create_app
from app.models import Role
from tests import factories as f

PUBLIC = "https://doku.example.org"


@pytest.fixture
def http(monkeypatch, db):
    monkeypatch.setenv("LH_PUBLIC_URL", PUBLIC)
    get_settings.cache_clear()
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    with TestClient(create_app(), base_url=PUBLIC) as client:
        yield client
    monkeypatch.undo()
    get_settings.cache_clear()


def login(http, **headers):
    return http.post(
        "/api/auth/login", json={"username": "anna", "password": f.PASSWORD}, headers=headers
    )


def test_same_origin_and_requests_without_origin_are_allowed(http):
    assert login(http, Origin=PUBLIC).status_code == 200
    assert login(http, Origin="https://DOKU.example.org:443").status_code == 200
    assert login(http).status_code == 200  # ohne Origin, z. B. Dienste


@pytest.mark.parametrize(
    "origin",
    [
        "https://boese.example.org",
        "http://doku.example.org",
        "https://doku.example.org:8443",
        "null",
    ],
)
def test_foreign_origin_is_rejected(http, origin):
    response = login(http, Origin=origin)
    assert response.status_code == 403
    assert response.json() == {"detail": "Anfrage von fremder Herkunft abgewiesen."}


def test_reading_is_not_affected(http):
    assert (
        http.get("/api/health/ready", headers={"Origin": "https://boese.example.org"}).status_code
        == 200
    )


def test_without_public_url_no_check(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    response = client.post(
        "/api/auth/login",
        json={"username": "anna", "password": f.PASSWORD},
        headers={"Origin": "https://boese.example.org"},
    )
    assert response.status_code == 200


def test_origin_normalization():
    assert origin_of("https://Doku.Example.org/pfad") == "https://doku.example.org"
    assert origin_of("http://localhost:8080") == "http://localhost:8080"
    assert origin_of("https://x.example.org:443") == "https://x.example.org"
