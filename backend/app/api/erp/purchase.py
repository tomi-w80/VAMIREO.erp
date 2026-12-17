"""Einkauf (EK-001 … EK-010): Lieferanten je Artikel, Bestellvorschläge, Freigabe,
Bestellausgabe (PDF/E-Mail) und Wareneingang mit Belegen.

Jeder Endpunkt prüft das passende Recht serverseitig (AUTH-001). Preise sieht nur, wer
„Preise ansehen“ hat oder Vorschläge freigeben darf. Gebucht wird nur in sichtbaren Lagern.
"""

import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.erp import batches, planning
from app.erp import forms as F
from app.erp import mail_texts as MT
from app.erp import purchase as P
from app.erp import sales as S
from app.erp import stock as core
from app.erp.access import visible_warehouses
from app.erp.models import (
    RECEIPT_DOCUMENT_KINDS,
    ErpBatch,
    ErpBin,
    ErpGoodsReceipt,
    ErpGoodsReceiptLine,
    ErpItem,
    ErpItemSupplier,
    ErpPartner,
    ErpPurchaseOrder,
    ErpPurchaseOrderEvent,
    ErpPurchaseOrderLine,
    ErpPurchaseProposal,
    ErpReceiptDocument,
    ErpUnit,
    ErpWarehouse,
)
from app.erp.values import NUMBER_RE
from app.files import attachments as FILES
from app.files import organization as ORG
from app.files.upload import read_upload
from app.mail import config as mail_config
from app.mail import smtp
from app.models import User
from app.permissions import Perm, permissions_of
from app.reports import erp_pdf, sales_pdf

router = APIRouter(prefix="/purchase", tags=["ERP – Einkauf"])
PurchaseRead = Perm("erp.purchase.read")
Conditions = Perm("erp.purchase.conditions")
Approve = Perm("erp.purchase.approve")
Send = Perm("erp.purchase.send")
Receive = Perm("erp.purchase.receive")
CatalogsManage = Perm("erp.catalogs.manage")
DocumentKind = Literal["delivery_note", "customs", "certificate", "invoice", "other"]

EMAIL_RE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
FILE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "sandbox; default-src 'none'",
}


def _sees_prices(perms: set[str]) -> bool:
    return "erp.prices.read" in perms or "erp.purchase.approve" in perms


def _partner_label(partner: ErpPartner | None) -> str | None:
    return f"{partner.partner_number} {partner.name}" if partner else None


def _units(db: Session) -> dict[uuid.UUID, str]:
    return dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())


def _raise(exc: P.PurchaseError | core.StockError) -> HTTPException:
    if isinstance(exc, P.PurchaseError) and (exc.changes or exc.issues):
        detail = {
            "message": str(exc),
            "changes": exc.changes,
            "issues": [{"code": c, "text": P.ISSUES[c]} for c in exc.issues],
        }
        return HTTPException(exc.status, detail=detail)
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Lieferanten je Artikel


class SupplierOut(BaseModel):
    id: uuid.UUID
    partner_id: uuid.UUID
    partner: str
    partner_active: bool
    valid_from: date
    valid_until: date | None
    preferred: bool
    lead_time_days: int
    supplier_item_number: str | None
    note: str | None
    #: heute gültig (beide Grenztage zählen)
    current: bool


class SupplierIn(BaseModel):
    partner_id: uuid.UUID
    valid_from: date
    valid_until: date | None = None
    preferred: bool = False
    lead_time_days: int = Field(default=0, ge=0, le=999)
    supplier_item_number: str | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=300)

    _clean = text_fields("supplier_item_number", "note")

    @model_validator(mode="after")
    def _range(self) -> "SupplierIn":
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValueError("„Gültig bis“ darf nicht vor „Gültig ab“ liegen.")
        return self


def _suppliers(db: Session, item_id: uuid.UUID) -> list[SupplierOut]:
    today = core.today_berlin()
    rows = db.execute(
        select(ErpItemSupplier, ErpPartner)
        .join(ErpPartner, ErpPartner.id == ErpItemSupplier.partner_id)
        .where(ErpItemSupplier.item_id == item_id)
        .order_by(ErpItemSupplier.valid_from.desc(), ErpPartner.partner_number)
    ).all()
    return [
        SupplierOut(
            id=s.id,
            partner_id=p.id,
            partner=_partner_label(p),
            partner_active=p.is_active and p.is_supplier,
            valid_from=s.valid_from,
            valid_until=s.valid_until,
            preferred=s.preferred,
            lead_time_days=s.lead_time_days,
            supplier_item_number=s.supplier_item_number,
            note=s.note,
            current=s.valid_on(today),
        )
        for s, p in rows
    ]


def _item(db: Session, item_id: uuid.UUID) -> ErpItem:
    item = db.get(ErpItem, item_id)
    if item is None:
        raise not_found("Artikel")
    return item


def _check_supplier(
    db: Session, item: ErpItem, body: SupplierIn, own_id: uuid.UUID | None = None
) -> None:
    if item.item_type != "purchased":
        raise HTTPException(
            422, detail="Lieferanten lassen sich nur Einkaufsteilen zuordnen (Artikelart)."
        )
    partner = db.get(ErpPartner, body.partner_id)
    if partner is None or not partner.is_active or not partner.is_supplier:
        raise HTTPException(422, detail="Bitte einen aktiven Lieferanten wählen.")
    if body.supplier_item_number and not NUMBER_RE.match(body.supplier_item_number):
        raise HTTPException(422, detail="Lieferanten-Artikelnummer enthält unzulässige Zeichen.")
    # Gleicher Lieferant, überlappender Zeitraum → mehrdeutig (Wiederbeschaffungszeit)
    others = db.execute(
        select(ErpItemSupplier).where(
            ErpItemSupplier.item_id == item.id, ErpItemSupplier.partner_id == partner.id
        )
    ).scalars()
    far = date.max
    for other in others:
        if other.id == own_id:
            continue
        if body.valid_from <= (other.valid_until or far) and other.valid_from <= (
            body.valid_until or far
        ):
            raise conflict(
                "Dieser Lieferant ist dem Artikel im gewählten Zeitraum bereits zugeordnet."
            )


@router.get(
    "/items/{item_id}/suppliers",
    response_model=list[SupplierOut],
    summary="Lieferanten eines Artikels",
)
def list_suppliers(item_id: uuid.UUID, user: PurchaseRead, db: DbSession) -> list[SupplierOut]:
    return _suppliers(db, _item(db, item_id).id)


@router.post(
    "/items/{item_id}/suppliers",
    response_model=list[SupplierOut],
    status_code=201,
    summary="Lieferant zuordnen",
)
def add_supplier(
    item_id: uuid.UUID, body: SupplierIn, actor: Conditions, db: DbSession
) -> list[SupplierOut]:
    item = _item(db, item_id)
    _check_supplier(db, item, body)
    row = ErpItemSupplier(item_id=item.id, created_by=actor.id, updated_by=actor.id)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit.record(
        db,
        "erp.purchase.supplier_added",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item.id,
        details={"assignment": str(row.id)},
    )
    db.commit()
    return _suppliers(db, item.id)


def _assignment(db: Session, assignment_id: uuid.UUID) -> ErpItemSupplier:
    row = db.get(ErpItemSupplier, assignment_id)
    if row is None:
        raise not_found("Lieferantenzuordnung")
    return row


@router.put(
    "/suppliers/{assignment_id}",
    response_model=list[SupplierOut],
    summary="Lieferantenzuordnung ändern",
)
def update_supplier(
    assignment_id: uuid.UUID, body: SupplierIn, actor: Conditions, db: DbSession
) -> list[SupplierOut]:
    row = _assignment(db, assignment_id)
    item = _item(db, row.item_id)
    _check_supplier(db, item, body, own_id=row.id)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.updated_by = actor.id
    audit.record(
        db,
        "erp.purchase.supplier_updated",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item.id,
        details={"assignment": str(row.id)},
    )
    db.commit()
    return _suppliers(db, item.id)


@router.delete(
    "/suppliers/{assignment_id}",
    response_model=list[SupplierOut],
    summary="Lieferantenzuordnung entfernen",
)
def delete_supplier(
    assignment_id: uuid.UUID, actor: Conditions, db: DbSession
) -> list[SupplierOut]:
    row = _assignment(db, assignment_id)
    item_id = row.item_id
    db.delete(row)
    audit.record(
        db,
        "erp.purchase.supplier_removed",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item_id,
        details={"assignment": str(assignment_id)},
    )
    db.commit()
    return _suppliers(db, item_id)


