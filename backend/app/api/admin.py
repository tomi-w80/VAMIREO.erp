"""Verwaltung: Benutzer, Rollen und Zuordnungen (Systemadministration). Technische und
organisatorische Rechte sind getrennt (AUTH-009); jede Änderung erzeugt einen Audit-Eintrag.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from sqlalchemy import delete, func, select

from app import accounts, audit
from app.auth import mfa, role_rules
from app.auth.deps import DbSession, require_roles
from app.core import password_policy
from app.core.security import hash_password
from app.mail import smtp, welcome
from app.models import (
    AuthSession,
    AuthSource,
    Role,
    User,
    UserRole,
)
from app.stammdaten import photos

router = APIRouter(prefix="/admin", tags=["Verwaltung"])

SystemAdmin = Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))]


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden.")


def _conflict(msg: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail=msg)


# --------------------------------------------------------------------------- Benutzer


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    display_name: str
    auth_source: str
    is_active: bool
    roles: list[str]
    last_login_at: datetime | None
    email: str | None = None
    must_change_password: bool = False
    #: AD-Konto nicht mehr in der VAMIREO-Gruppe seit (Sperre nach Frist, Nr. 46)
    directory_missing_since: datetime | None = None
    #: Zwei-Faktor eingerichtet (HL-401) bzw. Pflicht wegen Sys-Rechten (TA-P03)
    mfa_enabled: bool = False
    mfa_required: bool = False
    #: Bestand vor 0.3.0: unwirksame oder gemischte Rollen (HL-402)
    role_warning: str | None = None
    #: Nur in der Antwort auf Anlegen/Zurücksetzen: Ergebnis des E-Mail-Versands
    mail_status: str | None = None
    mail_message: str | None = None

    @classmethod
    def of(cls, user: User) -> "UserOut":
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            auth_source=user.auth_source,
            is_active=user.is_active,
            roles=sorted(user.assigned_role_names),
            last_login_at=user.last_login_at,
            email=user.email,
            must_change_password=user.must_change_password,
            directory_missing_since=user.directory_missing_since,
            mfa_enabled=user.mfa_enabled,
            mfa_required=user.mfa_required,
            role_warning=role_rules.warning(user),
        )


def _check_password(value: str) -> str:
    """Passwortregeln nach TA-P06 (``app.core.password_policy``)."""
    return password_policy.check(value)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=150, pattern=r"^[A-Za-z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=200)
    #: Pflicht für neue Konten: Zugangsdaten und Hinweise gehen an diese Adresse (Nr. 39)
    email: EmailStr = Field(max_length=254)
    password: str = Field(max_length=1024)
    roles: list[Role] = Field(default_factory=list)
    #: Zugangsdaten per E-Mail senden (Standard: ja, wenn der Versand eingerichtet ist)
    send_welcome_mail: bool = True

    _pw = field_validator("password")(_check_password)

    @model_validator(mode="after")
    def _password_without_username(self) -> "UserCreate":
        password_policy.check(self.password, self.username)
        return self


class PasswordReset(BaseModel):
    password: str = Field(max_length=1024)
    #: Neues Passwort per E-Mail an das Konto senden
    send_mail: bool = False

    _pw = field_validator("password")(_check_password)


class RolesUpdate(BaseModel):
    roles: list[Role]


def _get_user(db: DbSession, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise _not_found()
    return user


def _guard_directory_admin(actor: User, changed: set[str]) -> None:
    # AUTH-006: Die Verzeichnis-Administrationsrolle darf nur von Inhabern dieser Rolle
    # vergeben oder entzogen werden – ein Systemadministrator allein reicht nicht.
    if Role.DIRECTORY_ADMIN.value in changed and Role.DIRECTORY_ADMIN.value not in actor.role_names:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Verzeichnis-Administration darf nur von deren Inhabern vergeben werden.",
        )


@router.get("/users", response_model=list[UserOut], summary="Benutzer auflisten")
def list_users(_: SystemAdmin, db: DbSession) -> list[UserOut]:
    users = db.execute(select(User).order_by(User.username)).scalars()
    return [UserOut.of(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=201, summary="Lokales Konto anlegen")
def create_user(body: UserCreate, actor: SystemAdmin, db: DbSession) -> UserOut:
    roles = {r.value for r in body.roles}
    _guard_directory_admin(actor, roles)
    if reason := role_rules.problem(AuthSource.LOCAL, roles):
        raise _conflict(reason)
    username = body.username.lower()
    if db.execute(select(User.id).where(func.lower(User.username) == username)).first():
        raise _conflict("Benutzername ist bereits vergeben.")
    user = User(
        username=username,
        display_name=body.display_name,
        email=str(body.email).strip().lower(),
        auth_source=AuthSource.LOCAL,
        password_hash=hash_password(body.password),
        must_change_password=True,
        roles=[UserRole(role=r, granted_by=actor.id) for r in sorted(roles)],
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        "user.created",
        actor_id=actor.id,
        entity="user",
        entity_id=user.id,
        details={"roles": sorted(roles), "auth_source": "local"},
    )
    db.commit()
    out = UserOut.of(user)
    if body.send_welcome_mail:
        _mail_credentials(db, actor, user, body.password, out, reset=False)
    return out


MAIL_MESSAGES = {
    "sent": "Die Zugangsdaten wurden per E-Mail verschickt.",
    "disabled": "Der E-Mail-Versand ist nicht eingerichtet – bitte die Zugangsdaten persönlich "
    "übergeben.",
    "no_address": "Für dieses Konto ist keine E-Mail-Adresse hinterlegt.",
}


def _mail_credentials(
    db: DbSession, actor: User, user: User, password: str, out: UserOut, *, reset: bool
) -> None:
    """Zugangsdaten senden; das Konto bleibt in jedem Fall angelegt bzw. geändert."""
    status_code = welcome.send(db, user, password, reset=reset)
    out.mail_status = status_code
    out.mail_message = MAIL_MESSAGES.get(status_code) or (
        "Die E-Mail konnte nicht verschickt werden: "
        + smtp.reason(status_code)
        + " Bitte die Zugangsdaten persönlich übergeben oder später ein neues Passwort mit "
        "E-Mail vergeben."
    )
    # Nur Ergebnis und Fehlercode – keine Adresse, kein Passwort (SEC-003)
    audit.record(
        db,
        "user.credentials_mailed",
        actor_id=actor.id,
        entity="user",
        entity_id=user.id,
        details={"status": status_code, "reset": reset},
    )
    db.commit()


def mail_info(db: DbSession, actor: User, user: User, out: UserOut, *, kind: str) -> None:
    """Begrüßung ohne Passwort senden (AD-Konten, „noch einmal senden“, Nr. 48)."""
    status_code = welcome.send_info(db, user, kind=kind)
    out.mail_status = status_code
    out.mail_message = (
        "Die Begrüßung wurde per E-Mail verschickt."
        if status_code == "sent"
        else MAIL_MESSAGES.get(status_code)
        or "Die E-Mail konnte nicht verschickt werden: " + smtp.reason(status_code)
    )
    # Nur Ergebnis und Anlass – keine Adresse (SEC-003)
    audit.record(
        db,
        "user.welcome_mailed",
        actor_id=actor.id,
        entity="user",
        entity_id=user.id,
        details={"status": status_code, "kind": kind},
    )
    db.commit()


@router.post(
    "/users/{user_id}/welcome", response_model=UserOut, summary="Begrüßung noch einmal senden"
)
def resend_welcome(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> UserOut:
    """Adresse, Anmeldename, Rollen und Gruppen – ohne Passwort. Lokale Konten erhalten ein neues
    Passwort weiterhin über „Passwort neu setzen“ mit E-Mail."""
    user = _get_user(db, user_id)
    if not user.email:
        raise _conflict("Für dieses Konto ist keine E-Mail-Adresse hinterlegt.")
    if not user.is_active:
        raise _conflict("Das Konto ist gesperrt.")
    out = UserOut.of(user)
    mail_info(db, actor, user, out, kind="repeat")
    return out


class UserUpdate(BaseModel):
    """Nur übermittelte Felder werden geändert."""

    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    username: str | None = Field(
        default=None, min_length=3, max_length=150, pattern=r"^[A-Za-z0-9._-]+$"
    )
    #: Für Benachrichtigungen (ADR 0008); leer = entfernen
    email: EmailStr | Literal[""] | None = Field(default=None, max_length=254)


@router.patch("/users/{user_id}", response_model=UserOut, summary="Konto bearbeiten")
def update_user(user_id: uuid.UUID, body: UserUpdate, actor: SystemAdmin, db: DbSession) -> UserOut:
    user = _get_user(db, user_id)
    changed: list[str] = []
    if body.display_name is not None and body.display_name.strip() != user.display_name:
        if not body.display_name.strip():
            raise HTTPException(422, detail="Der Anzeigename darf nicht leer sein.")
        user.display_name = body.display_name.strip()
        changed.append("display_name")
    if body.username is not None and body.username.lower() != user.username:
        if user.auth_source != AuthSource.LOCAL:
            # MA-001: AD-Konten werden über die Verzeichniskennung geführt
            raise _conflict("Der Benutzername von AD-Konten wird im Verzeichnis gepflegt.")
        username = body.username.lower()
        taken = db.execute(
            select(User.id).where(func.lower(User.username) == username, User.id != user.id)
        ).first()
        if taken:
            raise _conflict("Benutzername ist bereits vergeben.")
        user.username = username
        changed.append("username")
    if body.email is not None:
        email = body.email.strip().lower() or None
        if email != user.email:
            user.email = email
            changed.append("email")
    if changed:
        audit.record(
            db,
            "user.updated",
            actor_id=actor.id,
            entity="user",
            entity_id=user.id,
            details={"fields": changed},
        )
        db.commit()
    return UserOut.of(user)


@router.put("/users/{user_id}/roles", response_model=UserOut, summary="Rollen setzen")
def set_roles(user_id: uuid.UUID, body: RolesUpdate, actor: SystemAdmin, db: DbSession) -> UserOut:
    user = _get_user(db, user_id)
    new = {r.value for r in body.roles}
    old = user.assigned_role_names
    _guard_directory_admin(actor, new ^ old)
    if user.id == actor.id and new - old:
        # TA-A04: Die Systemadministration kann sich selbst keine Rollen geben
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Eigene Rollen können Sie nicht erweitern."
        )
    if user.id == actor.id and Role.SYSTEM_ADMIN.value not in new:
        raise _conflict("Die eigene Systemadministrator-Rolle kann nicht entzogen werden.")
    if new != old and (reason := role_rules.problem(user.auth_source, new)):
        raise _conflict(reason)
    user.roles = [r for r in user.roles if r.role in new] + [
        UserRole(role=r, granted_by=actor.id) for r in sorted(new - old)
    ]
    audit.record(
        db,
        "user.roles_changed",
        actor_id=actor.id,
        entity="user",
        entity_id=user.id,
        details={"added": sorted(new - old), "removed": sorted(old - new)},
    )
    db.commit()
    db.refresh(user)
    return UserOut.of(user)


@router.post("/users/{user_id}/deactivate", response_model=UserOut, summary="Konto sperren")
def deactivate_user(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> UserOut:
    user = _get_user(db, user_id)
    if user.id == actor.id:
        raise _conflict("Das eigene Konto kann nicht gesperrt werden.")
    user.is_active = False
    # Laufende Sitzungen sofort beenden
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, "user.deactivated", actor_id=actor.id, entity="user", entity_id=user.id)
    db.commit()
    return UserOut.of(user)


@router.post(
    "/users/{user_id}/mfa/reset", response_model=UserOut, summary="Zwei-Faktor zurücksetzen"
)
def reset_mfa(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> UserOut:
    """TA-P05: nur durch eine andere Person; bei der nächsten Anmeldung wird neu eingerichtet."""
    user = _get_user(db, user_id)
    if user.id == actor.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Die eigene Zwei-Faktor-Anmeldung kann nur eine andere Person zurücksetzen.",
        )
    if not user.mfa_enabled and user.mfa_pending_secret_enc is None:
        raise _conflict("Für dieses Konto ist keine Zwei-Faktor-Anmeldung eingerichtet.")
    mfa.disable(user)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, "user.mfa_reset", actor_id=actor.id, entity="user", entity_id=user.id)
    db.commit()
    return UserOut.of(user)


@router.post("/users/{user_id}/activate", response_model=UserOut, summary="Konto entsperren")
def activate_user(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> UserOut:
    user = _get_user(db, user_id)
    user.is_active = True
    audit.record(db, "user.activated", actor_id=actor.id, entity="user", entity_id=user.id)
    db.commit()
    return UserOut.of(user)


@router.post("/users/{user_id}/password", response_model=UserOut, summary="Passwort zurücksetzen")
def reset_password(
    user_id: uuid.UUID, body: PasswordReset, actor: SystemAdmin, db: DbSession
) -> UserOut:
    user = _get_user(db, user_id)
    if user.auth_source != AuthSource.LOCAL:
        raise _conflict("Nur lokale Konten haben ein Passwort in dieser Anwendung.")
    if body.send_mail and not user.email:
        raise _conflict("Für dieses Konto ist keine E-Mail-Adresse hinterlegt.")
    if problems := password_policy.violations(body.password, user.username):
        raise HTTPException(422, detail=problems[0])
    user.password_hash = hash_password(body.password)
    # Wer ein von der Administration vergebenes Passwort hat, ändert es bei der nächsten Anmeldung
    # – außer die Administration setzt ihr eigenes Konto zurück.
    user.must_change_password = user.id != actor.id
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit.record(db, "user.password_reset", actor_id=actor.id, entity="user", entity_id=user.id)
    db.commit()
    out = UserOut.of(user)
    if body.send_mail:
        _mail_credentials(db, actor, user, body.password, out, reset=True)
    return out


class DeletionCheck(BaseModel):
    deletable: bool
    #: Was das Konto im Betrieb hinterlassen hat, z. B. {"Dokumentationen": 3}
    reasons: dict[str, int]
    message: str | None = None


def _deletion_check(db: DbSession, actor: User, user: User) -> DeletionCheck:
    if user.id == actor.id:
        return DeletionCheck(
            deletable=False, reasons={}, message="Das eigene Konto kann nicht gelöscht werden."
        )
    reasons = accounts.deletion_blockers(db, user)
    if reasons:
        return DeletionCheck(
            deletable=False,
            reasons=reasons,
            message="Das Konto wurde bereits genutzt und bleibt für die Nachvollziehbarkeit "
            "erhalten. Bitte stattdessen sperren.",
        )
    return DeletionCheck(deletable=True, reasons={})


@router.get(
    "/users/{user_id}/deletion-check",
    response_model=DeletionCheck,
    summary="Darf das Konto gelöscht werden?",
)
def deletion_check(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> DeletionCheck:
    return _deletion_check(db, actor, _get_user(db, user_id))


@router.delete("/users/{user_id}", status_code=204, summary="Ungenutztes Konto löschen")
def delete_user(user_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> None:
    """Nur Konten, die nie etwas Fachliches angelegt haben (Nr. 47). Das Prüfprotokoll bleibt
    vollständig erhalten; es verweist weiter auf die Kennung des Kontos."""
    user = _get_user(db, user_id)
    check = _deletion_check(db, actor, user)
    if not check.deletable:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"message": check.message, "reasons": check.reasons},
        )
    avatar = user.avatar_file
    source = user.auth_source
    accounts.delete_user(db, user)
    # Keine Namen ins Protokoll (SEC-003) – nur Kennung und Art des Kontos
    audit.record(
        db,
        "user.deleted",
        actor_id=actor.id,
        entity="user",
        entity_id=user_id,
        details={"auth_source": source},
    )
    db.commit()
    photos.delete_photo(avatar)
