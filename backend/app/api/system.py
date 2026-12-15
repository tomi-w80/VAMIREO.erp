"""Sys → System: Einstellungen mit den VAMIREO-Anwendungen und Audit-Protokoll.

- VAMIREO-Anwendungen (HL-405, TA-Q01–Q04): Liste mit Name, Adresse und Reihenfolge; ein Link
  erscheint nur mit Adresse, nur ``https://`` (außerhalb des Echtbetriebs auch
  ``http://localhost``). Es werden keine Anmeldedaten oder Kennungen übergeben.
- Audit-Protokoll (TA §5.1): Anzeige und Filter. Das Protokoll enthält nur Metadaten (SEC-003).

Beides sind Sys-Punkte der Systemadministration (HL-404); jede Änderung wird protokolliert
(TA-S03).
"""

import json
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.api.admin import SystemAdmin
from app.auth.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.files import organization as ORG
from app.models import AuditEvent, User

router = APIRouter(tags=["System"])

APPS_SETTING = "vamireo_apps"
MAX_APPS = 20
#: Startwerte: Namen ohne Adresse – erscheinen erst mit eingetragener Adresse (TA-Q03)
DEFAULT_APPS = (
    {"name": "VAMIREO.doku", "url": ""},
    {"name": "VAMIREO.project", "url": ""},
    {"name": "VAMIREO.recruiting", "url": ""},
)
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


# ------------------------------------------------------------------ VAMIREO-Anwendungen


class AppLink(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    #: leer = Link wird nicht angezeigt
    url: str = Field(default="", max_length=500)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Bitte einen Namen angeben.")
        return value

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        value = value.strip()
        if value:
            check_app_url(value)
        return value


class AppLinksIn(BaseModel):
    #: Reihenfolge der Liste = Reihenfolge in der Navigation
    apps: list[AppLink] = Field(max_length=MAX_APPS)

    @model_validator(mode="after")
    def _unique(self) -> "AppLinksIn":
        names = [a.name.casefold() for a in self.apps]
        if len(names) != len(set(names)):
            raise ValueError("Jeder Name darf nur einmal vorkommen.")
        return self


class AppLinksOut(BaseModel):
    apps: list[AppLink]


def check_app_url(value: str) -> None:
    """TA-Q03: nur https://; im Test- und Entwicklungsbetrieb zusätzlich http://localhost."""
    parts = urlsplit(value)
    if parts.username or parts.password:
        raise ValueError("Die Adresse darf keine Anmeldedaten enthalten.")
    if not parts.hostname or any(c.isspace() for c in value):
        raise ValueError("Bitte eine vollständige Adresse angeben, z. B. https://vamireo.example.")
    if parts.scheme == "https":
        return
    local = parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS
    if local and get_settings().environment != "production":
        return
    raise ValueError("Nur Adressen mit https:// sind erlaubt.")


def load_apps(db: Session) -> list[dict]:
    raw = ORG.get(db, APPS_SETTING)
    if raw is None:
        return [dict(a) for a in DEFAULT_APPS]
    try:
        data = json.loads(raw)
        return [AppLink(**a).model_dump() for a in data]
    except (ValueError, TypeError):
        return []


@router.get(
    "/settings/apps",
    response_model=AppLinksOut,
    summary="Links zu anderen VAMIREO-Anwendungen (Navigation)",
)
def visible_apps(_: CurrentUser, db: DbSession) -> AppLinksOut:
    """Für alle Angemeldeten: nur Einträge mit Adresse (TA-Q03)."""
    return AppLinksOut(apps=[AppLink(**a) for a in load_apps(db) if a["url"]])


@router.get("/admin/settings/apps", response_model=AppLinksOut, summary="VAMIREO-Anwendungen")
def get_apps(_: SystemAdmin, db: DbSession) -> AppLinksOut:
    return AppLinksOut(apps=[AppLink(**a) for a in load_apps(db)])


@router.put(
    "/admin/settings/apps", response_model=AppLinksOut, summary="VAMIREO-Anwendungen speichern"
)
def set_apps(body: AppLinksIn, actor: SystemAdmin, db: DbSession) -> AppLinksOut:
    before = load_apps(db)
    after = [a.model_dump() for a in body.apps]
    if after != before:
        ORG.put(db, APPS_SETTING, json.dumps(after, ensure_ascii=False), actor.id)
        audit.record(
            db,
            "settings.apps_changed",
            actor_id=actor.id,
            entity="app_settings",
            entity_id=APPS_SETTING,
            details={"before": before, "after": after},
        )
        db.commit()
    return AppLinksOut(apps=body.apps)


# ------------------------------------------------------------------------ Audit-Protokoll


class AuditEntry(BaseModel):
    id: uuid.UUID
    occurred_at: datetime
    actor_id: uuid.UUID | None
    #: Anzeigename; „System“ ohne handelnde Person, „gelöschtes Konto“ bei gelöschten Konten
    actor_name: str
    action: str
    entity: str | None
    entity_id: str | None
    details: dict | None


class AuditPage(BaseModel):
    total: int
    entries: list[AuditEntry]
    #: Alle vorkommenden Aktionen (für die Filterauswahl)
    actions: list[str]


def _day_start(day: date) -> datetime:
    """Tagesbeginn in der Anzeigezeitzone, gespeichert und verglichen wird in UTC."""
    local = datetime.combine(day, time.min, tzinfo=ZoneInfo(get_settings().timezone_display))
    return local.astimezone(UTC)


@router.get("/admin/audit", response_model=AuditPage, summary="Audit-Protokoll")
def audit_log(
    _: SystemAdmin,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=80)] = None,
    actor_id: uuid.UUID | None = None,
    entity: Annotated[str | None, Query(max_length=80)] = None,
    entity_id: Annotated[str | None, Query(max_length=64)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditPage:
    conditions = []
    if action:
        # „auth.“ filtert alle Anmeldeereignisse, „auth.login“ genau dieses
        conditions.append(
            AuditEvent.action.startswith(action)
            if action.endswith(".")
            else AuditEvent.action == action
        )
    if actor_id:
        conditions.append(AuditEvent.actor_id == actor_id)
    if entity:
        conditions.append(AuditEvent.entity == entity)
    if entity_id:
        conditions.append(AuditEvent.entity_id == entity_id)
    if date_from:
        conditions.append(AuditEvent.occurred_at >= _day_start(date_from))
    if date_to:
        conditions.append(AuditEvent.occurred_at < _day_start(date_to + timedelta(days=1)))

    total = db.execute(select(func.count()).select_from(AuditEvent).where(*conditions)).scalar()
    rows = db.execute(
        select(AuditEvent, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .where(*conditions)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    actions = db.execute(select(AuditEvent.action).distinct().order_by(AuditEvent.action))
    return AuditPage(
        total=total or 0,
        entries=[
            AuditEntry(
                id=event.id,
                occurred_at=event.occurred_at,
                actor_id=event.actor_id,
                actor_name=name if name else ("gelöschtes Konto" if event.actor_id else "System"),
                action=event.action,
                entity=event.entity,
                entity_id=event.entity_id,
                details=event.details,
            )
            for event, name in rows
        ],
        actions=list(actions.scalars()),
    )