# ===================================================================== Einstellungen


class SettingsOut(BaseModel):
    delivery_address: str | None
    #: Lagerplatz, in den geprüfte Wareneingänge umgebucht werden (0.33.0, Nr. 58 (5))
    release_target_bin_id: uuid.UUID | None = None


class SettingsIn(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=P.MAX_ADDRESS)
    release_target_bin_id: uuid.UUID | None = None

    _clean = text_fields("delivery_address")


def _settings_out(db: Session) -> SettingsOut:
    raw = ORG.get(db, batches.RELEASE_TARGET_BIN)
    try:
        target = uuid.UUID(raw) if raw else None
    except ValueError:
        target = None
    return SettingsOut(
        delivery_address=ORG.get(db, P.DELIVERY_ADDRESS), release_target_bin_id=target
    )


@router.get("/settings", response_model=SettingsOut, summary="Einstellungen Einkauf")
def get_settings_(user: PurchaseRead, db: DbSession) -> SettingsOut:
    return _settings_out(db)


@router.put("/settings", response_model=SettingsOut, summary="Einstellungen Einkauf ändern")
def put_settings(body: SettingsIn, actor: CatalogsManage, db: DbSession) -> SettingsOut:
    value = (body.delivery_address or "").strip() or None
    if body.release_target_bin_id is not None:
        place = db.get(ErpBin, body.release_target_bin_id)
        warehouse = db.get(ErpWarehouse, place.warehouse_id) if place else None
        if place is None or warehouse is None or not place.is_active:
            raise HTTPException(422, detail="Der Lagerplatz ist unbekannt oder deaktiviert.")
        if warehouse.kind in ("receiving", "quarantine", "scrap"):
            raise HTTPException(
                422,
                detail="Ziel muss ein normales Lager sein (kein Wareneingangs-, Sperr- oder "
                "Ausschusslager).",
            )
    ORG.put(db, P.DELIVERY_ADDRESS, value, actor.id)
    ORG.put(
        db,
        batches.RELEASE_TARGET_BIN,
        str(body.release_target_bin_id) if body.release_target_bin_id else None,
        actor.id,
    )
    audit.record(db, "erp.purchase.settings_updated", actor_id=actor.id)
    db.commit()
    return _settings_out(db)


# ===================================================================== Bestellvorschläge


class ItemRef(BaseModel):
    id: uuid.UUID
    item_number: str
    name1: str
    name2: str | None
    unit: str
    #: Chargen (0.30.0)
    lot_managed: bool = False
    batch_numbering: str = "auto"
    best_before_required: bool = False
    pack_quantity: Num | None = None


class Candidate(BaseModel):
    partner_id: uuid.UUID
    partner: str
    preferred: bool
    lead_time_days: int


class PriceInfo(BaseModel):
    unit_price: Num
    per_quantity: Num
    currency: str
    tax_mode: str
    min_quantity: Num | None


class Issue(BaseModel):
    code: str
    text: str


class ProposalOut(BaseModel):
    id: uuid.UUID
    status: str
    item: ItemRef
    stock: Num
    on_order: Num
    #: Bedarf aus Kundenaufträgen, Fertigungsaufträgen und Stücklistenauflösung (0.32.0)
    demand: Num = Decimal(0)
    effective: Num
    min_stock: Num
    target_stock: Num | None
    min_lot: Num | None = None
    lot_rounding: Num | None = None
    #: Herkunft des Bedarfs (Kundenauftrag, Fertigungsartikel, Mindestbestand)
    sources: list[dict] = []
    #: Bestellmenge: von Hand eingetragen, sonst berechnet
    quantity: Num | None
    calculated_quantity: Num | None = None
    manual_quantity: Num | None = None
    partner_id: uuid.UUID | None
    partner: str | None
    manual_partner_id: uuid.UUID | None
    candidates: list[Candidate] = []
    lead_time_days: int | None = None
    expected_date: date | None = None
    #: leer ohne Recht „Preise ansehen“
    price: PriceInfo | None = None
    issues: list[Issue] = []
    can_release: bool = False
    #: Werte, die bei der Freigabe unverändert sein müssen – unverändert zurückschicken
    snapshot: dict[str, str | None] = {}
    checked_at: datetime
    closed_at: datetime | None
    released_at: datetime | None
    order_id: uuid.UUID | None = None
    order_number: str | None = None


def _item_ref(item: ErpItem, units: dict[uuid.UUID, str]) -> ItemRef:
    return ItemRef(
        id=item.id,
        item_number=item.item_number,
        name1=item.name1,
        name2=item.name2,
        unit=units.get(item.unit_id, ""),
        lot_managed=item.lot_managed,
        batch_numbering=item.batch_numbering,
        best_before_required=item.best_before_required,
        pack_quantity=item.pack_quantity,
    )


def _proposal_out(
    db: Session,
    proposal: ErpPurchaseProposal,
    perms: set[str],
    units: dict[uuid.UUID, str],
    plans: dict | None = None,
) -> ProposalOut:
    item = db.get(ErpItem, proposal.item_id)
    out = ProposalOut(
        id=proposal.id,
        status=proposal.status,
        item=_item_ref(item, units),
        stock=proposal.stock_qty,
        on_order=proposal.on_order_qty,
        demand=proposal.demand_qty,
        effective=proposal.stock_qty + proposal.on_order_qty - proposal.demand_qty,
        min_lot=item.min_lot,
        lot_rounding=item.lot_rounding,
        sources=planning.sources_of(proposal.sources),
        min_stock=proposal.min_stock,
        target_stock=proposal.target_stock,
        quantity=proposal.quantity,
        calculated_quantity=proposal.quantity,
        manual_quantity=proposal.manual_quantity,
        partner_id=proposal.partner_id,
        partner=_partner_label(db.get(ErpPartner, proposal.partner_id))
        if proposal.partner_id
        else None,
        manual_partner_id=proposal.manual_partner_id,
        checked_at=proposal.checked_at,
        closed_at=proposal.closed_at,
        released_at=proposal.released_at,
    )
    if proposal.status == "released":
        order = P.order_for_proposal(db, proposal.id)
        if order:
            out.order_id, out.order_number = order.id, order.order_number
    if proposal.status != "open":
        return out

    # Offene Vorschläge: Bestand und Konditionen live – so sieht man, was die Freigabe nimmt
    today = core.today_berlin()
    ev = P.evaluate(db, item, proposal, today, plans)
    demand = ev.demand
    out.stock, out.on_order, out.effective = demand.stock, demand.on_order, demand.effective
    out.demand, out.sources = demand.demand, demand.sources
    out.min_stock = demand.min_stock if demand.min_stock is not None else out.min_stock
    out.target_stock, out.quantity = demand.target_stock, ev.quantity
    out.calculated_quantity = demand.quantity
    partners = {
        p.id: p
        for p in db.execute(
            select(ErpPartner).where(ErpPartner.id.in_([c.partner_id for c in ev.candidates]))
        ).scalars()
    }
    out.candidates = [
        Candidate(
            partner_id=c.partner_id,
            partner=_partner_label(partners.get(c.partner_id)) or "",
            preferred=c.preferred,
            lead_time_days=c.lead_time_days,
        )
        for c in ev.candidates
    ]
    if ev.supplier is not None:
        out.partner_id = ev.supplier.partner_id
        out.partner = _partner_label(partners.get(ev.supplier.partner_id))
        out.lead_time_days = ev.supplier.lead_time_days
        out.expected_date = ev.expected_date
    issues = list(ev.issues)
    if not demand.needed:
        issues.append("no_demand")
    out.issues = [
        Issue(code=c, text=P.ISSUES.get(c, "Kein Bedarf mehr – wird bei der Freigabe geschlossen."))
        for c in issues
    ]
    if ev.price is not None and _sees_prices(perms):
        out.price = PriceInfo(
            unit_price=ev.price.price,
            per_quantity=ev.price.per_quantity,
            currency=ev.price.currency,
            tax_mode=ev.price.tax_mode,
            min_quantity=ev.price.min_quantity,
        )
    out.can_release = not issues and "erp.purchase.approve" in perms
    if "erp.purchase.approve" in perms:
        out.snapshot = ev.snapshot()
    return out


