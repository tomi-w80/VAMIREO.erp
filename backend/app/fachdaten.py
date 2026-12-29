"""ERP-Daten aus der Probezeit entfernen, Einstellungen behalten (0.3.1, Nr. 83).

Entfernt alle Stamm-, Bestands- und Belegdaten von VAMIREO.erp – Artikel, Kunden und Lieferanten,
Standorte und Lager mit Zuordnungen, Bestände und Buchungen, Einkauf, Verkauf mit Rechnungen und
Begleitpapieren, Chargen, Fertigung, Formulare für Belege, Firmendaten für Belege – setzt die
Nummernkreise zurück und löscht die Demokonten mit bekanntem Passwort.

Es bleiben: Einstellungen in sys (Mailserver, Windows-Anmeldung, Organisation und Logo, Links),
Benutzerkonten mit Rollen und Zwei-Faktor, Rechte, Fachbereiche, die ERP-Kataloge (``KEEP_TABLES``)
und das Audit-Protokoll (ohne Inhalte, SEC-003).

Aufruf nur über ``scripts/fachdaten-entfernen`` (vorher Sicherung) oder
``python -m app.cli fachdaten-entfernen [--ja]``. Ohne ``--ja`` wird nur gezählt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app import accounts, audit
from app.core.config import get_settings
from app.db.base import Base
from app.models import AppSetting, User

#: ERP-Kataloge – bleiben erhalten (Entscheidung Nr. 83)
KEEP_TABLES = frozenset(
    {
        "erp_units",
        "erp_tax_rates",
        "erp_partner_terms",
        "erp_text_templates",
        "erp_stock_reasons",
        "erp_batch_types",
        "erp_price_groups",
        "erp_work_groups",
        "erp_item_groups",
        "erp_machines",
        "erp_gl_accounts",  # Sachkonten (Nr. 89)
    }
)
#: Einstellungen (app_settings) der ERP-Daten: Firmendaten für Belege, Lieferadresse im Einkauf
SETTING_KEYS = ("erp_company", "erp_delivery_address")
#: Lesbare Namen für die Ausgabe
LABELS = {
    "erp_items": "Artikel",
    "erp_item_photos": "Produktfotos",
    "erp_partners": "Kunden und Lieferanten",
    "erp_warehouses": "Lager",
    "erp_stock_movements": "Lagerbuchungen",
    "erp_purchase_orders": "Bestellungen",
    "erp_goods_receipts": "Wareneingänge",
    "erp_quotes": "Angebote",
    "erp_sales_orders": "Aufträge",
    "erp_delivery_notes": "Lieferscheine",
    "erp_returns": "Retouren",
    "erp_invoices": "Rechnungen und Gutschriften",
    "erp_invoice_attachments": "Begleitpapiere",
    "erp_batches": "Chargen",
    "erp_production_orders": "Fertigungsaufträge",
    "erp_inventories": "Inventuren",
    "erp_fibu_exports": "Fibu-Exporte",
    "erp_forms": "Formulare für Belege",
}
#: Ordner, deren Dateien nur zu ERP-Daten gehören (Lieferpapiere zum Wareneingang)
FACH_DIRS = ("attachments",)
#: Höchstens so lange auf Sperren laufender Anfragen warten (nur PostgreSQL)
LOCK_TIMEOUT_S = 60
#: Konten aus ``python -m app.cli seed-demo`` (gemeinsames, bekanntes Passwort)
DEMO_USERNAMES = (
    "demo.admin",
    "erik.erp",
    "leo.leitung",
    "lisa.lager",
    "sven.verkauf",
    "rita.revision",
)


def fach_tables() -> list:  # noqa: ANN201
    """Zu leerende Tabellen in umgekehrter Abhängigkeitsfolge: alle ``erp_*`` außer Katalogen."""
    return [
        t
        for t in reversed(Base.metadata.sorted_tables)
        if t.name.startswith("erp_") and t.name not in KEEP_TABLES
    ]


@dataclass
class Result:
    rows: dict[str, int] = field(default_factory=dict)
    settings: int = 0
    files: int = 0
    demo_deleted: list[str] = field(default_factory=list)
    demo_deactivated: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"  {label:<30} {self.rows.get(t, 0):>7}" for t, label in LABELS.items()]
        other = sum(n for t, n in self.rows.items() if t not in LABELS)
        out.append(f"  {'weitere Einträge':<30} {other:>7}")
        out.append(f"  {'Firmendaten, Lieferadresse':<30} {self.settings:>7}")
        out.append(f"  {'Dateien':<30} {self.files:>7}")
        return out


def _files_dir() -> Path:
    return Path(get_settings().files_dir)


def _fach_files() -> list[Path]:
    base = _files_dir()
    return [
        p for d in FACH_DIRS if (base / d).is_dir() for p in (base / d).rglob("*") if p.is_file()
    ]


def count(db: Session) -> Result:
    """Was entfernt würde – ohne etwas zu ändern."""
    result = Result()
    for table in fach_tables():
        result.rows[table.name] = db.execute(select(func.count()).select_from(table)).scalar_one()
    result.settings = db.execute(
        select(func.count()).select_from(AppSetting).where(AppSetting.key.in_(SETTING_KEYS))
    ).scalar_one()
    result.files = len(_fach_files())
    existing = db.execute(select(User.username).where(User.username.in_(DEMO_USERNAMES)))
    result.demo_deleted = sorted(existing.scalars())
    return result


def _release_demo_references(db: Session, ids: list) -> None:  # noqa: ANN001
    """Verweise anderer Datensätze auf Demokonten (z. B. „angelegt von“) leeren, soweit erlaubt."""
    for table, column in accounts._user_references():
        if table.name == "users" or table.name in {t.name for t in fach_tables()}:
            continue
        if accounts.OWN_ROWS.get(table.name) == column.name or not column.nullable:
            continue
        db.execute(update(table).where(column.in_(ids)).values({column.name: None}))


def remove(db: Session, *, actor: str = "scripts/fachdaten-entfernen") -> Result:
    """Löscht ERP-Daten und Demokonten in einer Transaktion; Dateien erst nach dem Commit."""
    result = count(db)
    files = _fach_files()
    tables = fach_tables()
    if db.get_bind().dialect.name == "postgresql":
        # Buchungen und Audit-Protokoll sind per Trigger nur anfügbar; TRUNCATE löst diese
        # Zeilen-Trigger nicht aus. Ohne CASCADE: Verweist eine Tabelle außerhalb der Liste auf
        # ERP-Daten, bricht PostgreSQL ab, statt mitzulöschen. Nicht endlos auf Sperren warten.
        db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT_S}s'"))
        names = ", ".join(t.name for t in tables)
        db.execute(text(f"TRUNCATE {names}"))  # noqa: S608 – feste Tabellennamen aus dem Modell
    else:
        for table in tables:
            db.execute(delete(table))
    db.execute(delete(AppSetting).where(AppSetting.key.in_(SETTING_KEYS)))

    demo = (
        db.execute(select(User).where(User.username.in_(DEMO_USERNAMES)).order_by(User.username))
        .scalars()
        .all()
    )
    _release_demo_references(db, [u.id for u in demo])
    db.flush()
    result.demo_deleted = []
    for user in demo:
        avatar = user.avatar_file
        if accounts.deletion_blockers(db, user):
            # Verweise ohne Löschmöglichkeit: Konto unbrauchbar machen statt löschen
            user.is_active = False
            user.password_hash = None
            user.roles.clear()
            user.mfa_secret_enc = user.mfa_pending_secret_enc = None
            user.mfa_enabled_at = None
            user.mfa_recovery_hashes = None
            user.avatar_file = None
            result.demo_deactivated.append(user.username)
        else:
            accounts.delete_user(db, user)
            result.demo_deleted.append(user.username)
        if avatar:
            files.append(_files_dir() / "photos" / Path(avatar).name)

    audit.record(
        db,
        "fachdaten.removed",
        details={
            "actor": actor,
            "rows": {k: v for k, v in result.rows.items() if v},
            "settings": result.settings,
            "files": len(files),
            "demo_deleted": len(result.demo_deleted),
            "demo_deactivated": len(result.demo_deactivated),
        },
    )
    db.commit()
    for path in files:
        path.unlink(missing_ok=True)
    return result
