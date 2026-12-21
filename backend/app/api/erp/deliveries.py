"""Lieferscheine und Warenausgang (0.35.0, Nr. 60 L1–L8, CH-VK-001..003).

Lesen: ``erp.delivery.read``; anlegen und ändern: ``erp.delivery.edit``; Entnahmen (Lagerplatz,
Charge) zuordnen: ``erp.delivery.edit`` oder ``erp.delivery.post``; buchen:
``erp.delivery.post`` (nur aus den sichtbaren Lagern); stornieren: ``erp.delivery.cancel``.
Jeder Endpunkt prüft das Recht serverseitig (AUTH-001).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.erp.common import Num, conflict, not_found, text_fields
from app.api.erp.invoices import InvoiceRefOut, refs
from app.api.erp.sales import MailDraftOut, MailOut, SendIn, _names, _partner_label, mail_list
from app.auth.deps import DbSession
from app.erp import delivery as D
from app.erp import forms as F
from app.erp import invoices as I
from app.erp import mail_texts as MT
from app.erp import purchase as P
from app.erp import returns as R
from app.erp import sales as S
from app.erp import sales_mail as M
from app.erp.access import visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpDeliveryNote,
    ErpItem,
    ErpPartner,
    ErpPartnerAddress,
    ErpSalesOrder,
    ErpStockMovement,
    ErpWarehouse,
)
from app.files import organization as ORG
from app.models import User
from app.permissions import Perm, permissions_of
from app.reports import sales_pdf

router = APIRouter(tags=["ERP – Lieferscheine"])
DeliveryRead = Perm("erp.delivery.read")
DeliveryEdit = Perm("erp.delivery.edit")
DeliveryPick = Perm("erp.delivery.edit", "erp.delivery.post")
DeliveryPost = Perm("erp.delivery.post")
DeliveryCancel = Perm("erp.delivery.cancel")

QtyField = Field(gt=0, max_digits=18, decimal_places=6)


def _raise(exc: D.DeliveryError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Schemata


class PickIn(BaseModel):
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    quantity: Decimal = QtyField


class LineIn(BaseModel):
    id: uuid.UUID | None = None
    kind: Literal["item", "text"]
    description: str = Field(default="", max_length=5000)
    item_id: uuid.UUID | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    order_line_key: uuid.UUID | None = None
    #: leer = Entnahmen der Position behalten bzw. neu vorschlagen
    picks: list[PickIn] | None = Field(default=None, max_length=50)

    _clean = text_fields("description")


class DeliveryBody(BaseModel):
    version: int
    contact_id: uuid.UUID | None = None
    #: eigenes Formular (Nr. 66 F7); nicht gesendet = unverändert
    form_id: uuid.UUID | None = None
    delivery_address_id: uuid.UUID | None = None
    delivery_date: date
    customer_order_ref: str | None = Field(default=None, max_length=100)
    packages: int | None = Field(default=None, gt=0, le=100000)
    weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    header_text: str | None = Field(default=None, max_length=5000)
    footer_text: str | None = Field(default=None, max_length=5000)
    note: str | None = Field(default=None, max_length=5000)
    lines: list[LineIn] = Field(default_factory=list, max_length=500)

    _clean = text_fields("customer_order_ref", "header_text", "footer_text", "note")


class DeliveryCreate(BaseModel):
    partner_id: uuid.UUID


class CollectiveCreate(BaseModel):
    """Sammellieferschein (0.7.0, Nr. 88): Aufträge eines Kunden mit derselben Lieferanschrift."""

    partner_id: uuid.UUID
    order_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class CollectiveOrderOut(BaseModel):
    id: uuid.UUID
    order_number: str
    order_date: date
    customer_order_ref: str | None
    open_lines: int


class CollectiveGroupOut(BaseModel):
    delivery_address_id: uuid.UUID | None
    delivery_address: str | None
    orders: list[CollectiveOrderOut]


class LinePicksIn(BaseModel):
    line_id: uuid.UUID
    picks: list[PickIn] = Field(default_factory=list, max_length=50)


class PicksBody(BaseModel):
    version: int
    lines: list[LinePicksIn] = Field(max_length=500)


class VersionIn(BaseModel):
    version: int


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


class PickOut(BaseModel):
    id: uuid.UUID | None = None
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    best_before: date | None
    quantity: Num
    #: Freilager (Kaffeesteuer, docs/erp/zoll-erklaerung.md) – nur Hinweis
    free_warehouse: bool = False
    #: Lager ist für die Person nicht sichtbar – Entnahme nicht änderbar
    foreign: bool = False


class LineOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: str
    item_id: uuid.UUID | None
    item_number: str | None
    #: Kundenartikelnummer (0.7.0, Nr. 88)
    customer_item_number: str | None = None
    description: str
    quantity: Num | None
    unit_code: str | None
    order_line_key: uuid.UUID | None
    order_position: int | None
    #: offen im Auftrag (nur Entwurf zum Auftrag)
    open_quantity: Num | None = None
    lot_managed: bool = False
    stock_managed: bool = True
    picked: Num | None = None
    picks: list[PickOut] = []


class OrderLineOption(BaseModel):
    line_key: uuid.UUID
    order_number: str | None = None
    position: int
    item_id: uuid.UUID
    item_number: str | None
    description: str
    unit_code: str | None
    open_quantity: Num


class DeliveryReturnOut(BaseModel):
    id: uuid.UUID
    return_number: str
    status: str
    status_label: str
    return_date: date
    replacement: bool


class DeliverySummary(BaseModel):
    id: uuid.UUID
    delivery_number: str
    status: str
    status_label: str
    partner_id: uuid.UUID
    partner: str
    sales_order_id: uuid.UUID | None
    order_number: str | None
    #: Sammellieferschein (0.7.0, Nr. 88) mit den Aufträgen seiner Positionen
    collective: bool = False
    order_numbers: list[str] = []
    delivery_date: date
    customer_order_ref: str | None
    posted_at: datetime | None


class DeliveryDetail(DeliverySummary):
    contact_id: uuid.UUID | None
    form_id: uuid.UUID | None = None
    form_name: str | None = None
    contact_name: str | None
    delivery_address_id: uuid.UUID | None
    delivery_address: str | None
    recipient_address: str
    shipping_terms: str | None
    packages: int | None
    weight_kg: Num | None
    header_text: str | None
    footer_text: str | None
    note: str | None
    version: int
    created_by: str | None
    posted_by: str | None
    movement_doc: str | None
    cancelled_at: datetime | None
    cancelled_by: str | None
    cancel_reason: str | None
    reversal_doc: str | None
    lines: list[LineOut]
    order_lines: list[OrderLineOption] = []
    problems: list[str] = []
    can_edit: bool
    can_pick: bool
    can_post: bool
    can_cancel: bool
    can_delete: bool
    can_send: bool
    mail_to: str | None = None
    mails: list[MailOut] = []
    #: Retouren zu diesem Lieferschein (0.36.1)
    returns: list[DeliveryReturnOut] = []
    can_return: bool = False
    #: Rechnung, die den Lieferschein berechnet (0.37.0)
    invoice: InvoiceRefOut | None = None
    can_invoice: bool = False


class PlaceOut(BaseModel):
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    best_before: date | None
    free: Num
    free_warehouse: bool = False


# ===================================================================== Hilfen


def _note(db: Session, note_id: uuid.UUID, lock: bool = False) -> ErpDeliveryNote:
    note = D.lock(db, note_id) if lock else db.get(ErpDeliveryNote, note_id)
    if note is None:
        raise not_found("Lieferschein")
    return note


def _version(note: ErpDeliveryNote, version: int) -> None:
    if version != note.version:
        raise conflict("Der Lieferschein wurde zwischenzeitlich geändert. Bitte neu laden.")


def _summary(db: Session, dn: ErpDeliveryNote, cls=DeliverySummary, **extra):  # noqa: ANN001, ANN202
    order = db.get(ErpSalesOrder, dn.sales_order_id) if dn.sales_order_id else None
    numbers = (
        sorted(db.get(ErpSalesOrder, i).order_number for i in D.note_orders(db, dn))
        if dn.collective
        else ([order.order_number] if order else [])
    )
    return cls(
        id=dn.id,
        delivery_number=dn.delivery_number,
        status=dn.status,
        status_label=D.STATUS_LABELS[dn.status],
        partner_id=dn.partner_id,
        partner=_partner_label(db.get(ErpPartner, dn.partner_id)),
        sales_order_id=dn.sales_order_id,
        order_number=order.order_number if order else None,
        collective=dn.collective,
        order_numbers=numbers,
        delivery_date=dn.delivery_date,
        customer_order_ref=dn.customer_order_ref,
        posted_at=dn.posted_at,
        **extra,
    )


class _Places:
    """Zwischenspeicher für Lager, Plätze und Chargen beim Aufbau der Ausgabe."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.warehouses: dict[uuid.UUID, ErpWarehouse] = {}
        self.bins: dict[uuid.UUID, ErpBin] = {}
        self.batches: dict[uuid.UUID, ErpBatch] = {}

    def warehouse(self, wid: uuid.UUID) -> ErpWarehouse:
        if wid not in self.warehouses:
            self.warehouses[wid] = self.db.get(ErpWarehouse, wid)
        return self.warehouses[wid]

    def bin(self, bid: uuid.UUID) -> ErpBin:
        if bid not in self.bins:
            self.bins[bid] = self.db.get(ErpBin, bid)
        return self.bins[bid]

    def batch(self, batch_id: uuid.UUID | None) -> ErpBatch | None:
        if batch_id is None:
            return None
        if batch_id not in self.batches:
            self.batches[batch_id] = self.db.get(ErpBatch, batch_id)
        return self.batches[batch_id]

    def label(self, wid: uuid.UUID, bid: uuid.UUID) -> tuple[str, str]:
        w, b = self.warehouse(wid), self.bin(bid)
        return f"{w.code} {w.name}", b.code