@router.get("/proposals", response_model=list[ProposalOut], summary="Bestellvorschläge")
def list_proposals(
    user: PurchaseRead,
    db: DbSession,
    state: Literal["open", "closed"] = "open",
    limit: int = Query(default=100, ge=1, le=500),
) -> list[ProposalOut]:
    stmt = select(ErpPurchaseProposal)
    if state == "open":
        stmt = stmt.where(ErpPurchaseProposal.status == "open").order_by(
            ErpPurchaseProposal.created_at
        )
    else:
        stmt = stmt.where(ErpPurchaseProposal.status != "open").order_by(
            ErpPurchaseProposal.updated_at.desc()
        )
    perms, units = permissions_of(db, user), _units(db)
    rows = list(db.execute(stmt.limit(limit)).scalars())
    # ein Planungslauf für alle offenen Vorschläge (nicht je Zeile)
    plans = planning.compute(db) if state == "open" and rows else None
    return [_proposal_out(db, p, perms, units, plans) for p in rows]


def _proposal(db: Session, proposal_id: uuid.UUID) -> ErpPurchaseProposal:
    row = db.get(ErpPurchaseProposal, proposal_id)
    if row is None:
        raise not_found("Bestellvorschlag")
    return row


@router.get("/proposals/{proposal_id}", response_model=ProposalOut, summary="Bestellvorschlag")
def get_proposal(proposal_id: uuid.UUID, user: PurchaseRead, db: DbSession) -> ProposalOut:
    return _proposal_out(db, _proposal(db, proposal_id), permissions_of(db, user), _units(db))


class CheckOut(BaseModel):
    checked: int
    open: int
    created: int
    closed: int


@router.post("/proposals/check", response_model=CheckOut, summary="Bedarf aller Artikel prüfen")
def check_proposals(actor: Approve, db: DbSession) -> CheckOut:
    try:
        result = P.check_all(db)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Gleichzeitige Prüfung – bitte erneut versuchen.") from None
    audit.record(db, "erp.purchase.checked", actor_id=actor.id, details=result)
    db.commit()
    return CheckOut(**result)


class SupplierChoice(BaseModel):
    #: leer = wieder automatisch wählen
    partner_id: uuid.UUID | None = None


@router.put(
    "/proposals/{proposal_id}/supplier",
    response_model=ProposalOut,
    summary="Lieferant von Hand wählen (Klärung)",
)
def choose_supplier(
    proposal_id: uuid.UUID, body: SupplierChoice, actor: Approve, db: DbSession
) -> ProposalOut:
    proposal = _proposal(db, proposal_id)
    if proposal.status != "open":
        raise conflict("Nur offene Vorschläge lassen sich ändern.")
    if body.partner_id is not None:
        valid = P.valid_suppliers(db, proposal.item_id, core.today_berlin())
        if body.partner_id not in {v.partner_id for v in valid}:
            raise HTTPException(
                422, detail="Dieser Lieferant ist dem Artikel heute nicht gültig zugeordnet."
            )
    proposal.manual_partner_id = body.partner_id
    audit.record(
        db,
        "erp.purchase.supplier_chosen",
        actor_id=actor.id,
        entity="erp_purchase_proposal",
        entity_id=proposal.id,
        details={"manual": body.partner_id is not None},
    )
    db.commit()
    return _proposal_out(db, proposal, permissions_of(db, actor), _units(db))


class QuantityIn(BaseModel):
    #: leer = wieder die berechnete Menge
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)


@router.put(
    "/proposals/{proposal_id}/quantity",
    response_model=ProposalOut,
    summary="Bestellmenge im Vorschlag von Hand ändern",
)
def set_quantity(
    proposal_id: uuid.UUID, body: QuantityIn, actor: Approve, db: DbSession
) -> ProposalOut:
    """Die berechnete Menge bleibt sichtbar; freigegeben wird die eingetragene Menge, der Preis
    folgt der Staffel für diese Menge."""
    proposal = _proposal(db, proposal_id)
    if proposal.status != "open":
        raise conflict("Nur offene Vorschläge lassen sich ändern.")
    proposal.manual_quantity = body.quantity
    audit.record(
        db,
        "erp.purchase.quantity_set",
        actor_id=actor.id,
        entity="erp_purchase_proposal",
        entity_id=proposal.id,
        details={"manual": body.quantity is not None},
    )
    db.commit()
    return _proposal_out(db, proposal, permissions_of(db, actor), _units(db))


# ===================================================================== Bestellungen


class EventOut(BaseModel):
    kind: str
    status: str
    error: str | None
    recipient: str | None
    created_at: datetime
    created_by: str | None


class OrderLineOut(BaseModel):
    id: uuid.UUID
    position: int
    item: ItemRef
    supplier_item_number: str | None
    quantity: Num
    received: Num
    cancelled: Num
    open: Num
    unit: str
    unit_price: Num | None
    per_quantity: Num | None
    currency: str | None
    tax_mode: str | None
    #: Umsatzsteuersatz in Prozent (festgeschrieben; im Entwurf ggf. noch leer)
    tax_rate: Num | None
    expected_date: date | None
    price_source: str | None = None
    #: nur Entwurf: von Hand eingetragener Liefertermin (sonst aus der Wiederbeschaffungszeit)
    manual_expected_date: date | None = None
    #: nur Entwurf: Klärungsbedarf (sperrt die Freigabe) und Hinweise
    problems: list[str] = []
    hints: list[str] = []


class DocumentOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime
    uploaded_by: str | None


class ReceiptLineOut(BaseModel):
    order_line_id: uuid.UUID
    position: int
    item_number: str
    quantity: Num
    unit: str
    warehouse: str
    bin: str
    batch_id: uuid.UUID | None = None
    batch_number: str | None = None
    supplier_batch_number: str | None = None
    quality_status: str | None = None


class ReceiptOut(BaseModel):
    id: uuid.UUID
    receipt_number: str
    order_id: uuid.UUID
    order_number: str
    delivery_date: date
    delivery_note: str
    movement_number: str
    posted_at: datetime
    posted_by: str | None
    reversed_at: datetime | None
    can_reverse: bool = False
    lines: list[ReceiptLineOut]
    documents: list[DocumentOut]


class OrderSummary(BaseModel):
    id: uuid.UUID
    order_number: str
    order_date: date
    partner_id: uuid.UUID
    partner: str
    status: str
    status_label: str
    #: none | sent | error – letzter E-Mail-Versuch
    mail_status: str
    mail_at: datetime | None
    pdf_count: int
    items: str
    next_expected: date | None


class OrderDetail(OrderSummary):
    supplier_address: str
    supplier_email: str | None
    current_email: str | None
    delivery_address: str | None
    payment_terms: str | None
    shipping_terms: str | None
    payment_method: str | None
    note: str | None
    lines: list[OrderLineOut]
    events: list[EventOut]
    receipts: list[ReceiptOut]
    can_send: bool
    can_receive: bool
    can_cancel: bool
    can_edit_dates: bool
    version: int = 1
    from_proposal: bool = False
    can_edit: bool = False
    can_release: bool = False
    can_delete: bool = False
    problems: list[str] = []
    #: eigenes Formular (0.37.5, Nr. 70 B2); leer = Briefkopf aus den Firmendaten
    form_id: uuid.UUID | None = None
    form_name: str | None = None
    can_choose_form: bool = False


def _names(db: Session, ids) -> dict[uuid.UUID, str]:  # noqa: ANN001
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, User.display_name).where(User.id.in_(ids))).all())


def _events(db: Session, order_id: uuid.UUID) -> list[ErpPurchaseOrderEvent]:
    return list(
        db.execute(
            select(ErpPurchaseOrderEvent)
            .where(ErpPurchaseOrderEvent.order_id == order_id)
            .order_by(ErpPurchaseOrderEvent.created_at.desc())
        ).scalars()
    )


