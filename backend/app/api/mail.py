"""E-Mail-Versand nach TA §8 (ADR 0008, ADR 0018) – nur Systemadministration.

Einstellungen des Mailservers, Testmail, Vorlagen mit Vorschau und Versandprotokoll.
"""

import re
import uuid
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app import __version__, audit, worker
from app.api.admin import SystemAdmin
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.files import organization as ORG
from app.mail import config as mail_config
from app.mail import smtp, templates
from app.mail import version_notice as notice
from app.models import MAIL_STATUSES, MailJob, User, utcnow

router = APIRouter(prefix="/admin/mail", tags=["Verwaltung"])


class MailStatus(BaseModel):
    enabled: bool
    #: "sys" (in VAMIREO.erp gespeichert) oder "env" (aus der Umgebung)
    source: str
    version: str
    announced_version: str | None
    #: Update-Mitteilung eingeschaltet (TA-M07)
    version_notice: bool
    #: Leitung/Administration mit bzw. ohne hinterlegte Adresse (nur Anzahl)
    recipients: int
    without_address: int
    own_address: bool


@router.get("", response_model=MailStatus, summary="Status des E-Mail-Versands")
def mail_status(actor: SystemAdmin, db: DbSession) -> MailStatus:
    config = mail_config.load(db)
    return MailStatus(
        enabled=smtp.enabled(config),
        source=config.source,
        version=__version__,
        announced_version=ORG.get(db, notice.SETTING),
        version_notice=notice.notices_enabled(db),
        recipients=len(notice.recipients(db)),
        without_address=len(notice.without_address(db)),
        own_address=bool(actor.email),
    )


# ------------------------------------------- Einstellungen des Mailservers (TA-M01)


class MailSettingsOut(BaseModel):
    source: str
    active: bool
    host: str
    port: int
    security: Literal["starttls", "ssl", "none"]
    tls_name: str
    tls_verify: bool
    ca_pem: str
    user: str
    #: ein Passwort ist hinterlegt (der Wert wird nie ausgegeben)
    has_password: bool
    password_unreadable: bool
    timeout_s: int
    from_address: str
    from_name: str
    reply_to: str


class MailSettingsIn(BaseModel):
    active: bool
    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    security: Literal["starttls", "ssl", "none"] = "starttls"
    tls_name: str = Field(default="", max_length=255)
    tls_verify: bool = True
    ca_pem: str = Field(default="", max_length=20_000)
    user: str = Field(default="", max_length=255)
    #: ``None`` = bisheriges Passwort behalten
    password: str | None = Field(default=None, max_length=500)
    clear_password: bool = False
    timeout_s: int = Field(default=15, ge=2, le=120)
    from_address: str = Field(default="", max_length=255)
    from_name: str = Field(default="", max_length=100)
    reply_to: str = Field(default="", max_length=255)

    @field_validator("host", "tls_name", "user", "from_address", "from_name", "reply_to")
    @classmethod
    def _single_line(cls, value: str) -> str:
        if "\n" in value or "\r" in value:
            raise ValueError("Bitte ohne Zeilenumbruch.")
        return value.strip()

    @field_validator("from_address", "reply_to")
    @classmethod
    def _address(cls, value: str) -> str:
        if value and not _ADDRESS.fullmatch(value):
            raise ValueError("Bitte eine gültige E-Mail-Adresse angeben.")
        return value


_ADDRESS = re.compile(r"[^@\s<>\"]+@[^@\s<>\"]+\.[^@\s<>\"]+")


def _settings_out(config: mail_config.MailConfig) -> MailSettingsOut:
    return MailSettingsOut(
        source=config.source,
        active=config.transport != "disabled",
        host=config.host,
        port=config.port,
        security=config.security,
        tls_name=config.tls_name,
        tls_verify=config.tls_verify,
        ca_pem=config.ca_pem,
        user=config.user,
        has_password=bool(config.password) or config.password_unreadable,
        password_unreadable=config.password_unreadable,
        timeout_s=config.timeout_s,
        from_address=config.from_address,
        from_name=config.from_name,
        reply_to=config.reply_to,
    )


