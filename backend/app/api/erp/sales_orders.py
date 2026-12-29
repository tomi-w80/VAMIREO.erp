"""Kundenaufträge (0.29.0): aus einem Angebot übernommen oder ohne Bezug angelegt.

Ablauf: Entwurf → „Bestätigen“ (Auftragsbestätigung, Fassung 1). Ein bestätigter Auftrag lässt
sich wieder öffnen und vollständig ändern; jede erneute Bestätigung ist eine neue Fassung
(2, 3 …). Jede bestätigte Fassung wird vollständig und unveränderlich gespeichert, ihr PDF
bleibt jederzeit abrufbar. „Änderung verwerfen“ stellt die zuletzt bestätigte Fassung wieder
her. Der verfügbare Bestand je Position wird nur angezeigt (keine Reservierung).

Jeder Endpunkt prüft das passende Recht serverseitig (AUTH-001).
"""

import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.api.erp.invoices import InvoiceRefOut, refs
from app.api.erp.sales import (
    LineIn,
    LineOut,
    MailDraftOut,
    MailOut,
    MoneyField,
    PercentField,
    SendIn,
    Totals,
    _customer,
    _line_out,
    _names,
    _partner_label,
    _term,
    _totals,
    check_labor_template,
    mail_list,
)
from app.auth.deps import DbSession
from app.erp import bom as BOM
from app.erp import delivery as D
from app.erp import forms as F
from app.erp import invoices as I
from app.erp import mail_texts as MT
from app.erp import purchase as P
from app.erp import returns as R
from app.erp import sales as S
from app.erp import sales_mail as M
from app.erp import stock as core
from app.erp.models import (
    ErpItem,
    ErpPartner,
    ErpPartnerAddress,
    ErpPartnerContact,
    ErpQuote,
    ErpQuoteLine,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesOrderRevision,
    ErpTaxRate,
)
from app.files import organization as ORG
from app.models import User, utcnow
from app.permissions import Perm, permissions_of
from app.reports import sales_pdf

router = APIRouter(prefix="/sales", tags=["ERP – Auftragsbearbeitung"])
SalesRead = Perm("erp.sales.read")
OrdersEdit = Perm("erp.sales.orders")

STATUS_LABELS = {
    "draft": "Entwurf",
    "changing": "In Änderung",
    "confirmed": "Bestätigt",
    "cancelled": "Storniert",
    "partial": "Teilweise geliefert",
    "delivered": "Geliefert",
}
LINE_FIELDS = (
    "position",
    "kind",
    "item_id",
    "item_number",
    "customer_item_number",
    "description",
    "quantity",
    "unit_id",
    "unit_code",
    "unit_price",
    "per_quantity",
    "discount_percent",
    "discount_amount",
    "tax_rate_id",
    "tax_rate",
    "line_total",
    "price_source",
    "delivery_date",
    "line_key",
)
#: Kopfdaten, die in einer Fassung gespeichert und beim Verwerfen wiederhergestellt werden
HEAD_FIELDS = (
    "partner_id",
    "contact_id",
    "form_id",
    "order_date",
    "requested_date",
    "customer_order_ref",
    "delivery_address_id",
    "price_mode",
    "currency",
    "header_text",
    "footer_text",
    "discount_percent",
    "discount_amount",
    "labor_template_id",
    "labor_total",
    "labor_text",
    "net_total",
    "tax_total",
    "gross_total",
    "recipient_address",
    "delivery_address",
    "contact_name",
    "payment_terms",
    "shipping_terms",
    "note",
)


#: Spalten der Auftragsposition, die es in der Angebotsposition nicht (so) gibt
QUOTE_EXCLUDED = ("price_source", "delivery_date", "line_key")


# ===================================================================== Schemata


class OrderLineIn(LineIn):
    delivery_date: date | None = None
    #: Schlüssel einer vorhandenen Position (bleibt erhalten – Lieferscheine verweisen darauf)
    line_key: uuid.UUID | None = None


class OrderBody(BaseModel):
    """Kopf und Positionen eines Auftragsentwurfs (vollständig, Positionen in Reihenfolge)."""

    partner_id: uuid.UUID
    contact_id: uuid.UUID | None = None
    #: eigenes Formular (Nr. 66 F7); nicht gesendet = unverändert
    form_id: uuid.UUID | None = None
    order_date: date
    requested_date: date | None = None
    customer_order_ref: str | None = Field(default=None, max_length=100)
    delivery_address_id: uuid.UUID | None = None
    price_mode: Literal["net", "gross"]
    header_text: str | None = Field(default=None, max_length=5000)
    footer_text: str | None = Field(default=None, max_length=5000)
    discount_percent: Decimal | None = PercentField
    discount_amount: Decimal | None = MoneyField
    #: Hinweis Lohnanteil (1.1.0, Nr. 91); nicht gesendet = unverändert
    labor_template_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=5000)
    lines: list[OrderLineIn] = Field(default_factory=list, max_length=500)

    _clean = text_fields("customer_order_ref", "header_text", "footer_text", "note")


class OrderUpdate(OrderBody):
    version: int


class OrderCreate(BaseModel):
    partner_id: uuid.UUID


class OrderLineOut(LineOut):
    delivery_date: date | None = None
    #: verfügbarer Bestand (nur Anzeige, keine Reservierung)
    stock: Num | None = None
    shortage: bool = False
    line_key: uuid.UUID | None = None
    #: Lieferstand (0.35.0): gebucht geliefert, gestrichen, offen
    delivered: Num | None = None
    closed: Num | None = None
    closed_reason: str | None = None
    open_quantity: Num | None = None
    #: Retouren (0.36.1): zurückgegeben gesamt und davon mit „Ersatz liefern“ (wieder offen)
    returned: Num | None = None
    replaced: Num | None = None


class OrderReturnOut(BaseModel):
    id: uuid.UUID
    return_number: str
    status: str
    status_label: str
    return_date: date
    replacement: bool
    delivery_number: str


class OrderDeliveryOut(BaseModel):
    id: uuid.UUID
    delivery_number: str
    status: str
    status_label: str
    delivery_date: date


class OrderCalcOut(Totals):
    lines: list[OrderLineOut]


class RevisionOut(BaseModel):
    revision: int
    confirmed_at: datetime
    confirmed_by: str | None


class OrderSummary(BaseModel):
    id: uuid.UUID
    order_number: str
    status: str
    status_label: str
    revision: int
    partner_id: uuid.UUID
    partner: str
    order_date: date
    requested_date: date | None
    customer_order_ref: str | None
    quote_id: uuid.UUID | None
    quote_number: str | None
    net_total: Num
    gross_total: Num
    currency: str
    price_mode: str