def _summary(db: Session, order: ErpPurchaseOrder, cls=OrderSummary, **extra) -> OrderSummary:  # noqa: ANN001
    events = _events(db, order.id)
    mails = [e for e in events if e.kind == "mail"]
    lines = P.order_lines(db, order.id)
    items = {line.item_id: db.get(ErpItem, line.item_id) for line in lines}
    open_dates = [line.expected_date for line in lines if line.open_qty > 0 and line.expected_date]
    return cls(
        id=order.id,
        order_number=order.order_number,
        order_date=order.order_date,
        partner_id=order.partner_id,
        partner=_partner_label(db.get(ErpPartner, order.partner_id)) or "",
        status=order.status,
        status_label=P.STATUS_LABELS[order.status],
        mail_status=("sent" if mails[0].status == "ok" else "error") if mails else "none",
        mail_at=mails[0].created_at if mails else None,
        pdf_count=sum(1 for e in events if e.kind == "pdf"),
        items=", ".join(f"{i.item_number} {i.name1}" for i in items.values() if i),
        next_expected=min(open_dates) if open_dates else None,
        **extra,
    )


def _receipts(db: Session, user: User, order: ErpPurchaseOrder, perms: set[str]):  # noqa: ANN202
    units = _units(db)
    rows = list(
        db.execute(
            select(ErpGoodsReceipt)
            .where(ErpGoodsReceipt.order_id == order.id)
            .order_by(ErpGoodsReceipt.posted_at)
        ).scalars()
    )
    return [_receipt_out(db, user, r, order, perms, units) for r in rows]


def _can_reverse_receipt(user: User, receipt: ErpGoodsReceipt, perms: set[str]) -> bool:
    if receipt.reversed_at is not None or "erp.purchase.receive" not in perms:
        return False
    if "erp.stock.reverse" in perms:
        return True
    posted = receipt.posted_at.replace(tzinfo=receipt.posted_at.tzinfo or UTC)
    same_day = posted.astimezone(core.BERLIN).date() == core.today_berlin()
    return receipt.posted_by == user.id and same_day


def _receipt_out(  # noqa: PLR0913
    db: Session,
    user: User,
    receipt: ErpGoodsReceipt,
    order: ErpPurchaseOrder,
    perms: set[str],
    units: dict[uuid.UUID, str],
) -> ReceiptOut:
    from app.erp.models import ErpStockMovement

    docs = list(
        db.execute(
            select(ErpReceiptDocument)
            .where(ErpReceiptDocument.receipt_id == receipt.id)
            .order_by(ErpReceiptDocument.uploaded_at)
        ).scalars()
    )
    names = _names(db, [receipt.posted_by, *(d.uploaded_by for d in docs)])
    lines = []
    for row in db.execute(
        select(ErpGoodsReceiptLine).where(ErpGoodsReceiptLine.receipt_id == receipt.id)
    ).scalars():
        order_line = db.get(ErpPurchaseOrderLine, row.order_line_id)
        item = db.get(ErpItem, order_line.item_id)
        batch = db.get(ErpBatch, row.batch_id) if row.batch_id else None
        warehouse = db.get(ErpWarehouse, row.warehouse_id)
        place = db.get(ErpBin, row.bin_id)
        lines.append(
            ReceiptLineOut(
                order_line_id=order_line.id,
                position=order_line.position,
                item_number=item.item_number,
                quantity=row.quantity,
                unit=units.get(item.unit_id, ""),
                warehouse=f"{warehouse.code} {warehouse.name}",
                bin=place.code,
                batch_id=batch.id if batch else None,
                batch_number=batch.batch_number if batch else None,
                supplier_batch_number=batch.supplier_batch_number if batch else None,
                quality_status=batch.quality_status if batch else None,
            )
        )
    movement = db.get(ErpStockMovement, receipt.movement_id)
    return ReceiptOut(
        id=receipt.id,
        receipt_number=receipt.receipt_number,
        order_id=order.id,
        order_number=order.order_number,
        delivery_date=receipt.delivery_date,
        delivery_note=receipt.delivery_note,
        movement_number=movement.doc_number,
        posted_at=receipt.posted_at,
        posted_by=names.get(receipt.posted_by),
        reversed_at=receipt.reversed_at,
        can_reverse=_can_reverse_receipt(user, receipt, perms),
        lines=lines,
        documents=[
            DocumentOut(
                id=d.id,
                kind=d.kind,
                kind_label=RECEIPT_DOCUMENT_KINDS.get(d.kind, d.kind),
                filename=d.filename,
                content_type=d.content_type,
                size_bytes=d.size_bytes,
                uploaded_at=d.uploaded_at,
                uploaded_by=names.get(d.uploaded_by),
            )
            for d in docs
        ],
    )


def _order_detail(db: Session, user: User, order: ErpPurchaseOrder) -> OrderDetail:
    perms = permissions_of(db, user)
    prices = _sees_prices(perms)
    units = _units(db)
    lines = []
    draft = order.status == "draft"
    today = core.today_berlin()
    for line in P.order_lines(db, order.id):
        item = db.get(ErpItem, line.item_id)
        # Entwurf: Lieferantenpreis und Liefertermin live (ohne zu speichern), Eingaben bleiben
        v = P.price_draft_line(db, order.partner_id, _draft_in(line), today) if draft else line
        lines.append(
            OrderLineOut(
                id=line.id,
                position=line.position,
                item=_item_ref(item, units),
                supplier_item_number=v.supplier_item_number,
                quantity=line.quantity,
                received=line.received_qty,
                cancelled=line.cancelled_qty,
                open=line.open_qty,
                unit=units.get(line.unit_id, ""),
                unit_price=v.unit_price if prices else None,
                per_quantity=v.per_quantity if prices else None,
                currency=v.currency if prices else None,
                tax_mode=v.tax_mode if prices else None,
                tax_rate=v.tax_rate,
                expected_date=v.expected_date,
                price_source=v.price_source,
                manual_expected_date=line.expected_date if draft else None,
                problems=v.problems if draft else [],
                hints=v.hints if draft else [],
            )
        )
    events = _events(db, order.id)
    names = _names(db, [e.created_by for e in events])
    partner = db.get(ErpPartner, order.partner_id)
    active = order.status in P.ACTIVE_ORDER_STATUSES
    problems = [x for x in P.draft_problems(db, order) if not x.startswith("Pos.")] if draft else []
    return _summary(
        db,
        order,
        OrderDetail,
        supplier_address=order.supplier_address,
        supplier_email=order.supplier_email,
        current_email=partner.email if partner else None,
        delivery_address=order.delivery_address,
        payment_terms=order.payment_terms,
        shipping_terms=order.shipping_terms,
        payment_method=order.payment_method,
        note=order.note,
        lines=lines,
        events=[
            EventOut(
                kind=e.kind,
                status=e.status,
                error=smtp.reason(e.error_code)
                if e.error_code and e.error_code != "no_recipient"
                else ("Keine E-Mail-Adresse" if e.error_code else None),
                recipient=e.recipient,
                created_at=e.created_at,
                created_by=names.get(e.created_by),
            )
            for e in events
        ],
        receipts=_receipts(db, user, order, perms),
        can_send=not draft and "erp.purchase.send" in perms,
        can_receive=active and "erp.purchase.receive" in perms,
        can_cancel=active and "erp.purchase.approve" in perms,
        can_edit_dates=active and "erp.purchase.approve" in perms,
        version=order.version,
        from_proposal=order.proposal_id is not None,
        can_edit=draft and "erp.purchase.approve" in perms,
        can_release=draft
        and "erp.purchase.approve" in perms
        and not problems
        and all(not line.problems for line in lines),
        can_delete=draft and "erp.purchase.approve" in perms,
        problems=problems,
        form_id=order.form_id,
        form_name=F.name_of(db, order.form_id),
        can_choose_form="erp.purchase.approve" in perms,
    )


def _draft_in(line: ErpPurchaseOrderLine) -> P.DraftLineIn:
    """Im Entwurf gespeichert sind nur die Eingaben: Menge, Preis von Hand, Termin von Hand."""
    manual = line.price_source == "manuell"
    return P.DraftLineIn(
        item_id=line.item_id,
        quantity=line.quantity,
        unit_price=line.unit_price if manual else None,
        per_quantity=line.per_quantity if manual else None,
        expected_date=line.expected_date,
    )


def _order(db: Session, order_id: uuid.UUID) -> ErpPurchaseOrder:
    order = db.get(ErpPurchaseOrder, order_id)
    if order is None:
        raise not_found("Bestellung")
    return order