@router.get("/settings", response_model=MailSettingsOut, summary="Einstellungen des Mailservers")
def get_mail_settings(_: SystemAdmin, db: DbSession) -> MailSettingsOut:
    config = mail_config.load(db)
    if config.transport == "memory":  # nur Tests: wie gespeichert bzw. aus der Umgebung zeigen
        config = replace(config, transport="smtp" if config.host else "disabled")
    return _settings_out(config)


@router.put("/settings", response_model=MailSettingsOut, summary="Mailserver einstellen")
def put_mail_settings(body: MailSettingsIn, actor: SystemAdmin, db: DbSession) -> MailSettingsOut:
    before = mail_config.load(db)
    if body.clear_password:
        password = ""
    elif body.password:
        password = body.password
    else:  # behalten – auch ein bisher nur in der Umgebung hinterlegtes Passwort
        password = "" if before.password_unreadable else before.password
    config = mail_config.MailConfig(
        transport="smtp" if body.active else "disabled",
        source="sys",
        host=body.host,
        port=body.port,
        security=body.security,
        tls_name=body.tls_name,
        tls_verify=body.tls_verify,
        ca_pem=body.ca_pem.strip(),
        user=body.user,
        password=password,
        timeout_s=body.timeout_s,
        from_address=body.from_address,
        from_name=body.from_name,
        reply_to=body.reply_to,
    )
    problem = mail_config.check(config)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)
    mail_config.save(db, config, actor.id)
    changed = sorted(
        name for name in _SETTING_FIELDS if getattr(before, name) != getattr(config, name)
    )
    if before.source != "sys":
        changed.append("source")
    audit.record(
        db,
        "mail.settings_changed",
        actor_id=actor.id,
        entity="app_settings",
        entity_id=mail_config.SETTING,
        # Nur Feldnamen und der Schalter – keine Zugangsdaten
        details={"fields": changed, "active": body.active},
    )
    db.commit()
    return get_mail_settings(actor, db)


_SETTING_FIELDS = (
    "transport",
    "host",
    "port",
    "security",
    "tls_name",
    "tls_verify",
    "ca_pem",
    "user",
    "password",
    "timeout_s",
    "from_address",
    "from_name",
    "reply_to",
)


class TestMailIn(BaseModel):
    #: Empfänger; leer = eigene, im Profil hinterlegte Adresse
    to: str | None = Field(default=None, max_length=255)


@router.post("/test", status_code=status.HTTP_204_NO_CONTENT, summary="Testmail senden")
def send_test(actor: SystemAdmin, db: DbSession, body: TestMailIn | None = None) -> None:
    """Testmail an eine frei eingegebene Adresse oder an die eigene (TA-M02)."""
    config = mail_config.load(db)
    if not smtp.enabled(config):
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Der E-Mail-Versand ist ausgeschaltet."
        )
    to = (body.to or "").strip() if body else ""
    if to and not _ADDRESS.fullmatch(to):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Bitte eine gültige E-Mail-Adresse angeben.",
        )
    if not to:
        if not actor.email:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="Bitte eine Adresse eingeben oder im eigenen Profil eine hinterlegen.",
            )
        to = actor.email
    subject, text = templates.render(
        db, "test", {"name": actor.display_name, "version": __version__}
    )
    own = to == actor.email
    try:
        smtp.send(to, subject, text, config=config, automatic=False)
    except smtp.MailError as exc:
        audit.record(
            db, "mail.test", actor_id=actor.id, details={"ok": False, "code": exc.code, "own": own}
        )
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=smtp.reason(exc.code)) from None
    audit.record(db, "mail.test", actor_id=actor.id, details={"ok": True, "own": own})
    db.commit()


# ------------------------------------------- Vorlagen (TA-M05)


class PlaceholderOut(BaseModel):
    name: str
    description: str
    required: bool


class TemplateOut(BaseModel):
    key: str
    label: str
    description: str
    subject: str
    body: str
    default_subject: str
    default_body: str
    customized: bool
    placeholders: list[PlaceholderOut]