class OrderDetail(OrderSummary):
    contact_id: uuid.UUID | None
    form_id: uuid.UUID | None = None
    form_name: str | None = None
    contact_name: str | None
    delivery_address_id: uuid.UUID | None
    delivery_address: str | None
    header_text: str | None
    footer_text: str | None
    discount_percent: Num | None
    discount_amount: Num | None
    labor_template_id: uuid.UUID | None = None
    recipient_address: str
    payment_terms: str | None
    shipping_terms: str | None
    note: str | None
    version: int
    created_by: str | None
    confirmed_at: datetime | None
    confirmed_by: str | None
    cancelled_at: datetime | None
    cancelled_by: str | None
    cancel_reason: str | None
    #: „Als geliefert gekennzeichnet“ (0.32.0, Nr. 57) – Ende des Bedarfs bis zum Lieferschein
    delivered_on: date | None = None
    delivered_at: datetime | None = None
    delivered_by: str | None = None
    delivered_reason: str | None = None
    #: none | partial | complete (aus den gebuchten Lieferscheinen und gestrichenen Resten)
    delivery_status: str = "none"
    deliveries: list[OrderDeliveryOut] = []
    #: Retouren zum Auftrag (0.36.1)
    returns: list[OrderReturnOut] = []
    #: Rechnungen, Gutschriften und Stornos zum Auftrag (0.37.0)
    invoices: list[InvoiceRefOut] = []
    can_create_delivery: bool = False
    can_close_rest: bool = False
    can_deliver: bool = False
    can_undeliver: bool = False
    totals: Totals
    lines: list[OrderLineOut]
    revisions: list[RevisionOut]
    can_edit: bool
    can_confirm: bool
    can_reopen: bool
    can_discard: bool
    can_cancel: bool
    can_delete: bool
    mail_to: str | None = None
    mails: list[MailOut] = []
    can_send: bool = False


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


# ===================================================================== Hilfen


def _order(db: Session, order_id: uuid.UUID, lock: bool = False) -> ErpSalesOrder:
    stmt = select(ErpSalesOrder).where(ErpSalesOrder.id == order_id)
    if lock and core._locking(db):
        stmt = stmt.with_for_update()
    order = db.execute(stmt).scalar()
    if order is None:
        raise not_found("Auftrag")
    return order


def _rows(db: Session, order_id: uuid.UUID) -> list[ErpSalesOrderLine]:
    return list(
        db.execute(
            select(ErpSalesOrderLine)
            .where(ErpSalesOrderLine.order_id == order_id)
            .order_by(ErpSalesOrderLine.position)
        ).scalars()
    )


def _display_status(order: ErpSalesOrder, delivery: str = "none") -> str:
    if order.status == "draft" and order.revision > 0:
        return "changing"
    if order.status == "confirmed" and (order.delivered_on is not None or delivery == "complete"):
        return "delivered"
    if order.status == "confirmed" and delivery == "partial":
        return "partial"
    return order.status


def _summary(db: Session, order: ErpSalesOrder, cls=OrderSummary, **extra):  # noqa: ANN001, ANN202
    delivery = (
        D.delivery_status(D.order_state(db, order)) if order.status == "confirmed" else "none"
    )
    shown = _display_status(order, delivery)
    quote = db.get(ErpQuote, order.quote_id) if order.quote_id else None
    return cls(
        id=order.id,
        order_number=order.order_number,
        status=shown,
        status_label=STATUS_LABELS[shown],
        revision=order.revision,
        partner_id=order.partner_id,
        partner=_partner_label(db.get(ErpPartner, order.partner_id)),
        order_date=order.order_date,
        requested_date=order.requested_date,
        customer_order_ref=order.customer_order_ref,
        quote_id=order.quote_id,
        quote_number=quote.quote_number if quote else None,
        net_total=order.net_total,
        gross_total=order.gross_total,
        currency=order.currency,
        price_mode=order.price_mode,
        **extra,
    )


def _lines_in(rows: list[ErpSalesOrderLine]) -> list[S.LineIn]:
    """Von Hand gesetzte (oder aus Angebot/Bestätigung übernommene) Preise bleiben fest."""
    return [
        S.LineIn(
            kind=r.kind,
            description=r.description,
            item_id=r.item_id,
            quantity=r.quantity,
            unit_price=r.unit_price if r.price_source == "manuell" else None,
            per_quantity=r.per_quantity if r.price_source == "manuell" else None,
            discount_percent=r.discount_percent,
            discount_amount=r.discount_amount,
            tax_rate_id=r.tax_rate_id,
        )
        for r in rows
    ]


def _calculate(
    db: Session,
    partner: ErpPartner,
    day: date,
    price_mode: str,
    lines: list[S.LineIn],
    discount_percent: Decimal | None,
    discount_amount: Decimal | None,
) -> S.Result:
    return S.calculate(db, partner, day, price_mode, lines, discount_percent, discount_amount)


def _calc(db: Session, order: ErpSalesOrder, rows: list[ErpSalesOrderLine]) -> S.Result:
    return _calculate(
        db,
        db.get(ErpPartner, order.partner_id),
        order.order_date,
        order.price_mode,
        _lines_in(rows),
        order.discount_percent,
        order.discount_amount,
    )


def _with_stock(db: Session, line: OrderLineOut) -> OrderLineOut:
    if line.kind == "item" and line.item_id is not None:
        # nur freigegebene, nicht reservierte Ware (Nr. 56 (8): Quarantäne zählt nicht)
        line.stock = BOM.available_stock(db, {line.item_id}, None).get(line.item_id, Decimal(0))
        line.shortage = line.quantity is not None and line.quantity > line.stock
    return line


def _live_line(
    db: Session, line: S.LineOut, row_id: uuid.UUID | None, delivery: date | None
) -> OrderLineOut:
    out = OrderLineOut(**_line_out(line, row_id).model_dump(), delivery_date=delivery)
    return _with_stock(db, out)


def _stored_line(db: Session, row: ErpSalesOrderLine, stock: bool = True) -> OrderLineOut:
    out = OrderLineOut(
        id=row.id,
        position=row.position,
        kind=row.kind,
        description=row.description,
        item_id=row.item_id,
        item_number=row.item_number,
        customer_item_number=row.customer_item_number,
        quantity=row.quantity,
        unit_code=row.unit_code,
        unit_price=row.unit_price,
        per_quantity=row.per_quantity,
        discount_percent=row.discount_percent,
        discount_amount=row.discount_amount,
        tax_rate_id=row.tax_rate_id,
        tax_rate=row.tax_rate,
        line_total=row.line_total,
        price_source=row.price_source,
        delivery_date=row.delivery_date,
        line_key=row.line_key,
    )
    return _with_stock(db, out) if stock else out


def _frozen_totals(order: ErpSalesOrder, rows: list[ErpSalesOrderLine]) -> Totals:
    frozen = [
        S.LineOut(
            position=r.position,
            kind=r.kind,
            description=r.description,
            tax_rate=r.tax_rate,
            line_total=r.line_total,
        )
        for r in rows
    ]
    return _totals(
        S.summarize(frozen, order.price_mode, order.discount_percent, order.discount_amount),
        (order.labor_total, order.labor_text),
    )


