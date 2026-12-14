"""Datenmodell des Kerns: Identität, Rechte, Fachbereiche, Protokoll, Einstellungen, E-Mail.

Die Fachtabellen von VAMIREO.erp liegen in :mod:`app.erp.models` (erp_*). Alle Zeitstempel sind
UTC. Kunden- und Artikelnummern sind Text.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite liefert naive Datumswerte; PostgreSQL liefert aware. Beides vereinheitlichen."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class Role(StrEnum):
    """Anwendungsrollen: Sys-Rollen (VAMIREO.sys) und Fachrollen von VAMIREO.erp."""

    SYSTEM_ADMIN = "system_admin"  # Technik, Benutzer-/Rollenverwaltung – kein Fachzugriff
    DIRECTORY_ADMIN = "directory_admin"  # LDAP-/AD-Konfiguration (AUTH-006)
    ERP_STOREKEEPER = "erp_storekeeper"  # Lager: Bestände, Ein-/Aus-/Umlagern in eigenen Lagern
    ERP_LEAD = "erp_lead"  # Lagerleitung: Artikel, Stücklisten, Preise, Korrekturen
    ERP_ADMIN = "erp_admin"  # ERP-Administration: Lagerstamm, Kataloge, Lagerzuordnung
    ERP_AUDITOR = "erp_auditor"  # ERP-Revision: nur lesen
    ERP_SALES = "erp_sales"  # Auftragsbearbeitung: Angebote, Aufträge, Lieferscheine, Rechnungen


#: Bezeichnungen wie in der Oberfläche (frontend/src/api.ts, ROLE_LABELS)
ROLE_LABELS: dict[str, str] = {
    "system_admin": "Systemadministration",
    "directory_admin": "Verzeichnis-Administration (AD)",
    "erp_storekeeper": "Lager",
    "erp_lead": "Lagerleitung",
    "erp_admin": "ERP-Administration",
    "erp_auditor": "ERP-Revision",
    "erp_sales": "Auftragsbearbeitung",
}

#: Wer den Reiter erp sieht: Die Systemadministration hat keinen Fachzugriff
ERP_ROLES = frozenset(
    {
        Role.ERP_STOREKEEPER.value,
        Role.ERP_LEAD.value,
        Role.ERP_ADMIN.value,
        Role.ERP_AUDITOR.value,
        Role.ERP_SALES.value,
    }
)
#: Rollen mit Sys-Rechten (TA-P01): nur für lokale Konten, immer mit Zwei-Faktor
#: (TA-P03) und nie zusammen mit einer ERP-Rolle auf demselben Konto (TA-A04, TA-P01a)
SYS_ROLES = frozenset({Role.SYSTEM_ADMIN.value, Role.DIRECTORY_ADMIN.value})


class AuthSource(StrEnum):
    LOCAL = "local"
    LDAP = "ldap"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(150), unique=True)  # immer kleingeschrieben
    display_name: Mapped[str] = mapped_column(String(200))
    auth_source: Mapped[str] = mapped_column(String(10), default=AuthSource.LOCAL)
    # Stabile Verzeichniskennung (objectGUID) – nicht der Anzeigename (MA-001)
    directory_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Eigenes Profil (freiwillige Angaben, vom Benutzer selbst gepflegt)
    email: Mapped[str | None] = mapped_column(String(254))
    avatar_file: Mapped[str | None] = mapped_column(String(40))
    avatar_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Von der Administration gesetztes Passwort (z. B. per Willkommens-E-Mail verschickt):
    # bis zur eigenen Änderung ist nur die Passwortänderung erlaubt (Nr. 39)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    # AD-Konten: letzte Prüfung gegen das Verzeichnis (Gruppe, Konto aktiv – AUTH-007)
    directory_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # AD-Konten: seit wann nicht mehr in der VAMIREO-Gruppe; nach Frist wird gesperrt (Nr. 46)
    directory_missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Zwei-Faktor-Anmeldung (HL-401, TA-P02): TOTP-Geheimnis nur verschlüsselt (app.core.crypto)
    mfa_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    #: Während der Einrichtung, bis der erste Code bestätigt ist
    mfa_pending_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Zuletzt verwendeter Zeitschritt – jeder Code gilt nur einmal
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger)
    #: Argon2-Hashes der noch nicht verwendeten Wiederherstellungscodes
    mfa_recovery_hashes: Mapped[list | None] = mapped_column(JSON)

    roles: Mapped[list["UserRole"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
        foreign_keys="UserRole.user_id",
    )

    __table_args__ = (
        CheckConstraint("auth_source IN ('local', 'ldap')", name="auth_source"),
        CheckConstraint(
            "auth_source = 'ldap' OR directory_id IS NULL", name="directory_id_only_ldap"
        ),
    )

    @property
    def assigned_role_names(self) -> set[str]:
        """Alle eingetragenen Rollen, auch unwirksame (Anzeige in der Benutzerverwaltung)."""
        return {r.role for r in self.roles}

    @property
    def role_names(self) -> set[str]:
        """Wirksame Rollen: Sys-Rollen gelten an AD-Konten nie (HL-402, TA-P01)."""
        names = self.assigned_role_names
        if self.auth_source != AuthSource.LOCAL:
            names -= SYS_ROLES
        return names

    @property
    def mfa_enabled(self) -> bool:
        return self.mfa_enabled_at is not None and self.mfa_secret_enc is not None

    @property
    def mfa_required(self) -> bool:
        """Konten mit Sys-Rechten brauchen immer Zwei-Faktor (TA-P03), andere freiwillig."""
        return self.auth_source == AuthSource.LOCAL and bool(self.role_names & SYS_ROLES)


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(30), primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    user: Mapped[User] = relationship(back_populates="roles", foreign_keys=[user_id])


class RolePermission(Base):
    """Recht je Rolle (konfigurierbar, Entscheidung Nr. 26). Fehlt die Zeile: kein Recht."""

    __tablename__ = "role_permissions"

    role: Mapped[str] = mapped_column(String(30), primary_key=True)
    permission: Mapped[str] = mapped_column(String(64), primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class AuthSession(Base):
    """Serverseitige Sitzung; im Cookie steht nur ein zufälliges Token (AUTH-008)."""

    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: Zweiter Faktor in dieser Sitzung bestätigt (HL-401)
    mfa_passed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    __table_args__ = (Index("ix_auth_sessions_user_id", "user_id"),)


class Department(TimestampMixin, Base):
    """Fachbereich (z. B. Werkstatt, Rösterei) – Zuordnung der Standorte (erp_sites)."""

    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuditEvent(Base):
    """Prüfprotokoll – nur Metadaten, keine Inhalte (SEC-003, AUTH-009)."""

    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Bewusst ohne Fremdschlüssel: das Protokoll überdauert gelöschte Konten (Nr. 47)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict | None] = mapped_column(JSON)

    __table_args__ = (
        Index("ix_audit_events_occurred_at", "occurred_at"),
        Index("ix_audit_events_entity", "entity", "entity_id"),
    )


class AppSetting(Base):
    """Einfache Einstellungen der Organisation (z. B. Name, Logo-Datei für Berichte)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class KerberosReplay(Base):
    """Bereits verwendete Kerberos-Tickets (Hash), damit jedes nur einmal gilt (TA-SSO22).

    Einträge älter als die Zeittoleranz von Kerberos (5 Minuten) werden beim nächsten Login
    gelöscht; aufbewahrt wird nur der SHA-256-Hash, nie das Ticket.
    """

    __tablename__ = "kerberos_replay"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_kerberos_replay_seen_at", "seen_at"),)


