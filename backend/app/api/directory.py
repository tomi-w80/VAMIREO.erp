"""Verwaltung der AD-Anbindung, Übernahme von Konten und Kopieren von Zuordnungen
(AUTH-004, AUTH-006, MA-001, AT-03, Nr. 46).

- Einstellungen ansehen und Verbindung testen: nur Verzeichnisadministration (AUTH-006).
  Die Einstellungen selbst stehen in .env – VAMIREO ändert sie nicht und nichts im AD.
- Konten übernehmen, umstellen, Zuordnungen kopieren: Systemadministration.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app import accounts, audit
from app.api.admin import UserOut, _guard_directory_admin, mail_info
from app.auth import directory, directory_sync, kerberos
from app.auth.deps import DbSession, require_roles
from app.auth.directory_login import apply_directory_data, local_match
from app.core.config import get_settings
from app.models import SYS_ROLES, AuthSession, AuthSource, Role, User, UserRole

router = APIRouter(prefix="/admin", tags=["Verwaltung – Verzeichnis"])
SystemAdmin = Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))]
DirectoryAdmin = Annotated[User, Depends(require_roles(Role.DIRECTORY_ADMIN))]
UserAdmin = Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.DIRECTORY_ADMIN))]


def _directory() -> directory.Directory:
    found = directory.get_directory()
    if found is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Die Anmeldung über das Active Directory ist nicht eingeschaltet (LH_LDAP).",
        )
    return found


def _unavailable(exc: directory.DirectoryError) -> HTTPException:
    return HTTPException(status.HTTP_502_BAD_GATEWAY, detail=exc.reason)


# --------------------------------------------------------------- Status und Test


class DirectoryStatus(BaseModel):
    enabled: bool
    host: str | None = None
    port: int | None = None
    security: str | None = None
    tls_name: str | None = None
    ca_file: str | None = None
    base_dn: str | None = None
    group: str | None = None
    bind_user: str | None = None
    recheck_minutes: int | None = None


@router.get("/directory", response_model=DirectoryStatus, summary="AD-Anbindung: Status")
def directory_status(actor: UserAdmin) -> DirectoryStatus:
    """Systemadministration sieht nur, ob die Anbindung eingeschaltet ist; Einzelheiten nur die
    Verzeichnisadministration (AUTH-006). Das Passwort wird nie herausgegeben."""
    enabled = directory.enabled()
    if Role.DIRECTORY_ADMIN.value not in actor.role_names or not enabled:
        return DirectoryStatus(enabled=enabled)
    s = get_settings()
    return DirectoryStatus(
        enabled=True,
        host=s.ldap_host,
        port=s.ldap_port,
        security=s.ldap_security,
        tls_name=s.ldap_tls_name or None,
        ca_file=s.ldap_ca_file or None,
        base_dn=s.ldap_base_dn,
        group=s.ldap_group,
        bind_user=s.ldap_bind_user,
        recheck_minutes=s.ldap_recheck_minutes,
    )


class TestResult(BaseModel):
    ok: bool
    message: str
    group_dn: str | None = None
    members: int | None = None


@router.post("/directory/test", response_model=TestResult, summary="AD-Verbindung testen")
def directory_test(actor: DirectoryAdmin, db: DbSession) -> TestResult:
    found = _directory()
    try:
        info = found.check()
    except directory.DirectoryError as exc:
        audit.record(db, "directory.tested", actor_id=actor.id, details={"result": exc.code})
        db.commit()
        return TestResult(ok=False, message=exc.reason)
    audit.record(db, "directory.tested", actor_id=actor.id, details={"result": "ok"})
    db.commit()
    return TestResult(
        ok=True,
        message="Verbindung verschlüsselt, Dienstkonto angenommen, Gruppe gefunden.",
        group_dn=info.get("group_dn"),
        members=info.get("members"),
    )


# ------------------------------------------------------------ Konten übernehmen


class Candidate(BaseModel):
    guid: str
    login: str
    display_name: str
    email: str | None
    #: bereits übernommen
    user_id: uuid.UUID | None = None
    #: lokales Konto mit gleichem Namen – kann umgestellt werden
    local_user_id: uuid.UUID | None = None


@router.get(
    "/directory/members", response_model=list[Candidate], summary="Mitglieder der VAMIREO-Gruppe"
)
def directory_members(actor: SystemAdmin, db: DbSession) -> list[Candidate]:
    found = _directory()
    try:
        members = found.members()
    except directory.DirectoryError as exc:
        raise _unavailable(exc) from None
    linked = dict(
        db.execute(select(User.directory_id, User.id).where(User.directory_id.is_not(None))).all()
    )
    local_users = list(
        db.execute(select(User).where(User.auth_source == AuthSource.LOCAL)).scalars()
    )
    local = {u.username.lower(): u.id for u in local_users}
    # gleiche E-Mail-Adresse zählt ebenfalls als „lokales Konto vorhanden“ (Nr. 47)
    by_mail = {u.email.lower(): u.id for u in local_users if u.email}
    return [
        Candidate(
            guid=m.guid,
            login=m.login,
            display_name=m.display_name,
            email=m.email,
            user_id=linked.get(m.guid),
            local_user_id=None
            if m.guid in linked
            else local.get(m.login) or (by_mail.get(m.email.lower()) if m.email else None),
        )
        for m in members
    ]


class ImportIn(BaseModel):
    guids: list[str] = Field(min_length=1, max_length=500)
    roles: list[Role] = Field(default_factory=list)
    #: Zuordnungen dieses Kontos übernehmen (Rollen, Lagergruppen, Lager)
    template_user_id: uuid.UUID | None = None
    #: Begrüßung per E-Mail: Adresse, Anmeldename, Rollen, Lager – ohne Passwort (Nr. 48)
    send_welcome_mail: bool = True


class ImportRow(BaseModel):
    guid: str
    ok: bool
    message: str
    user: UserOut | None = None


@router.post(
    "/directory/import", response_model=list[ImportRow], summary="Mitglieder als Konten übernehmen"
)
def directory_import(body: ImportIn, actor: SystemAdmin, db: DbSession) -> list[ImportRow]:
    found = _directory()
    roles = {r.value for r in body.roles}
    _guard_directory_admin(actor, roles)
    template = db.get(User, body.template_user_id) if body.template_user_id else None
    if body.template_user_id and template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Vorlage nicht gefunden.")
    parts = {k for k, v in accounts.allowed_parts(db, actor).items() if v}
    out: list[ImportRow] = []
    created: list[tuple[ImportRow, User]] = []
    for guid in dict.fromkeys(body.guids):
        try:
            person = found.lookup(directory.guid_text(guid))
        except ValueError:
            out.append(ImportRow(guid=guid, ok=False, message="Ungültige Kennung."))
            continue
        except directory.DirectoryError as exc:
            raise _unavailable(exc) from None
        if person is None:
            out.append(
                ImportRow(guid=guid, ok=False, message="Nicht (mehr) in der VAMIREO-Gruppe.")
            )
            continue
        if db.execute(select(User.id).where(User.directory_id == person.guid)).first():
            out.append(ImportRow(guid=guid, ok=False, message="Bereits übernommen."))
            continue
        if local_match(db, person) is not None:
            out.append(
                ImportRow(
                    guid=guid,
                    ok=False,
                    message=f"Für „{person.login}“ gibt es bereits ein Konto (gleicher "
                    "Benutzername oder gleiche E-Mail) – dieses stattdessen auf AD umstellen.",
                )
            )
            continue
        user = User(
            username=person.login,
            display_name=person.display_name[:200],
            email=person.email,
            auth_source=AuthSource.LDAP,
            directory_id=person.guid,
            password_hash=None,
            is_active=True,
            roles=[UserRole(role=r, granted_by=actor.id) for r in sorted(roles)],
        )
        db.add(user)
        db.flush()
        apply_directory_data(db, user, person)
        copied = None
        if template is not None:
            copied = accounts.copy_assignments(db, actor, template, user, parts, apply=True)
        audit.record(
            db,
            "user.created_from_directory",
            actor_id=actor.id,
            entity="user",
            entity_id=user.id,
            details={
                "roles": sorted(roles),
                "template": str(template.id) if template else None,
                "copied": copied.count if copied else 0,
            },
        )
        db.flush()
        db.refresh(user)
        row = ImportRow(guid=guid, ok=True, message="Übernommen.", user=UserOut.of(user))
        out.append(row)
        created.append((row, user))
    db.commit()
    if body.send_welcome_mail:
        # erst nach dem Speichern: Rollen und Lager stehen dann fest
        for row, user in created:
            db.refresh(user)
            mail_info(db, actor, user, row.user, kind="new")
    return out


class LinkIn(BaseModel):
    #: Anmeldename im AD (sAMAccountName), z. B. mmeyer
    login: str = Field(min_length=1, max_length=150)
    #: Hinweis per E-Mail, dass ab jetzt das Windows-Konto gilt (Nr. 48)
    send_mail: bool = True


@router.post(
    "/users/{user_id}/directory-link",
    response_model=UserOut,
    summary="Lokales Konto auf AD umstellen",
)
def link_user(user_id: uuid.UUID, body: LinkIn, actor: SystemAdmin, db: DbSession) -> UserOut:
    """Zuordnungen, Rollen und Verlauf bleiben erhalten; das lokale Passwort wird gelöscht."""
    found = _directory()
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden.")
    if user.auth_source != AuthSource.LOCAL:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Das Konto ist bereits ein AD-Konto.")
    if user.id == actor.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Das eigene Konto bitte nicht umstellen – das lokale Konto bleibt als "
            "Notfallzugang erhalten.",
        )
    if user.assigned_role_names & SYS_ROLES:
        # TA-P01: Ein Konto mit Sys-Rechten wird nicht auf AD umgestellt
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Konten mit Administrationsrollen bleiben lokale Konten. Für die fachliche "
            "Arbeit bitte das AD-Konto der Person verwenden.",
        )
    try:
        person = found.find(body.login)
    except directory.DirectoryError as exc:
        raise _unavailable(exc) from None
    if person is None:
        raise HTTPException(
            422, detail="Im AD nicht gefunden, deaktiviert oder nicht in der VAMIREO-Gruppe."
        )
    if db.execute(select(User.id).where(User.directory_id == person.guid)).first():
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Dieses AD-Konto ist bereits einem Konto zugeordnet."
        )
    user.auth_source = AuthSource.LDAP
    user.directory_id = person.guid
    user.password_hash = None
    user.must_change_password = False
    apply_directory_data(db, user, person)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(
        db, "user.linked_to_directory", actor_id=actor.id, entity="user", entity_id=user.id
    )
    db.commit()
    out = UserOut.of(user)
    if body.send_mail:
        mail_info(db, actor, user, out, kind="linked")
    return out


@router.post(
    "/users/{user_id}/directory-unlink",
    response_model=UserOut,
    summary="AD-Zuordnung lösen (z. B. versehentlich angelegtes AD-Konto)",
)
def unlink_user(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> UserOut:
    """Das Konto wird ein gesperrtes lokales Konto ohne Passwort und bekommt einen anderen
    Anmeldenamen (z. B. menzel.alt). Danach lässt sich das AD-Konto einem anderen VAMIREO-Konto
    zuordnen („Auf AD umstellen“). Verlauf und Protokoll bleiben erhalten (Nr. 47)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden.")
    if user.auth_source != AuthSource.LDAP:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Das Konto ist kein AD-Konto.")
    if user.id == actor.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Das eigene Konto kann nicht gelöst werden."
        )
    base = f"{user.username}.alt"[:146]
    name, n = base, 2
    while db.execute(select(User.id).where(func.lower(User.username) == name)).first():
        name = f"{base}{n}"
        n += 1
    user.username = name
    user.auth_source = AuthSource.LOCAL
    user.directory_id = None
    user.password_hash = None
    user.directory_missing_since = None
    user.is_active = False
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(
        db, "user.unlinked_from_directory", actor_id=actor.id, entity="user", entity_id=user.id
    )
    db.commit()
    return UserOut.of(user)