def _address(db: Session, address_id: uuid.UUID | None) -> ErpPartnerAddress | None:
    return db.get(ErpPartnerAddress, address_id) if address_id else None


def _contact(db: Session, contact_id: uuid.UUID | None) -> ErpPartnerContact | None:
    return db.get(ErpPartnerContact, contact_id) if contact_id else None


def _revisions(db: Session, order_id: uuid.UUID) -> list[ErpSalesOrderRevision]:
    return list(
        db.execute(
            select(ErpSalesOrderRevision)
            .where(ErpSalesOrderRevision.order_id == order_id)
            .order_by(ErpSalesOrderRevision.revision)
        ).scalars()
    )


def _live_head(db: Session, order: ErpSalesOrder) -> dict:
    """Anschrift, Ansprechpartner, Lieferanschrift und Konditionen aus den Stammdaten."""
    partner = db.get(ErpPartner, order.partner_id)
    contact = _contact(db, order.contact_id)
    contact_name = contact.full_name if contact else None
    address = _address(db, order.delivery_address_id)
    return {
        "contact_name": contact_name,
        "recipient_address": S.recipient_address(partner, contact_name),
        "delivery_address": S.address_text(address) if address else None,
        "payment_terms": _term(db, partner.payment_terms_id),
        "shipping_terms": _term(db, partner.shipping_terms_id),
    }


def _detail(db: Session, user: User, order: ErpSalesOrder) -> OrderDetail:
    perms = permissions_of(db, user)
    rows = _rows(db, order.id)
    if order.status == "draft":
        result = _calc(db, order, rows)
        lines = [
            _live_line(db, line, row.id, row.delivery_date)
            for line, row in zip(result.lines, rows, strict=True)
        ]
        for line, row in zip(lines, rows, strict=True):
            line.line_key = row.line_key
        totals = _totals(result, I.labor_of(db, order.labor_template_id, result, order.currency))
        head = _live_head(db, order)
    else:
        lines = [_stored_line(db, r) for r in rows]
        totals = _frozen_totals(order, rows)
        head = {k: getattr(order, k) for k in _live_head_keys()}
    states = {s.line.line_key: s for s in D.order_state(db, order)}
    for line in lines:
        state = states.get(line.line_key)
        if state is not None:
            line.delivered, line.closed = state.delivered, state.closed
            line.open_quantity = state.open
            line.returned, line.replaced = state.returned, state.replaced
            line.closed_reason = state.closure.reason if state.closure else None
    delivery = D.delivery_status(list(states.values()))
    notes = D.notes_of_order(db, order.id)
    posted = any(n.status == "posted" for n in notes)
    revisions = _revisions(db, order.id)
    names = _names(
        db,
        order.created_by,
        order.delivered_by,
        order.confirmed_by,
        order.cancelled_by,
        *(r.confirmed_by for r in revisions),
    )
    may = "erp.sales.orders" in perms
    draft = order.status == "draft"
    editable = draft and may
    return _summary(
        db,
        order,
        OrderDetail,
        contact_id=order.contact_id,
        form_id=order.form_id,
        form_name=F.name_of(db, order.form_id),
        contact_name=head["contact_name"],
        delivery_address_id=order.delivery_address_id,
        delivery_address=head["delivery_address"],
        header_text=order.header_text,
        footer_text=order.footer_text,
        discount_percent=order.discount_percent,
        discount_amount=order.discount_amount,
        labor_template_id=order.labor_template_id,
        recipient_address=head["recipient_address"] or "",
        payment_terms=head["payment_terms"],
        shipping_terms=head["shipping_terms"],
        note=order.note,
        version=order.version,
        created_by=names.get(order.created_by),
        confirmed_at=order.confirmed_at,
        confirmed_by=names.get(order.confirmed_by),
        cancelled_at=order.cancelled_at,
        cancelled_by=names.get(order.cancelled_by),
        cancel_reason=order.cancel_reason,
        totals=totals,
        lines=lines,
        revisions=[
            RevisionOut(
                revision=r.revision,
                confirmed_at=r.confirmed_at,
                confirmed_by=names.get(r.confirmed_by),
            )
            for r in revisions
        ],
        can_edit=editable,
        can_confirm=editable and not totals.problems and any(r.kind == "item" for r in rows),
        can_reopen=order.status == "confirmed" and may and order.delivered_on is None,
        can_discard=editable and order.revision > 0,
        can_cancel=may
        and order.status != "cancelled"
        and order.revision > 0
        and order.delivered_on is None
        and not posted,
        delivered_on=order.delivered_on,
        delivered_at=order.delivered_at,
        delivered_by=names.get(order.delivered_by),
        delivered_reason=order.delivered_reason,
        delivery_status=delivery,
        deliveries=[
            OrderDeliveryOut(
                id=n.id,
                delivery_number=n.delivery_number,
                status=n.status,
                status_label=D.STATUS_LABELS[n.status],
                delivery_date=n.delivery_date,
            )
            for n in notes
        ],
        returns=[
            OrderReturnOut(
                id=r.id,
                return_number=r.return_number,
                status=r.status,
                status_label=R.STATUS_LABELS[r.status],
                return_date=r.return_date,
                replacement=r.replacement,
                delivery_number=next(
                    (n.delivery_number for n in notes if n.id == r.delivery_id), ""
                ),
            )
            for r in R.returns_of_order(db, order.id)
        ]
        if "erp.returns.read" in perms
        else [],
        invoices=refs(I.invoices_of_order(db, order.id)) if "erp.invoices.read" in perms else [],
        can_create_delivery="erp.delivery.edit" in perms
        and order.status == "confirmed"
        and order.delivered_on is None
        and any(s.open > 0 for s in states.values()),
        can_close_rest=may and order.status == "confirmed",
        can_deliver=may
        and order.status == "confirmed"
        and order.delivered_on is None
        and delivery != "complete",
        can_undeliver=may and order.delivered_on is not None,
        can_delete=editable and order.revision == 0,
        mail_to=M.default_recipient(db, db.get(ErpPartner, order.partner_id), order.contact_id),
        mails=mail_list(db, "order", order.id),
        can_send=may and order.status == "confirmed",
    )


def _live_head_keys() -> tuple[str, ...]:
    return (
        "contact_name",
        "recipient_address",
        "delivery_address",
        "payment_terms",
        "shipping_terms",
    )