def _pick_out(cache: _Places, p, allowed) -> PickOut:  # noqa: ANN001
    warehouse, bin_ = cache.label(p.warehouse_id, p.bin_id)
    batch = cache.batch(p.batch_id)
    return PickOut(
        id=getattr(p, "id", None),
        warehouse_id=p.warehouse_id,
        warehouse=warehouse,
        bin_id=p.bin_id,
        bin=bin_,
        batch_id=p.batch_id,
        batch_number=batch.batch_number if batch else None,
        best_before=batch.best_before if batch else None,
        quantity=p.quantity if hasattr(p, "quantity") else p.free,
        free_warehouse=cache.warehouse(p.warehouse_id).is_free_warehouse,
        foreign=allowed is not None and p.warehouse_id not in allowed,
    )


def _detail(db: Session, user: User, note: ErpDeliveryNote) -> DeliveryDetail:  # noqa: C901
    perms = permissions_of(db, user)
    allowed = visible_warehouses(db, user)
    rows = D.lines(db, note.id)
    invoice = I.invoice_of_delivery(db, note.id)
    taken = D.picks(db, [r.id for r in rows])
    orders = [db.get(ErpSalesOrder, i) for i in D.note_orders(db, note)]
    numbers = {o.id: o.order_number for o in orders}
    bound = D.order_bound(note)
    draft = note.status == "draft"
    states = {s.line.line_key: s for o in orders for s in D.order_state(db, o)} if draft else {}
    cache = _Places(db)
    problems: list[str] = []
    out_lines = []
    for row in rows:
        item = db.get(ErpItem, row.item_id) if row.item_id else None
        entries = [_pick_out(cache, p, allowed) for p in taken[row.id]]
        picked = sum((p.quantity for p in taken[row.id]), Decimal(0)) if item else None
        state = states.get(row.order_line_key) if row.order_line_key else None
        if draft and item is not None:
            if item.stock_managed and picked != row.quantity:
                problems.append(
                    f"Position {row.position} ({row.item_number}): Entnahmen "
                    f"{_qty(picked)} von {_qty(row.quantity)} {row.unit_code or ''}".rstrip()
                    + " zugeordnet."
                )
            if bound and state is None:
                problems.append(f"Position {row.position}: nicht mehr im Auftrag enthalten.")
            elif state is not None and row.quantity > state.open:
                problems.append(
                    f"Position {row.position} ({row.item_number}): offen sind nur noch "
                    f"{_qty(state.open)}."
                )
        out_lines.append(
            LineOut(
                id=row.id,
                position=row.position,
                kind=row.kind,
                item_id=row.item_id,
                item_number=row.item_number,
                customer_item_number=row.customer_item_number,
                description=row.description,
                quantity=row.quantity,
                unit_code=row.unit_code,
                order_line_key=row.order_line_key,
                order_position=row.order_position,
                open_quantity=state.open if state else None,
                lot_managed=bool(item and item.lot_managed),
                stock_managed=bool(item is None or item.stock_managed),
                picked=picked,
                picks=entries,
            )
        )
    if draft and not any(r.kind == "item" for r in rows):
        problems.append("Der Lieferschein enthält keine Artikelposition.")
    for order in orders if draft else []:
        try:
            D._check_order(order)  # noqa: SLF001
        except D.DeliveryError as exc:
            problems.append(f"Auftrag {order.order_number}: {exc}" if note.collective else str(exc))
    head = (
        D.live_head(db, note)
        if draft
        else {
            k: getattr(note, k)
            for k in ("contact_name", "recipient_address", "delivery_address", "shipping_terms")
        }
    )
    movement = db.get(ErpStockMovement, note.movement_id) if note.movement_id else None
    reversal = (
        db.get(ErpStockMovement, note.reversal_movement_id) if note.reversal_movement_id else None
    )
    names = _names(db, note.created_by, note.posted_by, note.cancelled_by)
    options = []
    if bound and draft:
        used = {r.order_line_key for r in rows}
        options = [
            OrderLineOption(
                line_key=s.line.line_key,
                order_number=numbers.get(s.line.order_id) if note.collective else None,
                position=s.line.position,
                item_id=s.line.item_id,
                item_number=s.line.item_number,
                description=s.line.description,
                unit_code=s.line.unit_code,
                open_quantity=s.open,
            )
            for s in states.values()
            if s.open > 0 and s.line.line_key not in used
        ]
    editable = draft and "erp.delivery.edit" in perms
    pickable = draft and bool({"erp.delivery.edit", "erp.delivery.post"} & perms)
    return _summary(
        db,
        note,
        DeliveryDetail,
        contact_id=note.contact_id,
        form_id=note.form_id,
        form_name=F.name_of(db, note.form_id),
        contact_name=head["contact_name"],
        delivery_address_id=note.delivery_address_id,
        delivery_address=head["delivery_address"],
        recipient_address=head["recipient_address"] or "",
        shipping_terms=head["shipping_terms"],
        packages=note.packages,
        weight_kg=note.weight_kg,
        header_text=note.header_text,
        footer_text=note.footer_text,
        note=note.note,
        version=note.version,
        created_by=names.get(note.created_by),
        posted_by=names.get(note.posted_by),
        movement_doc=movement.doc_number if movement else None,
        cancelled_at=note.cancelled_at,
        cancelled_by=names.get(note.cancelled_by),
        cancel_reason=note.cancel_reason,
        reversal_doc=reversal.doc_number if reversal else None,
        lines=out_lines,
        order_lines=options,
        problems=problems,
        can_edit=editable,
        can_pick=pickable,
        can_post=draft and "erp.delivery.post" in perms and not problems,
        can_cancel=note.status == "posted"
        and "erp.delivery.cancel" in perms
        and invoice is None
        and not any(r.status != "cancelled" for r in R.returns_of_delivery(db, note.id)),
        can_delete=editable,
        can_send=note.status == "posted" and "erp.delivery.edit" in perms,
        mail_to=M.default_recipient(db, db.get(ErpPartner, note.partner_id), note.contact_id),
        mails=mail_list(db, "delivery", note.id),
        returns=[
            DeliveryReturnOut(
                id=r.id,
                return_number=r.return_number,
                status=r.status,
                status_label=R.STATUS_LABELS[r.status],
                return_date=r.return_date,
                replacement=r.replacement,
            )
            for r in R.returns_of_delivery(db, note.id)
        ]
        if "erp.returns.read" in perms
        else [],
        can_return=note.status == "posted" and "erp.returns.create" in perms,
        invoice=refs([invoice])[0] if invoice and "erp.invoices.read" in perms else None,
        can_invoice=note.status == "posted" and invoice is None and "erp.invoices.edit" in perms,
    )


