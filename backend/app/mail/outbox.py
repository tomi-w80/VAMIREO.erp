"""E-Mail-Warteschlange (Outbox) der Grundausstattung (HL-103).

Übernommen aus dem Versand von VAMIREO.project (ADR 0012 Nr. 6–8) und von Projektbezügen gelöst:

- **Auftrag statt Direktversand:** Ein Versandauftrag (:class:`app.models.MailJob`) enthält nur
  Art, Empfänger-ID und Angaben ohne Personenbezug. Betreff und Text entstehen erst beim Versand.
  Doppelte Aufträge verhindert der ``dedupe_key``.
- **Versand durch den Worker:** Aufträge werden einzeln mit ``FOR UPDATE SKIP LOCKED`` und
  Ablaufzeit übernommen. Vor dem Senden wird „wird gesendet“ festgeschrieben; ein Auftrag, der so
  hängen bleibt, geht „zur Prüfung“ und wird nicht von selbst erneut gesendet.
- **Wiederholung:** Vorübergehende Fehler werden bis zu ``MAX_ATTEMPTS`` Mal mit wachsendem
  Abstand wiederholt.
- Logs nennen nur Auftrags-ID, Art, Status und Fehlerkategorie (SEC-003).

Mails mit Geheimnissen (z. B. ein neues Passwort in der Willkommens-Mail) laufen **nicht** über
die Warteschlange, damit das Geheimnis nie gespeichert wird.
"""

import hashlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.mail import config as mail_config
from app.mail import smtp
from app.mail.config import MailConfig
from app.models import MailJob, User

log = logging.getLogger(__name__)

#: Höchstzahl Versuche und Wartezeiten nach dem 1. bis 4. Fehlversuch
MAX_ATTEMPTS = 5
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15), timedelta(hours=1))
#: Übernahmedauer – länger als die höchste SMTP-Zeitüberschreitung (120 s)
LEASE = timedelta(minutes=10)
#: Aufträge je Lauf
BATCH = 200


@dataclass(frozen=True)
class Kind:
    """Eine Art von Versandauftrag.

    ``compose`` liefert Betreff und Text, ``stale`` einen Grund, nicht (mehr) zu senden, oder
    ``None``. Beide bekommen die Datenbank, den Auftrag und den Empfänger.
    """

    compose: Callable[[Session, MailJob, User], tuple[str, str]]
    stale: Callable[[Session, MailJob, User], str | None]


KINDS: dict[str, Kind] = {}


def register(name: str, kind: Kind) -> None:
    KINDS[name] = kind


def queue(
    db: Session, kind: str, recipient_id: uuid.UUID, dedupe_key: str, meta: dict | None = None
) -> bool:
    """Auftrag in der laufenden Transaktion anlegen, falls ``dedupe_key`` noch frei ist.

    Gibt ``True`` zurück, wenn ein neuer Auftrag entstanden ist.
    """
    if kind not in KINDS:
        raise ValueError(f"unbekannte Auftragsart: {kind}")
    dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
    stmt = (
        dialect.insert(MailJob)
        .values(
            id=uuid.uuid4(),
            kind=kind,
            recipient_id=recipient_id,
            meta=meta or {},
            dedupe_key=dedupe_key,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(MailJob.id)
    )
    return db.execute(stmt).scalar_one_or_none() is not None


@dataclass
class RunResult:
    to_review: int = 0
    done: dict[str, int] = field(default_factory=dict)

    def count(self, status: str) -> None:
        self.done[status] = self.done.get(status, 0) + 1


def recover_stuck(db: Session, now: datetime) -> int:
    """„Wird gesendet“ mit abgelaufener Übernahme: Absturz beim Senden → zur Prüfung."""
    result = db.execute(
        update(MailJob)
        .where(MailJob.status == "sending", MailJob.claimed_until < now)
        .values(status="review", claimed_until=None)
    )
    db.commit()
    if result.rowcount:
        log.warning("Mail: %s Auftrag/Aufträge zur Prüfung gestellt", result.rowcount)
    return result.rowcount


def claim_next(db: Session, now: datetime) -> MailJob | None:
    """Einen fälligen Auftrag atomar übernehmen."""
    job = db.execute(
        select(MailJob)
        .where(
            MailJob.status == "pending",
            MailJob.next_attempt_at <= now,
            or_(MailJob.claimed_until.is_(None), MailJob.claimed_until < now),
        )
        .order_by(MailJob.next_attempt_at, MailJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if job is None:
        db.rollback()
        return None
    job.claimed_until = now + LEASE
    db.commit()
    return job


def _finish(job: MailJob, status: str, now: datetime, reason: str | None = None) -> None:
    job.status, job.reason, job.finished_at, job.claimed_until = status, reason, now, None


def message_id(job: MailJob) -> str:
    """Stabile Message-ID aus dem ``dedupe_key`` (für spätere Duplikaterkennung)."""
    digest = hashlib.sha256(job.dedupe_key.encode()).hexdigest()[:32]
    return f"vamireo-erp-{digest}"


def process(db: Session, job: MailJob, now: datetime, config: MailConfig) -> str:
    """Einen übernommenen Auftrag prüfen und senden. Gibt den neuen Status zurück."""
    kind = KINDS.get(job.kind)
    user = db.get(User, job.recipient_id)
    reason = "gone" if kind is None or user is None else kind.stale(db, job, user)
    if reason is not None:
        _finish(job, "suppressed", now, reason)
        db.commit()
        return job.status
    if not user.email:
        _finish(job, "skipped", now, "no_address")
        db.commit()
        return job.status
    subject, body = kind.compose(db, job, user)
    address = user.email
    # Vor dem Senden festschreiben: Ein Absturz führt zur Prüfung statt zu doppeltem Versand
    job.status = "sending"
    job.attempts += 1
    db.commit()
    try:
        smtp.send(address, subject, body, config=config, message_id=message_id(job))
    except smtp.MailError as exc:
        job.last_error_category, job.last_error_at = exc.code, now
        if exc.code in smtp.TRANSIENT and job.attempts < MAX_ATTEMPTS:
            job.status, job.claimed_until = "pending", None
            job.next_attempt_at = now + BACKOFF[job.attempts - 1]
        else:
            _finish(job, "failed", now)
        db.commit()
        log.warning(
            "Mail %s (%s): Versuch %s – %s, jetzt %s",
            job.id,
            job.kind,
            job.attempts,
            exc.code,
            job.status,
        )
        return job.status
    job.sent_at = now
    _finish(job, "sent", now)
    db.commit()
    return job.status


def run_once(session_factory, now: datetime) -> RunResult:  # noqa: ANN001
    """Ein Worker-Lauf: Hängende prüfen, fällige Aufträge senden."""
    result = RunResult()
    now = now.astimezone(UTC)  # gespeichert und verglichen wird in UTC
    with session_factory() as db:
        config = mail_config.load(db)
        if not smtp.enabled(config):
            return result
        result.to_review = recover_stuck(db, now)
    for _ in range(BATCH):
        with session_factory() as db:
            job = claim_next(db, now)
            if job is None:
                break
            result.count(process(db, job, now, config))
    return result