@router.get("/orders", response_model=list[OrderSummary], summary="Bestellungen")
def list_orders(
    user: PurchaseRead,
    db: DbSession,
    state: Literal["open", "draft", "all"] = "open",
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[OrderSummary]:
    stmt = select(ErpPurchaseOrder)
    if state == "open":
        # offen = Entwürfe und noch nicht vollständig gelieferte Bestellungen
        stmt = stmt.where(ErpPurchaseOrder.status.in_(("draft", *P.ACTIVE_ORDER_STATUSES)))
    elif state == "draft":
        stmt = stmt.where(ErpPurchaseOrder.status == "draft")
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        items = (
            select(ErpPurchaseOrderLine.order_id)
            .join(ErpItem, ErpItem.id == ErpPurchaseOrderLine.item_id)
            .where(
                func.lower(ErpItem.item_number).contains(term, autoescape=True)
                | func.lower(ErpItem.name1).contains(term, autoescape=True)
            )
        )
        stmt = stmt.where(
            func.lower(ErpPurchaseOrder.order_number).contains(term, autoescape=True)
            | ErpPurchaseOrder.partner_id.in_(partners)
            | ErpPurchaseOrder.id.in_(items)
        )
    rows = db.execute(
        stmt.order_by(
            ErpPurchaseOrder.order_date.desc(), ErpPurchaseOrder.order_number.desc()
        ).limit(limit)
    ).scalars()
    return [_summary(db, o) for o in rows]


def _not_draft(order: ErpPurchaseOrder) -> None:
    if order.status == "draft":
        raise conflict("Ein Bestellentwurf wird erst nach der Freigabe gedruckt oder versendet.")


class DraftCreate(BaseModel):
    partner_id: uuid.UUID


class DraftLineBody(BaseModel):
    item_id: uuid.UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    #: leer = Preis aus den Lieferantenkonditionen (Staffel)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    per_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    #: leer = Bestelldatum + Wiederbeschaffungszeit
    expected_date: date | None = None


class DraftBody(BaseModel):
    version: int
    note: str | None = Field(default=None, max_length=500)
    lines: list[DraftLineBody] = Field(default_factory=list, max_length=200)

    _clean = text_fields("note")


def _supplier(db: Session, partner_id: uuid.UUID) -> ErpPartner:
    partner = db.get(ErpPartner, partner_id)
    if partner is None or not partner.is_supplier:
        raise HTTPException(422, detail="Bitte einen Lieferanten wählen.")
    if not partner.is_active:
        raise HTTPException(422, detail="Der Lieferant ist nicht aktiv.")
    return partner


def _draft(db: Session, order_id: uuid.UUID) -> ErpPurchaseOrder:
    stmt = select(ErpPurchaseOrder).where(ErpPurchaseOrder.id == order_id)
    if core._locking(db):
        stmt = stmt.with_for_update()
    order = db.execute(stmt).scalar()
    if order is None:
        raise not_found("Bestellung")
    if order.status != "draft":
        raise conflict("Eine freigegebene Bestellung kann nicht mehr bearbeitet werden.")
    return order


@router.post(
    "/orders",
    response_model=OrderDetail,
    status_code=201,
    summary="Bestellung ohne Vorschlag anlegen (Entwurf)",
)
def create_draft(body: DraftCreate, actor: Approve, db: DbSession) -> OrderDetail:
    partner = _supplier(db, body.partner_id)
    today = core.today_berlin()
    order = ErpPurchaseOrder(
        order_number=core.next_number(db, "BE", today.year),
        partner_id=partner.id,
        order_date=today,
        status="draft",
        supplier_address=P.partner_address(partner),
        supplier_email=partner.email,
        version=1,
        created_by=actor.id,
        form_id=F.default_for(db, actor, "purchase"),
    )
    db.add(order)
    db.flush()
    audit.record(
        db,
        "erp.purchase.order_drafted",
        actor_id=actor.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"order_number": order.order_number},
    )
    db.commit()
    return _order_detail(db, actor, order)


@router.put("/orders/{order_id}", response_model=OrderDetail, summary="Bestellentwurf speichern")
def save_draft(order_id: uuid.UUID, body: DraftBody, actor: Approve, db: DbSession) -> OrderDetail:
    """Positionen vollständig in Reihenfolge. Gespeichert werden die Eingaben; Lieferantenpreis
    und Liefertermin werden bis zur Freigabe live ermittelt."""
    order = _draft(db, order_id)
    if body.version != order.version:
        raise conflict("Die Bestellung wurde zwischenzeitlich geändert. Bitte neu laden.")
    for line in body.lines:
        item = db.get(ErpItem, line.item_id)
        if item is None:
            raise HTTPException(422, detail="Artikel nicht gefunden.")
    for row in P.order_lines(db, order.id):
        db.delete(row)
    db.flush()
    for position, line in enumerate(body.lines, start=1):
        item = db.get(ErpItem, line.item_id)
        manual = line.unit_price is not None
        db.add(
            ErpPurchaseOrderLine(
                order_id=order.id,
                position=position,
                item_id=item.id,
                quantity=line.quantity,
                unit_id=item.unit_id,
                unit_price=line.unit_price,
                per_quantity=(line.per_quantity or Decimal(1)) if manual else None,
                currency="EUR" if manual else None,
                tax_mode="net" if manual else None,
                price_source="manuell" if manual else None,
                expected_date=line.expected_date,
                received_qty=Decimal(0),
                cancelled_qty=Decimal(0),
            )
        )
    order.note = body.note
    order.version += 1
    audit.record(
        db,
        "erp.purchase.order_draft_saved",
        actor_id=actor.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"lines": len(body.lines)},
    )
    db.commit()
    return _order_detail(db, actor, order)


class DraftRelease(BaseModel):
    version: int


@router.post(
    "/orders/{order_id}/release",
    response_model=OrderDetail,
    summary="Bestellentwurf freigeben (ohne Versand)",
)
def release_draft(
    order_id: uuid.UUID, body: DraftRelease, actor: Approve, db: DbSession
) -> OrderDetail:
    order = _draft(db, order_id)
    if body.version != order.version:
        raise conflict("Die Bestellung wurde zwischenzeitlich geändert. Bitte neu laden.")
    try:
        items = P.release_draft(db, actor, order)
        db.commit()
    except P.PurchaseError as exc:
        db.rollback()
        raise _raise(exc) from None
    # offene Vorschläge dieser Artikel neu bewerten (Bestellung zählt jetzt als offen bestellt)
    P.check_items_after_commit(db, items)
    return _order_detail(db, actor, order)