def _qty(value: Decimal | None) -> str:
    return "0" if value is None else D.core.num(value)


# ===================================================================== Endpunkte


@router.get("/deliveries", response_model=list[DeliverySummary], summary="Lieferscheine")
def list_deliveries(
    user: DeliveryRead,
    db: DbSession,
    status_filter: Literal["open", "draft", "posted", "cancelled", "all"] = Query(
        default="all", alias="status"
    ),
    partner_id: uuid.UUID | None = None,
    order_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[DeliverySummary]:
    stmt = select(ErpDeliveryNote)
    if status_filter == "open":
        stmt = stmt.where(ErpDeliveryNote.status == "draft")
    elif status_filter != "all":
        stmt = stmt.where(ErpDeliveryNote.status == status_filter)
    if partner_id:
        stmt = stmt.where(ErpDeliveryNote.partner_id == partner_id)
    if order_id:
        stmt = stmt.where(ErpDeliveryNote.id.in_(D.notes_with_order([order_id])))
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        orders = select(ErpSalesOrder.id).where(
            func.lower(ErpSalesOrder.order_number).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpDeliveryNote.delivery_number).contains(term, autoescape=True),
                func.lower(ErpDeliveryNote.customer_order_ref).contains(term, autoescape=True),
                ErpDeliveryNote.partner_id.in_(partners),
                ErpDeliveryNote.id.in_(D.notes_with_order(orders)),
            )
        )
    rows = db.execute(
        stmt.order_by(
            ErpDeliveryNote.delivery_date.desc(), ErpDeliveryNote.delivery_number.desc()
        ).limit(limit)
    ).scalars()
    return [_summary(db, r) for r in rows]