class TemplateIn(BaseModel):
    subject: str = Field(max_length=templates.MAX_SUBJECT)
    body: str = Field(max_length=templates.MAX_BODY)


class PreviewOut(BaseModel):
    subject: str
    body: str


def _template(key: str) -> templates.Template:
    template = templates.TEMPLATES.get(key)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Vorlage nicht gefunden.")
    return template


def _template_out(db: DbSession, template: templates.Template) -> TemplateOut:
    subject, text, customized = templates.current(db, template.key)
    return TemplateOut(
        key=template.key,
        label=template.label,
        description=template.description,
        subject=subject,
        body=text,
        default_subject=template.subject,
        default_body=template.body,
        customized=customized,
        placeholders=[
            PlaceholderOut(name=p.name, description=p.description, required=p.required)
            for p in template.placeholders
        ],
    )


@router.get("/templates", response_model=list[TemplateOut], summary="E-Mail-Vorlagen")
def list_templates(_: SystemAdmin, db: DbSession) -> list[TemplateOut]:
    return [_template_out(db, t) for t in templates.TEMPLATES.values()]


@router.put("/templates/{key}", response_model=TemplateOut, summary="Vorlage ändern")
def put_template(key: str, body: TemplateIn, actor: SystemAdmin, db: DbSession) -> TemplateOut:
    template = _template(key)
    try:
        templates.save(db, key, body.subject, body.body, actor.id)
    except templates.TemplateError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    audit.record(
        db, "mail.template_changed", actor_id=actor.id, entity="mail_template", entity_id=key
    )
    db.commit()
    return _template_out(db, template)


@router.delete("/templates/{key}", response_model=TemplateOut, summary="Standardtext verwenden")
def reset_template(key: str, actor: SystemAdmin, db: DbSession) -> TemplateOut:
    template = _template(key)
    templates.reset(db, key, actor.id)
    audit.record(
        db, "mail.template_reset", actor_id=actor.id, entity="mail_template", entity_id=key
    )
    db.commit()
    return _template_out(db, template)


@router.post("/templates/{key}/preview", response_model=PreviewOut, summary="Vorschau")
def preview_template(key: str, body: TemplateIn, _: SystemAdmin) -> PreviewOut:
    """Vorschau mit Beispielwerten – ohne Speichern und ohne Versand."""
    _template(key)
    try:
        templates.validate(key, body.subject, body.body)
    except templates.TemplateError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    subject, text = templates.fill(body.subject, body.body, templates.sample_values(key))
    return PreviewOut(subject=subject, body=text)


# ------------------------------------------- E-Mail-Warteschlange (HL-103)


class MailJobOut(BaseModel):
    """Versandprotokoll (TA-M06): Empfänger, Art, Zeitpunkte, Status – kein Inhalt."""

    id: uuid.UUID
    kind: str
    #: Bezeichnung der Vorlage
    kind_label: str
    recipient_name: str | None
    recipient_email: str | None
    status: str
    reason: str | None
    attempts: int
    created_at: datetime
    next_attempt_at: datetime | None
    sent_at: datetime | None
    finished_at: datetime | None
    last_error_category: str | None
    last_error_at: datetime | None
    #: verständliche Erklärung der Fehlerkategorie
    error_text: str | None


class MailOverview(BaseModel):
    enabled: bool
    #: letzter Lauf des Worker-Dienstes (None = noch nie)
    worker_seen: datetime | None
    counts: dict[str, int]
    total: int
    items: list[MailJobOut]


def _job_out(job: MailJob, recipient: User | None) -> MailJobOut:
    template = templates.TEMPLATES.get(job.kind)
    return MailJobOut(
        id=job.id,
        kind=job.kind,
        kind_label=template.label if template else job.kind,
        recipient_name=recipient.display_name if recipient else None,
        recipient_email=recipient.email if recipient else None,
        status=job.status,
        reason=job.reason,
        attempts=job.attempts,
        created_at=job.created_at,
        next_attempt_at=job.next_attempt_at if job.status == "pending" else None,
        sent_at=job.sent_at,
        finished_at=job.finished_at,
        last_error_category=job.last_error_category,
        last_error_at=job.last_error_at,
        error_text=smtp.reason(job.last_error_category) if job.last_error_category else None,
    )