def _check_body(db: Session, body: OrderBody, order: ErpSalesOrder | None) -> ErpPartner:
    partner = _customer(db, body.partner_id)
    if order is not None and order.quote_id and body.partner_id != order.partner_id:
        raise HTTPException(
            422, detail="Bei einem aus einem Angebot übernommenen Auftrag bleibt der Kunde fest."
        )
    if body.requested_date is not None and body.requested_date < body.order_date:
        raise HTTPException(422, detail="Der Liefertermin darf nicht vor dem Auftragsdatum liegen.")
    if body.contact_id is not None:
        contact = db.get(ErpPartnerContact, body.contact_id)
        if contact is None or contact.partner_id != partner.id:
            raise HTTPException(422, detail="Der Ansprechpartner gehört nicht zu diesem Kunden.")
    check_labor_template(db, body.labor_template_id)
    if body.delivery_address_id is not None:
        address = db.get(ErpPartnerAddress, body.delivery_address_id)
        if address is None or address.partner_id != partner.id:
            raise HTTPException(422, detail="Die Lieferanschrift gehört nicht zu diesem Kunden.")
        if not address.is_active and (order is None or order.delivery_address_id != address.id):
            raise HTTPException(422, detail="Die Lieferanschrift ist nicht mehr aktiv.")
    for line in body.lines:
        if line.kind == "item" and line.item_id is None:
            raise HTTPException(422, detail="Artikelposition ohne Artikel.")
        if line.tax_rate_id is not None and db.get(ErpTaxRate, line.tax_rate_id) is None:
            raise HTTPException(422, detail="Unbekannter Steuersatz.")
        if line.item_id is not None and db.get(ErpItem, line.item_id) is None:
            raise HTTPException(422, detail="Artikel nicht gefunden.")
        if line.delivery_date is not None and line.delivery_date < body.order_date:
            raise HTTPException(
                422, detail="Ein Liefertermin darf nicht vor dem Auftragsdatum liegen."
            )
    return partner


def _to_core(lines: list[OrderLineIn]) -> list[S.LineIn]:
    return [S.LineIn(**line.model_dump(exclude={"delivery_date", "line_key"})) for line in lines]


def _line_keys(db: Session, order: ErpSalesOrder, body: list[OrderLineIn]) -> list[uuid.UUID]:
    """Schlüssel je Position: vorhandene bleiben, neue Positionen erhalten einen neuen.
    Bereits (teilweise) gelieferte Positionen dürfen nicht entfallen, den Artikel nicht
    wechseln und nicht unter die gelieferte Menge sinken (Nr. 60 L2)."""
    existing = {r.line_key: r for r in _rows(db, order.id)}
    keys, seen = [], set()
    for line in body:
        key = line.line_key
        if key is None or key not in existing or key in seen:
            key = uuid.uuid4()
        seen.add(key)
        keys.append(key)
    done = D.delivered(db, [order.id])
    for (_, key), quantity in done.items():
        if quantity <= 0 or key not in existing:
            continue
        row = existing[key]
        if key not in seen:
            raise HTTPException(
                422,
                detail=f"Position {row.position} ({row.item_number}) ist bereits (teilweise) "
                "geliefert und kann nicht entfallen – stattdessen den Rest streichen.",
            )
        line = body[keys.index(key)]
        if line.kind != "item" or line.item_id != row.item_id:
            raise HTTPException(
                422,
                detail=f"Bei Position {row.position} ist bereits geliefert – der Artikel bleibt.",
            )
        if line.quantity is None or line.quantity < quantity:
            raise HTTPException(
                422,
                detail=f"Position {row.position}: Geliefert sind bereits "
                f"{core.num(quantity)} – die Menge darf nicht kleiner sein.",
            )
    return keys


def _write_lines(
    db: Session,
    order: ErpSalesOrder,
    lines: list[S.LineOut],
    dates: list[date | None],
    keys: list[uuid.UUID],
) -> None:
    for row in _rows(db, order.id):
        db.delete(row)
    db.flush()
    for line, delivery, key in zip(lines, dates, keys, strict=True):
        db.add(
            ErpSalesOrderLine(
                order_id=order.id,
                line_key=key,
                position=line.position,
                kind=line.kind,
                item_id=line.item_id,
                item_number=line.item_number,
                customer_item_number=line.customer_item_number,
                description=line.description or "",
                quantity=line.quantity if line.kind == "item" else None,
                unit_id=line.unit_id,
                unit_code=line.unit_code,
                unit_price=line.unit_price,
                per_quantity=line.per_quantity,
                discount_percent=line.discount_percent,
                discount_amount=line.discount_amount,
                tax_rate_id=line.tax_rate_id,
                tax_rate=line.tax_rate,
                line_total=line.line_total,
                price_source=line.price_source,
                delivery_date=delivery if line.kind == "item" else None,
            )
        )


def _set_totals(order: ErpSalesOrder, result: S.Result) -> None:
    order.net_total, order.tax_total, order.gross_total = (
        result.net_total,
        result.tax_total,
        result.gross_total,
    )


def _primary_contact(db: Session, partner_id: uuid.UUID) -> uuid.UUID | None:
    return db.execute(
        select(ErpPartnerContact.id).where(
            ErpPartnerContact.partner_id == partner_id,
            ErpPartnerContact.is_primary.is_(True),
            ErpPartnerContact.is_active.is_(True),
        )
    ).scalar()


def _default_address(db: Session, partner_id: uuid.UUID) -> uuid.UUID | None:
    return db.execute(
        select(ErpPartnerAddress.id).where(
            ErpPartnerAddress.partner_id == partner_id,
            ErpPartnerAddress.is_default.is_(True),
            ErpPartnerAddress.is_active.is_(True),
        )
    ).scalar()


def _jsonable(value):  # noqa: ANN001, ANN202
    if isinstance(value, Decimal | uuid.UUID):
        return str(value)
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def _snapshot(order: ErpSalesOrder, rows: list[ErpSalesOrderLine], totals: Totals) -> str:
    """Vollständiger Stand einer bestätigten Fassung (Kopf, Positionen, Summen)."""
    data = {
        "order_number": order.order_number,
        "revision": order.revision,
        "quote_id": _jsonable(order.quote_id),
        "head": {k: _jsonable(getattr(order, k)) for k in HEAD_FIELDS},
        "lines": [{k: _jsonable(getattr(r, k)) for k in LINE_FIELDS} for r in rows],
        "totals": json.loads(totals.model_dump_json()),
    }
    return json.dumps(data, ensure_ascii=False)


def _parse(column, value):  # noqa: ANN001, ANN202
    """Wert aus der Fassung in den Spaltentyp zurückwandeln."""
    if value is None:
        return None
    python_type = column.type.python_type
    if python_type is uuid.UUID:
        return uuid.UUID(value)
    if python_type is Decimal:
        return Decimal(value)
    if python_type is date:
        return date.fromisoformat(value)
    return value


def _restore(db: Session, order: ErpSalesOrder, data: dict) -> None:
    table = ErpSalesOrder.__table__.c
    for key, value in data["head"].items():
        setattr(order, key, _parse(table[key], value))
    current = _rows(db, order.id)
    # Fassungen vor 0.35.0 kennen keinen Positionsschlüssel: über Position und Artikel zuordnen
    by_position = {(r.position, str(r.item_id) if r.item_id else None): r.line_key for r in current}
    for row in current:
        db.delete(row)
    db.flush()
    line_table = ErpSalesOrderLine.__table__.c
    for line in data["lines"]:
        values = {k: _parse(line_table[k], v) for k, v in line.items()}
        if values.get("line_key") is None:
            values["line_key"] = by_position.get(
                (line["position"], line.get("item_id")), uuid.uuid4()
            )
        db.add(ErpSalesOrderLine(order_id=order.id, **values))


