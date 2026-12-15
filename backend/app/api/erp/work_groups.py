"""Arbeitsgruppen mit Kostenstelle (0.36.0, Nr. 65).

Pflegen darf, wer „Arbeitsgruppen pflegen“ hat (Standard: ERP-Administration). Lesen dürfen alle,
die Artikel oder Fertigungsaufträge sehen – die Gruppen erscheinen dort als Auswahlliste. Die
Kostenstelle ist Text: führende Nullen bleiben erhalten. Eine Gruppe, die an einem Artikel oder
Fertigungsauftrag hängt, wird deaktiviert statt gelöscht.
"""

import re
import uuid

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp.models import ErpItem, ErpProductionOrder, ErpWorkGroup
from app.models import User
from app.permissions import Perm

router = APIRouter(tags=["ERP – Arbeitsgruppen"])
Read = Perm("erp.items.read", "erp.production.read", "erp.workgroups.manage")
Manage = Perm("erp.workgroups.manage")

COST_CENTER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,19}$")
DUPLICATE = "Eine Arbeitsgruppe mit diesem Namen existiert bereits."


def work_group_label(group: ErpWorkGroup | None) -> str | None:
    """Anzeige „Name (Kostenstelle 0815)“ für Artikel, Fertigungsauftrag und PDF."""
    if group is None:
        return None
    if group.cost_center:
        return f"{group.name} (Kostenstelle {group.cost_center})"
    return group.name


class WorkGroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    cost_center: str | None = Field(default=None, max_length=20)
    is_active: bool = True

    _clean = text_fields("name", "cost_center")

    @field_validator("cost_center")
    @classmethod
    def _cost_center(cls, value: str | None) -> str | None:
        if value is not None and not COST_CENTER_RE.match(value):
            raise ValueError("Kostenstelle: Buchstaben, Ziffern, . _ / - (höchstens 20 Zeichen)")
        return value


class WorkGroupOut(BaseModel):
    id: uuid.UUID
    name: str
    cost_center: str | None
    is_active: bool
    #: Anzahl Artikel und Fertigungsaufträge mit dieser Gruppe
    items: int = 0
    production_orders: int = 0


def _usage(db: Session) -> tuple[dict[uuid.UUID, int], dict[uuid.UUID, int]]:
    items = dict(
        db.execute(
            select(ErpItem.work_group_id, func.count())
            .where(ErpItem.work_group_id.is_not(None))
            .group_by(ErpItem.work_group_id)
        ).all()
    )
    orders = dict(
        db.execute(
            select(ErpProductionOrder.work_group_id, func.count())
            .where(ErpProductionOrder.work_group_id.is_not(None))
            .group_by(ErpProductionOrder.work_group_id)
        ).all()
    )
    return items, orders


def _out(db: Session, group: ErpWorkGroup) -> WorkGroupOut:
    items, orders = _usage(db)
    return WorkGroupOut(
        id=group.id,
        name=group.name,
        cost_center=group.cost_center,
        is_active=group.is_active,
        items=items.get(group.id, 0),
        production_orders=orders.get(group.id, 0),
    )


@router.get("/work-groups", response_model=list[WorkGroupOut], summary="Arbeitsgruppen")
def list_work_groups(user: Read, db: DbSession) -> list[WorkGroupOut]:
    items, orders = _usage(db)
    rows = db.execute(select(ErpWorkGroup).order_by(ErpWorkGroup.name)).scalars()
    return [
        WorkGroupOut(
            id=g.id,
            name=g.name,
            cost_center=g.cost_center,
            is_active=g.is_active,
            items=items.get(g.id, 0),
            production_orders=orders.get(g.id, 0),
        )
        for g in rows
    ]


def _save(db: Session, actor: User, group: ErpWorkGroup, action: str) -> WorkGroupOut:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(DUPLICATE) from None
    audit.record(
        db, action, actor_id=actor.id, entity="erp_work_group", entity_id=group.id, details={}
    )
    db.commit()
    return _out(db, group)


@router.post(
    "/work-groups",
    response_model=WorkGroupOut,
    status_code=status.HTTP_201_CREATED,
    summary="Arbeitsgruppe anlegen",
)
def create_work_group(body: WorkGroupIn, actor: Manage, db: DbSession) -> WorkGroupOut:
    group = ErpWorkGroup(name=body.name, cost_center=body.cost_center, is_active=body.is_active)
    db.add(group)
    return _save(db, actor, group, "erp.work_group.created")


def _get(db: Session, group_id: uuid.UUID) -> ErpWorkGroup:
    group = db.get(ErpWorkGroup, group_id)
    if group is None:
        raise not_found("Arbeitsgruppe")
    return group


@router.put("/work-groups/{group_id}", response_model=WorkGroupOut, summary="Arbeitsgruppe ändern")
def update_work_group(
    group_id: uuid.UUID, body: WorkGroupIn, actor: Manage, db: DbSession
) -> WorkGroupOut:
    group = _get(db, group_id)
    group.name = body.name
    group.cost_center = body.cost_center
    group.is_active = body.is_active
    return _save(db, actor, group, "erp.work_group.updated")


@router.delete(
    "/work-groups/{group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Arbeitsgruppe löschen (nur unbenutzt)",
)
def delete_work_group(group_id: uuid.UUID, actor: Manage, db: DbSession) -> Response:
    group = _get(db, group_id)
    items, orders = _usage(db)
    if items.get(group.id) or orders.get(group.id):
        raise conflict(
            "Die Arbeitsgruppe ist Artikeln oder Fertigungsaufträgen zugeordnet und kann nicht "
            "gelöscht werden. Bitte stattdessen deaktivieren."
        )
    db.delete(group)
    audit.record(
        db,
        "erp.work_group.deleted",
        actor_id=actor.id,
        entity="erp_work_group",
        entity_id=group_id,
        details={},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
