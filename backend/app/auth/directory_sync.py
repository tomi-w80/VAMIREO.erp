"""Abgleich der AD-Konten mit der VAMIREO-Gruppe (AUTH-007, Nr. 46).

Wer nicht mehr in der Gruppe (oder im AD deaktiviert) ist, wird markiert; nach
`LH_LDAP_INACTIVE_DAYS` (Standard 30) wird das Konto in VAMIREO gesperrt. Ist die Person
vorher wieder in der Gruppe, entfällt die Markierung. Gesperrte Konten entsperrt nur die
Administration. Bei einem Ausfall des AD oder einer leeren Gruppe wird nichts geändert.
"""

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import audit
from app.auth.directory import get_directory
from app.core.config import get_settings
from app.models import AuthSession, AuthSource, User, as_utc, utcnow

log = logging.getLogger(__name__)


@dataclass
class SyncResult:
    members: int = 0
    #: neu als „nicht mehr in der Gruppe“ markiert
    marked: list[str] = field(default_factory=list)
    #: wieder in der Gruppe
    returned: list[str] = field(default_factory=list)
    #: nach Ablauf der Frist gesperrt
    deactivated: list[str] = field(default_factory=list)
    #: Abgleich übersprungen (Grund)
    skipped: str | None = None


def deactivation_due(user: User) -> datetime | None:
    if user.directory_missing_since is None:
        return None
    return as_utc(user.directory_missing_since) + timedelta(days=get_settings().ldap_inactive_days)


def sync(db: Session) -> SyncResult:
    """Wirft DirectoryError, wenn das AD nicht erreichbar ist (dann ändert sich nichts)."""
    result = SyncResult()
    directory = get_directory()
    if directory is None:
        result.skipped = "disabled"
        return result
    members = {m.guid: m for m in directory.members()}
    result.members = len(members)
    users = list(
        db.execute(
            select(User).where(User.auth_source == AuthSource.LDAP, User.directory_id.is_not(None))
        ).scalars()
    )
    if not members and users:
        # Schutz: eine leere Gruppe ist eher ein Einrichtungsfehler als ein Austritt aller
        log.warning("AD-Abgleich übersprungen: VAMIREO-Gruppe ohne Mitglieder.")
        result.skipped = "empty_group"
        return result
    now = utcnow()
    for user in users:
        if user.directory_id in members:
            if user.directory_missing_since is not None:
                user.directory_missing_since = None
                result.returned.append(user.username)
            continue
        if user.directory_missing_since is None:
            user.directory_missing_since = now
            result.marked.append(user.username)
            audit.record(db, "user.directory_missing", entity="user", entity_id=user.id, details={})
        due = deactivation_due(user)
        if user.is_active and due is not None and now >= due:
            user.is_active = False
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            result.deactivated.append(user.username)
            audit.record(
                db,
                "user.deactivated",
                entity="user",
                entity_id=user.id,
                details={"via": "directory_sync", "days": get_settings().ldap_inactive_days},
            )
    audit.record(
        db,
        "directory.synced",
        details={
            "members": result.members,
            "marked": len(result.marked),
            "returned": len(result.returned),
            "deactivated": len(result.deactivated),
        },
    )
    db.commit()
    return result


def start_background_sync(session_factory) -> None:  # noqa: ANN001
    """Abgleich beim Start und danach alle `LH_LDAP_SYNC_HOURS` Stunden."""
    from app.auth.directory import DirectoryError

    hours = get_settings().ldap_sync_hours

    def loop() -> None:
        stop = threading.Event()
        while True:
            try:
                with session_factory() as db:
                    done = sync(db)
                log.info(
                    "AD-Abgleich: %s Mitglieder, %s markiert, %s gesperrt",
                    done.members,
                    len(done.marked),
                    len(done.deactivated),
                )
            except DirectoryError as exc:
                log.warning("AD-Abgleich nicht möglich: %s", exc.code)
            except Exception:  # noqa: BLE001 – der Abgleich darf die API nie beenden
                log.exception("AD-Abgleich fehlgeschlagen")
            stop.wait(hours * 3600)

    threading.Thread(target=loop, name="ad-sync", daemon=True).start()