@router.delete("/orders/{order_id}", status_code=204, summary="Bestellentwurf löschen")
def delete_draft(order_id: uuid.UUID, actor: Approve, db: DbSession) -> Response:
    order = _draft(db, order_id)
    number = order.order_number
    for row in P.order_lines(db, order.id):
        db.delete(row)
    db.delete(order)
    audit.record(
        db,
        "erp.purchase.order_draft_deleted",
        actor_id=actor.id,
        entity="erp_purchase_order",
        entity_id=order_id,
        details={"order_number": number},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/orders/{order_id}", response_model=OrderDetail, summary="Bestellung")
def get_order(order_id: uuid.UUID, user: PurchaseRead, db: DbSession) -> OrderDetail:
    return _order_detail(db, user, _order(db, order_id))


def _order_pdf(db: Session, user: User, order: ErpPurchaseOrder) -> bytes:
    """Bestellung als Geschäftsbrief wie die Verkaufsbelege (0.37.5, Nr. 70): Lieferant im
    Anschriftfeld, Infoblock mit der angemeldeten Person („Erstellt von“, B4), Briefkopf und
    Fußzeile aus den Firmendaten oder das eigene Formular (B2). Neu erzeugt bei jedem Abruf (B3)."""
    units = _units(db)
    partner = db.get(ErpPartner, order.partner_id)
    company = S.company(db)
    lines = []
    for line in P.order_lines(db, order.id):
        item = db.get(ErpItem, line.item_id)
        lines.append(
            erp_pdf.OrderLineData(
                position=line.position,
                item_number=item.item_number,
                name=item.name1 + (f"\n{item.name2}" if item.name2 else ""),
                supplier_item_number=line.supplier_item_number,
                quantity=line.quantity,
                unit=units.get(line.unit_id, ""),
                unit_price=line.unit_price,
                per_quantity=line.per_quantity,
                currency=line.currency,
                tax_mode=line.tax_mode,
                tax_rate=line.tax_rate,
                expected_date=line.expected_date,
            )
        )
    modes = {line.tax_mode for line in lines}
    mixed = len(modes) > 1
    currencies = sorted({line.currency for line in lines}) or ["EUR"]
    doc_lines = []
    for line in lines:
        note = []
        if line.supplier_item_number:
            note.append(f"Ihre Art.-Nr. {line.supplier_item_number}")
        note.append(f"Liefertermin {sales_pdf.de_date(line.expected_date)}")
        if mixed:
            note.append("Preis netto" if line.tax_mode == "net" else "Preis brutto")
        doc_lines.append(
            sales_pdf.DocLine(
                kind="item",
                description=line.name,
                item_number=line.item_number,
                quantity=line.quantity,
                unit=line.unit,
                unit_price=line.unit_price,
                per_quantity=line.per_quantity,
                tax_rate=line.tax_rate,
                line_total=erp_pdf.line_total(line),
                note=" · ".join(note),
                currency=line.currency,
            )
        )
    totals: list[tuple[str, str, bool]] = []
    for currency, groups in erp_pdf.tax_summary(lines).items():
        net = sum((g[1] for g in groups), Decimal(0))
        tax = sum((g[2] for g in groups), Decimal(0))
        totals.append(("Summe netto", erp_pdf.money(net, currency), True))
        for rate, base, amount in groups:
            label = f"zzgl. USt. {sales_pdf.percent(rate)} auf {erp_pdf.money(base, currency)}"
            totals.append((label, erp_pdf.money(amount, currency), False))
        totals.append(("Gesamtbetrag", erp_pdf.money(net + tax, currency), True))
    if mixed:
        price_note = "Preise netto oder brutto wie je Position angegeben."
    elif modes == {"gross"}:
        price_note = "Alle Preise inklusive Umsatzsteuer."
    else:
        price_note = "Alle Preise netto zzgl. Umsatzsteuer."
    meta = [
        ("Bestell-Nr.", order.order_number),
        ("Datum", sales_pdf.de_date(order.order_date)),
        ("Lieferanten-Nr.", partner.partner_number),
        ("Erstellt von", user.display_name),
    ]
    if company.get("phone"):
        meta.append(("Telefon", company["phone"]))
    if company.get("email"):
        meta.append(("E-Mail", company["email"]))
    terms = [("Lieferadresse", order.delivery_address or "–")]
    for label, value in (
        ("Zahlungsbedingung", order.payment_terms),
        ("Lieferbedingung", order.shipping_terms),
        ("Zahlungsart", order.payment_method),
    ):
        if value:
            terms.append((label, value))
    footer = (
        "Bitte geben Sie auf Lieferschein und Rechnung unsere Bestellnummer "
        f"{order.order_number} an."
    )
    zero = Decimal(0)
    doc = sales_pdf.SalesDoc(
        title="Bestellung",
        number=order.order_number,
        recipient_address=order.supplier_address,
        meta=meta,
        lines=doc_lines,
        price_mode="gross" if modes == {"gross"} else "net",
        currency=currencies[0],
        subtotal=zero,
        discount_percent=None,
        discount_amount=None,
        discount_total=zero,
        taxes=[],
        net_total=zero,
        tax_total=zero,
        gross_total=zero,
        header_text=order.note,
        footer_text=footer,
        terms=terms,
        discounts=False,
        total_rows=totals,
        price_note=price_note,
    )
    logo = ORG.logo_path()
    return sales_pdf.render(
        doc,
        company,
        logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        S.sender_line(company),
        F.pages_for(db, order.form_id, order.order_date),
    )


class FormChoiceIn(BaseModel):
    #: leer = Briefkopf aus den Firmendaten
    form_id: uuid.UUID | None = None


@router.put("/orders/{order_id}/form", response_model=OrderDetail, summary="Formular wählen")
def choose_form(
    order_id: uuid.UUID, body: FormChoiceIn, actor: Approve, db: DbSession
) -> OrderDetail:
    """Formular der Bestellung (0.37.5, Nr. 70 B2) – auch nach der Freigabe, denn das PDF wird bei
    jedem Abruf neu erzeugt (B3). Nur zugeordnete, aktive Formulare der Belegart „Bestellung“; ein
    schon gesetztes darf bleiben."""
    order = _order(db, order_id)
    try:
        F.check_choice(db, actor, "purchase", body.form_id, order.form_id)
    except F.FormError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    if body.form_id != order.form_id:
        order.form_id = body.form_id
        audit.record(
            db,
            "erp.purchase.form_chosen",
            actor_id=actor.id,
            entity="erp_purchase_order",
            entity_id=order.id,
            details={"form": "eigenes" if body.form_id else "Briefkopf"},
        )
        db.commit()
    return _order_detail(db, actor, order)


@router.get("/orders/{order_id}/pdf", summary="Bestellung als PDF (wird protokolliert)")
def order_pdf(order_id: uuid.UUID, user: Send, db: DbSession) -> Response:
    order = _order(db, order_id)
    _not_draft(order)
    content = _order_pdf(db, user, order)
    db.add(ErpPurchaseOrderEvent(order_id=order.id, kind="pdf", status="ok", created_by=user.id))
    audit.record(
        db,
        "erp.purchase.pdf",
        actor_id=user.id,
        entity="erp_purchase_order",
        entity_id=order.id,
    )
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="bestellung-{order.order_number}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


class SendIn(BaseModel):
    #: abweichende Empfängeradresse; leer = E-Mail-Adresse des Lieferanten
    to: str | None = Field(default=None, max_length=254)
    #: Betreff und Text für diesen Versand; leer = aus der Vorlage (Nr. 86)
    subject: str | None = Field(default=None, max_length=MT.T.MAX_SUBJECT)
    body: str | None = Field(default=None, max_length=MT.T.MAX_BODY)


class MailDraftOut(BaseModel):
    to: str | None
    subject: str
    body: str


def _mail_values(db: Session, order: ErpPurchaseOrder) -> MT.Values:
    partner = db.get(ErpPartner, order.partner_id)
    return MT.Values(
        number=order.order_number or "",
        day=order.order_date,
        partner=partner.name if partner else "",
        firm=ORG.get(db, ORG.ORG_NAME) or "VAMIREO",
    )


def mail_text(db: Session, order: ErpPurchaseOrder) -> tuple[str, str]:
    return MT.render(db, "purchase", _mail_values(db, order))


def _recipient(db: Session, order: ErpPurchaseOrder) -> str | None:
    partner = db.get(ErpPartner, order.partner_id)
    return (partner.email if partner else None) or order.supplier_email


@router.get(
    "/orders/{order_id}/mail-draft",
    response_model=MailDraftOut,
    summary="Vorbelegung für den Versand einer Bestellung",
)
def order_mail_draft(order_id: uuid.UUID, user: Send, db: DbSession) -> MailDraftOut:
    order = _order(db, order_id)
    _not_draft(order)
    subject, text = mail_text(db, order)
    return MailDraftOut(to=_recipient(db, order), subject=subject, body=text)


@router.post(
    "/orders/{order_id}/send",
    response_model=OrderDetail,
    summary="Bestellung per E-Mail an den Lieferanten senden",
)
def send_order(order_id: uuid.UUID, body: SendIn, user: Send, db: DbSession) -> OrderDetail:
    order = _order(db, order_id)
    _not_draft(order)
    partner = db.get(ErpPartner, order.partner_id)
    to = (body.to or "").strip() or (partner.email if partner else None) or order.supplier_email
    if body.to and not EMAIL_RE.match(to):
        raise HTTPException(422, detail="Bitte eine gültige E-Mail-Adresse angeben.")
    error: str | None = None
    if not to:
        error = "no_recipient"
    else:
        subject, text = MT.compose(db, "purchase", _mail_values(db, order), body.subject, body.body)
        pdf = _order_pdf(db, user, order)
        try:
            smtp.send(
                to,
                subject,
                text,
                attachments=[(f"Bestellung-{order.order_number}.pdf", "application/pdf", pdf)],
                config=mail_config.load(db),
                automatic=False,
            )
        except smtp.MailError as exc:
            error = exc.code
    db.add(
        ErpPurchaseOrderEvent(
            order_id=order.id,
            kind="mail",
            status="error" if error else "ok",
            error_code=error,
            recipient=to,
            created_by=user.id,
        )
    )
    # Ins Prüfprotokoll nur Ergebnis und Code – keine Adresse (SEC-003)
    audit.record(
        db,
        "erp.purchase.mail",
        actor_id=user.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"status": "error" if error else "ok", "code": error},
    )
    db.commit()
    if error == "no_recipient":
        raise HTTPException(
            422,
            detail="Für diesen Lieferanten ist keine E-Mail-Adresse hinterlegt. Bitte im "
            "Lieferanten ergänzen oder eine Adresse angeben.",
        )
    if error:
        raise HTTPException(502, detail=f"E-Mail nicht versendet: {smtp.reason(error)}")
    return _order_detail(db, user, order)