@router.post(
    "/deliveries",
    response_model=DeliveryDetail,
    status_code=201,
    summary="Lieferschein ohne Auftrag anlegen",
)
def create_delivery(body: DeliveryCreate, actor: DeliveryEdit, db: DbSession) -> DeliveryDetail:
    try:
        note = D.create_free(db, actor, body.partner_id)
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.post(
    "/sales/orders/{order_id}/delivery",
    response_model=DeliveryDetail,
    status_code=201,
    summary="Lieferschein aus dem Auftrag erstellen (offene Mengen)",
)
def delivery_from_order(order_id: uuid.UUID, actor: DeliveryEdit, db: DbSession) -> DeliveryDetail:
    order = db.get(ErpSalesOrder, order_id)
    if order is None:
        raise not_found("Auftrag")
    try:
        note = D.create_from_order(db, actor, order, visible_warehouses(db, actor))
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.get(
    "/deliveries/collective",
    response_model=list[CollectiveGroupOut],
    summary="Offene Aufträge eines Kunden für den Sammellieferschein",
)
def collective_options(
    partner_id: uuid.UUID, actor: DeliveryEdit, db: DbSession
) -> list[CollectiveGroupOut]:
    partner = db.get(ErpPartner, partner_id)
    if partner is None or not partner.is_customer:
        raise not_found("Kunde")
    out = []
    for group in D.collective_groups(db, partner.id):
        address = (
            db.get(ErpPartnerAddress, group.delivery_address_id)
            if group.delivery_address_id
            else None
        )
        out.append(
            CollectiveGroupOut(
                delivery_address_id=group.delivery_address_id,
                delivery_address=S.address_text(address) if address else None,
                orders=[
                    CollectiveOrderOut(
                        id=o.id,
                        order_number=o.order_number,
                        order_date=o.order_date,
                        customer_order_ref=o.customer_order_ref,
                        open_lines=sum(1 for s in D.order_state(db, o) if s.open > 0),
                    )
                    for o in group.orders
                ],
            )
        )
    return out


