"""Anmeldung und Abgleich von AD-Konten (AUTH-004, AUTH-007, Nr. 46).

Getrennt vom Verzeichniszugriff, damit Tests ein nachgebildetes Verzeichnis einsetzen können.
"""

import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.auth.directory import DirectoryError, DirectoryUser, get_directory
from app.core.config import get_settings
from app.models import AuthSource, User, as_utc, utcnow

log = logging.getLogger(__name__)


def apply_directory_data(db: Session, user: User, person: DirectoryUser) -> None:
    """Name und E-Mail kommen aus dem AD; der Anmeldename folgt, wenn er frei ist."""
    user.display_name = person.display_name[:200]
    user.email = person.email[:254] if person.email else None
    if person.login and person.login != user.username:
        taken = db.execute(
            select(User.id).where(func.lower(User.username) == person.login, User.id != user.id)
        ).first()
        if not taken:
            user.username = person.login
    user.directory_checked_at = utcnow()
    # wieder (oder noch) in der Gruppe: keine Sperre fällig
    user.directory_missing_since = None


class DirectoryConflict(Exception):
    """AD-Anmeldung stimmt, aber es gibt bereits ein lokales Konto dieser Person."""


def local_match(db: Session, person: DirectoryUser) -> User | None:
    """Konto mit gleichem Anmeldenamen oder lokales Konto mit gleicher E-Mail-Adresse."""
    found = db.execute(
        select(User).where(func.lower(User.username) == person.login)
    ).scalar_one_or_none()
    if found is None and person.email:
        found = (
            db.execute(
                select(User).where(
                    User.auth_source == AuthSource.LOCAL,
                    func.lower(User.email) == person.email.lower(),
                )
            )
            .scalars()
            .first()
        )
    return found


def login_with_directory(db: Session, login: str, password: str) -> User | None:
    """Prüft Name/Passwort im AD. Liefert das (ggf. neu angelegte) Konto oder None.

    Neue Gruppenmitglieder bekommen bei der ersten Anmeldung ein Konto **ohne Rollen** – sie
    sehen VAMIREO erst, wenn die Administration Rollen vergibt (Nr. 46, Variante A).
    Wirft DirectoryError, wenn das Verzeichnis nicht erreichbar ist.
    """
    directory = get_directory()
    if directory is None:
        return None
    person = directory.authenticate(login, password)
    if person is None:
        return None
    return provision(db, person)


def provision(db: Session, person: DirectoryUser, trigger: str = "first_login") -> User | None:
    """Konto zu einer im AD bestätigten Person (Passwort oder Windows-Anmeldung, HL-403).

    Legt beim ersten Mal ein Konto ohne Rollen an. None, wenn die Kennung zu einem lokalen Konto
    gehört; DirectoryConflict, wenn es die Person schon als lokales Konto gibt.
    """
    user = db.execute(select(User).where(User.directory_id == person.guid)).scalar_one_or_none()
    if user is None:
        existing = local_match(db, person)
        if existing is not None:
            # Es gibt die Person schon als lokales Konto: kein zweites Konto anlegen, sondern
            # die Administration stellt das vorhandene Konto um (Nr. 47, keine Doppelkonten)
            audit.record(
                db,
                "auth.directory_conflict",
                entity="user",
                entity_id=existing.id,
                details={"reason": "local_account_exists"},
            )
            raise DirectoryConflict
        user = User(
            username=person.login,
            display_name=person.display_name[:200],
            email=person.email,
            auth_source=AuthSource.LDAP,
            directory_id=person.guid,
            password_hash=None,
            is_active=True,
        )
        db.add(user)
        db.flush()
        audit.record(
            db,
            "user.created_from_directory",
            actor_id=user.id,
            entity="user",
            entity_id=user.id,
            details={"trigger": trigger},
        )
    if user.auth_source != AuthSource.LDAP:
        return None
    apply_directory_data(db, user, person)
    return user


def enabled_for(user: User) -> bool:
    """AD-Konten können sich nur anmelden, solange die AD-Anbindung eingeschaltet ist."""
    return user.auth_source != AuthSource.LDAP or get_directory() is not None


def recheck_due(user: User) -> bool:
    if user.auth_source != AuthSource.LDAP or get_directory() is None:
        return False
    if user.directory_checked_at is None:
        return True
    minutes = get_settings().ldap_recheck_minutes
    return utcnow() - as_utc(user.directory_checked_at) >= timedelta(minutes=minutes)


def still_allowed(db: Session, user: User) -> bool:
    """Laufende Sitzung: ist die Person noch aktiv und in der Gruppe? Bei einem Ausfall des
    Verzeichnisses bleibt die Sitzung bestehen (keine neuen Rechte), geprüft wird später erneut.
    """
    directory = get_directory()
    if directory is None or not user.directory_id:
        return False
    try:
        person = directory.lookup(user.directory_id)
    except DirectoryError:
        user.directory_checked_at = utcnow()
        return True
    if person is None:
        audit.record(
            db, "auth.directory_revoked", actor_id=user.id, entity="user", entity_id=user.id
        )
        if user.directory_missing_since is None:
            user.directory_missing_since = utcnow()
        db.commit()
        return False
    apply_directory_data(db, user, person)
    return True
