"""Anmeldung, Abmeldung, aktueller Benutzer (AUTH-005, AUTH-008), Windows-Anmeldung (HL-403)."""

import base64
import binascii
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.auth import directory, directory_login, kerberos
from app.auth.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    CurrentUser,
    DbSession,
    get_current_session,
    mfa_state,
)
from app.auth.ratelimit import login_limiter
from app.core.config import get_settings
from app.core.security import (
    hash_password,
    needs_rehash,
    new_token,
    token_digest,
    verify_password,
)
from app.files import organization as ORG
from app.models import AuthSession, AuthSource, User, utcnow
from app.permissions import permissions_of

router = APIRouter(prefix="/auth", tags=["Anmeldung"])

# Bewusst eine einzige, neutrale Meldung – verrät nicht, ob der Benutzer existiert.
_LOGIN_FAILED = "Benutzername oder Passwort ist falsch, oder das Konto ist gesperrt."


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=1024)


class MeResponse(BaseModel):
    id: str
    username: str
    display_name: str
    roles: list[str]
    #: Rechte aus „Rollen & Rechte“ – nur für die Anzeige; geprüft wird serverseitig.
    permissions: list[str]
    #: Zuschaltbare Funktionen, die auf diesem Server eingerichtet sind (derzeit keine).
    features: list[str]
    #: Name aus VAMIREO.sys → Organisation (Anzeige im Seitenkopf)
    organization_name: str | None
    #: Kennung des eigenen Profilbilds; None = kein Bild
    avatar_version: str | None
    #: Bis zur Änderung ist nur „Passwort ändern“ möglich (Nr. 39)
    must_change_password: bool = False
    #: local | ldap – AD-Konten ändern ihr Passwort im Windows-Konto
    auth_source: str = "local"
    #: ok | verify (Code eingeben) | setup (einrichten, Pflicht bei Sys-Rechten) – HL-401
    mfa: str = "ok"
    mfa_enabled: bool = False
    #: Sys-Rechte: Zwei-Faktor ist Pflicht und nicht abschaltbar (TA-P03)
    mfa_required: bool = False
    csrf_token: str


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unbekannt"


def _set_cookies(response: Response, token: str, csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_absolute_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
    )
    # Lesbar für das Frontend, damit es den CSRF-Header setzen kann.
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def _me(db: Session, user: User, auth_session: AuthSession) -> MeResponse:
    state = mfa_state(auth_session, user)
    # Vor der Bestätigung des zweiten Faktors keine Rechte preisgeben
    hidden = state == "verify"
    return MeResponse(
        id=str(user.id),
        username=user.username,
        display_name=user.display_name,
        roles=[] if hidden else sorted(user.role_names),
        permissions=[] if hidden else sorted(permissions_of(db, user)),
        features=[],
        organization_name=ORG.get(db, ORG.ORG_NAME),
        avatar_version=(
            str(int(user.avatar_updated_at.timestamp()))
            if user.avatar_file and user.avatar_updated_at
            else None
        ),
        must_change_password=user.must_change_password,
        auth_source=user.auth_source,
        mfa=state,
        mfa_enabled=user.mfa_enabled,
        mfa_required=user.mfa_required,
        csrf_token=auth_session.csrf_token,
    )


@router.post("/login", response_model=MeResponse, summary="Anmelden (lokal oder AD)")
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> MeResponse:
    settings = get_settings()
    username = body.username.strip().lower()
    limit_key = f"{username}|{_client_ip(request)}"
    window_s = settings.login_window_minutes * 60

    if login_limiter.is_blocked(limit_key, settings.login_max_failures, window_s):
        audit.record(db, "auth.login_blocked", details={"reason": "rate_limit"})
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Zu viele Fehlversuche. Bitte später erneut versuchen.",
        )

    user = db.execute(
        select(User).where(func.lower(User.username) == username)
    ).scalar_one_or_none()
    if user is None and directory.enabled():
        # „mmeyer@firma.local“ oder „FIRMA\mmeyer“ wie „mmeyer“ behandeln
        user = db.execute(
            select(User).where(func.lower(User.username) == directory.normalize_login(username))
        ).scalar_one_or_none()

    if user is not None and user.auth_source == AuthSource.LOCAL:
        password_ok = verify_password(user.password_hash, body.password)
    else:
        # AD-Konto oder unbekannter Name: Prüfung im Active Directory (AUTH-004)
        verify_password(None, body.password)  # gleiche Laufzeit, verrät nichts
        try:
            user = directory_login.login_with_directory(db, username, body.password)
        except directory_login.DirectoryConflict:
            db.commit()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="Ihre Windows-Anmeldung hat geklappt, aber für Sie gibt es bereits ein "
                "VAMIREO-Konto. Bitte die Administration bitten, es auf das Active Directory "
                "umzustellen.",
            ) from None
        except directory.DirectoryError:
            audit.record(db, "auth.login_failed", details={"reason": "directory_unavailable"})
            db.commit()
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Die Anmeldung über das Verzeichnis ist gerade nicht möglich. "
                "Bitte später erneut versuchen oder die Administration informieren.",
            ) from None
        password_ok = user is not None

    if user is None or not password_ok or not user.is_active:
        login_limiter.register_failure(limit_key)
        audit.record(
            db,
            "auth.login_failed",
            actor_id=user.id if user else None,
            entity="user" if user else None,
            entity_id=user.id if user else None,
        )
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=_LOGIN_FAILED)

    login_limiter.reset(limit_key)
    if user.password_hash and needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    return _start_session(db, user, response, "password")


