"""0.3.1: ERP-Daten aus der Probezeit entfernen, Einstellungen und Kataloge behalten (Nr. 83).

Ausgangslage wie auf dem Server nach der Probeinstallation: Demokonten, eigene Konten mit Rollen,
Lager, Artikel, Kunden, eine ausgegebene Rechnung mit Begleitpapier und E-Rechnung, Firmendaten,
Einstellungen in sys. Alle Namen sind synthetisch.
"""

# ruff: noqa: F811 – Fixtures werden importiert und als Parameter verwendet

from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app import cli, fachdaten
from app.core.config import get_settings
from app.db.base import Base
from app.erp.models import (
    ErpGlAccount,
    ErpInvoice,
    ErpNumberRange,
    ErpPartnerTerm,
    ErpStockReason,
    ErpTaxRate,
    ErpUnit,
    ErpUserWarehouse,
)
from app.models import AppSetting, AuditEvent, Department, Role, User, UserRole
from tests.fibu_listen import fibu_listen
from tests.test_erp_angebote import SALES, verkauf  # noqa: F401
from tests.test_erp_begleitpapiere import lines, upload
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_erechnung import erechnung, free_invoice  # noqa: F401
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import issue

CATALOGS = (ErpUnit, ErpTaxRate, ErpPartnerTerm, ErpStockReason, ErpGlAccount)


def _files() -> Path:
    return Path(get_settings().files_dir)


def _put(folder: str, name: str) -> Path:
    path = _files() / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"synthetisch")
    return path


def _count(db, model) -> int:  # noqa: ANN001
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def _probeinstallation(erechnung, db):  # noqa: ANN001, ANN202
    """ERP-Daten aus den Fixtures, eine ausgegebene Rechnung mit Begleitpapier, Demokonten."""
    sven = erechnung["http"]["sven"]
    inv = free_invoice(sven, erechnung, lines(erechnung))
    assert upload(sven, inv).status_code == 201
    inv = sven.get(f"{SALES}/invoices/{inv['id']}").json()
    assert issue(sven, inv).status_code == 200
    assert cli.seed_demo() == 0
    fibu_listen(db, accounts=("8400",))  # Sachkonto (Katalog, Nr. 89)
    db.expire_all()
    demo_admin = db.execute(select(User).where(User.username == "demo.admin")).scalar_one()
    # Einstellung in sys, zuletzt von der Demo-Administration geändert
    db.add(AppSetting(key="vamireo_apps", value="[]", updated_by=demo_admin.id))
    lisa = db.execute(select(User).where(User.username == "lisa")).scalar_one()
    lisa.avatar_file = "avatar-lisa.jpg"
    db.commit()
    files = {
        "lieferpapier": _put("attachments", "a" * 32 + ".bin"),
        "avatar": _put("photos", "avatar-lisa.jpg"),
        "logo": _put("organization", "logo.png"),
    }
    return files


def test_preview_changes_nothing(erechnung, db, capsys):
    _probeinstallation(erechnung, db)
    before = _count(db, ErpInvoice)
    db.commit()
    assert cli.main(["fachdaten-entfernen"]) == 0
    out = capsys.readouterr().out
    assert "nichts geändert" in out and "erik.erp" in out and "Begleitpapiere" in out
    db.expire_all()
    assert _count(db, ErpInvoice) == before > 0
    assert db.get(AppSetting, "erp_company") is not None
    assert db.execute(select(User).where(User.username == "sven.verkauf")).first() is not None


def test_removes_erp_data_and_demo_accounts_keeps_settings_and_catalogs(
    erechnung, db, client, capsys
):
    files = _probeinstallation(erechnung, db)
    catalogs = {model: _count(db, model) for model in CATALOGS}
    assert all(catalogs.values())
    departments = _count(db, Department)
    assert _count(db, ErpNumberRange) > 0 and _count(db, ErpUserWarehouse) > 0
    db.commit()  # Lesetransaktion beenden, sonst wartet TRUNCATE auf PostgreSQL

    assert cli.main(["fachdaten-entfernen", "--ja"]) == 0
    out = capsys.readouterr().out
    assert (
        "Demokonten gelöscht: demo.admin, erik.erp, leo.leitung, lisa.lager, rita.revision, "
        "sven.verkauf" in out
    )
    db.expire_all()

    # ERP-Daten weg – in allen Tabellen, Nummernkreise zurückgesetzt, Firmendaten weg
    for table in fachdaten.fach_tables():
        assert db.execute(select(func.count()).select_from(table)).scalar_one() == 0, table.name
    assert db.get(AppSetting, "erp_company") is None
    assert not files["lieferpapier"].exists()
    # Demokonten mit bekanntem Passwort weg, Anmeldung nicht mehr möglich
    left = db.execute(select(User.username).where(User.username.in_(fachdaten.DEMO_USERNAMES)))
    assert left.scalars().all() == []
    response = client.post(
        "/api/auth/login", json={"username": "erik.erp", "password": cli.DEMO_PASSWORD}
    )
    assert response.status_code == 401

    # Erhalten: Kataloge, Fachbereiche, eigene Konten mit Rollen, sys-Einstellung, Logo, Profilbild
    for model, n in catalogs.items():
        assert _count(db, model) == n, model.__tablename__
    assert _count(db, Department) == departments
    lisa = db.execute(select(User).where(User.username == "lisa")).scalar_one()
    assert lisa.role_names == {Role.ERP_STOREKEEPER.value}
    setting = db.get(AppSetting, "vamireo_apps")
    assert setting.value == "[]" and setting.updated_by is None
    assert files["avatar"].exists() and files["logo"].exists()

    # Protokoll: ein Eintrag mit Zahlen, ohne Namen; frühere Einträge bleiben
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "fachdaten.removed")
    ).scalar_one()
    assert event.details["rows"]["erp_invoices"] == 1
    assert event.details["rows"]["erp_invoice_attachments"] == 1
    assert event.details["settings"] >= 1 and event.details["demo_deleted"] == 6
    assert "Lieferschein-0815" not in str(event.details) and "erik" not in str(event.details)
    assert (
        db.execute(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "demo.seeded")
        ).scalar_one()
        == 1
    )

    # Die Anwendung arbeitet danach normal: ERP-Administration legt einen Standort neu an
    erik = erechnung["http"]["erik"]
    site = erik.post(f"{API}/sites", json={"name": "Neuer Standort"})
    assert site.status_code == 201, site.text

    # Zweiter Lauf ist harmlos
    db.commit()
    assert cli.main(["fachdaten-entfernen", "--ja"]) == 0