def _record(db: Session, action: str, actor: User, order: ErpSalesOrder, **details) -> None:
    audit.record(
        db,
        action,
        actor_id=actor.id,
        entity="erp_sales_order",
        entity_id=order.id,
        details={"order_number": order.order_number, **details},
    )


# ===================================================================== Endpunkte


@router.get("/orders", response_model=list[OrderSummary], summary="Kundenaufträge")
def list_orders(
    user: SalesRead,
    db: DbSession,
    status_filter: Literal["open", "draft", "confirmed", "cancelled", "all"] = Query(
        default="open", alias="status"
    ),
    partner_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[OrderSummary]:
    stmt = select(ErpSalesOrder)
    if status_filter == "open":
        stmt = stmt.where(ErpSalesOrder.status.in_(("draft", "confirmed")))
    elif status_filter != "all":
        stmt = stmt.where(ErpSalesOrder.status == status_filter)
    if partner_id:
        stmt = stmt.where(ErpSalesOrder.partner_id == partner_id)
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        quotes = select(ErpQuote.id).where(
            func.lower(ErpQuote.quote_number).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpSalesOrder.order_number).contains(term, autoescape=True),
                func.lower(ErpSalesOrder.customer_order_ref).contains(term, autoescape=True),
                ErpSalesOrder.partner_id.in_(partners),
                ErpSalesOrder.quote_id.in_(quotes),
            )
        )
    rows = db.execute(
        stmt.order_by(ErpSalesOrder.order_date.desc(), ErpSalesOrder.order_number.desc()).limit(
            limit
        )
    ).scalars()
    return [_summary(db, r) for r in rows]