class LinePatch(BaseModel):
    expected_date: date


@router.patch(
    "/order-lines/{line_id}",
    response_model=OrderDetail,
    summary="Erwarteten Liefertermin ändern",
)
def patch_line(line_id: uuid.UUID, body: LinePatch, actor: Approve, db: DbSession) -> OrderDetail:
    line = db.get(ErpPurchaseOrderLine, line_id)
    if line is None:
        raise not_found("Bestellposition")
    order = _order(db, line.order_id)
    if order.status not in P.ACTIVE_ORDER_STATUSES or line.open_qty <= 0:
        raise conflict("Der Liefertermin lässt sich nur bei offenen Positionen ändern.")
    if body.expected_date < order.order_date:
        raise HTTPException(422, detail="Der Liefertermin darf nicht vor dem Bestelldatum liegen.")
    line.expected_date = body.expected_date
    audit.record(
        db,
        "erp.purchase.date_changed",
        actor_id=actor.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"position": line.position},
    )
    db.commit()
    return _order_detail(db, actor, order)


@router.post(
    "/orders/{order_id}/cancel-remainder",
    response_model=OrderDetail,
    summary="Offene Restmenge stornieren",
)
def cancel_remainder(order_id: uuid.UUID, actor: Approve, db: DbSession) -> OrderDetail:
    order = P.lock_order(db, order_id)
    if order is None:
        raise not_found("Bestellung")
    try:
        items = P.cancel_remainder(db, actor, order)
        db.commit()
    except P.PurchaseError as exc:
        db.rollback()
        raise _raise(exc) from None
    P.check_items_after_commit(db, items)
    return _order_detail(db, actor, order)


class ReleaseIn(BaseModel):
    #: `snapshot` aus der Anzeige – weicht der aktuelle Stand ab, gibt es 409 mit Änderungen
    seen: dict[str, str | None] | None = None


@router.post(
    "/proposals/{proposal_id}/release",
    response_model=OrderDetail,
    status_code=201,
    summary="Vorschlag freigeben – erzeugt die Bestellung (ohne Versand)",
)
def release_proposal(
    proposal_id: uuid.UUID, body: ReleaseIn, actor: Approve, db: DbSession, response: Response
) -> OrderDetail:
    try:
        order, created = P.release(db, actor, proposal_id, body.seen)
        db.commit()
    except (P.PurchaseError, core.StockError) as exc:
        if getattr(exc, "keep", False):
            db.commit()
        else:
            db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        # Gleichzeitige Freigabe desselben Vorschlags: die andere Bestellung gilt
        db.rollback()
        order, created = P.order_for_proposal(db, proposal_id), False
        if order is None:
            raise conflict("Die Freigabe kollidierte. Bitte erneut versuchen.") from None
    if created:
        P.check_items_after_commit(db, [line.item_id for line in P.order_lines(db, order.id)])
    else:
        response.status_code = status.HTTP_200_OK
    return _order_detail(db, actor, order)


# ===================================================================== Wareneingang


class ReceiptBatchIn(BaseModel):
    """Eine Charge innerhalb einer Wareneingangsposition (CH-WE-001 … 004)."""

    #: vorhandene Charge desselben Artikels – sonst wird eine neue angelegt
    batch_id: uuid.UUID | None = None
    batch_number: str | None = Field(default=None, max_length=40)
    supplier_batch_number: str | None = Field(default=None, max_length=60)
    origin_country: str | None = Field(default=None, max_length=60)
    produced_on: date | None = None
    best_before: date | None = None
    #: Menge direkt oder als Gebinde × Menge je Gebinde (10 Säcke × 69 kg = 690 kg)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    packages: int | None = Field(default=None, gt=0, le=100000)
    per_package: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    note: str | None = Field(default=None, max_length=2000)

    _clean = text_fields("batch_number", "supplier_batch_number", "origin_country", "note")

    def total(self) -> Decimal | None:
        if self.packages is not None and self.per_package is not None:
            computed = (self.per_package * self.packages).quantize(core.SIX)
            if self.quantity is not None and self.quantity.quantize(core.SIX) != computed:
                raise HTTPException(
                    422,
                    detail=f"Menge {core._plain(self.quantity)} passt nicht zu "
                    f"{self.packages} × {core._plain(self.per_package)}.",
                )
            return computed
        if (self.packages is None) != (self.per_package is None):
            raise HTTPException(422, detail="Bitte Anzahl Gebinde und Menge je Gebinde angeben.")
        return self.quantity


class ReceiptLineIn(BaseModel):
    order_line_id: uuid.UUID
    #: bei Chargen: Summe der Chargenmengen (darf fehlen)
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    bin_id: uuid.UUID
    batches: list[ReceiptBatchIn] | None = Field(default=None, max_length=100)


class ReceiptIn(BaseModel):
    delivery_date: date
    delivery_note: str = Field(min_length=1, max_length=50)
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=200)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=64)

    _clean = text_fields("delivery_note")


def _receipt_bin(db: Session, bin_id: uuid.UUID, allowed) -> tuple[ErpBin, ErpWarehouse]:  # noqa: ANN001
    place = db.get(ErpBin, bin_id)
    warehouse = db.get(ErpWarehouse, place.warehouse_id) if place else None
    if place is None or warehouse is None or (allowed is not None and warehouse.id not in allowed):
        raise not_found("Lagerplatz")
    if not place.is_active or not warehouse.is_active:
        raise HTTPException(422, detail="Lagerplatz oder Lager ist deaktiviert.")
    return place, warehouse


@router.post(
    "/orders/{order_id}/receipts",
    response_model=ReceiptOut,
    status_code=201,
    summary="Wareneingang buchen",
)
def post_receipt(
    order_id: uuid.UUID, body: ReceiptIn, user: Receive, db: DbSession, response: Response
) -> ReceiptOut:
    perms = permissions_of(db, user)
    existing = P.find_receipt(db, user, body.idempotency_key)
    if existing is not None:
        if existing.order_id != order_id:
            raise conflict("Dieser Vorgang wurde bereits für eine andere Bestellung gebucht.")
        response.status_code = status.HTTP_200_OK
        order = _order(db, existing.order_id)
        return _receipt_out(db, user, existing, order, perms, _units(db))

    today = core.today_berlin()
    if body.delivery_date > today:
        raise HTTPException(422, detail="Das Lieferdatum darf nicht in der Zukunft liegen.")
    if body.delivery_date < today and "erp.stock.backdate" not in perms:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Rückwirkendes Buchen ist für Sie nicht freigegeben – Lieferdatum = heute.",
        )
    allowed = visible_warehouses(db, user)
    order = P.lock_order(db, order_id)
    if order is None:
        raise not_found("Bestellung")
    order_items = {line.id: db.get(ErpItem, line.item_id) for line in P.order_lines(db, order.id)}
    lines = []
    created: list[ErpBatch] = []
    try:
        for entry in body.lines:
            place, warehouse = _receipt_bin(db, entry.bin_id, allowed)
            item = order_items.get(entry.order_line_id)
            if item is None:
                raise HTTPException(422, detail="Die Position gehört nicht zu dieser Bestellung.")
            lines += _receipt_lines(
                db, user, perms, order, item, entry, warehouse, place, body.delivery_date, created
            )
        receipt = P.receive(
            db,
            user,
            order,
            delivery_date=body.delivery_date,
            delivery_note=body.delivery_note,
            lines=lines,
            idempotency_key=body.idempotency_key,
        )
        for batch in created:
            batch.goods_receipt_id = receipt.id
        db.commit()
    except (P.PurchaseError, core.StockError) as exc:
        db.rollback()
        raise _raise(exc) from None
    except batches.BatchError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        # Gleichzeitige Wiederholung mit demselben Schlüssel: der andere Wareneingang gilt
        db.rollback()
        existing = P.find_receipt(db, user, body.idempotency_key)
        if existing is None:
            raise conflict(
                "Die Buchung kollidierte mit einer anderen. Bitte erneut versuchen."
            ) from None
        response.status_code = status.HTTP_200_OK
        receipt = existing
    P.check_items_after_commit(db, [line.item_id for line in P.order_lines(db, order_id)])
    return _receipt_out(db, user, receipt, _order(db, receipt.order_id), perms, _units(db))


