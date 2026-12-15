"""Röster und Röstprotokoll (0.33.0, CH-ROE-001/002, ROAST-001/004, Nr. 58).

Röster pflegt die ERP-Administration („Kataloge pflegen“); lesen dürfen alle mit
„Fertigungsaufträge ansehen“. Das Röstprotokoll zeigt je Röstvorgang Einsatz, Ausbringung und
Einbrand – als Liste, CSV und PDF. Stornierte Röstmeldungen zählen nicht.
"""

import csv
import io
import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import stock as core
from app.erp.models import (
    ErpBatch,
    ErpItem,
    ErpMachine,
    ErpProductionOrder,
    ErpProductionReport,
    ErpStockMovementLine,
)
from app.files import organization as ORG
from app.models import User
from app.permissions import Perm
from app.reports import erp_pdf
from app.reports import pdf as PDF

router = APIRouter(tags=["ERP – Rösten"])
Read = Perm("erp.production.read", "erp.catalogs.manage")
Manage = Perm("erp.catalogs.manage")
ProductionRead = Perm("erp.production.read")


class MachineIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    capacity_kg: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    is_active: bool = True

    _clean = text_fields("name")


class MachineOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    capacity_kg: Num
    is_active: bool


def _out(m: ErpMachine) -> MachineOut:
    return MachineOut(
        id=m.id, name=m.name, kind=m.kind, capacity_kg=m.capacity_kg, is_active=m.is_active
    )


@router.get("/machines", response_model=list[MachineOut], summary="Röster")
def list_machines(user: Read, db: DbSession) -> list[MachineOut]:
    rows = db.execute(select(ErpMachine).order_by(ErpMachine.name)).scalars()
    return [_out(m) for m in rows]


