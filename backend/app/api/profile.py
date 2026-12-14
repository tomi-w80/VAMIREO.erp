"""Eigenes Profil des angemeldeten Benutzers.

Jeder Endpunkt wirkt ausschließlich auf das eigene Konto (`user` aus der Sitzung) – es gibt
keine Benutzer-ID in der Adresse, die sich manipulieren ließe (AUTH-001, AUTH-010).
Prüfprotokoll: nur *dass* etwas geändert wurde, keine Werte (SEC-003).
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import audit
from app.api.admin import _check_password
from app.auth.deps import CurrentUser, DbSession, get_current_session
from app.auth.ratelimit import login_limiter
from app.core import password_policy
from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.erp.models import ErpGroupUser, ErpWarehouseGroup
from app.files import organization as ORG
from app.files.upload import read_upload
from app.models import ROLE_LABELS, AuthSession, AuthSource, User, utcnow
from app.stammdaten import photos

router = APIRouter(prefix="/me", tags=["Eigenes Profil"])


# ------------------------------------------------------------------------------ Profil


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    department: str
    since: date


class ProfileOut(BaseModel):
    username: str
    display_name: str
    email: str | None
    auth_source: str
    roles: list[str]
    has_avatar: bool
    #: ändert sich mit jedem neuen Bild – für die Bildadresse (Browser-Zwischenspeicher)
    avatar_version: str | None
    groups: list[GroupOut]
    organization_name: str | None


def _groups(db: Session, user: User) -> list[GroupOut]:
    """Aktive Lagergruppen der Person (Nr. 42)."""
    rows = db.execute(
        select(ErpWarehouseGroup, ErpGroupUser.created_at)
        .join(ErpGroupUser, ErpGroupUser.group_id == ErpWarehouseGroup.id)
        .where(ErpGroupUser.user_id == user.id, ErpWarehouseGroup.is_active.is_(True))
        .order_by(ErpWarehouseGroup.name)
    ).all()
    return [
        GroupOut(id=g.id, name=g.name, department="Lagergruppe", since=since.date())
        for g, since in rows
    ]


def avatar_version(user: User) -> str | None:
    if not user.avatar_file or not user.avatar_updated_at:
        return None
    return str(int(user.avatar_updated_at.timestamp()))


def _profile(db: Session, user: User) -> ProfileOut:
    return ProfileOut(
        username=user.username,
        display_name=user.display_name,
        email=user.email,
        auth_source=user.auth_source,
        roles=[ROLE_LABELS.get(r, r) for r in sorted(user.role_names)],
        has_avatar=photos.photo_path(user.avatar_file) is not None,
        avatar_version=avatar_version(user),
        groups=_groups(db, user),
        organization_name=ORG.get(db, ORG.ORG_NAME),
    )


@router.get("/profile", response_model=ProfileOut, summary="Eigenes Profil")
def get_profile(user: CurrentUser, db: DbSession) -> ProfileOut:
    return _profile(db, user)


class ProfileIn(BaseModel):
    #: leer oder null entfernt die Adresse
    email: EmailStr | Literal[""] | None = Field(default=None, max_length=254)


@router.patch("/profile", response_model=ProfileOut, summary="Eigene E-Mail-Adresse ändern")
def update_profile(body: ProfileIn, user: CurrentUser, db: DbSession) -> ProfileOut:
    new = (body.email or "").strip().lower() or None
    if new != user.email:
        user.email = new
        audit.record(
            db,
            "user.profile_updated",
            actor_id=user.id,
            entity="user",
            entity_id=user.id,
            details={"fields": ["email"]},
        )
        db.commit()
    return _profile(db, user)


# ---------------------------------------------------------------------------- Passwort


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)

    @field_validator("new_password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return _check_password(value)


CurrentSession = Annotated[tuple[AuthSession, User], Depends(get_current_session)]


@router.post("/password", status_code=204, summary="Eigenes Passwort ändern")
def change_password(body: PasswordChange, current: CurrentSession, db: DbSession) -> None:
    auth_session, user = current
    if user.auth_source != AuthSource.LOCAL:
        raise HTTPException(
            409, detail="Das Passwort dieses Kontos wird im Verzeichnisdienst (AD/LDAP) geändert."
        )
    settings = get_settings()
    # Schutz gegen Ausprobieren des aktuellen Passworts an einer offenen Sitzung (AUTH-008)
    limit_key = f"pwchange|{user.id}"
    window_s = settings.login_window_minutes * 60
    if login_limiter.is_blocked(limit_key, settings.login_max_failures, window_s):
        raise HTTPException(429, detail="Zu viele Fehlversuche. Bitte später erneut versuchen.")
    if not verify_password(user.password_hash, body.current_password):
        login_limiter.register_failure(limit_key)
        audit.record(
            db, "user.password_change_failed", actor_id=user.id, entity="user", entity_id=user.id
        )
        db.commit()
        raise HTTPException(422, detail="Das aktuelle Passwort ist nicht richtig.")
    if body.new_password == body.current_password:
        raise HTTPException(422, detail="Das neue Passwort muss sich vom bisherigen unterscheiden.")
    if problems := password_policy.violations(body.new_password, user.username):
        raise HTTPException(422, detail=problems[0])

    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    # Alle ANDEREN Sitzungen beenden (z. B. vergessene Anmeldung an einem fremden Gerät)
    db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.token_hash != auth_session.token_hash
        )
    )
    login_limiter.reset(limit_key)
    audit.record(
        db,
        "user.password_changed",
        actor_id=user.id,
        entity="user",
        entity_id=user.id,
        details={"via": "self"},
    )
    db.commit()


# --------------------------------------------------------------------------- Profilbild


@router.put("/avatar", response_model=ProfileOut, summary="Eigenes Profilbild setzen")
def upload_avatar(
    file: Annotated[UploadFile, File(description="JPG, PNG oder WebP")],
    user: CurrentUser,
    db: DbSession,
) -> ProfileOut:
    raw = read_upload(file, get_settings().photo_max_bytes, "Das Bild")
    try:
        processed = photos.process_photo(raw)  # neu kodiert, ohne Metadaten
    except photos.PhotoError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    old = user.avatar_file
    user.avatar_file, user.avatar_updated_at = photos.store_photo(processed), utcnow()
    audit.record(db, "user.avatar_set", actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()
    photos.delete_photo(old)
    return _profile(db, user)


@router.delete("/avatar", response_model=ProfileOut, summary="Eigenes Profilbild löschen")
def delete_avatar(user: CurrentUser, db: DbSession) -> ProfileOut:
    old = user.avatar_file
    if old:
        user.avatar_file, user.avatar_updated_at = None, None
        audit.record(db, "user.avatar_deleted", actor_id=user.id, entity="user", entity_id=user.id)
        db.commit()
        photos.delete_photo(old)
    return _profile(db, user)


@router.get("/avatar", summary="Eigenes Profilbild", response_class=FileResponse)
def get_avatar(user: CurrentUser) -> FileResponse:
    path = photos.photo_path(user.avatar_file)
    if path is None:
        raise HTTPException(404, detail="Kein Profilbild vorhanden.")
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
