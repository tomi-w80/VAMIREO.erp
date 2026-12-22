"""Inventur (0.4.0, Nr. 85; INV-001 … INV-010, AT-14 … AT-17, AT-21).

Lesen mit „Bestände ansehen“, Anlegen/Zählen mit „Inventur durchführen“, Nachzählung,
Freigabe und Buchung mit „Inventur freigeben“. Alles nur für sichtbare Lager (AUTH-ERP-004);
Inventuren mit fremden Lagern sind nicht auffindbar (404).
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import batches as batch_core
from app.erp import inventory as core
from app.erp.access import visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpInventory,
    ErpInventoryLine,
    ErpInventoryWarehouse,
    ErpItem,
    ErpItemGroup,
    ErpUnit,
    ErpWarehouse,
)
from app.files import organization as ORG
from app.models import User
from app.permissions import Perm, has_permission
from app.reports import erp_pdf
from app.reports import pdf as PDF

router = APIRouter(prefix="/inventories", tags=["ERP – Inventur"])
Read = Perm("erp.stock.read")
Count = Perm("erp.inventory.count")
Release = Perm("erp.inventory.release")
CatalogsManage = Perm("erp.catalogs.manage")
NO_STORE = {"Cache-Control": "private, no-store"}


def _fail(err: core.InventoryError) -> HTTPException:
    return HTTPException(err.status, detail=str(err))


# ------------------------------------------------------------------ Modelle


class Settings(BaseModel):
    threshold_percent: Num = Field(ge=0, le=100)
    #: Kommentar bei auffälligen Abweichungen Pflicht (0.8.1); fehlt er beim Ändern, bleibt er
    comment_required: bool | None = None


class HeaderIn(BaseModel):
    kind: Literal["full", "partial", "initial"]
    count_date: date
    warehouse_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    group_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    responsible: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)

    _clean = text_fields("responsible", "note")


class Ref(BaseModel):
    id: uuid.UUID
    code: str | None = None
    name: str


class InventoryOut(BaseModel):
    id: uuid.UUID
    number: str
    kind: str
    kind_label: str
    status: str
    status_label: str
    count_date: date
    responsible: str | None
    note: str | None
    warehouses: list[Ref]
    groups: list[Ref]
    threshold_percent: Num | None
    #: Einstellung „Kommentar Pflicht“ – gilt sofort, auch für laufende Inventuren
    comment_required: bool
    lines_total: int
    lines_counted: int
    lines_found: int
    lines_diff: int
    lines_recount: int
    created_at: datetime
    started_at: datetime | None
    submitted_at: datetime | None
    booked_at: datetime | None
    booked_by: str | None
    cancelled_at: datetime | None
    has_report: bool
    report_sha256: str | None
    version: int
    #: Rechte der anfragenden Person für diese Inventur (nur Anzeige – geprüft wird serverseitig)
    may_count: bool
    may_release: bool
    i_counted: bool
    open_points: list[str]


class LineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    item_id: uuid.UUID
    item_number: str
    name: str
    barcode: str | None
    batch_id: uuid.UUID | None
    batch: str | None
    best_before: date | None
    lot_managed: bool
    unit: str
    pack_quantity: Num | None
    pack_unit: str | None
    #: Buchbestand – nur für Personen mit „Inventur freigeben“ oder nach der Buchung
    book_qty: Num | None
    counted_qty: Num | None
    difference: Num | None
    counted_at: datetime | None
    counted_by_me: bool
    comment: str | None
    #: Abweichung ab der Schwelle (markiert); nur für Personen, die den Buchbestand sehen
    notable: bool
    comment_required: bool
    recount: bool
    is_found: bool
    unit_value: Num | None
    version: int


class CountIn(BaseModel):
    quantity: Num | None = Field(default=None, ge=0, le=Decimal("999999999"))
    #: Menge in Verpackungseinheiten (z. B. Sack) – wird mit der Verpackungsmenge umgerechnet
    packs: Num | None = Field(default=None, ge=0, le=Decimal("999999999"))
    comment: str | None = Field(default=None, max_length=500)
    version: int

    _clean = text_fields("comment")


class NewBatchIn(BaseModel):
    batch_number: str | None = Field(default=None, max_length=40)
    best_before: date | None = None
    note: str | None = Field(default=None, max_length=500)

    _clean = text_fields("batch_number", "note")


class FoundIn(BaseModel):
    item_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    new_batch: NewBatchIn | None = None
    quantity: Num | None = Field(default=None, ge=0, le=Decimal("999999999"))
    packs: Num | None = Field(default=None, ge=0, le=Decimal("999999999"))
    comment: str | None = Field(default=None, max_length=500)

    _clean = text_fields("comment")


class RecountIn(BaseModel):
    line_ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)


# ------------------------------------------------------------------ Hilfen


def _visible(db: Session, user: User, inventory_id: uuid.UUID) -> ErpInventory:
    """Inventur nur, wenn alle ihre Lager für die Person sichtbar sind (sonst 404)."""
    inv = db.get(ErpInventory, inventory_id)
    if inv is None:
        raise not_found("Inventur")
    allowed = visible_warehouses(db, user)
    if allowed is not None and not set(core.warehouse_ids(db, inv)) <= allowed:
        raise not_found("Inventur")
    return inv


def _locked(db: Session, user: User, inventory_id: uuid.UUID) -> ErpInventory:
    _visible(db, user, inventory_id)
    inv = core.lock_row(db, inventory_id)
    if inv is None:
        raise not_found("Inventur")
    return inv


def _sees_book(db: Session, user: User, inv: ErpInventory) -> bool:
    return inv.status == "booked" or has_permission(db, user, "erp.inventory.release")


def _out(db: Session, user: User, inv: ErpInventory) -> InventoryOut:
    lines = core.lines_of(db, inv)
    warehouses = [
        db.get(ErpWarehouse, wid)
        for wid in db.scalars(
            select(ErpInventoryWarehouse.warehouse_id).where(
                ErpInventoryWarehouse.inventory_id == inv.id
            )
        )
    ]
    groups = [db.get(ErpItemGroup, gid) for gid in core.group_ids(db, inv)]
    booker = db.get(User, inv.booked_by) if inv.booked_by else None
    perms_count = has_permission(db, user, "erp.inventory.count")
    perms_release = has_permission(db, user, "erp.inventory.release")
    open_points = core.open_points(db, inv) if inv.status in ("counting", "review") else []
    return InventoryOut(
        id=inv.id,
        number=inv.number,
        kind=inv.kind,
        kind_label=core.KIND_LABELS[inv.kind],
        status=inv.status,
        status_label=core.STATUS_LABELS[inv.status],
        count_date=inv.count_date,
        responsible=inv.responsible,
        note=inv.note,
        warehouses=[
            Ref(id=w.id, code=w.code, name=w.name) for w in sorted(warehouses, key=lambda w: w.code)
        ],
        groups=[Ref(id=g.id, name=g.name) for g in sorted(groups, key=lambda g: g.name)],
        threshold_percent=inv.threshold_percent,
        comment_required=core.comment_mandatory(db),
        lines_total=len(lines),
        lines_counted=sum(1 for ln in lines if ln.counted_qty is not None),
        lines_found=sum(1 for ln in lines if ln.is_found),
        lines_diff=sum(1 for ln in lines if core.difference(ln)),
        lines_recount=sum(1 for ln in lines if ln.recount),
        created_at=inv.created_at,
        started_at=inv.started_at,
        submitted_at=inv.submitted_at,
        booked_at=inv.booked_at,
        booked_by=booker.display_name if booker else None,
        cancelled_at=inv.cancelled_at,
        has_report=inv.report_pdf is not None,
        report_sha256=inv.report_sha256,
        version=inv.version,
        may_count=perms_count,
        may_release=perms_release,
        i_counted=any(ln.counted_by == user.id for ln in lines),
        open_points=open_points,
    )


def _line_out(db: Session, user: User, inv: ErpInventory, ln: ErpInventoryLine) -> LineOut:
    item = db.get(ErpItem, ln.item_id)
    batch = db.get(ErpBatch, ln.batch_id) if ln.batch_id else None
    unit = db.get(ErpUnit, item.unit_id)
    pack_unit = db.get(ErpUnit, item.pack_unit_id) if item.pack_unit_id else None
    sees = _sees_book(db, user, inv)
    return LineOut(
        id=ln.id,
        position=ln.position,
        warehouse_id=ln.warehouse_id,
        warehouse=db.get(ErpWarehouse, ln.warehouse_id).code,
        bin_id=ln.bin_id,
        bin=db.get(ErpBin, ln.bin_id).code,
        item_id=item.id,
        item_number=item.item_number,
        name=item.name1 + (f" {item.name2}" if item.name2 else ""),
        barcode=item.barcode,
        batch_id=ln.batch_id,
        batch=batch.batch_number if batch else None,
        best_before=batch.best_before if batch else None,
        lot_managed=item.lot_managed,
        unit=unit.code,
        pack_quantity=item.pack_quantity,
        pack_unit=pack_unit.code if pack_unit else None,
        book_qty=ln.book_qty if sees else None,
        counted_qty=ln.counted_qty,
        difference=core.difference(ln) if sees else None,
        counted_at=ln.counted_at,
        counted_by_me=ln.counted_by == user.id,
        comment=ln.comment,
        notable=core.notable(inv, ln) if sees else False,
        comment_required=(
            core.comment_required(inv, ln, core.comment_mandatory(db)) if sees else False
        ),
        recount=ln.recount,
        is_found=ln.is_found,
        unit_value=ln.unit_value if sees else None,
        version=ln.version,
    )


def _quantity(db: Session, item: ErpItem, quantity: Decimal | None, packs: Decimal | None):  # noqa: ANN202
    if quantity is not None and packs is not None:
        raise HTTPException(422, detail="Bitte entweder Menge oder Verpackungseinheiten angeben.")
    if packs is not None:
        if not item.pack_quantity:
            raise HTTPException(
                422, detail=f"{item.item_number} hat keine Verpackungsmenge hinterlegt."
            )
        return packs * item.pack_quantity
    return quantity


def _context(db: Session, user: User) -> PDF.ReportContext:
    logo = ORG.logo_path()
    return PDF.ReportContext(
        org_name=ORG.get(db, ORG.ORG_NAME),
        org_logo=logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        generated_by=user.display_name,
        generated_at=datetime.now(UTC),
        signature_images={},
    )


def _report_rows(db: Session, inv: ErpInventory) -> list[core.ReportLine]:
    rows = []
    names: dict[uuid.UUID, str] = {}
    for ln in core.lines_of(db, inv):
        item = db.get(ErpItem, ln.item_id)
        batch = db.get(ErpBatch, ln.batch_id) if ln.batch_id else None
        if ln.counted_by and ln.counted_by not in names:
            names[ln.counted_by] = db.get(User, ln.counted_by).display_name
        rows.append(
            core.ReportLine(
                position=ln.position,
                warehouse=db.get(ErpWarehouse, ln.warehouse_id).code,
                bin=db.get(ErpBin, ln.bin_id).code,
                item_number=item.item_number,
                name=item.name1,
                batch=batch.batch_number if batch else None,
                unit=db.get(ErpUnit, item.unit_id).code,
                book_qty=ln.book_qty,
                counted_qty=ln.counted_qty,
                diff=core.difference(ln),
                comment=ln.comment,
                found=ln.is_found,
                counted_by=names.get(ln.counted_by) if ln.counted_by else None,
                counted_at=ln.counted_at,
                unit_value=ln.unit_value,
            )
        )
    return rows


def _report_pdf(db: Session, user: User, inv: ErpInventory) -> bytes:
    warehouses = [db.get(ErpWarehouse, w).code for w in core.warehouse_ids(db, inv)]
    counters = sorted(
        {db.get(User, ln.counted_by).display_name for ln in core.lines_of(db, inv) if ln.counted_by}
    )
    head = {
        "number": inv.number,
        "Art": core.KIND_LABELS[inv.kind],
        "Stichtag": inv.count_date.strftime("%d.%m.%Y"),
        "Lager": ", ".join(sorted(warehouses)),
        "Status": core.STATUS_LABELS[inv.status],
        "Gezählt": ", ".join(counters),
        "Freigegeben und gebucht": f"{user.display_name}, {PDF._local(inv.booked_at)}"  # noqa: SLF001
        if inv.booked_at
        else "",
    }
    return erp_pdf.render_inventory_report(head, _report_rows(db, inv), _context(db, user))


# ------------------------------------------------------------------ Einstellungen


@router.get("/settings", response_model=Settings, summary="Inventur-Einstellungen")
def get_settings_(user: Read, db: DbSession) -> Settings:
    return Settings(
        threshold_percent=core.threshold(db), comment_required=core.comment_mandatory(db)
    )


@router.put("/settings", response_model=Settings, summary="Inventur-Einstellungen ändern")
def put_settings(body: Settings, user: CatalogsManage, db: DbSession) -> Settings:
    try:
        core.set_threshold(db, body.threshold_percent, user, body.comment_required)
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return Settings(
        threshold_percent=core.threshold(db), comment_required=core.comment_mandatory(db)
    )


# ------------------------------------------------------------------ Inventuren


@router.get("", response_model=list[InventoryOut], summary="Inventuren")
def list_inventories(
    user: Read,
    db: DbSession,
    state: Literal["open", "all"] = "all",
) -> list[InventoryOut]:
    allowed = visible_warehouses(db, user)
    stmt = select(ErpInventory).order_by(ErpInventory.count_date.desc(), ErpInventory.number.desc())
    if state == "open":
        stmt = stmt.where(ErpInventory.status.in_(("prepared", "counting", "review")))
    out = []
    for inv in db.scalars(stmt.limit(500)):
        if allowed is not None and not set(core.warehouse_ids(db, inv)) <= allowed:
            continue
        out.append(_out(db, user, inv))
    return out


@router.post(
    "", response_model=InventoryOut, status_code=status.HTTP_201_CREATED, summary="Anlegen"
)
def create_inventory(body: HeaderIn, user: Count, db: DbSession) -> InventoryOut:
    data = core.Header(**body.model_dump())
    try:
        inv = core.create(db, user, data, visible_warehouses(db, user))
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.get("/{inventory_id}", response_model=InventoryOut, summary="Inventur")
def get_inventory(inventory_id: uuid.UUID, user: Read, db: DbSession) -> InventoryOut:
    return _out(db, user, _visible(db, user, inventory_id))


@router.put("/{inventory_id}", response_model=InventoryOut, summary="Vorbereitete ändern")
def update_inventory(
    inventory_id: uuid.UUID, body: HeaderIn, user: Count, db: DbSession
) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    try:
        core.update(db, user, inv, core.Header(**body.model_dump()), visible_warehouses(db, user))
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.post("/{inventory_id}/start", response_model=InventoryOut, summary="Zählung starten")
def start_inventory(inventory_id: uuid.UUID, user: Count, db: DbSession) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    try:
        core.start(db, user, inv)
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.post("/{inventory_id}/submit", response_model=InventoryOut, summary="Zur Prüfung")
def submit_inventory(inventory_id: uuid.UUID, user: Count, db: DbSession) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    try:
        core.submit(db, user, inv)
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.post("/{inventory_id}/recount", response_model=InventoryOut, summary="Nachzählung")
def recount_inventory(
    inventory_id: uuid.UUID, body: RecountIn, user: Release, db: DbSession
) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    try:
        core.request_recount(db, user, inv, body.line_ids)
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.post("/{inventory_id}/book", response_model=InventoryOut, summary="Freigeben und buchen")
def book_inventory(inventory_id: uuid.UUID, user: Release, db: DbSession) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    try:
        core.book(db, user, inv)
        db.flush()
        core.store_report(inv, _report_pdf(db, user, inv))
    except core.InventoryError as err:
        db.rollback()
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


@router.post("/{inventory_id}/cancel", response_model=InventoryOut, summary="Abbrechen")
def cancel_inventory(inventory_id: uuid.UUID, user: Count, db: DbSession) -> InventoryOut:
    inv = _locked(db, user, inventory_id)
    if inv.status != "prepared" and not has_permission(db, user, "erp.inventory.release"):
        raise HTTPException(
            403, detail="Eine gestartete Inventur abbrechen darf nur, wer Inventuren freigibt."
        )
    try:
        core.cancel(db, user, inv)
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _out(db, user, inv)


# ------------------------------------------------------------------ Positionen


@router.get("/{inventory_id}/lines", response_model=list[LineOut], summary="Positionen")
def list_lines(
    inventory_id: uuid.UUID,
    user: Read,
    db: DbSession,
    warehouse_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    only: Literal["all", "open", "diff", "recount"] = "all",
) -> list[LineOut]:
    inv = _visible(db, user, inventory_id)
    stmt = (
        select(ErpInventoryLine)
        .join(ErpItem, ErpItem.id == ErpInventoryLine.item_id)
        .outerjoin(ErpBatch, ErpBatch.id == ErpInventoryLine.batch_id)
        .where(ErpInventoryLine.inventory_id == inv.id)
        .order_by(ErpInventoryLine.position)
    )
    if warehouse_id:
        stmt = stmt.where(ErpInventoryLine.warehouse_id == warehouse_id)
    if q and q.strip():
        text = q.strip()
        like = f"%{text.lower()}%"
        stmt = stmt.where(
            or_(
                ErpItem.item_number == text,
                ErpItem.barcode == text,
                ErpBatch.batch_number == text,
                ErpItem.item_number.ilike(like),
                ErpItem.name1.ilike(like),
            )
        )
    if only == "open":
        stmt = stmt.where(ErpInventoryLine.counted_qty.is_(None))
    elif only == "recount":
        stmt = stmt.where(ErpInventoryLine.recount.is_(True))
    rows = [_line_out(db, user, inv, ln) for ln in db.scalars(stmt)]
    if only == "diff":
        if not _sees_book(db, user, inv):
            raise HTTPException(
                403, detail="Die Differenzliste sieht nur, wer Inventuren freigibt."
            )
        rows = [r for r in rows if r.difference]
    return rows


@router.put("/{inventory_id}/lines/{line_id}", response_model=LineOut, summary="Menge erfassen")
def count_line(
    inventory_id: uuid.UUID, line_id: uuid.UUID, body: CountIn, user: Count, db: DbSession
) -> LineOut:
    inv = _locked(db, user, inventory_id)
    line = db.get(ErpInventoryLine, line_id)
    if line is None or line.inventory_id != inv.id:
        raise not_found("Position")
    item = db.get(ErpItem, line.item_id)
    quantity = _quantity(db, item, body.quantity, body.packs)
    try:
        core.count(
            db, user, inv, line, quantity=quantity, comment=body.comment, version=body.version
        )
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _line_out(db, user, inv, line)


@router.post(
    "/{inventory_id}/lines",
    response_model=LineOut,
    status_code=status.HTTP_201_CREATED,
    summary="Fund hinzufügen",
)
def add_found(inventory_id: uuid.UUID, body: FoundIn, user: Count, db: DbSession) -> LineOut:
    inv = _locked(db, user, inventory_id)
    item = db.get(ErpItem, body.item_id)
    if item is None:
        raise not_found("Artikel")
    quantity = _quantity(db, item, body.quantity, body.packs)
    if quantity is None:
        raise HTTPException(422, detail="Bitte die gezählte Menge angeben.")
    new_batch = (
        batch_core.NewBatch(
            batch_number=body.new_batch.batch_number,
            best_before=body.new_batch.best_before,
            note=body.new_batch.note,
        )
        if body.new_batch
        else None
    )
    data = core.Found(
        item_id=item.id,
        bin_id=body.bin_id,
        batch_id=body.batch_id,
        new_batch=new_batch,
        quantity=quantity,
        comment=body.comment,
    )
    try:
        line = core.add_found(db, user, inv, data, visible_warehouses(db, user))
    except core.InventoryError as err:
        raise _fail(err) from err
    db.commit()
    return _line_out(db, user, inv, line)


# ------------------------------------------------------------------ Listen und Bericht


@router.get("/{inventory_id}/sheet.pdf", summary="Inventurliste je Lager (PDF)")
def sheet_pdf(
    inventory_id: uuid.UUID, warehouse_id: uuid.UUID, user: Count, db: DbSession
) -> Response:
    inv = _visible(db, user, inventory_id)
    if warehouse_id not in core.warehouse_ids(db, inv):
        raise not_found("Lager")
    if inv.status in ("prepared", "cancelled"):
        raise HTTPException(409, detail="Die Inventurliste gibt es ab dem Start der Zählung.")
    warehouse = db.get(ErpWarehouse, warehouse_id)
    sheet = []
    for ln in core.lines_of(db, inv):
        if ln.warehouse_id != warehouse_id:
            continue
        item = db.get(ErpItem, ln.item_id)
        batch = db.get(ErpBatch, ln.batch_id) if ln.batch_id else None
        sheet.append(
            erp_pdf.SheetLine(
                position=ln.position,
                bin=db.get(ErpBin, ln.bin_id).code,
                item_number=item.item_number,
                name=item.name1 + (f"\n{item.name2}" if item.name2 else ""),
                batch=batch.batch_number if batch else None,
                best_before=batch.best_before if batch else None,
                unit=db.get(ErpUnit, item.unit_id).code,
            )
        )
    content = erp_pdf.render_inventory_sheet(
        inv.number,
        core.KIND_LABELS[inv.kind],
        inv.count_date,
        f"{warehouse.code} {warehouse.name}",
        sheet,
        _context(db, user),
    )
    audit.record(
        db,
        "erp.inventory.sheet_exported",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"lines": len(sheet)},
    )
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="inventurliste_{inv.number}_'
            f'{warehouse.code}.pdf"',
            **NO_STORE,
        },
    )


@router.get("/{inventory_id}/report.pdf", summary="Inventurbericht (PDF, festgeschrieben)")
def report_pdf(inventory_id: uuid.UUID, user: Read, db: DbSession) -> Response:
    inv = _visible(db, user, inventory_id)
    if inv.report_pdf is None:
        raise HTTPException(409, detail="Den Bericht gibt es nach der Buchung der Inventur.")
    return Response(
        content=inv.report_pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="inventurbericht_{inv.number}.pdf"',
            "X-Content-SHA256": inv.report_sha256 or "",
            **NO_STORE,
        },
    )


@router.get("/{inventory_id}/report.csv", summary="Inventurbericht (CSV)")
def report_csv(inventory_id: uuid.UUID, user: Read, db: DbSession) -> Response:
    inv = _visible(db, user, inventory_id)
    if inv.status != "booked":
        raise HTTPException(409, detail="Den Bericht gibt es nach der Buchung der Inventur.")
    content = core.csv_report(_report_rows(db, inv))
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="inventurbericht_{inv.number}.csv"',
            **NO_STORE,
        },
    )
