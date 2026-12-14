"""Benachrichtigung „VAMIREO.erp wurde aktualisiert“ (ADR 0008, Nr. 36).

Beim Start vergleicht die API ihre Version mit der zuletzt gemeldeten. Hat sie sich geändert,
erhält jeder aktive Benutzer mit Rolle Leitung, Organisations- oder Systemadministration, der
eine E-Mail-Adresse hinterlegt hat, einen Versandauftrag in der E-Mail-Warteschlange (HL-103).
Der Worker-Dienst verschickt ihn mit Wiederholung bei vorübergehenden Fehlern. Die Mail enthält
nur Versionsnummer und Neuerungen – keine Fach- oder Personendaten.
"""

import logging

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import __version__, audit
from app.changelog import releases_between
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.files import organization as ORG
from app.mail import config as mail_config
from app.mail import outbox, smtp, templates
from app.models import AppSetting, MailJob, Role, User, UserRole, utcnow

log = logging.getLogger("lh.mail")

SETTING = "announced_version"
KIND = "version_notice"
#: „Leitung oder höher“ (Entscheidung Nr. 36): Lagerleitung, ERP- und Systemadministration
NOTIFIED_ROLES = (Role.ERP_LEAD.value, Role.ERP_ADMIN.value, Role.SYSTEM_ADMIN.value)


def _notified(db: Session, with_address: bool) -> list[User]:
    has_address = User.email.is_not(None) if with_address else User.email.is_(None)
    return list(
        db.execute(
            select(User)
            .where(
                User.is_active.is_(True),
                has_address,
                User.id.in_(select(UserRole.user_id).where(UserRole.role.in_(NOTIFIED_ROLES))),
            )
            .order_by(User.display_name)
        ).scalars()
    )


def recipients(db: Session) -> list[User]:
    return _notified(db, with_address=True)


def without_address(db: Session) -> list[User]:
    """Konten, die informiert würden, aber keine Adresse hinterlegt haben."""
    return _notified(db, with_address=False)


#: Schalter in Sys → Einstellungen (TA-M07): "0" = keine Update-Mitteilung
ENABLED_SETTING = "version_notice_enabled"


def notices_enabled(db: Session) -> bool:
    return ORG.get(db, ENABLED_SETTING) != "0"


def compose(
    db: Session, name: str, previous: str | None, current: str, organization: str | None
) -> tuple[str, str]:
    blocks = []
    for release in releases_between(previous, current):
        lines = [f"Neu in Version {release.version} – {release.title}:"]
        lines += [f"  - {change}" for change in release.changes]
        blocks.append("\n".join(lines))
    values = {
        "name": name,
        "einrichtung_zusatz": f" ({organization})" if organization else "",
        "version": current,
        "bisher_zusatz": f" (bisher {previous})" if previous else "",
        "aenderungen": "\n\n".join(blocks),
        "adresse_link": get_settings().public_url,
    }
    return templates.render(db, "version_notice", values)


def _claim(db: Session, previous: str | None) -> bool:
    """Merkt die neue Version, bevor verschickt wird – höchstens ein Versand je Version,
    auch wenn mehrere API-Prozesse gleichzeitig starten oder der Versand abbricht."""
    try:
        if previous is None and db.get(AppSetting, SETTING) is None:
            db.add(AppSetting(key=SETTING, value=__version__, updated_at=utcnow()))
            db.commit()
            return True
        done = db.execute(
            update(AppSetting)
            .where(AppSetting.key == SETTING, AppSetting.value == previous)
            .values(value=__version__, updated_at=utcnow())
        )
        db.commit()
        return done.rowcount == 1
    except IntegrityError:  # ein anderer Prozess war schneller
        db.rollback()
        return False


def announce(db: Session) -> dict[str, object]:
    """Meldet eine neue Version genau einmal. Liefert, was geschehen ist (für Tests/Protokoll)."""
    previous = ORG.get(db, SETTING)
    if previous == __version__:
        return {"announced": False, "reason": "unchanged"}
    if not _claim(db, previous):
        return {"announced": False, "reason": "claimed"}

    queued = 0
    mail_on = smtp.enabled(mail_config.load(db))
    wanted = notices_enabled(db)
    if mail_on and wanted:
        for user in recipients(db):
            if outbox.queue(
                db,
                KIND,
                user.id,
                dedupe_key=f"{KIND}:{__version__}:{user.id}",
                meta={"version": __version__, "previous": previous},
            ):
                queued += 1

    audit.record(
        db,
        "version.announced",
        details={
            "version": __version__,
            "previous": previous,
            "mail": mail_on,
            "notice": wanted,
            "queued": queued,
        },
    )
    db.commit()
    return {"announced": True, "previous": previous, "queued": queued}


def _stale(db: Session, job: MailJob, user: User) -> str | None:
    """Kein Versand, wenn das Konto inaktiv ist oder nicht mehr benachrichtigt wird."""
    if not user.is_active:
        return "no_access"
    if not user.role_names & set(NOTIFIED_ROLES):
        return "not_recipient"
    return None


def _compose(db: Session, job: MailJob, user: User) -> tuple[str, str]:
    return compose(
        db,
        user.display_name,
        job.meta.get("previous"),
        job.meta.get("version", __version__),
        ORG.get(db, ORG.ORG_NAME),
    )


outbox.register(KIND, outbox.Kind(compose=_compose, stale=_stale))


def announce_in_background() -> None:
    """Beim Start der API aufgerufen – darf den Start nie verzögern oder verhindern."""
    try:
        with get_sessionmaker()() as db:
            result = announce(db)
        if result.get("announced"):
            log.info("version gemeldet version=%s auftraege=%s", __version__, result.get("queued"))
    except Exception:  # noqa: BLE001 – ein Fehler hier darf die Anwendung nicht stoppen
        log.exception("versionshinweis fehlgeschlagen")
