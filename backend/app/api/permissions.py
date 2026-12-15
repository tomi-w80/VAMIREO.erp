"""VAMIREO.sys → Rollen & Rechte (Entscheidung Nr. 26, AUTH-009).

Nur die Systemadministration vergibt Rechte, und zwar nur fachliche Rechte an die doku-Rollen
(Sys-Punkt nach TA §5.1, HL-404; Nr. 26 geändert am 12.12.2026). Jede Änderung wird im append-only
Prüfprotokoll festgehalten (wer, wann, was – vorher/nachher als Liste der Änderungen).
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import audit
from app.api.admin import SystemAdmin
from app.auth.deps import DbSession
from app.models import ROLE_LABELS, AuditEvent, RolePermission, User
from app.permissions import (
    BY_KEY,
    CONFIGURABLE_ROLES,
    PERMISSIONS,
    current_grants,
    default_grants,
)

router = APIRouter(prefix="/admin/permissions", tags=["Rollen & Rechte"])

AUDIT_ACTION = "permissions.changed"


class RoleInfo(BaseModel):
    key: str
    label: str


class PermissionInfo(BaseModel):
    key: str
    area: str
    label: str
    assignable: list[str]
    defaults: list[str]
    hint: str | None


class Matrix(BaseModel):
    roles: list[RoleInfo]
    permissions: list[PermissionInfo]
    #: Rolle → vergebene Rechte
    grants: dict[str, list[str]]


class MatrixIn(BaseModel):
    grants: dict[str, list[str]]


class HistoryEntry(BaseModel):
    occurred_at: datetime
    actor_name: str | None
    reset: bool
    added: list[str]
    removed: list[str]


def _matrix(db: Session) -> Matrix:
    grants = current_grants(db)
    return Matrix(
        roles=[RoleInfo(key=r, label=ROLE_LABELS[r]) for r in CONFIGURABLE_ROLES],
        permissions=[
            PermissionInfo(
                key=p.key,
                area=p.area,
                label=p.label,
                assignable=[r for r in CONFIGURABLE_ROLES if r in p.assignable],
                defaults=[r for r in CONFIGURABLE_ROLES if r in p.defaults],
                hint=p.hint,
            )
            for p in PERMISSIONS
        ],
        grants={r: sorted(k for role, k in grants if role == r) for r in CONFIGURABLE_ROLES},
    )


def _apply(db: Session, actor: User, wanted: set[tuple[str, str]], reset: bool) -> Matrix:
    before = current_grants(db)
    added, removed = wanted - before, before - wanted
    if not added and not removed:
        return _matrix(db)
    for role, key in removed:
        db.execute(
            delete(RolePermission).where(
                RolePermission.role == role, RolePermission.permission == key
            )
        )
    db.add_all(RolePermission(role=r, permission=k, granted_by=actor.id) for r, k in added)
    audit.record(
        db,
        AUDIT_ACTION,
        actor_id=actor.id,
        entity="role_permissions",
        details={
            "reset": reset,
            "added": sorted(f"{r}:{k}" for r, k in added),
            "removed": sorted(f"{r}:{k}" for r, k in removed),
        },
    )
    db.commit()
    return _matrix(db)


@router.get("", response_model=Matrix, summary="Rechte je Rolle")
def get_matrix(_: SystemAdmin, db: DbSession) -> Matrix:
    return _matrix(db)


@router.put("", response_model=Matrix, summary="Rechte je Rolle speichern")
def set_matrix(body: MatrixIn, actor: SystemAdmin, db: DbSession) -> Matrix:
    wanted: set[tuple[str, str]] = set()
    for role, keys in body.grants.items():
        if role not in CONFIGURABLE_ROLES:
            raise HTTPException(422, detail=f"Unbekannte Rolle: {role}")
        for key in keys:
            perm = BY_KEY.get(key)
            if perm is None:
                raise HTTPException(422, detail=f"Unbekanntes Recht: {key}")
            if role not in perm.assignable:
                raise HTTPException(
                    422,
                    detail=f"„{perm.label}“ kann der Rolle {ROLE_LABELS[role]} nicht "
                    "gegeben werden.",
                )
            wanted.add((role, key))
    # Rollen, die im Body fehlen, behalten ihre Rechte (Teilaktualisierung)
    wanted |= {(r, k) for r, k in current_grants(db) if r not in body.grants}
    return _apply(db, actor, wanted, reset=False)


@router.post("/reset", response_model=Matrix, summary="Auf Standardrechte zurücksetzen")
def reset_matrix(actor: SystemAdmin, db: DbSession) -> Matrix:
    return _apply(db, actor, default_grants(), reset=True)


@router.get("/history", response_model=list[HistoryEntry], summary="Änderungsverlauf")
def history(_: SystemAdmin, db: DbSession) -> list[HistoryEntry]:
    rows = db.execute(
        select(AuditEvent, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .where(AuditEvent.action == AUDIT_ACTION)
        .order_by(AuditEvent.occurred_at.desc())
        .limit(200)
    ).all()
    return [
        HistoryEntry(
            occurred_at=event.occurred_at,
            actor_name=name,
            reset=bool((event.details or {}).get("reset")),
            added=list((event.details or {}).get("added", [])),
            removed=list((event.details or {}).get("removed", [])),
        )
        for event, name in rows
    ]