def test_keeps_role_assignment_by_demo_admin(erechnung, db):
    """Hat die Demo-Administration einem echten Konto eine Rolle vergeben, bleibt die Rolle."""
    _probeinstallation(erechnung, db)
    demo_admin = db.execute(select(User.id).where(User.username == "demo.admin")).scalar_one()
    lisa = db.execute(select(User).where(User.username == "lisa")).scalar_one()
    lisa.roles[0].granted_by = demo_admin
    db.commit()
    assert cli.main(["fachdaten-entfernen", "--ja"]) == 0
    db.expire_all()
    granted = db.execute(select(UserRole.granted_by).where(UserRole.user_id == lisa.id))
    assert granted.scalar_one() is None
    assert db.execute(select(User).where(User.username == "demo.admin")).first() is None


def test_demo_account_with_remaining_reference_is_locked_not_deleted(
    erechnung, db, capsys, monkeypatch
):
    """Bleibt ein zwingender Verweis auf ein Demokonto, wird es gesperrt statt gelöscht."""
    _probeinstallation(erechnung, db)
    erik_id = db.execute(select(User.id).where(User.username == "erik.erp")).scalar_one()
    original = fachdaten.accounts.deletion_blockers
    monkeypatch.setattr(
        fachdaten.accounts,
        "deletion_blockers",
        lambda db_, u: {"Test": 1} if u.id == erik_id else original(db_, u),
    )
    db.commit()
    assert cli.main(["fachdaten-entfernen", "--ja"]) == 0
    assert "gesperrt (Verweise vorhanden): erik.erp" in capsys.readouterr().out
    db.expire_all()
    erik = db.get(User, erik_id)
    assert erik is not None and not erik.is_active and erik.password_hash is None
    assert erik.roles == [] and erik.mfa_secret_enc is None


def test_demo_usernames_match_seed(db):
    assert cli.seed_demo() == 0
    names = db.execute(select(User.username)).scalars().all()
    assert set(fachdaten.DEMO_USERNAMES) <= set(names)


def test_catalogs_do_not_depend_on_removed_tables():
    """Kein Katalog und keine Tabelle außerhalb von ERP verweist auf zu löschende Tabellen –
    sonst bräche TRUNCATE ab (oder ein künftiges Schema löschte Kataloge mit)."""
    removed = {t.name for t in fachdaten.fach_tables()}
    assert "erp_invoices" in removed and "erp_number_ranges" in removed
    assert removed.isdisjoint(fachdaten.KEEP_TABLES)
    for table in Base.metadata.sorted_tables:
        if table.name in removed:
            continue
        targets = {fk.column.table.name for fk in table.foreign_keys}
        assert targets.isdisjoint(removed), table.name
    assert set(Base.metadata.tables) >= fachdaten.KEEP_TABLES


def test_busy_database_aborts_without_changes(erechnung, db, capsys):
    """Hält eine laufende Anfrage eine Sperre länger als die Wartezeit, bricht der Befehl ab
    und ändert nichts (nur PostgreSQL; SQLite kennt kein TRUNCATE)."""
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("nur PostgreSQL")
    _probeinstallation(erechnung, db)
    before = _count(db, ErpInvoice)
    db.execute(text("LOCK TABLE erp_invoices IN ACCESS SHARE MODE"))
    fachdaten.LOCK_TIMEOUT_S, saved = 1, fachdaten.LOCK_TIMEOUT_S
    try:
        assert cli.main(["fachdaten-entfernen", "--ja"]) == 1
    finally:
        fachdaten.LOCK_TIMEOUT_S = saved
    assert "nichts geändert" in capsys.readouterr().err
    db.rollback()
    assert _count(db, ErpInvoice) == before > 0
    assert db.execute(select(User).where(User.username == "erik.erp")).first() is not None