def _start_session(db: Session, user: User, response: Response, method: str) -> MeResponse:
    """Neue Sitzung; die Anmeldeart steht im Audit-Protokoll (TA-SSO26)."""
    settings = get_settings()
    token, csrf = new_token(), new_token()
    now = utcnow()
    auth_session = AuthSession(
        token_hash=token_digest(token),
        user_id=user.id,
        csrf_token=csrf,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_hours),
        mfa_passed=False,
    )
    db.add(auth_session)
    user.last_login_at = now
    audit.record(
        db,
        "auth.login",
        actor_id=user.id,
        entity="user",
        entity_id=user.id,
        details={"method": method},
    )
    db.commit()

    _set_cookies(response, token, csrf)
    return _me(db, user, auth_session)


# ------------------------------------------------------------ Windows-Anmeldung (HL-403)

_WINDOWS_FAILED = (
    "Die Windows-Anmeldung hat nicht geklappt. Bitte mit Benutzername und Passwort anmelden."
)
_NEGOTIATE = {"WWW-Authenticate": "Negotiate"}


class KerberosAvailability(BaseModel):
    #: Windows-Anmeldung eingerichtet und nutzbar
    available: bool
    #: Anmeldeseite versucht sie automatisch (nicht nach bewusstem Abmelden, TA-SSO25)
    auto_login: bool


@router.get(
    "/kerberos",
    response_model=KerberosAvailability,
    summary="Windows-Anmeldung: verfügbar? (für die Anmeldeseite)",
)
def kerberos_availability(db: DbSession) -> KerberosAvailability:
    active = kerberos.is_active(db)
    return KerberosAvailability(
        available=active, auto_login=active and kerberos.get_config(db).auto_login
    )


def _kerberos_user_key(principal: str) -> str:
    return f"kerberos|user|{principal.lower()}"


def _kerberos_failed(
    db: Session,
    limit_keys: list[str],
    code: str,
    user: User | None = None,
    *,
    cause: str | None = None,
) -> HTTPException:
    """Fehlversuch zählen und protokollieren. ``cause`` ist nur ein Kürzel (z. B. ``wrong_kvno``),
    nie der Fehlertext der Bibliothek oder Inhalte des Tickets (SEC-003)."""
    for key in limit_keys:
        login_limiter.register_failure(key)
    details = {"method": "kerberos", "reason": code}
    if cause:
        details["cause"] = cause
    audit.record(
        db,
        "auth.login_failed",
        actor_id=user.id if user else None,
        entity="user" if user else None,
        entity_id=user.id if user else None,
        details=details,
    )
    db.commit()
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=_WINDOWS_FAILED)


def _kerberos_blocked(db: Session, scope: str) -> HTTPException:
    audit.record(
        db,
        "auth.login_blocked",
        details={"method": "kerberos", "reason": "rate_limit", "scope": scope},
    )
    db.commit()
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Zu viele Fehlversuche. Bitte später erneut versuchen.",
    )