@router.post(
    "/deliveries/collective",
    response_model=DeliveryDetail,
    status_code=201,
    summary="Sammellieferschein über offene Aufträge eines Kunden anlegen",
)
def create_collective(body: CollectiveCreate, actor: DeliveryEdit, db: DbSession) -> DeliveryDetail:
    try:
        note = D.create_collective(
            db, actor, body.partner_id, body.order_ids, visible_warehouses(db, actor)
        )
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.get("/deliveries/places", response_model=list[PlaceOut], summary="Entnahmeplätze")
def delivery_places(item_id: uuid.UUID, user: DeliveryPick, db: DbSession) -> list[PlaceOut]:
    """Plätze mit freiem, lieferbarem Bestand des Artikels in den sichtbaren Lagern – in der
    Reihenfolge der Entnahmestrategie (FIFO/FEFO)."""
    item = db.get(ErpItem, item_id)
    if item is None:
        raise not_found("Artikel")
    allowed = visible_warehouses(db, user)
    cache = _Places(db)
    out = []
    for place in D.places(db, item, allowed):
        warehouse, bin_ = cache.label(place.warehouse_id, place.bin_id)
        batch = cache.batch(place.batch_id)
        out.append(
            PlaceOut(
                warehouse_id=place.warehouse_id,
                warehouse=warehouse,
                bin_id=place.bin_id,
                bin=bin_,
                batch_id=place.batch_id,
                batch_number=batch.batch_number if batch else None,
                best_before=batch.best_before if batch else None,
                free=place.free,
                free_warehouse=cache.warehouse(place.warehouse_id).is_free_warehouse,
            )
        )
    return out