@router.get("/jobs", response_model=MailOverview, summary="E-Mail-Warteschlange")
def mail_jobs(
    actor: SystemAdmin,
    db: DbSession,
    status_filter: str | None = Query(default=None, alias="status"),
    kind: str | None = Query(default=None, max_length=20),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MailOverview:
    if status_filter is not None and status_filter not in MAIL_STATUSES:
        raise HTTPException(422, detail="Unbekannter Status.")
    counts = dict(db.execute(select(MailJob.status, func.count()).group_by(MailJob.status)).all())
    stmt = select(MailJob)
    if status_filter:
        stmt = stmt.where(MailJob.status == status_filter)
    if kind:
        stmt = stmt.where(MailJob.kind == kind)
    zone = ZoneInfo(get_settings().timezone_display)
    if date_from:
        start = datetime.combine(date_from, time.min, zone)
        stmt = stmt.where(MailJob.created_at >= start)
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min, zone)
        stmt = stmt.where(MailJob.created_at < end)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    jobs = list(
        db.execute(
            stmt.order_by(MailJob.created_at.desc(), MailJob.id).limit(limit).offset(offset)
        ).scalars()
    )
    users = {
        u.id: u
        for u in db.execute(
            select(User).where(User.id.in_({j.recipient_id for j in jobs}))
        ).scalars()
    }
    seen = ORG.get(db, worker.SEEN_SETTING)
    return MailOverview(
        enabled=smtp.enabled(mail_config.load(db)),
        worker_seen=datetime.fromisoformat(seen) if seen else None,
        counts=counts,
        total=total,
        items=[_job_out(job, users.get(job.recipient_id)) for job in jobs],
    )


def _decide(db: DbSession, job_id: uuid.UUID) -> MailJob:
    job = db.execute(
        select(MailJob).where(MailJob.id == job_id).with_for_update()
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Versandauftrag nicht gefunden.")
    if job.status not in ("review", "failed"):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Nur Aufträge „zur Prüfung“ oder „fehlgeschlagen“ lassen sich entscheiden.",
        )
    return job


@router.post("/jobs/{job_id}/retry", response_model=MailJobOut, summary="Erneut senden")
def retry_job(job_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> MailJobOut:
    """Erneut senden. Vor dem Versand prüft der Worker erneut, ob der Auftrag noch passt."""
    job = _decide(db, job_id)
    previous = job.status
    job.status, job.attempts, job.reason = "pending", 0, None
    job.next_attempt_at, job.claimed_until, job.finished_at = utcnow(), None, None
    audit.record(
        db,
        "mail_job.retried",
        actor_id=actor.id,
        entity="mail_job",
        entity_id=job.id,
        details={"from": previous},
    )
    db.commit()
    return _job_out(job, db.get(User, job.recipient_id))


@router.post("/jobs/{job_id}/discard", response_model=MailJobOut, summary="Verwerfen")
def discard_job(job_id: uuid.UUID, actor: SystemAdmin, db: DbSession) -> MailJobOut:
    job = _decide(db, job_id)
    previous = job.status
    job.status, job.finished_at, job.claimed_until = "discarded", utcnow(), None
    audit.record(
        db,
        "mail_job.discarded",
        actor_id=actor.id,
        entity="mail_job",
        entity_id=job.id,
        details={"from": previous},
    )
    db.commit()
    return _job_out(job, db.get(User, job.recipient_id))


# ------------------------------------------- Update-Mitteilung ein/aus (TA-M07)


class VersionNoticeIn(BaseModel):
    enabled: bool


@router.put("/version-notice", response_model=MailStatus, summary="Update-Mitteilung schalten")
def put_version_notice(body: VersionNoticeIn, actor: SystemAdmin, db: DbSession) -> MailStatus:
    ORG.put(db, notice.ENABLED_SETTING, None if body.enabled else "0", actor.id)
    audit.record(db, "mail.version_notice", actor_id=actor.id, details={"enabled": body.enabled})
    db.commit()
    return mail_status(actor, db)
