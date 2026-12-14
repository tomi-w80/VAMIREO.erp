"""Worker-Dienst: verschickt die Aufträge der E-Mail-Warteschlange (HL-103, ADR 0012 Nr. 8).

Gleiches Image wie die API. Ohne Worker arbeitet VAMIREO.erp normal, die E-Mails warten dann.
"""

import logging
import signal
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_sessionmaker
from app.mail import config as mail_config
from app.mail import outbox, smtp
from app.mail import version_notice as _version_notice  # noqa: F401 – registriert die Art
from app.models import AppSetting

log = logging.getLogger("app.worker")

#: Letzter erfolgreicher Lauf (für die Übersicht in VAMIREO.sys)
SEEN_SETTING = "worker_seen"
#: Lebenszeichen für den Healthcheck des Containers
HEARTBEAT = Path("/tmp/vamireo-worker.alive")  # noqa: S108 – eigenes tmpfs des Containers


def _now() -> datetime:
    return datetime.now(UTC)


def mark_seen(session_factory, now: datetime) -> None:  # noqa: ANN001
    with session_factory() as db:
        row = db.get(AppSetting, SEEN_SETTING) or AppSetting(key=SEEN_SETTING)
        row.value, row.updated_at = now.isoformat(), now
        db.add(row)
        try:
            db.commit()
        except SQLAlchemyError:  # zwei Worker gleichzeitig beim ersten Lauf – unkritisch
            db.rollback()


def tick(session_factory, clock: Callable[[], datetime] = _now) -> outbox.RunResult:  # noqa: ANN001
    now = clock()
    result = outbox.run_once(session_factory, now)
    mark_seen(session_factory, now)
    if result.done or result.to_review:
        log.info("Worker-Lauf: %s zur Prüfung, Aufträge %s", result.to_review, result.done)
    return result


def main(clock: Callable[[], datetime] = _now, stop: threading.Event | None = None) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = stop or threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    with get_sessionmaker()() as db:
        if not smtp.enabled(mail_config.load(db)):
            log.warning(
                "E-Mail-Versand ist aus – der Worker sendet nichts, bis er eingeschaltet ist."
            )
    if not settings.public_url:
        log.warning("LH_PUBLIC_URL ist nicht gesetzt – E-Mails enthalten keinen Link.")
    log.info("Worker gestartet, Takt %s s", settings.worker_interval_s)
    session_factory = get_sessionmaker()
    while not stop.is_set():
        try:
            tick(session_factory, clock)
            HEARTBEAT.touch()
        except Exception:  # noqa: BLE001 – ein Fehler darf den Dienst nicht beenden
            log.exception("Worker-Lauf fehlgeschlagen")
        stop.wait(settings.worker_interval_s)
    log.info("Worker beendet")


if __name__ == "__main__":
    main()