# ------------------------------------------------------------------ E-Mail-Warteschlange

#: Arten und Zustände der Versandaufträge (HL-103, übernommen aus ADR 0012 Nr. 6–8)
MAIL_KINDS = ("version_notice",)
MAIL_STATUSES = (
    "pending",  # wartet (auch nach vorübergehendem Fehler)
    "sending",  # vor dem Senden festgeschrieben
    "sent",
    "suppressed",  # veraltet, z. B. Empfänger nicht mehr aktiv
    "skipped",  # keine Adresse hinterlegt
    "failed",
    "review",  # Absturz während des Versands – Systemadministration entscheidet
    "discarded",
)
#: Zustände, in denen ein Auftrag abgeschlossen ist
MAIL_FINAL = ("sent", "suppressed", "skipped", "failed", "discarded")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class MailJob(Base):
    """Versandauftrag (Outbox). Enthält keine Inhalte und keine Adressen, nur Verweise.

    Betreff und Text entstehen erst beim Versand. ``meta`` nimmt nur Angaben ohne Personenbezug
    auf (z. B. Versionsnummern).
    """

    __tablename__ = "mail_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20))
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    #: Grund bei „unterdrückt“ oder „übersprungen“ (ohne Inhalte)
    reason: Mapped[str | None] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    claimed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_category: Mapped[str | None] = mapped_column(String(30))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dedupe_key: Mapped[str] = mapped_column(String(160), unique=True)

    __table_args__ = (
        CheckConstraint(_in("kind", MAIL_KINDS), name="kind"),
        CheckConstraint(_in("status", MAIL_STATUSES), name="status"),
        Index("ix_mail_jobs_due", "status", "next_attempt_at"),
    )


# VAMIREO.erp – eigene Tabellen (erp_*), im selben Modell registriert
from app.erp import models as _erp_models  # noqa: E402, F401