# ------------------------------------------------------- Abgleich mit der Gruppe (Nr. 46)


class MissingUser(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str
    is_active: bool
    missing_since: datetime
    #: an diesem Tag wird gesperrt (sofern noch aktiv)
    deactivate_at: datetime


class SyncOut(BaseModel):
    members: int
    marked: int
    returned: int
    deactivated: int
    skipped: str | None
    inactive_days: int
    missing: list[MissingUser]


def _missing(db: DbSession) -> list[MissingUser]:
    users = db.execute(
        select(User)
        .where(User.directory_missing_since.is_not(None))
        .order_by(User.directory_missing_since)
    ).scalars()
    return [
        MissingUser(
            user_id=u.id,
            username=u.username,
            display_name=u.display_name,
            is_active=u.is_active,
            missing_since=u.directory_missing_since,
            deactivate_at=directory_sync.deactivation_due(u),
        )
        for u in users
    ]


@router.get("/directory/missing", response_model=SyncOut, summary="AD-Konten außerhalb der Gruppe")
def directory_missing(actor: SystemAdmin, db: DbSession) -> SyncOut:
    return SyncOut(
        members=0,
        marked=0,
        returned=0,
        deactivated=0,
        skipped=None,
        inactive_days=get_settings().ldap_inactive_days,
        missing=_missing(db),
    )


@router.post("/directory/sync", response_model=SyncOut, summary="Jetzt mit der Gruppe abgleichen")
def directory_sync_now(actor: SystemAdmin, db: DbSession) -> SyncOut:
    _directory()
    try:
        done = directory_sync.sync(db)
    except directory.DirectoryError as exc:
        db.rollback()
        raise _unavailable(exc) from None
    return SyncOut(
        members=done.members,
        marked=len(done.marked),
        returned=len(done.returned),
        deactivated=len(done.deactivated),
        skipped=done.skipped,
        inactive_days=get_settings().ldap_inactive_days,
        missing=_missing(db),
    )


# ------------------------------------------------------------ Zuordnungen kopieren


class CopyIn(BaseModel):
    source_user_id: uuid.UUID
    target_user_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    parts: list[str] = Field(default_factory=lambda: list(accounts.PARTS))
    #: true = nur Vorschau, nichts wird gespeichert
    dry_run: bool = True


class CopyRow(BaseModel):
    user_id: uuid.UUID
    display_name: str
    roles: list[str]
    erp_groups: int
    erp_warehouses: int


class CopyOut(BaseModel):
    applied: bool
    #: Teile, die die handelnde Person nicht übertragen darf
    skipped_parts: list[str]
    rows: list[CopyRow]
    at: datetime | None = None


@router.post("/users/copy-assignments", response_model=CopyOut, summary="Zuordnungen kopieren")
def copy_assignments(body: CopyIn, actor: SystemAdmin, db: DbSession) -> CopyOut:
    unknown = set(body.parts) - set(accounts.PARTS)
    if unknown:
        raise HTTPException(422, detail="Unbekannter Bereich: " + ", ".join(sorted(unknown)))
    source = db.get(User, body.source_user_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Vorlage nicht gefunden.")
    allowed = accounts.allowed_parts(db, actor)
    parts = {p for p in body.parts if allowed[p]}
    skipped = sorted(p for p in body.parts if not allowed[p])
    rows = []
    for target_id in dict.fromkeys(body.target_user_ids):
        if target_id == source.id:
            continue
        target = db.get(User, target_id)
        if target is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Benutzer nicht gefunden.")
        result = accounts.copy_assignments(db, actor, source, target, parts, apply=not body.dry_run)
        rows.append(
            CopyRow(
                user_id=target.id,
                display_name=target.display_name,
                roles=result.roles,
                erp_groups=len(result.erp_groups),
                erp_warehouses=len(result.erp_warehouses),
            )
        )
        if not body.dry_run and result.count:
            audit.record(
                db,
                "user.assignments_copied",
                actor_id=actor.id,
                entity="user",
                entity_id=target.id,
                details={
                    "source": str(source.id),
                    "roles": result.roles,
                    "erp_groups": len(result.erp_groups),
                    "erp_warehouses": len(result.erp_warehouses),
                },
            )
    if not body.dry_run:
        db.commit()
    else:
        db.rollback()
    return CopyOut(applied=not body.dry_run, skipped_parts=skipped, rows=rows)


# --------------------------------------------------------------- Windows-Anmeldung (HL-403)


class KeytabEntryOut(BaseModel):
    principal: str
    kvno: int
    enctype: str
    strong: bool


class KerberosOut(BaseModel):
    enabled: bool
    realm: str
    auto_login: bool
    version: int
    #: eingeschaltet und nutzbar – nur dann ist sie auf der Anmeldeseite zu sehen
    active: bool
    keytab_present: bool
    #: Prinzipal, Schlüsselversion, Verschlüsselungsart – nie die Schlüssel (TA-SSO24)
    keytab_entries: list[KeytabEntryOut]
    service_principal: str | None
    problems: list[str]


class KerberosIn(BaseModel):
    enabled: bool
    realm: str = Field(default="", max_length=255)
    auto_login: bool = True
    version: int = Field(ge=0)


def _kerberos_out(db: DbSession) -> KerberosOut:
    cfg = kerberos.get_config(db)
    info = kerberos.read_keytab(kerberos.keytab_path())
    return KerberosOut(
        enabled=cfg.enabled,
        realm=cfg.realm,
        auto_login=cfg.auto_login,
        version=cfg.version,
        active=cfg.enabled and not kerberos.blocking(cfg, info),
        keytab_present=info.present,
        keytab_entries=[
            KeytabEntryOut(
                principal=e.principal, kvno=e.kvno, enctype=e.enctype_name, strong=e.strong
            )
            for e in info.entries
        ],
        service_principal=kerberos.service_principal() or None,
        problems=kerberos.problems(cfg, info),
    )


@router.get("/kerberos", response_model=KerberosOut, summary="Windows-Anmeldung: Einrichtung")
def kerberos_status(actor: DirectoryAdmin, db: DbSession) -> KerberosOut:
    return _kerberos_out(db)


@router.put("/kerberos", response_model=KerberosOut, summary="Windows-Anmeldung einrichten")
def kerberos_update(body: KerberosIn, actor: DirectoryAdmin, db: DbSession) -> KerberosOut:
    current = kerberos.get_config(db)
    if body.version != current.version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Die Einstellungen wurden inzwischen geändert. Bitte neu laden.",
        )
    realm = body.realm.strip().upper()
    if realm and not kerberos.REALM_PATTERN.match(realm):
        raise HTTPException(
            422,
            detail="Der Kerberos-Bereich darf nur Buchstaben, Ziffern, Punkt und Bindestrich "
            "enthalten, z. B. FIRMA.LOCAL.",
        )
    if body.enabled and not realm:
        raise HTTPException(
            422,
            detail="Zum Einschalten bitte den Kerberos-Bereich (Realm) eintragen.",
        )
    wanted = kerberos.KerberosSettings(body.enabled, realm, body.auto_login, current.version)
    changed = [
        name
        for name in ("enabled", "realm", "auto_login")
        if getattr(wanted, name) != getattr(current, name)
    ]
    kerberos.save_config(db, wanted, actor.id)
    audit.record(
        db,
        "config.kerberos.updated",
        actor_id=actor.id,
        details={"changed": changed, "enabled": wanted.enabled},
    )
    db.commit()
    return _kerberos_out(db)