def _save(db: Session, actor: User, machine: ErpMachine, action: str) -> MachineOut:
    audit.record(
        db, action, actor_id=actor.id, entity="erp_machine", entity_id=machine.id, details={}
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Ein Röster mit diesem Namen existiert bereits.") from None
    return _out(machine)


@router.post("/machines", response_model=MachineOut, status_code=201, summary="Röster anlegen")
def create_machine(body: MachineIn, actor: Manage, db: DbSession) -> MachineOut:
    machine = ErpMachine(
        name=body.name.strip(),
        kind="roaster",
        capacity_kg=body.capacity_kg,
        is_active=body.is_active,
    )
    db.add(machine)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("Ein Röster mit diesem Namen existiert bereits.") from None
    return _save(db, actor, machine, "erp.machine.created")


@router.put("/machines/{machine_id}", response_model=MachineOut, summary="Röster ändern")
def update_machine(
    machine_id: uuid.UUID, body: MachineIn, actor: Manage, db: DbSession
) -> MachineOut:
    machine = db.get(ErpMachine, machine_id)
    if machine is None:
        raise not_found("Röster")
    machine.name = body.name.strip()
    machine.capacity_kg = body.capacity_kg
    machine.is_active = body.is_active
    return _save(db, actor, machine, "erp.machine.updated")


# ------------------------------------------------------------------ Röstprotokoll


class RoastRow(BaseModel):
    report_id: uuid.UUID
    roasted_at: datetime
    order_id: uuid.UUID
    order_number: str
    item_number: str
    item_name: str
    machine: str | None
    raw_batches: list[str]
    batch_id: uuid.UUID | None
    batch_number: str | None
    input_kg: Num
    output_kg: Num
    scrap_kg: Num
    roast_loss_kg: Num
    roast_loss_percent: Num
    target_percent: Num | None
    warning: str | None
    reported_by: str | None


class RoastLog(BaseModel):
    rows: list[RoastRow]
    count: int
    input_kg: Num
    output_kg: Num
    loss_kg: Num
    #: gewichteter Durchschnitt = Summe Einbrand / Summe Einsatz
    loss_percent: Num | None
    warnings: int


def _day_range(date_from: date | None, date_to: date | None) -> tuple[datetime, datetime]:
    start = datetime.combine(date_from or date(2000, 1, 1), time.min, tzinfo=core.BERLIN)
    end = datetime.combine(date_to or date(2999, 12, 31), time.max, tzinfo=core.BERLIN)
    return start.astimezone(UTC), end.astimezone(UTC)


def _log(  # noqa: PLR0913
    db: Session,
    date_from: date | None,
    date_to: date | None,
    item_id: uuid.UUID | None,
    machine_id: uuid.UUID | None,
    warnings_only: bool,
) -> RoastLog:
    start, end = _day_range(date_from, date_to)
    stmt = (
        select(ErpProductionReport, ErpProductionOrder, ErpItem)
        .join(ErpProductionOrder, ErpProductionOrder.id == ErpProductionReport.order_id)
        .join(ErpItem, ErpItem.id == ErpProductionOrder.item_id)
        .where(
            ErpProductionReport.input_kg.is_not(None),
            ErpProductionReport.reversal_movement_id.is_(None),
            ErpProductionReport.roasted_at >= start,
            ErpProductionReport.roasted_at <= end,
        )
        .order_by(ErpProductionReport.roasted_at.desc())
    )
    if item_id:
        stmt = stmt.where(ErpProductionOrder.item_id == item_id)
    if machine_id:
        stmt = stmt.where(ErpProductionReport.machine_id == machine_id)
    if warnings_only:
        stmt = stmt.where(ErpProductionReport.roast_warning.is_not(None))
    machines = {m.id: m.name for m in db.execute(select(ErpMachine)).scalars()}
    rows = []
    for entry, order, item in db.execute(stmt.limit(2000)).all():
        raw = [
            b.batch_number
            for b in db.execute(
                select(ErpBatch)
                .join(ErpStockMovementLine, ErpStockMovementLine.batch_id == ErpBatch.id)
                .where(
                    ErpStockMovementLine.movement_id == entry.movement_id,
                    ErpStockMovementLine.quantity < 0,
                )
                .order_by(ErpBatch.batch_number)
            ).scalars()
        ]
        batch = db.get(ErpBatch, entry.batch_id) if entry.batch_id else None
        author = db.get(User, entry.reported_by)
        scrap = entry.input_kg - entry.output_kg - entry.roast_loss_kg
        rows.append(
            RoastRow(
                report_id=entry.id,
                roasted_at=entry.roasted_at,
                order_id=order.id,
                order_number=order.order_number,
                item_number=item.item_number,
                item_name=item.name1,
                machine=machines.get(entry.machine_id),
                raw_batches=list(dict.fromkeys(raw)),
                batch_id=entry.batch_id,
                batch_number=batch.batch_number if batch else None,
                input_kg=entry.input_kg,
                output_kg=entry.output_kg,
                scrap_kg=max(scrap, Decimal(0)),
                roast_loss_kg=entry.roast_loss_kg,
                roast_loss_percent=entry.roast_loss_percent,
                target_percent=item.roast_loss_target,
                warning=entry.roast_warning,
                reported_by=author.display_name if author else None,
            )
        )
    total_in = sum((r.input_kg for r in rows), Decimal(0))
    total_out = sum((r.output_kg for r in rows), Decimal(0))
    loss = sum((r.roast_loss_kg for r in rows), Decimal(0))
    return RoastLog(
        rows=rows,
        count=len(rows),
        input_kg=total_in,
        output_kg=total_out,
        loss_kg=loss,
        loss_percent=(loss / total_in * 100).quantize(Decimal("0.001")) if total_in else None,
        warnings=sum(1 for r in rows if r.warning),
    )


@router.get("/roasting-log", response_model=RoastLog, summary="Röstprotokoll mit Einbrand")
def roasting_log(  # noqa: PLR0913
    user: ProductionRead,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    item_id: uuid.UUID | None = None,
    machine_id: uuid.UUID | None = None,
    warnings_only: Annotated[bool, Query()] = False,
) -> RoastLog:
    return _log(db, date_from, date_to, item_id, machine_id, warnings_only)


def _num(value: Decimal | None) -> str:
    return "" if value is None else erp_pdf.de_num(value)


@router.get("/roasting-log.csv", summary="Röstprotokoll als CSV")
def roasting_csv(  # noqa: PLR0913
    user: ProductionRead,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    item_id: uuid.UUID | None = None,
    machine_id: uuid.UUID | None = None,
    warnings_only: Annotated[bool, Query()] = False,
) -> Response:
    log = _log(db, date_from, date_to, item_id, machine_id, warnings_only)
    buf = io.StringIO()
    out = csv.writer(buf, delimiter=";")
    out.writerow(
        [
            "Röstzeit",
            "Fertigungsauftrag",
            "Artikel",
            "Bezeichnung",
            "Röster",
            "Rohkaffee-Chargen",
            "Röstcharge",
            "Einsatz kg",
            "Röstkaffee kg",
            "Ausschuss kg",
            "Einbrand kg",
            "Einbrand %",
            "Richtwert %",
            "Hinweis",
            "Mitarbeiter",
        ]
    )
    for r in log.rows:
        out.writerow(
            [
                r.roasted_at.astimezone(core.BERLIN).strftime("%d.%m.%Y %H:%M"),
                r.order_number,
                r.item_number,
                r.item_name,
                r.machine or "",
                ", ".join(r.raw_batches),
                r.batch_number or "",
                _num(r.input_kg),
                _num(r.output_kg),
                _num(r.scrap_kg),
                _num(r.roast_loss_kg),
                _num(r.roast_loss_percent),
                _num(r.target_percent),
                r.warning or "",
                r.reported_by or "",
            ]
        )
    audit.record(db, "erp.roasting.exported", actor_id=user.id, details={"rows": log.count})
    db.commit()
    return Response(
        content="﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="roestprotokoll.csv"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/roasting-log.pdf", summary="Röstprotokoll als PDF")
def roasting_pdf(  # noqa: PLR0913
    user: ProductionRead,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    item_id: uuid.UUID | None = None,
    machine_id: uuid.UUID | None = None,
    warnings_only: Annotated[bool, Query()] = False,
) -> Response:
    log = _log(db, date_from, date_to, item_id, machine_id, warnings_only)
    filters = [
        f"Zeitraum: {date_from:%d.%m.%Y} – " if date_from else "Zeitraum: ab Beginn – ",
    ]
    filters[0] += f"{date_to:%d.%m.%Y}" if date_to else "heute"
    if item_id and (item := db.get(ErpItem, item_id)):
        filters.append(f"Artikel: {item.item_number} {item.name1}")
    if machine_id and (machine := db.get(ErpMachine, machine_id)):
        filters.append(f"Röster: {machine.name}")
    if warnings_only:
        filters.append("nur Abweichungen vom Richtwert")
    logo = ORG.logo_path()
    context = PDF.ReportContext(
        org_name=ORG.get(db, ORG.ORG_NAME),
        org_logo=logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        generated_by=user.display_name,
        generated_at=datetime.now(UTC),
        signature_images={},
    )
    content = erp_pdf.render_roasting_log(log, context, filters)
    audit.record(db, "erp.roasting.printed", actor_id=user.id, details={"rows": log.count})
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="roestprotokoll.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
