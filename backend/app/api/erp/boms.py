"""Stücklisten mit Versionen, Freigabe und Bedarfsrechnung (BOM-001 … BOM-007, AT-07/08/10).

Entwürfe sind änderbar; freigegebene und veraltete Versionen nie. Änderungen entstehen als neue
Version (Kopie). Stücklisten sind Stammdaten ohne Lagerbezug; Bestände in der Bedarfsrechnung
stammen nur aus den sichtbaren Lagern und nur mit `erp.stock.read`.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import bom as rules
from app.erp import purchase
from app.erp import stock as core
from app.erp.access import visible_warehouses
from app.erp.models import ErpBom, ErpBomLine, ErpItem, ErpUnit
from app.models import User, utcnow
from app.permissions import Perm, has_permission

router = APIRouter(prefix="/boms", tags=["ERP – Stücklisten"])
BomRead = Perm("erp.bom.read")
BomEdit = Perm("erp.bom.edit")
BomApprove = Perm("erp.bom.approve")
STATUS_LABELS = {"draft": "Entwurf", "released": "Freigegeben", "obsolete": "Veraltet"}
MAX_LINES = 500


class LineIn(BaseModel):
    component_id: uuid.UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    #: leer = Einheit der Komponente
    unit_id: uuid.UUID | None = None
    scrap_percent: Decimal = Field(default=Decimal(0), ge=0, lt=100, decimal_places=3)
    note: str | None = Field(default=None, max_length=300)

    _clean = text_fields("note")


class BomIn(BaseModel):
    base_quantity: Decimal = Field(default=Decimal(1), gt=0, max_digits=18, decimal_places=6)
    valid_from: date | None = None
    note: str | None = Field(default=None, max_length=500)
    lines: list[LineIn] = Field(default_factory=list, max_length=MAX_LINES)

    _clean = text_fields("note")


class BomCreate(BomIn):
    item_id: uuid.UUID


class LineOut(BaseModel):
    id: uuid.UUID
    position: int
    component_id: uuid.UUID
    item_number: str
    name1: str
    name2: str | None
    item_type: str
    quantity: Num
    unit_id: uuid.UUID
    unit: str
    #: Einheit der Komponente (Bestand)
    item_unit: str
    scrap_percent: Num
    note: str | None
    #: Komponente hat selbst eine freigegebene Stückliste
    has_bom: bool


class BomSummary(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_number: str
    name1: str
    name2: str | None
    item_unit: str
    version: int
    status: str
    status_label: str
    base_quantity: Num
    valid_from: date | None
    line_count: int
    released_at: str | None


class BomDetail(BomSummary):
    note: str | None
    lines: list[LineOut]
    #: andere Versionen desselben Artikels
    versions: list[BomSummary]
    can_edit: bool
    can_approve: bool


def _units(db: Session) -> dict[uuid.UUID, ErpUnit]:
    return {u.id: u for u in db.execute(select(ErpUnit)).scalars()}


def _summary(db: Session, bom: ErpBom, units: dict[uuid.UUID, ErpUnit]) -> BomSummary:
    item = db.get(ErpItem, bom.item_id)
    count = db.execute(
        select(func.count()).select_from(ErpBomLine).where(ErpBomLine.bom_id == bom.id)
    ).scalar_one()
    return BomSummary(
        id=bom.id,
        item_id=item.id,
        item_number=item.item_number,
        name1=item.name1,
        name2=item.name2,
        item_unit=units[item.unit_id].code,
        version=bom.version,
        status=bom.status,
        status_label=STATUS_LABELS[bom.status],
        base_quantity=bom.base_quantity,
        valid_from=bom.valid_from,
        line_count=count,
        released_at=bom.released_at.isoformat() if bom.released_at else None,
    )


def _detail(db: Session, user: User, bom: ErpBom) -> BomDetail:
    units = _units(db)
    lines = []
    for line in db.execute(
        select(ErpBomLine).where(ErpBomLine.bom_id == bom.id).order_by(ErpBomLine.position)
    ).scalars():
        comp = db.get(ErpItem, line.component_id)
        lines.append(
            LineOut(
                id=line.id,
                position=line.position,
                component_id=comp.id,
                item_number=comp.item_number,
                name1=comp.name1,
                name2=comp.name2,
                item_type=comp.item_type,
                quantity=line.quantity,
                unit_id=line.unit_id,
                unit=units[line.unit_id].code,
                item_unit=units[comp.unit_id].code,
                scrap_percent=line.scrap_percent,
                note=line.note,
                has_bom=rules.released_bom(db, comp.id) is not None,
            )
        )
    others = db.execute(
        select(ErpBom).where(ErpBom.item_id == bom.item_id).order_by(ErpBom.version.desc())
    ).scalars()
    return BomDetail(
        **_summary(db, bom, units).model_dump(),
        note=bom.note,
        lines=lines,
        versions=[_summary(db, b, units) for b in others],
        can_edit=bom.status == "draft" and has_permission(db, user, "erp.bom.edit"),
        can_approve=has_permission(db, user, "erp.bom.approve"),
    )


def _get(db: Session, bom_id: uuid.UUID) -> ErpBom:
    bom = db.get(ErpBom, bom_id)
    if bom is None:
        raise not_found("Stückliste")
    return bom


def _bad(message: str) -> HTTPException:
    return HTTPException(422, detail=message)


def _head(db: Session, item_id: uuid.UUID) -> ErpItem:
    item = db.get(ErpItem, item_id)
    if item is None:
        raise not_found("Artikel")
    if item.item_type not in rules.HEAD_TYPES:
        raise _bad("Stücklisten gibt es nur für Fertigungsteile und Halbfertigteile.")
    return item


def _write_lines(db: Session, bom: ErpBom, head: ErpItem, lines: list[LineIn]) -> None:
    """Zeilen prüfen und ersetzen (nur Entwürfe)."""
    units = _units(db)
    seen: set[uuid.UUID] = set()
    rows = []
    for pos, line in enumerate(lines, start=1):
        comp = db.get(ErpItem, line.component_id)
        if comp is None:
            raise _bad(f"Zeile {pos}: Artikel nicht gefunden.")
        if comp.id == head.id:
            raise _bad(f"Zeile {pos}: Eine Stückliste kann sich nicht selbst enthalten.")
        if comp.id in seen:
            raise _bad(f"Zeile {pos}: {comp.item_number} ist bereits enthalten.")
        seen.add(comp.id)
        unit = units.get(line.unit_id or comp.unit_id)
        if unit is None:
            raise _bad(f"Zeile {pos}: Einheit nicht gefunden.")
        try:
            rules.unit_factor(unit, units[comp.unit_id])
        except rules.BomError as exc:
            raise _bad(f"Zeile {pos}: {exc}") from exc
        rows.append(
            ErpBomLine(
                bom_id=bom.id,
                position=pos * 10,
                component_id=comp.id,
                quantity=line.quantity,
                unit_id=unit.id,
                scrap_percent=line.scrap_percent,
                note=line.note,
            )
        )
    cycle = rules.find_cycle(db, head.id, [r.component_id for r in rows])
    if cycle:
        raise _bad("Kreisbezug: " + " → ".join(cycle))
    for old in db.execute(select(ErpBomLine).where(ErpBomLine.bom_id == bom.id)).scalars():
        db.delete(old)
    db.flush()
    db.add_all(rows)


def _next_version(db: Session, item_id: uuid.UUID) -> int:
    current = db.execute(
        select(func.max(ErpBom.version)).where(ErpBom.item_id == item_id)
    ).scalar_one()
    return (current or 0) + 1


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Die Stückliste wurde gleichzeitig geändert. Bitte neu laden.") from exc


@router.get("", response_model=list[BomSummary], summary="Stücklisten")
def list_boms(  # noqa: PLR0913
    user: BomRead,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100),
    item_id: uuid.UUID | None = None,
    component_id: uuid.UUID | None = None,
    bom_status: Literal["draft", "released", "obsolete", "current"] | None = Query(
        default="current", alias="status"
    ),
) -> list[BomSummary]:
    """`status=current`: je Artikel die freigegebene Version und offene Entwürfe.
    `component_id`: Verwendungsnachweis – wo steckt dieser Artikel drin?"""
    stmt = select(ErpBom).join(ErpItem, ErpItem.id == ErpBom.item_id)
    if item_id:
        stmt = stmt.where(ErpBom.item_id == item_id)
    if component_id:
        stmt = stmt.where(
            ErpBom.id.in_(select(ErpBomLine.bom_id).where(ErpBomLine.component_id == component_id))
        )
    if bom_status == "current":
        stmt = stmt.where(ErpBom.status.in_(("draft", "released")))
    elif bom_status:
        stmt = stmt.where(ErpBom.status == bom_status)
    if q and q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(
            or_(func.lower(ErpItem.item_number).like(like), func.lower(ErpItem.name1).like(like))
        )
    units = _units(db)
    boms = db.execute(stmt.order_by(ErpItem.item_number, ErpBom.version.desc()).limit(500))
    return [_summary(db, b, units) for b in boms.scalars()]


class TreeOut(BaseModel):
    level: int
    item_id: uuid.UUID
    item_number: str
    name1: str
    unit: str
    item_type: str
    required: Num
    from_stock: Num
    to_make: Num
    has_bom: bool
    bom_version: int | None


class SumOut(BaseModel):
    item_id: uuid.UUID
    item_number: str
    name1: str
    unit: str
    item_type: str
    required: Num
    available: Num | None
    from_stock: Num
    shortage: Num | None
    action: str
    has_bom: bool


class ExplosionOut(BaseModel):
    item_id: uuid.UUID
    item_number: str
    name1: str
    quantity: Num
    bom_id: uuid.UUID
    bom_version: int
    use_stock: bool
    stock_known: bool
    tree: list[TreeOut]
    summary: list[SumOut]
    warnings: list[str]

    @classmethod
    def from_result(cls, result: rules.Explosion, head: ErpItem) -> "ExplosionOut":
        return cls(
            item_id=head.id,
            item_number=head.item_number,
            name1=head.name1,
            quantity=result.quantity,
            bom_id=result.bom_id,
            bom_version=result.bom_version,
            use_stock=result.use_stock,
            stock_known=result.stock_known,
            tree=[TreeOut(**vars(r)) for r in result.tree],
            summary=[SumOut(**vars(r)) for r in result.summary],
            warnings=result.warnings,
        )


@router.get(
    "/explode", response_model=ExplosionOut, summary="Bedarfsrechnung (mehrstufige Auflösung)"
)
def explode(  # noqa: PLR0913
    user: BomRead,
    db: DbSession,
    item_id: uuid.UUID,
    quantity: Annotated[Decimal, Query(gt=0, max_digits=18, decimal_places=6)],
    use_stock: bool = True,
    bom_id: uuid.UUID | None = None,
) -> ExplosionOut:
    head = db.get(ErpItem, item_id)
    if head is None:
        raise not_found("Artikel")
    bom = None
    if bom_id:
        bom = _get(db, bom_id)
        if bom.item_id != head.id:
            raise not_found("Stückliste")
    stock_known = has_permission(db, user, "erp.stock.read")
    allowed = visible_warehouses(db, user) if stock_known else set()
    try:
        result = rules.explode(
            db,
            head,
            quantity,
            bom=bom,
            use_stock=use_stock,
            allowed=allowed,
            stock_known=stock_known,
        )
    except rules.BomError as exc:
        raise _bad(str(exc)) from exc
    return ExplosionOut.from_result(result, head)


@router.get("/{bom_id}", response_model=BomDetail, summary="Stückliste")
def get_bom(bom_id: uuid.UUID, user: BomRead, db: DbSession) -> BomDetail:
    return _detail(db, user, _get(db, bom_id))


@router.post("", response_model=BomDetail, status_code=201, summary="Stückliste anlegen")
def create_bom(body: BomCreate, actor: BomEdit, db: DbSession) -> BomDetail:
    head = _head(db, body.item_id)
    bom = ErpBom(
        item_id=head.id,
        version=_next_version(db, head.id),
        status="draft",
        base_quantity=body.base_quantity,
        valid_from=body.valid_from,
        note=body.note,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(bom)
    db.flush()
    _write_lines(db, bom, head, body.lines)
    audit.record(
        db,
        "erp.bom.created",
        actor_id=actor.id,
        entity="erp_bom",
        entity_id=bom.id,
        details={"version": bom.version, "lines": len(body.lines)},
    )
    _commit(db)
    return _detail(db, actor, bom)


@router.put("/{bom_id}", response_model=BomDetail, summary="Entwurf ändern")
def update_bom(bom_id: uuid.UUID, body: BomIn, actor: BomEdit, db: DbSession) -> BomDetail:
    bom = _get(db, bom_id)
    if bom.status != "draft":
        raise conflict("Nur Entwürfe sind änderbar. Bitte eine neue Version anlegen.")
    head = db.get(ErpItem, bom.item_id)
    bom.base_quantity = body.base_quantity
    bom.valid_from = body.valid_from
    bom.note = body.note
    bom.updated_by = actor.id
    _write_lines(db, bom, head, body.lines)
    audit.record(
        db,
        "erp.bom.updated",
        actor_id=actor.id,
        entity="erp_bom",
        entity_id=bom.id,
        details={"lines": len(body.lines)},
    )
    _commit(db)
    return _detail(db, actor, bom)


@router.post(
    "/{bom_id}/copy", response_model=BomDetail, status_code=201, summary="Neue Version als Kopie"
)
def copy_bom(bom_id: uuid.UUID, actor: BomEdit, db: DbSession) -> BomDetail:
    source = _get(db, bom_id)
    bom = ErpBom(
        item_id=source.item_id,
        version=_next_version(db, source.item_id),
        status="draft",
        base_quantity=source.base_quantity,
        note=source.note,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(bom)
    db.flush()
    for line in db.execute(select(ErpBomLine).where(ErpBomLine.bom_id == source.id)).scalars():
        db.add(
            ErpBomLine(
                bom_id=bom.id,
                position=line.position,
                component_id=line.component_id,
                quantity=line.quantity,
                unit_id=line.unit_id,
                scrap_percent=line.scrap_percent,
                note=line.note,
            )
        )
    audit.record(
        db,
        "erp.bom.created",
        actor_id=actor.id,
        entity="erp_bom",
        entity_id=bom.id,
        details={"version": bom.version, "copy_of": str(source.id)},
    )
    _commit(db)
    return _detail(db, actor, bom)


@router.delete("/{bom_id}", status_code=204, summary="Entwurf löschen")
def delete_bom(bom_id: uuid.UUID, actor: BomEdit, db: DbSession) -> Response:
    bom = _get(db, bom_id)
    if bom.status != "draft":
        raise conflict("Nur Entwürfe können gelöscht werden.")
    for line in db.execute(select(ErpBomLine).where(ErpBomLine.bom_id == bom.id)).scalars():
        db.delete(line)
    db.delete(bom)
    audit.record(db, "erp.bom.deleted", actor_id=actor.id, entity="erp_bom", entity_id=bom_id)
    _commit(db)
    return Response(status_code=204)


@router.post("/{bom_id}/release", response_model=BomDetail, summary="Freigeben")
def release_bom(bom_id: uuid.UUID, actor: BomApprove, db: DbSession) -> BomDetail:
    """Prüft Inhalt, Einheiten und Kreisbezug (AT-08). Die bisher freigegebene Version wird
    veraltet – laufende Vorgänge behalten später ihre Kopie (BOM-005)."""
    bom = _get(db, bom_id)
    if bom.status != "draft":
        raise conflict("Nur Entwürfe können freigegeben werden.")
    head = db.get(ErpItem, bom.item_id)
    today = core.today_berlin()
    if head.passive_on(today):
        raise _bad(f"{head.item_number} ist passiv gesetzt.")
    lines = list(db.execute(select(ErpBomLine).where(ErpBomLine.bom_id == bom.id)).scalars())
    if not lines:
        raise _bad("Eine Stückliste ohne Komponenten kann nicht freigegeben werden.")
    units = _units(db)
    for line in lines:
        comp = db.get(ErpItem, line.component_id)
        if comp.passive_on(today):
            raise _bad(f"Komponente {comp.item_number} ist passiv gesetzt.")
        try:
            rules.unit_factor(units[line.unit_id], units[comp.unit_id])
        except rules.BomError as exc:
            raise _bad(f"{comp.item_number}: {exc}") from exc
    cycle = rules.find_cycle(db, head.id, [line.component_id for line in lines])
    if cycle:
        raise _bad("Freigabe nicht möglich – Kreisbezug: " + " → ".join(cycle))
    previous = rules.released_bom(db, head.id)
    if previous is not None:
        previous.status = "obsolete"
        previous.updated_by = actor.id
        db.flush()
    bom.status = "released"
    bom.released_at = utcnow()
    bom.released_by = actor.id
    bom.updated_by = actor.id
    audit.record(
        db,
        "erp.bom.released",
        actor_id=actor.id,
        entity="erp_bom",
        entity_id=bom.id,
        details={
            "version": bom.version,
            "replaces": str(previous.id) if previous else None,
        },
    )
    _commit(db)
    # neue Stückliste ändert die Bedarfsauflösung (0.32.0)
    purchase.check_items_after_commit(db)
    return _detail(db, actor, bom)


@router.post("/{bom_id}/obsolete", response_model=BomDetail, summary="Als veraltet kennzeichnen")
def obsolete_bom(bom_id: uuid.UUID, actor: BomApprove, db: DbSession) -> BomDetail:
    bom = _get(db, bom_id)
    if bom.status != "released":
        raise conflict("Nur freigegebene Stücklisten können veraltet werden.")
    bom.status = "obsolete"
    bom.updated_by = actor.id
    audit.record(db, "erp.bom.obsoleted", actor_id=actor.id, entity="erp_bom", entity_id=bom.id)
    _commit(db)
    return _detail(db, actor, bom)