@router.post(
    "/kerberos",
    response_model=MeResponse,
    summary="Anmelden mit Windows-Anmeldung (Kerberos/SPNEGO)",
    responses={401: {"description": "Ticket fehlt (WWW-Authenticate: Negotiate) oder ungültig"}},
)
def login_kerberos(request: Request, response: Response, db: DbSession):  # noqa: ANN201
    """Ohne Ticket antwortet der Server mit 401 „Negotiate“; der Browser auf einem Domänenrechner
    sendet daraufhin das Kerberos-Ticket. Der Kopf ``X-VAMIREO-Login`` kann nur ein Skript vom
    eigenen Ursprung setzen – fremde Seiten lösen so keine Anmeldung aus (TA-SSO26)."""
    if request.headers.get("X-VAMIREO-Login") != "1":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="Die Anfrage konnte nicht bestätigt werden."
        )
    cfg = kerberos.get_config(db)
    if not kerberos.is_active(db):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail="Die Windows-Anmeldung ist nicht eingerichtet."
        )
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "negotiate" or not value.strip():
        return JSONResponse(
            {"detail": "Windows-Anmeldung wird angefordert.", "code": "negotiate"},
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers=_NEGOTIATE,
        )

    # Anmeldebremse (0.5.4): Fehlversuche mit bekanntem Absender zählen je Person, alle übrigen
    # je Adresse mit eigener, höherer Grenze. So sperrt am Terminalserver ein einzelner Benutzer
    # nicht die Windows-Anmeldung aller anderen.
    settings = get_settings()
    window = settings.login_window_minutes * 60
    address_key = f"kerberos|ip|{_client_ip(request)}"
    if login_limiter.is_blocked(address_key, settings.kerberos_address_max_failures, window):
        raise _kerberos_blocked(db, "address")
    try:
        token = base64.b64decode(value.strip(), validate=True)
    except (binascii.Error, ValueError):
        token = b""
    # Jedes Ticket nur einmal – zusätzlich zur Sperre der Kerberos-Bibliothek (TA-SSO22)
    if token and not kerberos.register_token(db, token):
        raise _kerberos_failed(db, [address_key], "replayed_ticket")
    try:
        result = kerberos.accept(
            token, kerberos.keytab_path(), kerberos.service_principal(), cfg.realm
        )
    except kerberos.KerberosRejected as exc:
        keys = [address_key]
        if exc.principal:
            user_key = _kerberos_user_key(exc.principal)
            if login_limiter.is_blocked(user_key, settings.login_max_failures, window):
                raise _kerberos_blocked(db, "user") from None
            keys.append(user_key)
        raise _kerberos_failed(db, keys, exc.code, cause=exc.cause) from None

    user_key = _kerberos_user_key(f"{result.username}@{result.realm}")
    if login_limiter.is_blocked(user_key, settings.login_max_failures, window):
        raise _kerberos_blocked(db, "user")

    # Ab hier wie die Anmeldung mit AD-Passwort: aktiv, in der Gruppe, Konto ohne Rollen
    found = directory.get_directory()
    try:
        person = found.find(result.username) if found else None
        user = directory_login.provision(db, person, trigger="windows_login") if person else None
    except directory_login.DirectoryConflict:
        db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Ihre Windows-Anmeldung hat geklappt, aber für Sie gibt es bereits ein "
            "VAMIREO-Konto. Bitte die Administration bitten, es auf das Active Directory "
            "umzustellen.",
        ) from None
    except directory.DirectoryError:
        audit.record(
            db,
            "auth.login_failed",
            details={"method": "kerberos", "reason": "directory_unavailable"},
        )
        db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Die Anmeldung über das Verzeichnis ist gerade nicht möglich. "
            "Bitte später erneut versuchen oder die Administration informieren.",
        ) from None
    if person is None:
        raise _kerberos_failed(db, [address_key, user_key], "not_in_group")
    if user is None or not user.is_active:
        raise _kerberos_failed(db, [address_key, user_key], "account_blocked", user)

    login_limiter.reset(user_key)
    me = _start_session(db, user, response, "kerberos")
    if result.output_token:
        response.headers["WWW-Authenticate"] = "Negotiate " + base64.b64encode(
            result.output_token
        ).decode("ascii")
    return me


@router.post("/logout", status_code=204, summary="Abmelden")
def logout(
    response: Response,
    db: DbSession,
    current: Annotated[tuple[AuthSession, User], Depends(get_current_session)],
) -> Response:
    auth_session, user = current
    db.delete(auth_session)
    audit.record(db, "auth.logout", actor_id=user.id, entity="user", entity_id=user.id)
    db.commit()
    response.status_code = 204
    response.delete_cookie(SESSION_COOKIE, path="/api")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/me", response_model=MeResponse, summary="Aktueller Benutzer")
def me(
    user: CurrentUser,
    db: DbSession,
    current: Annotated[tuple[AuthSession, User], Depends(get_current_session)],
) -> MeResponse:
    return _me(db, user, current[0])
