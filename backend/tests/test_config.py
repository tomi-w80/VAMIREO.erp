import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_placeholder_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="change-me-change-me-change-me-123456")


def test_production_rejects_short_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", secret_key="kurz-aber-16-zei")


def test_production_accepts_strong_secret():
    settings = Settings(
        environment="production",
        secret_key="Xk3v9QzP2mL7tR8wY4nB6cJ1hF5dG0sA",
        cookie_secure=True,
        malware_scan="clamav",
    )
    assert settings.environment == "production"


def test_development_allows_default_secret():
    assert Settings(environment="development").secret_key


def test_production_requires_malware_scan():
    """DAT-002: ohne Virenprüfung darf Produktion nicht starten."""
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            secret_key="Xk3v9QzP2mL7tR8wY4nB6cJ1hF5dG0sA",
            cookie_secure=True,
            malware_scan="disabled",
        )