@router.get("/deliveries/{delivery_id}", response_model=DeliveryDetail, summary="Lieferschein")
def get_delivery(delivery_id: uuid.UUID, user: DeliveryRead, db: DbSession) -> DeliveryDetail:
    return _detail(db, user, _note(db, delivery_id))


def _line_data(line: LineIn) -> D.LineData:
    return D.LineData(
        kind=line.kind,
        description=line.description,
        item_id=line.item_id,
        quantity=line.quantity,
        order_line_key=line.order_line_key,
        id=line.id,
        picks=None
        if line.picks is None
        else [D.PickData(p.bin_id, p.batch_id, p.quantity) for p in line.picks],
    )


@router.put("/deliveries/{delivery_id}", response_model=DeliveryDetail, summary="Entwurf speichern")
def update_delivery(
    delivery_id: uuid.UUID, body: DeliveryBody, actor: DeliveryEdit, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id, lock=True)
    _version(note, body.version)
    if "form_id" in body.model_fields_set and note.status == "draft":
        try:
            F.check_choice(db, actor, "delivery", body.form_id, note.form_id)
        except F.FormError as exc:
            raise HTTPException(422, detail=str(exc)) from None
        note.form_id = body.form_id
    data = D.NoteData(
        contact_id=body.contact_id,
        delivery_address_id=body.delivery_address_id,
        delivery_date=body.delivery_date,
        customer_order_ref=body.customer_order_ref,
        packages=body.packages,
        weight_kg=body.weight_kg,
        header_text=body.header_text,
        footer_text=body.footer_text,
        note=body.note,
        lines=[_line_data(line) for line in body.lines],
    )
    try:
        D.update(db, actor, note, data, visible_warehouses(db, actor))
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.put(
    "/deliveries/{delivery_id}/picks",
    response_model=DeliveryDetail,
    summary="Entnahmen (Lagerplatz, Charge, Menge) zuordnen",
)
def update_picks(
    delivery_id: uuid.UUID, body: PicksBody, actor: DeliveryPick, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id, lock=True)
    _version(note, body.version)
    data = {
        line.line_id: [D.PickData(p.bin_id, p.batch_id, p.quantity) for p in line.picks]
        for line in body.lines
    }
    try:
        D.set_picks(db, actor, note, data, visible_warehouses(db, actor))
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.post(
    "/deliveries/{delivery_id}/suggest",
    response_model=DeliveryDetail,
    summary="Entnahmen neu vorschlagen (FIFO/FEFO)",
)
def suggest_picks(
    delivery_id: uuid.UUID, body: VersionIn, actor: DeliveryPick, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id, lock=True)
    _version(note, body.version)
    try:
        D.refill_picks(db, actor, note, visible_warehouses(db, actor))
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, note)


