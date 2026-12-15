"""Zwei-Faktor-Anmeldung: bestätigen, einrichten, Wiederherstellungscodes (HL-401, TA-P02–P07).

Pflicht für lokale Konten mit Sys-Rechten (TA-P03, nicht abschaltbar), freiwillig für andere
lokale Konten (TA-P07). AD-Konten melden sich mit Windows an und haben hier keinen zweiten
Faktor; Sys-Rechte bekommen sie nie (HL-402).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app import audit
from app.auth import mfa
from app.auth.deps import DbSession, get_current_session, mfa_state
from app.auth.ratelimit import login_limiter
from app.core.config import get_settings
from app.core.crypto import SecretUnreadable
from app.core.security import verify_password
from app.models import AuthSession, AuthSource, User, utcnow

router = APIRouter(prefix="/auth/mfa", tags=["Anmeldung"])

Current = Annotated[tuple[AuthSession, User], Depends(get_current_session)]

_WRONG_CODE = "Der Code ist nicht gültig. Bitte den aktuellen Code aus der App eingeben."


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=40)


class SetupOut(BaseModel):
    #: Zum Abtippen, falls der QR-Code nicht gelesen werden kann
    secret: str
    uri: str
    qr_svg: str


class RecoveryCodesOut(BaseModel):
    #: Nur jetzt sichtbar; gespeichert werden nur Hashes
    recovery_codes: list[str]


class DisableIn(BaseModel):
    code: str = Field(min_length=6, max_length=40)
    password: str = Field(min_length=1, max_length=1024)


def _limit_key(user: User) -> str:
    return f"mfa|{user.id}"


def _guard_rate(db: DbSession, user: User) -> None:
    settings = get_settings()
    if login_limiter.is_blocked(
        _limit_key(user), settings.login_max_failures, settings.login_window_minutes * 60
    ):
        audit.record(db, "auth.mfa_blocked", actor_id=user.id, entity="user", entity_id=user.id)
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Zu viele falsche Codes. Bitte später erneut versuchen.",
        )


def _fail(db: DbSession, user: User, action: str = "auth.mfa_failed") -> HTTPException:
    login_limiter.register_failure(_limit_key(user))
    audit.record(db, action, actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=_WRONG_CODE)


def _secret(user: User) -> str:
    try:
        return mfa.decrypt(user.mfa_secret_enc or b"")
    except SecretUnreadable:
        # Anderer LH_SECRET_KEY als bei der Einrichtung – nur Zurücksetzen hilft (TA-P05)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Die Zwei-Faktor-Anmeldung dieses Kontos lässt sich nicht mehr prüfen. "
            "Bitte die Administration bitten, sie zurückzusetzen.",
        ) from None


def _check_code(db: DbSession, user: User, code: str, *, allow_recovery: bool) -> None:
    """Prüft TOTP (bzw. einen Wiederherstellungscode) oder wirft 400/429."""
    _guard_rate(db, user)
    if mfa.verify_code(_secret(user), code, user):
        login_limiter.reset(_limit_key(user))
        return
    if allow_recovery and mfa.consume_recovery_code(user, code):
        login_limiter.reset(_limit_key(user))
        audit.record(
            db,
            "auth.mfa_recovery_used",
            actor_id=user.id,
            entity="user",
            entity_id=user.id,
            details={"remaining": len(user.mfa_recovery_hashes or [])},
        )
        return
    raise _fail(db, user)


def _local_only(user: User) -> None:
    if user.auth_source != AuthSource.LOCAL:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Windows-Konten melden sich über das Active Directory an.",
        )


@router.post("/verify", status_code=204, summary="Anmeldung mit dem zweiten Faktor bestätigen")
def verify(body: CodeIn, current: Current, db: DbSession) -> None:
    auth_session, user = current
    if mfa_state(auth_session, user) != "verify":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Keine Bestätigung nötig.")
    _check_code(db, user, body.code, allow_recovery=True)
    auth_session.mfa_passed = True
    audit.record(db, "auth.mfa_passed", actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()


@router.post("/setup", response_model=SetupOut, summary="Zwei-Faktor einrichten: Schlüssel")
def setup(current: Current, db: DbSession) -> SetupOut:
    _, user = current
    _local_only(user)
    if user.mfa_enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Die Zwei-Faktor-Anmeldung ist bereits eingerichtet."
        )
    secret = mfa.new_secret()
    user.mfa_pending_secret_enc = mfa.encrypt(secret)
    db.commit()
    uri, svg = mfa.provisioning(user, secret)
    return SetupOut(secret=secret, uri=uri, qr_svg=svg)


@router.post(
    "/activate", response_model=RecoveryCodesOut, summary="Zwei-Faktor einrichten: Code bestätigen"
)
def activate(body: CodeIn, current: Current, db: DbSession) -> RecoveryCodesOut:
    auth_session, user = current
    _local_only(user)
    if user.mfa_enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Die Zwei-Faktor-Anmeldung ist bereits eingerichtet."
        )
    if user.mfa_pending_secret_enc is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Bitte zuerst den Schlüssel erzeugen.")
    _guard_rate(db, user)
    try:
        secret = mfa.decrypt(user.mfa_pending_secret_enc)
    except SecretUnreadable:
        user.mfa_pending_secret_enc = None
        db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Bitte die Einrichtung neu beginnen."
        ) from None
    if not mfa.verify_code(secret, body.code, user):
        raise _fail(db, user)
    login_limiter.reset(_limit_key(user))
    codes, hashes = mfa.new_recovery_codes()
    user.mfa_secret_enc = user.mfa_pending_secret_enc
    user.mfa_pending_secret_enc = None
    user.mfa_enabled_at = utcnow()
    user.mfa_recovery_hashes = hashes
    auth_session.mfa_passed = True
    audit.record(db, "user.mfa_enabled", actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post(
    "/recovery-codes",
    response_model=RecoveryCodesOut,
    summary="Neue Wiederherstellungscodes (alte werden ungültig)",
)
def renew_recovery_codes(body: CodeIn, current: Current, db: DbSession) -> RecoveryCodesOut:
    _, user = current
    _local_only(user)
    if not user.mfa_enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Die Zwei-Faktor-Anmeldung ist nicht eingerichtet."
        )
    _check_code(db, user, body.code, allow_recovery=False)
    codes, hashes = mfa.new_recovery_codes()
    user.mfa_recovery_hashes = hashes
    audit.record(
        db, "user.mfa_recovery_renewed", actor_id=user.id, entity="user", entity_id=user.id
    )
    db.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/disable", status_code=204, summary="Freiwillige Zwei-Faktor-Anmeldung ausschalten")
def disable(body: DisableIn, current: Current, db: DbSession) -> None:
    _, user = current
    _local_only(user)
    if user.mfa_required:
        # TA-P03: für Konten mit Sys-Rechten nicht abschaltbar
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Für Konten mit Administrationsrechten ist die Zwei-Faktor-Anmeldung Pflicht.",
        )
    if not user.mfa_enabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Die Zwei-Faktor-Anmeldung ist nicht eingerichtet."
        )
    if not verify_password(user.password_hash, body.password):
        raise _fail(db, user)
    _check_code(db, user, body.code, allow_recovery=False)
    mfa.disable(user)
    audit.record(db, "user.mfa_disabled", actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()
