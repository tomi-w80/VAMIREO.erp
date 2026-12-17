"""Konfigurierbare Rechte je Rolle (Entscheidung Nr. 26, AUTH-009).

Die Systemadministration vergibt unter sys → „Rollen und Rechte“ per Häkchen, welche ERP-Rolle
welche Aktion ausführen darf. Der Server prüft jede Aktion gegen die Tabelle
``role_permissions`` (default deny); die Oberfläche blendet nur passend ein und aus.

Bewusst **nicht** konfigurierbar:
- *welche* Lager jemand ohne ``erp.warehouses.all`` sieht – das regelt allein die
  Lagerzuordnung (AUTH-ERP-003);
- die Sys-Punkte Benutzer, Rollen und Rechte, Organisation, Verzeichnisdienst, E-Mail-Versand,
  Einstellungen und Audit-Protokoll: fest Systemadministration, nur lokale Konten mit
  Zwei-Faktor (TA-P01–P03).

Vergeben werden nur fachliche Rechte an die ERP-Rollen; die Systemadministration kann sich
damit selbst keine Rechte geben (TA-A04).

Neue Rechte: hier eintragen **und** per Alembic-Migration mit ihren Standardrollen befüllen.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser, DbSession
from app.models import Role, RolePermission, User

E_STORE, E_LEAD = Role.ERP_STOREKEEPER.value, Role.ERP_LEAD.value
E_ADMIN, E_AUDIT = Role.ERP_ADMIN.value, Role.ERP_AUDITOR.value
E_SALES = Role.ERP_SALES.value
#: Rollen, die in der Übersicht als Spalten erscheinen (feste Rollen, Entscheidung Nr. 26).
CONFIGURABLE_ROLES: tuple[str, ...] = (E_STORE, E_LEAD, E_ADMIN, E_AUDIT, E_SALES)
ERP_ALL = frozenset(CONFIGURABLE_ROLES)
ERP_MANAGE = frozenset({E_LEAD, E_ADMIN})


@dataclass(frozen=True)
class Permission:
    key: str
    area: str
    label: str
    defaults: frozenset[str]
    #: Rollen, denen das Recht überhaupt gegeben werden darf
    assignable: frozenset[str] = ERP_ALL
    hint: str | None = None


PERMISSIONS: tuple[Permission, ...] = (
    # ---------------------------------------------------------------- Kataloge
    Permission(
        "departments.manage",
        "ERP",
        "Fachbereiche pflegen",
        frozenset({E_ADMIN}),
        hint="Zuordnung der Standorte zu Fachbereichen",
    ),
    # ------------------------------------------------------------- VAMIREO.erp
    Permission("erp.items.read", "ERP", "Artikel ansehen", ERP_ALL, assignable=ERP_ALL),
    Permission(
        "erp.items.edit", "ERP", "Artikel anlegen und ändern", ERP_MANAGE, assignable=ERP_ALL
    ),
    Permission(
        "erp.items.csv", "ERP", "Artikel, Preise, Partner per CSV", ERP_MANAGE, assignable=ERP_ALL
    ),
    Permission(
        "erp.prices.read",
        "ERP",
        "Einkaufs- und Verkaufspreise ansehen",
        ERP_MANAGE | {E_SALES},
        assignable=ERP_ALL,
        hint="Standard: ab Lagerleitung (Nr. 41)",
    ),
    Permission(
        "erp.prices.edit",
        "ERP",
        "Preise pflegen, auch Material- und Lohnanteil",
        ERP_MANAGE | {E_SALES},
        assignable=ERP_ALL,
        hint="Auftragsbearbeitung seit 0.36.0 (Nr. 65)",
    ),
    Permission(
        "erp.partners.read",
        "ERP",
        "Kunden und Lieferanten ansehen",
        frozenset({E_LEAD, E_ADMIN, E_AUDIT, E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.partners.edit",
        "ERP",
        "Kunden und Lieferanten pflegen, auch Ansprechpartner",
        ERP_MANAGE | {E_SALES},
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.catalogs.manage",
        "ERP",
        "Einheiten, Artikel- und Preisgruppen pflegen",
        ERP_MANAGE,
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.workgroups.manage",
        "ERP",
        "Arbeitsgruppen mit Kostenstelle pflegen",
        {E_ADMIN},
        assignable=ERP_ALL,
        hint="Nr. 65",
    ),
    Permission(
        "erp.warehouses.manage",
        "ERP",
        "Standorte, Lager und Lagerplätze pflegen",
        frozenset({E_ADMIN}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.warehouses.all",
        "ERP",
        "Alle Lager sehen (ohne Lagerzuordnung)",
        frozenset({E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
        hint="ohne dieses Recht nur die zugeordneten Lager (AUTH-ERP-003)",
    ),
    Permission(
        "erp.batches.read",
        "ERP",
        "Chargen ansehen (Chargenverwaltung)",
        ERP_ALL,
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.batches.create",
        "ERP",
        "Chargen anlegen (beim Einlagern und im Wareneingang)",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.batches.edit",
        "ERP",
        "Chargenstammdaten bearbeiten",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.batches.release",
        "ERP",
        "Chargen prüfen und freigeben",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.batches.block",
        "ERP",
        "Chargen sperren, in Quarantäne setzen oder als zurückgerufen kennzeichnen",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.production.read",
        "ERP",
        "Fertigungsaufträge ansehen",
        ERP_ALL,
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.production.manage",
        "ERP",
        "Fertigungsaufträge anlegen, planen, freigeben, Reservierungen ändern, abschließen und "
        "stornieren",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
        hint="auch Überproduktion über die Sollmenge (PROD-006)",
    ),
    Permission(
        "erp.production.report",
        "ERP",
        "Fertigungsaufträge zurückmelden (Verbrauch und Fertigware buchen)",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
        hint="nur in sichtbaren Lagern",
    ),
    Permission(
        "erp.stock.read",
        "ERP",
        "Bestände und Buchungen ansehen",
        ERP_ALL,
        assignable=ERP_ALL,
        hint="nur in sichtbaren Lagern",
    ),
    Permission(
        "erp.stock.post",
        "ERP",
        "Ein-, Aus- und Umlagern",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
        hint="eigene Buchungen am selben Tag stornieren",
    ),
    Permission(
        "erp.stock.correct",
        "ERP",
        "Anfangsbestand und Korrekturen buchen",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.stock.reverse",
        "ERP",
        "Beliebige Buchungen stornieren",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.stock.backdate",
        "ERP",
        "Rückwirkend buchen (Buchungsdatum in der Vergangenheit)",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.inventory.count",
        "ERP",
        "Inventur durchführen (anlegen, Listen drucken, Mengen erfassen)",
        frozenset({E_STORE, E_LEAD, E_ADMIN}),
        assignable=ERP_ALL,
        hint="nur in sichtbaren Lagern",
    ),
    Permission(
        "erp.inventory.release",
        "ERP",
        "Inventur freigeben und buchen",
        frozenset({E_LEAD, E_ADMIN}),
        assignable=ERP_ALL,
        hint="nicht, wer in dieser Inventur gezählt hat (Vier-Augen-Prinzip)",
    ),
    Permission(
        "erp.stock.check",
        "ERP",
        "Prüflauf Journal und Bestände",
        frozenset({E_ADMIN}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.bom.read",
        "ERP",
        "Stücklisten ansehen und Bedarf berechnen",
        ERP_ALL,
        assignable=ERP_ALL,
        hint="Bestände im Bedarf nur aus sichtbaren Lagern",
    ),
    Permission(
        "erp.bom.edit",
        "ERP",
        "Stücklisten anlegen und Entwürfe ändern",
        ERP_MANAGE,
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.bom.approve",
        "ERP",
        "Stücklisten freigeben und als veraltet kennzeichnen",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.purchase.read",
        "ERP",
        "Einkauf ansehen: Vorschläge, Bestellungen, Wareneingänge",
        ERP_ALL,
        assignable=ERP_ALL,
        hint="Preise nur mit „Preise ansehen“",
    ),
    Permission(
        "erp.purchase.conditions",
        "ERP",
        "Lieferanten der Einkaufsteile pflegen",
        ERP_MANAGE,
        assignable=ERP_ALL,
        hint="Preisstaffeln über „Preise pflegen“",
    ),
    Permission(
        "erp.purchase.approve",
        "ERP",
        "Bestellvorschläge klären und freigeben, Restmengen stornieren",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.purchase.send",
        "ERP",
        "Bestellungen als PDF ausgeben und per E-Mail an Lieferanten senden",
        frozenset({E_LEAD}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.purchase.receive",
        "ERP",
        "Wareneingang zu Bestellungen buchen, Lieferscheine ablegen",
        frozenset({E_STORE, E_LEAD}),
        assignable=ERP_ALL,
        hint="nur in sichtbaren Lagern",
    ),
    Permission(
        "erp.sales.read",
        "ERP",
        "Auftragsbearbeitung ansehen: Angebote, Aufträge",
        frozenset({E_SALES, E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.sales.quotes",
        "ERP",
        "Angebote anlegen, ändern, ausgeben und abschließen",
        frozenset({E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.sales.orders",
        "ERP",
        "Kundenaufträge anlegen, ändern, bestätigen und stornieren",
        frozenset({E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.delivery.read",
        "ERP",
        "Lieferscheine ansehen und drucken (auch als Packzettel)",
        frozenset({E_SALES, E_STORE, E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.delivery.edit",
        "ERP",
        "Lieferscheine anlegen, ändern und versenden",
        frozenset({E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.delivery.post",
        "ERP",
        "Lieferschein buchen (Warenausgang)",
        frozenset({E_SALES, E_STORE, E_LEAD}),
        assignable=ERP_ALL,
        hint="nur aus den sichtbaren Lagern",
    ),
    Permission(
        "erp.delivery.cancel",
        "ERP",
        "Gebuchten Lieferschein stornieren (Rückbuchung ins Lager)",
        frozenset({E_SALES, E_LEAD}),
        assignable=ERP_ALL,
        hint="nur, wenn alle betroffenen Lager sichtbar sind",
    ),
    Permission(
        "erp.returns.read",
        "ERP",
        "Retouren ansehen",
        frozenset({E_SALES, E_STORE, E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.returns.create",
        "ERP",
        "Retouren zu gebuchten Lieferscheinen erfassen (ins Sperrlager) und ungeprüft stornieren",
        frozenset({E_SALES, E_STORE, E_LEAD}),
        assignable=ERP_ALL,
        hint="nur in die sichtbaren Sperrlager",
    ),
    Permission(
        "erp.returns.check",
        "ERP",
        "Retouren prüfen: Freigabe auf einen Lagerplatz oder Ausschuss",
        frozenset({E_LEAD, E_ADMIN}),
        assignable=ERP_ALL,
        hint="nur zwischen sichtbaren Lagern",
    ),
    Permission(
        "erp.invoices.read",
        "ERP",
        "Rechnungen, Gutschriften und Stornorechnungen ansehen und drucken",
        frozenset({E_SALES, E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.invoices.edit",
        "ERP",
        "Rechnungen und Gutschriften anlegen, ändern, ausgeben und versenden",
        frozenset({E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.invoices.cancel",
        "ERP",
        "Ausgegebene Rechnungen und Gutschriften stornieren (Stornorechnung)",
        frozenset({E_SALES}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.fibu.read",
        "ERP",
        "Fibu-Exporte ansehen und herunterladen",
        frozenset({E_LEAD, E_ADMIN, E_AUDIT}),
        assignable=ERP_ALL,
        hint="Nr. 86",
    ),
    Permission(
        "erp.fibu.export",
        "ERP",
        "Rechnungen an die Fibu exportieren (DATEV) und den Export einrichten",
        frozenset({E_LEAD, E_ADMIN}),
        assignable=ERP_ALL,
        hint="Nr. 86",
    ),
    Permission(
        "erp.sales.texts",
        "ERP",
        "Textbausteine für Belege pflegen",
        frozenset({E_SALES, E_ADMIN}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.company.manage",
        "ERP",
        "Firmendaten und eigene Formulare für Belege pflegen (Briefkopf, Bank, Steuer- und "
        "Registerangaben, Briefpapier)",
        frozenset({E_ADMIN}),
        assignable=ERP_ALL,
    ),
    Permission(
        "erp.warehouses.tax",
        "ERP",
        "Freilager kennzeichnen (Kaffeesteuer)",
        frozenset({E_ADMIN}),
        assignable=ERP_ALL,
        hint="Änderungen werden protokolliert, nie rückwirkend",
    ),
    Permission(
        "erp.assignments.manage",
        "ERP",
        "Lagerzuordnung der Mitarbeitenden",
        frozenset({E_ADMIN}),
        assignable=ERP_ALL,
    ),
)

BY_KEY: dict[str, Permission] = {p.key: p for p in PERMISSIONS}


def default_grants() -> set[tuple[str, str]]:
    """(Rolle, Recht) mit den Standardrollen je Recht."""
    return {(role, p.key) for p in PERMISSIONS for role in p.defaults}


def seed_defaults(db: Session) -> bool:
    """Standardrechte eintragen, falls die Tabelle leer ist (Tests, Neuinstallation)."""
    if db.execute(select(RolePermission.role).limit(1)).first():
        return False
    db.add_all(RolePermission(role=r, permission=k) for r, k in sorted(default_grants()))
    db.commit()
    return True


def current_grants(db: Session) -> set[tuple[str, str]]:
    rows = db.execute(select(RolePermission.role, RolePermission.permission)).all()
    return {(r, k) for r, k in rows if k in BY_KEY}


def permissions_of(db: Session, user: User) -> set[str]:
    roles = user.role_names
    if not roles:
        return set()
    rows = db.execute(
        select(RolePermission.permission).where(RolePermission.role.in_(roles))
    ).scalars()
    return {k for k in rows if k in BY_KEY}


def has_permission(db: Session, user: User, key: str) -> bool:
    if key not in BY_KEY:  # Tippfehler im Code dürfen nie Rechte gewähren
        raise ValueError(f"Unbekanntes Recht: {key}")
    return key in permissions_of(db, user)


def require_permission(*keys: str) -> Callable[..., User]:
    """Abhängigkeit: mindestens eines der Rechte ist nötig (default deny, 403)."""
    for key in keys:
        if key not in BY_KEY:
            raise ValueError(f"Unbekanntes Recht: {key}")

    def checker(user: CurrentUser, db: DbSession) -> User:
        if not permissions_of(db, user) & set(keys):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung.")
        return user

    return checker


def Perm(*keys: str):  # noqa: N802 – liest sich an den Endpunkten wie ein Typ
    return Annotated[User, Depends(require_permission(*keys))]


def check(db: Session, user: User, key: str, what: str) -> None:
    """Prüfung innerhalb eines Endpunkts mit verständlicher Meldung."""
    if not has_permission(db, user, key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"{what}: keine Berechtigung.")