@router.post(
    "/deliveries/{delivery_id}/post",
    response_model=DeliveryDetail,
    summary="Lieferschein buchen (Warenausgang)",
)
def post_delivery(
    delivery_id: uuid.UUID, body: VersionIn, actor: DeliveryPost, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id, lock=True)
    _version(note, body.version)
    try:
        D.post(db, actor, note, visible_warehouses(db, actor))
        db.commit()
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    P.check_items_after_commit(db)
    return _detail(db, actor, note)


@router.post(
    "/deliveries/{delivery_id}/cancel",
    response_model=DeliveryDetail,
    summary="Gebuchten Lieferschein stornieren (Rückbuchung)",
)
def cancel_delivery(
    delivery_id: uuid.UUID, body: CancelIn, actor: DeliveryCancel, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id, lock=True)
    try:
        D.cancel(db, actor, note, body.reason, visible_warehouses(db, actor))
        db.commit()
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    P.check_items_after_commit(db)
    return _detail(db, actor, note)


@router.delete("/deliveries/{delivery_id}", status_code=204, summary="Entwurf löschen")
def delete_delivery(delivery_id: uuid.UUID, actor: DeliveryEdit, db: DbSession) -> Response:
    note = _note(db, delivery_id, lock=True)
    try:
        D.delete_draft(db, actor, note)
    except D.DeliveryError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ===================================================================== PDF und Versand


def _pdf(db: Session, user: User, note: ErpDeliveryNote, packing: bool) -> bytes:
    """Lieferschein ohne Preise mit Chargen (CH-VK-003); Packzettel mit Lagerplätzen."""
    detail = _detail(db, user, note)
    company = S.company(db)
    partner = db.get(ErpPartner, note.partner_id)
    meta = [
        ("Lieferschein-Nr.", note.delivery_number),
        ("Lieferdatum", sales_pdf.de_date(note.delivery_date)),
        ("Kunden-Nr.", partner.partner_number),
    ]
    if note.customer_order_ref:
        meta.append(("Ihre Bestellung", note.customer_order_ref))
    if detail.order_number:
        meta.append(("Unser Auftrag", detail.order_number))
    elif detail.collective and detail.order_numbers:
        meta.append(
            (
                "Unser Auftrag" if len(detail.order_numbers) == 1 else "Unsere Aufträge",
                ", ".join(detail.order_numbers),
            )
        )
    if detail.created_by:
        meta.append(("Ansprechpartner", detail.created_by))
    if company.get("phone"):
        meta.append(("Telefon", company["phone"]))
    if company.get("email"):
        meta.append(("E-Mail", company["email"]))
    terms = []
    if detail.delivery_address:
        terms.append(("Lieferanschrift", detail.delivery_address))
    if detail.shipping_terms:
        terms.append(("Lieferbedingung", detail.shipping_terms))
    if note.packages:
        terms.append(("Packstücke", str(note.packages)))
    if note.weight_kg:
        terms.append(("Gewicht", f"{sales_pdf.de_num(note.weight_kg)} kg"))
    lines = []
    for line in detail.lines:
        notes = []
        for p in line.picks:
            if packing:
                part = f"Platz {p.warehouse} / {p.bin}"
                if p.batch_number:
                    part += f" · Charge {p.batch_number}"
                if p.best_before:
                    part += f" · MHD {sales_pdf.de_date(p.best_before)}"
                part += f": {sales_pdf.de_num(p.quantity)} {line.unit_code or ''}".rstrip()
                notes.append(part)
            elif p.batch_number:
                part = f"Charge {p.batch_number}"
                if p.best_before:
                    part += f" · MHD {sales_pdf.de_date(p.best_before)}"
                if len(line.picks) > 1:
                    part += f": {sales_pdf.de_num(p.quantity)} {line.unit_code or ''}".rstrip()
                notes.append(part)
        lines.append(
            sales_pdf.DocLine(
                kind=line.kind,
                description=line.description,
                item_number=line.item_number,
                customer_item_number=line.customer_item_number,
                quantity=line.quantity,
                unit=line.unit_code,
                note="\n".join(notes) or None,
            )
        )
    notice = None
    if note.status == "cancelled":
        notice = "Der Lieferschein wurde storniert."
    elif packing and note.status == "draft":
        notice = "Packzettel zum Entwurf – die Ware ist noch nicht ausgebucht."
    zero = Decimal(0)
    doc = sales_pdf.SalesDoc(
        title="Packzettel" if packing else "Lieferschein",
        number=note.delivery_number,
        recipient_address=detail.recipient_address,
        meta=meta,
        lines=lines,
        price_mode="net",
        currency="EUR",
        subtotal=zero,
        discount_percent=None,
        discount_amount=None,
        discount_total=zero,
        taxes=[],
        net_total=zero,
        tax_total=zero,
        gross_total=zero,
        header_text=None if packing else note.header_text,
        footer_text=None if packing else note.footer_text,
        terms=terms,
        draft=note.status == "draft" and not packing,
        notice=notice,
        priced=False,
    )
    logo = ORG.logo_path()
    return sales_pdf.render(
        doc,
        company,
        logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        S.sender_line(company),
        # Packzettel: intern, ohne Formular
        None if packing else F.pages_for(db, note.form_id, note.delivery_date),
    )


