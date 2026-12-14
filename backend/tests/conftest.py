"""Testumgebung.

Standard: SQLite im Speicher (schnell, ohne Docker).
Mit LH_TEST_DATABASE_URL=postgresql+psycopg://... laufen dieselben Tests gegen PostgreSQL
inklusive echter Migrationen (so in der CI).
"""

import os
import tempfile
from pathlib import Path

os.environ["LH_ENVIRONMENT"] = "test"
os.environ["LH_COOKIE_SECURE"] = "false"  # TestClient spricht http://testserver
TEST_DB = os.environ.get("LH_TEST_DATABASE_URL")
os.environ["LH_DATABASE_URL"] = TEST_DB or "sqlite+pysqlite:///:memory:"
# Geschützte Dateiablage für Tests in einem temporären Verzeichnis
os.environ["LH_FILES_DIR"] = tempfile.mkdtemp(prefix="vamireo-test-files-")
# Virenprüfung in Tests standardmäßig aus; eigene Tests nutzen einen nachgebauten clamd
os.environ["LH_MALWARE_SCAN"] = "disabled"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth.ratelimit import login_limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.main import create_app  # noqa: E402

IS_POSTGRES = bool(TEST_DB and TEST_DB.startswith("postgresql"))
BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def engine():
    eng = get_engine()
    if IS_POSTGRES:
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    else:
        import app.models  # noqa: F401

        Base.metadata.create_all(eng)
    return eng


@pytest.fixture(autouse=True)
def _clean(engine):
    yield
    login_limiter.reset()
    with engine.begin() as conn:
        if IS_POSTGRES:
            names = ", ".join(t.name for t in Base.metadata.sorted_tables)
            conn.execute(text(f"TRUNCATE {names} CASCADE"))
        else:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())


@pytest.fixture(autouse=True)
def _default_permissions(engine):
    """Standardrechte je Rolle (wie Migration 0010) – jeder Test startet damit."""
    from app.permissions import seed_defaults

    session = get_sessionmaker()()
    seed_defaults(session)
    session.close()


@pytest.fixture
def db(engine):
    session = get_sessionmaker()()
    yield session
    session.close()


@pytest.fixture
def client(engine) -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def make_client(engine):
    """Erzeugt einen weiteren HTTP-Client mit eigenen Cookies (z. B. zweiter Benutzer)."""
    return lambda: TestClient(create_app())


@pytest.fixture
def memory_mail(monkeypatch):
    """Mailtransport im Arbeitsspeicher (LH_MAIL=memory, nur Tests; ADR 0012)."""
    from app.core.config import get_settings
    from app.mail import smtp

    smtp.MEMORY_OUTBOX.clear()
    smtp.MEMORY_FAILURES.clear()
    monkeypatch.setenv("LH_MAIL", "memory")
    monkeypatch.setenv("LH_MAIL_FROM", "VAMIREO <vamireo@example.org>")
    monkeypatch.setenv("LH_PUBLIC_URL", "https://vamireo.example.org/")
    get_settings.cache_clear()
    yield smtp.MEMORY_OUTBOX
    monkeypatch.undo()
    get_settings.cache_clear()
    smtp.MEMORY_OUTBOX.clear()
    smtp.MEMORY_FAILURES.clear()