def _receipt_lines(  # noqa: PLR0913
    db: Session,
    user: User,
    perms: set[str],
    order: ErpPurchaseOrder,
    item: ErpItem,
    entry: ReceiptLineIn,
    warehouse: ErpWarehouse,
    place: ErpBin,
    delivery_date: date,
    created: list[ErpBatch],
) -> list[P.ReceiptLine]:
    """Ohne Chargenpflicht eine Zeile; sonst je Charge eine Zeile (neu oder vorhanden)."""
    if not item.lot_managed:
        if entry.batches:
            raise HTTPException(422, detail=f"{item.item_number} ist nicht chargenpflichtig.")
        if entry.quantity is None:
            raise HTTPException(422, detail="Bitte die eingegangene Menge angeben.")
        return [
            P.ReceiptLine(
                entry.order_line_id, entry.quantity.quantize(core.SIX), warehouse.id, place.id
            )
        ]
    if not entry.batches:
        raise HTTPException(
            422,
            detail=f"{item.item_number} ist chargenpflichtig – bitte mindestens eine Charge "
            "erfassen.",
        )
    out = []
    for raw in entry.batches:
        quantity = raw.total()
        if quantity is None:
            raise HTTPException(422, detail="Bitte die Menge der Charge angeben.")
        if raw.batch_id is not None:
            batch = db.get(ErpBatch, raw.batch_id)
            if batch is None or batch.item_id != item.id:
                raise HTTPException(422, detail="Die Charge gehört nicht zu diesem Artikel.")
        else:
            if "erp.batches.create" not in perms:
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung, Chargen anzulegen."
                )
            batch = batches.create(
                db,
                user,
                item,
                batches.NewBatch(
                    batch_number=raw.batch_number,
                    supplier_batch_number=raw.supplier_batch_number,
                    origin_country=raw.origin_country,
                    produced_on=raw.produced_on,
                    best_before=raw.best_before,
                    note=raw.note,
                ),
                received_on=delivery_date,
                supplier_id=order.partner_id,
                quantity=quantity,
            )
            created.append(batch)
        out.append(
            P.ReceiptLine(
                entry.order_line_id, quantity.quantize(core.SIX), warehouse.id, place.id, batch.id
            )
        )
    total = sum((line.quantity for line in out), Decimal(0))
    if entry.quantity is not None and entry.quantity.quantize(core.SIX) != total:
        raise HTTPException(
            422,
            detail=f"{item.item_number}: Summe der Chargen ({core._plain(total)}) weicht von der "
            f"Menge ({core._plain(entry.quantity)}) ab.",
        )
    return out


def _receipt(db: Session, receipt_id: uuid.UUID) -> ErpGoodsReceipt:
    receipt = db.get(ErpGoodsReceipt, receipt_id)
    if receipt is None:
        raise not_found("Wareneingang")
    return receipt


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut, summary="Wareneingang")
def get_receipt(receipt_id: uuid.UUID, user: PurchaseRead, db: DbSession) -> ReceiptOut:
    receipt = _receipt(db, receipt_id)
    return _receipt_out(
        db, user, receipt, _order(db, receipt.order_id), permissions_of(db, user), _units(db)
    )


@router.post(
    "/receipts/{receipt_id}/reverse",
    response_model=ReceiptOut,
    summary="Wareneingang stornieren",
)
def reverse_receipt(receipt_id: uuid.UUID, user: Receive, db: DbSession) -> ReceiptOut:
    perms = permissions_of(db, user)
    receipt = _receipt(db, receipt_id)
    if receipt.reversed_at is not None:
        raise conflict("Dieser Wareneingang ist bereits storniert.")
    if not _can_reverse_receipt(user, receipt, perms):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Eigene Wareneingänge können am selben Tag storniert werden, "
            "sonst durch die Lagerleitung.",
        )
    allowed = visible_warehouses(db, user)
    if allowed is not None:
        used = set(
            db.execute(
                select(ErpGoodsReceiptLine.warehouse_id).where(
                    ErpGoodsReceiptLine.receipt_id == receipt.id
                )
            ).scalars()
        )
        if not used <= allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Der Wareneingang betrifft fremde Lager."
            )
    try:
        items = P.reverse_receipt(db, user, receipt)
        db.commit()
    except (P.PurchaseError, core.StockError) as exc:
        db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        db.rollback()
        raise conflict("Dieser Wareneingang ist bereits storniert.") from None
    P.check_items_after_commit(db, items)
    return _receipt_out(db, user, receipt, _order(db, receipt.order_id), perms, _units(db))


@router.post(
    "/receipts/{receipt_id}/documents",
    response_model=ReceiptOut,
    status_code=201,
    summary="Lieferschein oder Begleitpapier ablegen",
)
def upload_document(
    receipt_id: uuid.UUID,
    file: Annotated[UploadFile, File(description="PDF, DOCX, XLSX, JPG oder PNG")],
    user: Receive,
    db: DbSession,
    kind: Annotated[DocumentKind, Form(description="Belegart")] = "delivery_note",
) -> ReceiptOut:
    receipt = _receipt(db, receipt_id)
    raw = read_upload(file, get_settings().attachment_max_bytes, "Die Datei")
    try:
        checked = FILES.check_upload(raw, file.filename)
    except FILES.UploadRejected as exc:
        audit.record(
            db,
            "erp.purchase.document_rejected",
            actor_id=user.id,
            entity="erp_goods_receipt",
            entity_id=receipt.id,
            details={"reason": str(exc)[:120]},
        )
        db.commit()
        raise HTTPException(422, detail=str(exc)) from None
    except FILES.ScannerUnavailable:
        raise HTTPException(
            503,
            detail="Die Virenprüfung ist derzeit nicht erreichbar. Bitte später erneut versuchen.",
        ) from None
    document = ErpReceiptDocument(
        receipt_id=receipt.id,
        kind=kind,
        filename=checked.filename,
        content_type=checked.content_type,
        size_bytes=len(checked.data),
        sha256=checked.sha256,
        storage_name=FILES.store(checked.data),
        scan_status=checked.scan_status,
        uploaded_by=user.id,
    )
    db.add(document)
    db.flush()
    audit.record(
        db,
        "erp.purchase.document_uploaded",
        actor_id=user.id,
        entity="erp_receipt_document",
        entity_id=document.id,
        details={
            "receipt": str(receipt.id),
            "kind": kind,
            "type": checked.content_type,
            "size": len(checked.data),
            "scan": checked.scan_status,
        },
    )
    db.commit()
    return _receipt_out(
        db, user, receipt, _order(db, receipt.order_id), permissions_of(db, user), _units(db)
    )


@router.get(
    "/receipts/{receipt_id}/documents/{document_id}", summary="Beleg zum Wareneingang abrufen"
)
def download_document(
    receipt_id: uuid.UUID, document_id: uuid.UUID, user: PurchaseRead, db: DbSession
) -> FileResponse:
    receipt = _receipt(db, receipt_id)
    document = db.get(ErpReceiptDocument, document_id)
    # Objektbezug (AUTH-010): Beleg muss zu genau diesem Wareneingang gehören
    if document is None or document.receipt_id != receipt.id:
        raise not_found("Beleg")
    file_path = FILES.path(document.storage_name)
    if file_path is None:
        raise not_found("Beleg")
    audit.record(
        db,
        "erp.purchase.document_downloaded",
        actor_id=user.id,
        entity="erp_receipt_document",
        entity_id=document.id,
    )
    db.commit()
    return FileResponse(
        file_path,
        media_type=document.content_type,
        filename=document.filename,
        headers=FILE_HEADERS,
    )
