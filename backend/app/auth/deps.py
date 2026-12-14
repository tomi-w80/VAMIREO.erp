"""Abhängigkeiten für Authentifizierung, CSRF-Schutz und Rollenprüfung (AUTH-001, AUTH-008)."""

from collections.abc import Callable
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import constant_time_equals, token_digest
from app.db.session import get_db
from app.models import ERP_ROLES, AuthSession, AuthSource, Role, User, as_utc, utcnow

SESSION_COOKIE = "lh_session"
CSRF_COOKIE = "lh_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
#: Was ein Konto mit `must_change_password` noch aufrufen darf
PASSWORD_CHANGE_PATHS = frozenset({"/api/auth/me", "/api/auth/logout", "/api/me/password"})
#: Vor Bestätigung des zweiten Faktors (HL-401)
MFA_VERIFY_PATHS = frozenset({"/api/auth/me", "/api/auth/logout", "/api/auth/mfa/verify"})
#: Konto mit Sys-Rechten ohne eingerichteten zweiten Faktor: erst einrichten (TA-P03)
MFA_SETUP_PATHS = frozenset(
    {"/api/auth/me", "/api/auth/logout", "/api/auth/mfa/setup", "/api/auth/mfa/activate"}
)

DbSession = Annotated[Session, Depends(get_db)]

_UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Nicht angemeldet."
)


def load_session(request: Request, db: Session) -> tuple[AuthSession, User] | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    auth_session = db.get(AuthSession, token_digest(token))
    if auth_session is None:
        return None

    settings = get_settings()
    now = utcnow()
    idle_limit = as_utc(auth_session.last_seen_at) + timedelta(
        minutes=settings.session_idle_minutes
    )
    if now >= as_utc(auth_session.expires_at) or now >= idle_limit:
        db.delete(auth_session)
        db.commit()
        return None

    # Benutzer und Rollen bei jeder Anfrage frisch aus der DB (AUTH-007: Deaktivierung wirkt sofort)
    user = db.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        db.execute(delete(AuthSession).where(AuthSession.user_id == auth_session.user_id))
        db.commit()
        return None

    # AD-Konten: regelmäßig prüfen, ob die Person noch aktiv und in der Gruppe ist (AUTH-007)
    from app.auth import directory_login

    if user.auth_source == AuthSource.LDAP:
        if not directory_login.enabled_for(user):
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            db.commit()
            return None
        if directory_login.recheck_due(user):
            if not directory_login.still_allowed(db, user):
                db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
                db.commit()
                return None
            db.commit()

    # last_seen nur gelegentlich schreiben, um DB-Last zu sparen
    if now - as_utc(auth_session.last_seen_at) > timedelta(minutes=1):
        auth_session.last_seen_at = now
        db.commit()
    return auth_session, user


def get_current_session(request: Request, db: DbSession) -> tuple[AuthSession, User]:
    loaded = load_session(request, db)
    if loaded is None:
        raise _UNAUTHENTICATED
    auth_session, user = loaded

    # CSRF-Schutz (Double Submit): ändernde Anfragen brauchen den Header mit dem Sitzungs-Token.
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not constant_time_equals(sent, auth_session.csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="CSRF-Prüfung fehlgeschlagen.")

    # Reihenfolge (HL-401): eingerichteten zweiten Faktor bestätigen → vergebenes Passwort
    # ändern (Nr. 39) → bei Sys-Rechten den zweiten Faktor einrichten (TA-P03, TA-P04).
    # Serverseitig, damit die Sperren nicht über die Oberfläche umgangen werden können.
    path = request.url.path
    state = mfa_state(auth_session, user)
    if state == "verify" and path not in MFA_VERIFY_PATHS:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Bitte bestätigen Sie zuerst die Anmeldung mit Ihrem zweiten Faktor.",
            headers={"X-MFA-Required": "verify"},
        )
    if user.must_change_password and path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Bitte ändern Sie zuerst Ihr Passwort.",
            headers={"X-Password-Change-Required": "1"},
        )
    if state == "setup" and path not in MFA_SETUP_PATHS | PASSWORD_CHANGE_PATHS:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Bitte richten Sie zuerst die Zwei-Faktor-Anmeldung ein.",
            headers={"X-MFA-Required": "setup"},
        )
    return auth_session, user


def mfa_state(auth_session: AuthSession, user: User) -> str:
    """ok | verify (Code eingeben) | setup (Pflicht, noch nicht eingerichtet)."""
    if auth_session.mfa_passed:
        return "ok"
    if user.mfa_enabled and user.auth_source == AuthSource.LOCAL:
        return "verify"
    if user.mfa_required:
        return "setup"
    return "ok"


def get_current_user(
    current: Annotated[tuple[AuthSession, User], Depends(get_current_session)],
) -> User:
    return current[1]


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    """Erlaubt Zugriff nur, wenn der Benutzer mindestens eine der Rollen hat (default deny)."""
    allowed = {r.value for r in roles}

    def checker(user: CurrentUser) -> User:
        if not (user.role_names & allowed):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung.")
        return user

    return checker


def require_erp(user: CurrentUser) -> User:
    """Nur Konten mit einer ERP-Rolle (default deny) – gilt für alle fachlichen Endpunkte."""
    if not user.role_names & ERP_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Kein Zugang zu VAMIREO.erp.")
    return user


#: Angemeldet und mit einer ERP-Rolle (AUTH-ERP-001)
ErpUser = Annotated[User, Depends(require_erp)]