@router.get("/deliveries/{delivery_id}/pdf", summary="Lieferschein oder Packzettel als PDF")
def delivery_pdf(
    delivery_id: uuid.UUID,
    user: DeliveryRead,
    db: DbSession,
    packing: bool = False,
) -> Response:
    """Lieferschein ohne Preise (Entwurf mit Wasserzeichen); ``packing=true`` = Packzettel mit
    Lagerplätzen und Chargen für die Kommissionierung (Nr. 60 L4)."""
    note = _note(db, delivery_id)
    content = _pdf(db, user, note, packing)
    D._audit(db, user, note, "erp.delivery.pdf", packing=packing)  # noqa: SLF001
    db.commit()
    kind = "packzettel" if packing else "lieferschein"
    suffix = "-entwurf" if note.status == "draft" and not packing else ""
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{kind}-{note.delivery_number}{suffix}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


def _note_values(db: Session, note: ErpDeliveryNote) -> MT.Values:
    partner = db.get(ErpPartner, note.partner_id)
    return MT.Values(
        number=note.delivery_number,
        day=note.delivery_date,
        partner=partner.name if partner else "",
        contact=note.contact_name,
        firm=S.company(db).get("name"),
    )


def _sendable_note(note: ErpDeliveryNote) -> None:
    if note.status != "posted":
        raise conflict(
            "Versendet wird nur ein gebuchter Lieferschein."
            if note.status == "draft"
            else "Ein stornierter Lieferschein wird nicht versendet."
        )


@router.get(
    "/deliveries/{delivery_id}/mail-draft",
    response_model=MailDraftOut,
    summary="Vorbelegung für den Versand eines Lieferscheins",
)
def delivery_mail_draft(delivery_id: uuid.UUID, actor: DeliveryEdit, db: DbSession) -> MailDraftOut:
    note = _note(db, delivery_id)
    _sendable_note(note)
    partner = db.get(ErpPartner, note.partner_id)
    subject, text = MT.render(db, "delivery", _note_values(db, note))
    return MailDraftOut(
        to=M.default_recipient(db, partner, note.contact_id), subject=subject, body=text
    )


@router.post(
    "/deliveries/{delivery_id}/send",
    response_model=DeliveryDetail,
    summary="Lieferschein per E-Mail senden",
)
def send_delivery(
    delivery_id: uuid.UUID, body: SendIn, actor: DeliveryEdit, db: DbSession
) -> DeliveryDetail:
    note = _note(db, delivery_id)
    _sendable_note(note)
    content = _pdf(db, actor, note, packing=False)
    partner = db.get(ErpPartner, note.partner_id)
    subject, text = MT.compose(db, "delivery", _note_values(db, note), body.subject, body.body)
    try:
        M.send(
            db,
            actor,
            kind="delivery",
            document_id=note.id,
            revision=None,
            to=body.to or M.default_recipient(db, partner, note.contact_id),
            subject=subject,
            body=text,
            filename=f"Lieferschein-{note.delivery_number}.pdf",
            pdf=content,
        )
    except M.MailFailed as exc:
        raise HTTPException(exc.status, detail=exc.detail) from None
    return _detail(db, actor, note)