@router.post(
    "/orders", response_model=OrderDetail, status_code=201, summary="Auftrag ohne Angebot anlegen"
)
def create_order(body: OrderCreate, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    """Neuer Entwurf mit Vorschlägen aus dem Kunden: Standard-Ansprechpartner,
    Standard-Lieferanschrift, Preisausweis und Standardrabatt."""
    partner = _customer(db, body.partner_id)
    if not partner.is_active:
        raise HTTPException(422, detail="Der Kunde ist nicht aktiv.")
    today = core.today_berlin()
    order = ErpSalesOrder(
        order_number=core.next_number(db, "AU", today.year),
        status="draft",
        revision=0,
        partner_id=partner.id,
        contact_id=_primary_contact(db, partner.id),
        form_id=F.default_for(db, actor, "order"),
        delivery_address_id=_default_address(db, partner.id),
        order_date=today,
        price_mode=partner.price_display,
        currency="EUR",
        discount_percent=partner.default_discount_percent,
        labor_template_id=I.default_labor_template(db),
        version=1,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(order)
    db.flush()
    _record(db, "erp.order.created", actor, order)
    db.commit()
    return _detail(db, actor, order)


@router.post(
    "/quotes/{quote_id}/order",
    response_model=OrderDetail,
    status_code=201,
    summary="Angebot in einen Auftrag übernehmen",
)
def order_from_quote(quote_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    """Einmal je Angebot. Das Angebot gilt danach als angenommen; Positionen, Preise, Rabatte
    und Texte werden unverändert übernommen (Preise fest)."""
    stmt = select(ErpQuote).where(ErpQuote.id == quote_id)
    if core._locking(db):
        stmt = stmt.with_for_update()
    quote = db.execute(stmt).scalar()
    if quote is None:
        raise not_found("Angebot")
    existing = db.execute(
        select(ErpSalesOrder.order_number).where(
            ErpSalesOrder.quote_id == quote.id, ErpSalesOrder.status != "cancelled"
        )
    ).scalar()
    if existing:
        raise conflict(f"Aus diesem Angebot wurde bereits der Auftrag {existing} angelegt.")
    if quote.status not in ("issued", "accepted"):
        raise conflict("Nur ausgegebene oder angenommene Angebote lassen sich übernehmen.")
    partner = _customer(db, quote.partner_id)
    if not partner.is_active:
        raise HTTPException(422, detail="Der Kunde ist nicht aktiv.")
    today = core.today_berlin()
    order = ErpSalesOrder(
        order_number=core.next_number(db, "AU", today.year),
        status="draft",
        revision=0,
        partner_id=partner.id,
        contact_id=quote.contact_id,
        form_id=F.carry(db, actor, "order", quote.form_id),
        quote_id=quote.id,
        delivery_address_id=_default_address(db, partner.id),
        order_date=today,
        customer_order_ref=quote.customer_reference,
        price_mode=quote.price_mode,
        currency=quote.currency,
        header_text=quote.header_text,
        footer_text=quote.footer_text,
        discount_percent=quote.discount_percent,
        discount_amount=quote.discount_amount,
        labor_template_id=quote.labor_template_id,
        net_total=quote.net_total,
        tax_total=quote.tax_total,
        gross_total=quote.gross_total,
        version=1,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(order)
    db.flush()
    lines = db.execute(
        select(ErpQuoteLine)
        .where(ErpQuoteLine.quote_id == quote.id)
        .order_by(ErpQuoteLine.position)
    ).scalars()
    for row in lines:
        db.add(
            ErpSalesOrderLine(
                order_id=order.id,
                **{k: getattr(row, k) for k in LINE_FIELDS if k not in QUOTE_EXCLUDED},
                # Preise des Angebots bleiben im Auftrag fest
                price_source="manuell" if row.kind == "item" else None,
            )
        )
    if quote.status == "issued":
        quote.status = "accepted"
        quote.decided_at = utcnow()
        quote.decided_by = actor.id
        quote.decision_note = f"Auftrag {order.order_number}"
        quote.version += 1
    audit.record(
        db,
        "erp.quote.ordered",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"quote_number": quote.quote_number, "order_number": order.order_number},
    )
    _record(db, "erp.order.created", actor, order, quote_number=quote.quote_number)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Aus diesem Angebot wurde bereits ein Auftrag angelegt.") from None
    return _detail(db, actor, order)


@router.get("/orders/{order_id}", response_model=OrderDetail, summary="Auftrag")
def get_order(order_id: uuid.UUID, user: SalesRead, db: DbSession) -> OrderDetail:
    return _detail(db, user, _order(db, order_id))


@router.post(
    "/orders/calculate", response_model=OrderCalcOut, summary="Auftrag berechnen (Vorschau)"
)
def calculate_order(body: OrderBody, user: OrdersEdit, db: DbSession) -> OrderCalcOut:
    """Berechnet Preise, Rabatte, Steuer und Bestand wie beim Speichern – ohne zu speichern."""
    partner = _check_body(db, body, None)
    result = _calculate(
        db,
        partner,
        body.order_date,
        body.price_mode,
        _to_core(body.lines),
        body.discount_percent,
        body.discount_amount,
    )
    labor = I.labor_of(db, body.labor_template_id, result, "EUR")
    return OrderCalcOut(
        **_totals(result, labor).model_dump(),
        lines=[
            _live_line(db, line, None, raw.delivery_date)
            for line, raw in zip(result.lines, body.lines, strict=True)
        ],
    )


@router.put("/orders/{order_id}", response_model=OrderDetail, summary="Auftragsentwurf speichern")
def update_order(
    order_id: uuid.UUID, body: OrderUpdate, actor: OrdersEdit, db: DbSession
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    if order.status != "draft":
        raise conflict(
            "Ein bestätigter Auftrag muss zuerst über „Ändern“ geöffnet werden."
            if order.status == "confirmed"
            else "Ein stornierter Auftrag kann nicht geändert werden."
        )
    if body.version != order.version:
        raise conflict("Der Auftrag wurde zwischenzeitlich geändert. Bitte neu laden.")
    partner = _check_body(db, body, order)
    if "form_id" in body.model_fields_set:
        try:
            F.check_choice(db, actor, "order", body.form_id, order.form_id)
        except F.FormError as exc:
            raise HTTPException(422, detail=str(exc)) from None
        order.form_id = body.form_id
    if "labor_template_id" in body.model_fields_set:
        order.labor_template_id = body.labor_template_id
    keys = _line_keys(db, order, body.lines)
    for key in (
        "partner_id",
        "contact_id",
        "order_date",
        "requested_date",
        "customer_order_ref",
        "delivery_address_id",
        "price_mode",
        "header_text",
        "footer_text",
        "discount_percent",
        "discount_amount",
        "note",
    ):
        setattr(order, key, getattr(body, key))
    result = _calculate(
        db,
        partner,
        order.order_date,
        order.price_mode,
        _to_core(body.lines),
        order.discount_percent,
        order.discount_amount,
    )
    _write_lines(db, order, result.lines, [line.delivery_date for line in body.lines], keys)
    _set_totals(order, result)
    order.version += 1
    order.updated_by = actor.id
    _record(db, "erp.order.updated", actor, order, lines=len(result.lines))
    db.commit()
    return _detail(db, actor, order)


@router.post(
    "/orders/{order_id}/confirm",
    response_model=OrderDetail,
    summary="Auftrag bestätigen (neue Fassung der Auftragsbestätigung)",
)
def confirm_order(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    if order.status != "draft":
        raise conflict(
            "Der Auftrag ist bereits bestätigt."
            if order.status == "confirmed"
            else "Ein stornierter Auftrag kann nicht bestätigt werden."
        )
    rows = _rows(db, order.id)
    if not any(r.kind == "item" for r in rows):
        raise HTTPException(422, detail="Der Auftrag enthält keine Artikelposition.")
    result = _calc(db, order, rows)
    if result.problems:
        raise HTTPException(422, detail="Bitte zuerst klären: " + " ".join(result.problems[:5]))
    partner = db.get(ErpPartner, order.partner_id)
    if not partner.is_active:
        raise HTTPException(422, detail="Der Kunde ist nicht aktiv.")
    # Preise, Steuersätze und Beträge festschreiben (auch ermittelte Preise)
    for row, line in zip(rows, result.lines, strict=True):
        row.unit_price, row.per_quantity = line.unit_price, line.per_quantity
        row.tax_rate_id, row.tax_rate = line.tax_rate_id, line.tax_rate
        row.line_total, row.description = line.line_total, line.description or row.description
        row.item_number, row.unit_code = line.item_number, line.unit_code
        row.price_source = line.price_source
    for key, value in _live_head(db, order).items():
        setattr(order, key, value)
    _set_totals(order, result)
    # Lohnanteil und Hinweistext festschreiben (1.1.0, Nr. 91)
    order.labor_total, order.labor_text = I.labor_of(
        db, order.labor_template_id, result, order.currency
    )
    order.status = "confirmed"
    order.revision += 1
    order.confirmed_at = utcnow()
    order.confirmed_by = actor.id
    order.version += 1
    db.flush()
    db.add(
        ErpSalesOrderRevision(
            order_id=order.id,
            revision=order.revision,
            confirmed_at=order.confirmed_at,
            confirmed_by=actor.id,
            data=_snapshot(order, rows, _totals(result, (order.labor_total, order.labor_text))),
        )
    )
    _record(db, "erp.order.confirmed", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.post(
    "/orders/{order_id}/reopen",
    response_model=OrderDetail,
    summary="Bestätigten Auftrag zum Ändern öffnen",
)
def reopen_order(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    """Die zuletzt bestätigte Fassung bleibt gültig, bis eine neue bestätigt wird.
    Die bestätigten Preise bleiben fest (änderbar wie ein von Hand gesetzter Preis)."""
    order = _order(db, order_id, lock=True)
    if order.status != "confirmed":
        raise conflict("Nur bestätigte Aufträge lassen sich zum Ändern öffnen.")
    if order.delivered_on is not None:
        raise conflict("Der Auftrag ist als geliefert gekennzeichnet – bitte zuerst zurücknehmen.")
    for row in _rows(db, order.id):
        if row.kind == "item":
            row.price_source = "manuell"
    order.status = "draft"
    order.version += 1
    order.updated_by = actor.id
    _record(db, "erp.order.reopened", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.post(
    "/orders/{order_id}/discard",
    response_model=OrderDetail,
    summary="Änderung verwerfen (zuletzt bestätigte Fassung wiederherstellen)",
)
def discard_changes(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    if order.status != "draft" or order.revision == 0:
        raise conflict("Es gibt keine bestätigte Fassung, die wiederhergestellt werden kann.")
    last = db.execute(
        select(ErpSalesOrderRevision).where(
            ErpSalesOrderRevision.order_id == order.id,
            ErpSalesOrderRevision.revision == order.revision,
        )
    ).scalar_one()
    _restore(db, order, json.loads(last.data))
    order.status = "confirmed"
    order.version += 1
    order.updated_by = actor.id
    _record(db, "erp.order.discarded", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.post("/orders/{order_id}/cancel", response_model=OrderDetail, summary="Auftrag stornieren")
def cancel_order(
    order_id: uuid.UUID, body: CancelIn, actor: OrdersEdit, db: DbSession
) -> OrderDetail:
    """Nur bestätigte Aufträge (auch während einer Änderung); ein nie bestätigter Entwurf wird
    gelöscht. Offene Änderungen werden verworfen; die bestätigten Fassungen bleiben erhalten."""
    order = _order(db, order_id, lock=True)
    if order.status == "cancelled":
        raise conflict("Der Auftrag ist bereits storniert.")
    if order.delivered_on is not None:
        raise conflict("Der Auftrag ist als geliefert gekennzeichnet – bitte zuerst zurücknehmen.")
    if order.revision == 0:
        raise conflict("Ein nie bestätigter Entwurf wird gelöscht, nicht storniert.")
    if D.has_posted(db, order.id):
        raise conflict(
            "Zum Auftrag gibt es gebuchte Lieferscheine – bitte offene Mengen streichen "
            "statt zu stornieren."
        )
    if order.status == "draft":
        last = db.execute(
            select(ErpSalesOrderRevision).where(
                ErpSalesOrderRevision.order_id == order.id,
                ErpSalesOrderRevision.revision == order.revision,
            )
        ).scalar_one()
        _restore(db, order, json.loads(last.data))
    order.status = "cancelled"
    order.cancelled_at = utcnow()
    order.cancelled_by = actor.id
    order.cancel_reason = body.reason
    order.version += 1
    _record(db, "erp.order.cancelled", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


class DeliveredIn(BaseModel):
    #: leer = heute
    delivered_on: date | None = None
    #: Pflicht (Nr. 60 L8): nur für Sonderfälle, z. B. Lieferung vor Einführung der Lieferscheine
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


@router.post(
    "/orders/{order_id}/delivered",
    response_model=OrderDetail,
    summary="Als geliefert kennzeichnen (Sonderfall, mit Begründung)",
)
def mark_delivered(
    order_id: uuid.UUID, body: DeliveredIn, actor: OrdersEdit, db: DbSession
) -> OrderDetail:
    """Nr. 57 (1), Nr. 60 L8: Sonderfall ohne Lieferschein – der Auftrag zählt danach nicht mehr
    als Bedarf und lässt sich nicht mehr beliefern. Die Begründung ist Pflicht."""
    order = _order(db, order_id, lock=True)
    if order.status != "confirmed":
        raise conflict("Nur bestätigte Aufträge lassen sich als geliefert kennzeichnen.")
    if order.delivered_on is not None:
        raise conflict("Der Auftrag ist bereits als geliefert gekennzeichnet.")
    today = core.today_berlin()
    day = body.delivered_on or today
    if day > today:
        raise HTTPException(422, detail="Das Lieferdatum darf nicht in der Zukunft liegen.")
    if day < order.order_date:
        raise HTTPException(422, detail="Das Lieferdatum liegt vor dem Auftragsdatum.")
    order.delivered_on, order.delivered_at, order.delivered_by = day, utcnow(), actor.id
    order.delivered_reason = body.reason
    order.version += 1
    _record(db, "erp.order.delivered", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.post(
    "/orders/{order_id}/undeliver",
    response_model=OrderDetail,
    summary="Kennzeichnung „geliefert“ zurücknehmen",
)
def undo_delivered(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    if order.delivered_on is None:
        raise conflict("Der Auftrag ist nicht als geliefert gekennzeichnet.")
    order.delivered_on, order.delivered_at, order.delivered_by = None, None, None
    order.delivered_reason = None
    order.version += 1
    _record(db, "erp.order.undelivered", actor, order, revision=order.revision)
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


class CloseRestIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


@router.post(
    "/orders/{order_id}/lines/{line_key}/close",
    response_model=OrderDetail,
    summary="Rest einer Position streichen (kein Bedarf, nicht mehr lieferbar)",
)
def close_rest(
    order_id: uuid.UUID, line_key: uuid.UUID, body: CloseRestIn, actor: OrdersEdit, db: DbSession
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    try:
        D.close_rest(db, actor, order, line_key, body.reason)
    except D.DeliveryError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.delete(
    "/orders/{order_id}/lines/{line_key}/close",
    response_model=OrderDetail,
    summary="Gestrichenen Rest wieder öffnen",
)
def reopen_rest(
    order_id: uuid.UUID, line_key: uuid.UUID, actor: OrdersEdit, db: DbSession
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    try:
        D.reopen_rest(db, actor, order, line_key)
    except D.DeliveryError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    db.commit()
    P.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.delete("/orders/{order_id}", status_code=204, summary="Auftragsentwurf löschen")
def delete_order(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> Response:
    order = _order(db, order_id, lock=True)
    if order.status != "draft" or order.revision > 0:
        raise conflict("Nur nie bestätigte Entwürfe lassen sich löschen – sonst stornieren.")
    number = order.order_number
    for row in _rows(db, order.id):
        db.delete(row)
    db.delete(order)
    audit.record(
        db,
        "erp.order.deleted",
        actor_id=actor.id,
        entity="erp_sales_order",
        entity_id=order_id,
        details={"order_number": number},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ===================================================================== PDF


def _doc_from(db: Session, data: dict, *, draft: bool, notice: str | None) -> sales_pdf.SalesDoc:
    head, totals = data["head"], data["totals"]
    company = S.company(db)
    partner = db.get(ErpPartner, uuid.UUID(head["partner_id"]))
    order_date = date.fromisoformat(head["order_date"])
    meta = [
        ("Auftrags-Nr.", data["order_number"]),
        ("Datum", sales_pdf.de_date(order_date)),
        ("Kunden-Nr.", partner.partner_number),
    ]
    if head.get("customer_order_ref"):
        meta.append(("Ihre Bestellung", head["customer_order_ref"]))
    if data.get("quote_number"):
        meta.append(("Unser Angebot", data["quote_number"]))
    if data.get("creator"):
        meta.append(("Ansprechpartner", data["creator"]))
    if company.get("phone"):
        meta.append(("Telefon", company["phone"]))
    if company.get("email"):
        meta.append(("E-Mail", company["email"]))
    terms = []
    if head.get("requested_date"):
        terms.append(
            ("Liefertermin", sales_pdf.de_date(date.fromisoformat(head["requested_date"])))
        )
    if head.get("delivery_address"):
        terms.append(("Lieferanschrift", head["delivery_address"]))
    if head.get("payment_terms"):
        terms.append(("Zahlungsbedingung", head["payment_terms"]))
    if head.get("shipping_terms"):
        terms.append(("Lieferbedingung", head["shipping_terms"]))

    def num(value):  # noqa: ANN001, ANN202
        return Decimal(value) if value is not None else None

    lines = []
    for line in data["lines"]:
        if line["kind"] == "item" and line.get("line_total") is None:
            continue
        note = None
        if line.get("delivery_date"):
            note = "Liefertermin " + sales_pdf.de_date(date.fromisoformat(line["delivery_date"]))
        lines.append(
            sales_pdf.DocLine(
                kind=line["kind"],
                description=line["description"],
                item_number=line.get("item_number"),
                customer_item_number=line.get("customer_item_number"),
                quantity=num(line.get("quantity")),
                unit=line.get("unit_code"),
                unit_price=num(line.get("unit_price")),
                per_quantity=num(line.get("per_quantity")),
                discount_percent=num(line.get("discount_percent")),
                discount_amount=num(line.get("discount_amount")),
                tax_rate=num(line.get("tax_rate")),
                line_total=num(line.get("line_total")),
                note=note,
            )
        )
    return sales_pdf.SalesDoc(
        title="Auftragsbestätigung",
        number=data["order_number"],
        recipient_address=head.get("recipient_address") or "",
        meta=meta,
        lines=lines,
        price_mode=head["price_mode"],
        currency=head["currency"],
        subtotal=Decimal(totals["subtotal"]),
        discount_percent=num(head.get("discount_percent")),
        discount_amount=num(head.get("discount_amount")),
        discount_total=Decimal(totals["discount_total"]),
        taxes=[(Decimal(t["rate"]), Decimal(t["net"]), Decimal(t["tax"])) for t in totals["taxes"]],
        net_total=Decimal(totals["net_total"]),
        tax_total=Decimal(totals["tax_total"]),
        gross_total=Decimal(totals["gross_total"]),
        header_text=head.get("header_text"),
        footer_text=head.get("footer_text"),
        terms=terms,
        labor_total=num(totals.get("labor_total")) or None,
        labor_text=totals.get("labor_text"),
        draft=draft,
        notice=notice,
    )


def _draft_data(db: Session, user: User, order: ErpSalesOrder) -> dict:
    """Entwurf wie er bei der Bestätigung festgeschrieben würde (ohne zu speichern)."""
    detail = _detail(db, user, order)
    head = {k: _jsonable(getattr(order, k)) for k in HEAD_FIELDS}
    head.update(
        contact_name=detail.contact_name,
        recipient_address=detail.recipient_address,
        delivery_address=detail.delivery_address,
        payment_terms=detail.payment_terms,
        shipping_terms=detail.shipping_terms,
    )
    lines = [{k: _jsonable(getattr(line, k, None)) for k in LINE_FIELDS} for line in detail.lines]
    return {
        "order_number": order.order_number,
        "head": head,
        "lines": lines,
        "totals": json.loads(detail.totals.model_dump_json()),
    }


def _pdf(
    db: Session, user: User, order: ErpSalesOrder, revision: int | None
) -> tuple[bytes, int, bool]:
    """PDF der Auftragsbestätigung: (Inhalt, gezeigte Fassung, Entwurf?)."""
    revisions = {r.revision: r for r in _revisions(db, order.id)}
    if revision is None and order.status == "draft":
        data, draft, shown = _draft_data(db, user, order), True, order.revision + 1
    else:
        shown = revision or order.revision
        if shown not in revisions:
            raise not_found("Fassung")
        data, draft = json.loads(revisions[shown].data), False
    quote = db.get(ErpQuote, order.quote_id) if order.quote_id else None
    data["quote_number"] = quote.quote_number if quote else None
    data["creator"] = _names(db, order.created_by).get(order.created_by)
    notice_parts = []
    if shown > 1:
        previous = revisions.get(shown - 1)
        when = (
            f" vom {sales_pdf.de_date(previous.confirmed_at.date())}"
            if previous is not None
            else ""
        )
        notice_parts.append(f"{shown}. Fassung – ersetzt die Auftragsbestätigung{when}.")
    if not draft and shown < max(revisions, default=0):
        notice_parts.append(f"Diese Fassung ist durch die {max(revisions)}. Fassung ersetzt.")
    if order.status == "cancelled" and not draft:
        notice_parts.append("Der Auftrag wurde storniert.")
    doc = _doc_from(db, data, draft=draft, notice=" ".join(notice_parts) or None)
    company = S.company(db)
    logo = ORG.logo_path()
    form_id = data["head"].get("form_id")
    content = sales_pdf.render(
        doc,
        company,
        logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        S.sender_line(company),
        F.pages_for(
            db,
            uuid.UUID(form_id) if form_id else None,
            date.fromisoformat(data["head"]["order_date"]),
        ),
    )
    return content, shown, draft


@router.get("/orders/{order_id}/pdf", summary="Auftragsbestätigung als PDF")
def order_pdf(
    order_id: uuid.UUID,
    user: SalesRead,
    db: DbSession,
    revision: int | None = Query(default=None, ge=1),
) -> Response:
    """Ohne ``revision``: Entwurf (Wasserzeichen „ENTWURF“) bzw. die gültige Fassung.
    Mit ``revision``: genau diese bestätigte Fassung – auch wenn sie inzwischen ersetzt ist."""
    order = _order(db, order_id)
    content, shown, draft = _pdf(db, user, order, revision)
    _record(db, "erp.order.pdf", user, order, revision=None if draft else shown, draft=draft)
    db.commit()
    suffix = "-entwurf" if draft else f"-{shown}"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="auftragsbestaetigung-{order.order_number}{suffix}.pdf"'
            ),
            "Cache-Control": "private, no-store",
        },
    )


def _order_values(db: Session, order: ErpSalesOrder, shown: int) -> MT.Values:
    partner = db.get(ErpPartner, order.partner_id)
    return MT.Values(
        number=order.order_number,
        day=order.order_date,
        partner=partner.name if partner else "",
        contact=order.contact_name,
        firm=S.company(db).get("name"),
        revision=shown,
    )


def _sendable_order(order: ErpSalesOrder) -> None:
    if order.status != "confirmed":
        raise conflict(
            "Versendet wird nur ein bestätigter Auftrag – bitte zuerst bestätigen."
            if order.status == "draft"
            else "Ein stornierter Auftrag wird nicht versendet."
        )


@router.get(
    "/orders/{order_id}/mail-draft",
    response_model=MailDraftOut,
    summary="Vorbelegung für den Versand einer Auftragsbestätigung",
)
def order_mail_draft(order_id: uuid.UUID, actor: OrdersEdit, db: DbSession) -> MailDraftOut:
    order = _order(db, order_id)
    _sendable_order(order)
    partner = db.get(ErpPartner, order.partner_id)
    subject, text = MT.render(db, "order", _order_values(db, order, order.revision))
    return MailDraftOut(
        to=M.default_recipient(db, partner, order.contact_id), subject=subject, body=text
    )


@router.post(
    "/orders/{order_id}/send",
    response_model=OrderDetail,
    summary="Auftragsbestätigung (gültige Fassung) per E-Mail senden",
)
def send_order(order_id: uuid.UUID, body: SendIn, actor: OrdersEdit, db: DbSession) -> OrderDetail:
    """Nur bestätigte Aufträge; gesendet wird die gültige Fassung. Jeder Versuch wird
    protokolliert."""
    order = _order(db, order_id)
    _sendable_order(order)
    content, shown, _ = _pdf(db, actor, order, None)
    partner = db.get(ErpPartner, order.partner_id)
    subject, text = MT.compose(
        db, "order", _order_values(db, order, shown), body.subject, body.body
    )
    try:
        M.send(
            db,
            actor,
            kind="order",
            document_id=order.id,
            revision=shown,
            to=body.to or M.default_recipient(db, partner, order.contact_id),
            subject=subject,
            body=text,
            filename=f"Auftragsbestaetigung-{order.order_number}-{shown}.pdf",
            pdf=content,
        )
    except M.MailFailed as exc:
        raise HTTPException(exc.status, detail=exc.detail) from None
    return _detail(db, actor, order)
