"""Rechnungen, Gutschriften und Stornorechnungen (0.37.0, Nr. 60 R1–R4, E3, E5; Nr. 65).

Lesen: ``erp.invoices.read``; anlegen, ändern, ausgeben, Gutschrift, versenden:
``erp.invoices.edit``; stornieren: ``erp.invoices.cancel``. Jeder Endpunkt prüft das Recht
serverseitig (AUTH-001). Ausgegebene Belege liefern das archivierte PDF unverändert aus.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import FIBU_RE, Num, conflict, not_found, text_fields
from app.api.erp.sales import (
    MailDraftOut,
    MailOut,
    MoneyField,
    PercentField,
    SendIn,
    TaxOut,
    _names,
    _partner_label,
    mail_list,
)
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.erp import delivery as D
from app.erp import forms as F
from app.erp import invoice_attachments as A
from app.erp import invoices as I
from app.erp import mail_texts as MT
from app.erp import sales as S
from app.erp import sales_mail as M
from app.erp.models import (
    ErpDeliveryNote,
    ErpDeliveryNoteLine,
    ErpInvoice,
    ErpInvoiceLine,
    ErpPartner,
    ErpReturn,
    ErpSalesOrder,
    ErpTaxRate,
)
from app.files import attachments as FILES
from app.files.upload import read_upload
from app.models import User
from app.permissions import Perm, permissions_of

router = APIRouter(prefix="/sales", tags=["ERP – Rechnungen"])
InvoiceRead = Perm("erp.invoices.read")
InvoiceEdit = Perm("erp.invoices.edit")
InvoiceCancel = Perm("erp.invoices.cancel")


def _raise(exc: I.InvoiceError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Schemata


class LineIn(BaseModel):
    id: uuid.UUID | None = None
    kind: Literal["item", "text"]
    description: str = Field(default="", max_length=5000)
    item_id: uuid.UUID | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    #: leer = Preis aus der Preistabelle ermitteln
    unit_price: Decimal | None = MoneyField
    per_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    discount_percent: Decimal | None = PercentField
    discount_amount: Decimal | None = MoneyField
    tax_rate_id: uuid.UUID | None = None
    #: Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84); leer = aus dem Verkaufspreis
    contra_account: str | None = Field(default=None, max_length=20)
    cost_center: str | None = Field(default=None, max_length=20)

    _clean = text_fields("description")

    @field_validator("contra_account", "cost_center")
    @classmethod
    def _fibu(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is not None and not FIBU_RE.match(value):
            raise ValueError("Buchstaben, Ziffern, . _ / - (höchstens 20 Zeichen)")
        return value


class InvoiceBody(BaseModel):
    version: int
    invoice_date: date
    service_date: date | None = None
    contact_id: uuid.UUID | None = None
    #: eigenes Formular (Nr. 66 F7); nicht gesendet = unverändert
    form_id: uuid.UUID | None = None
    customer_order_ref: str | None = Field(default=None, max_length=100)
    price_mode: Literal["net", "gross"]
    header_text: str | None = Field(default=None, max_length=5000)
    footer_text: str | None = Field(default=None, max_length=5000)
    note: str | None = Field(default=None, max_length=5000)
    discount_percent: Decimal | None = PercentField
    discount_amount: Decimal | None = MoneyField
    labor_template_id: uuid.UUID | None = None
    lines: list[LineIn] = Field(default_factory=list, max_length=500)

    _clean = text_fields("customer_order_ref", "header_text", "footer_text", "note")


class InvoiceCreate(BaseModel):
    partner_id: uuid.UUID


class FromDeliveries(BaseModel):
    delivery_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class FromReturn(BaseModel):
    return_id: uuid.UUID


class VersionIn(BaseModel):
    version: int


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


class LineOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: str
    description: str
    item_id: uuid.UUID | None
    item_number: str | None
    #: Kundenartikelnummer (0.7.0, Nr. 88)
    customer_item_number: str | None = None
    quantity: Num | None
    unit_code: str | None
    unit_price: Num | None
    per_quantity: Num | None
    discount_percent: Num | None
    discount_amount: Num | None
    tax_rate_id: uuid.UUID | None
    tax_rate: Num | None
    line_total: Num | None
    price_source: str | None
    price_fixed: bool
    labor_percent: Num | None
    contra_account: str | None = None
    cost_center: str | None = None
    #: Bezug: Lieferschein (Nummer), Retoure oder berichtigte Rechnungsposition
    delivery_number: str | None = None
    delivery_line_id: uuid.UUID | None = None
    return_line_id: uuid.UUID | None = None
    source_line_id: uuid.UUID | None = None
    problems: list[str] = []


class Totals(BaseModel):
    subtotal: Num
    discount_total: Num
    net_total: Num
    tax_total: Num
    gross_total: Num
    labor_total: Num
    taxes: list[TaxOut]


class Ref(BaseModel):
    id: uuid.UUID
    number: str | None
    kind: str
    kind_label: str
    status: str
    status_label: str
    date: date
    gross_total: Num | None = None


class InvoiceSummary(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    invoice_number: str | None
    status: str
    status_label: str
    partner_id: uuid.UUID
    partner: str
    invoice_date: date
    service_date: date | None
    price_mode: str
    net_total: Num
    gross_total: Num
    labor_total: Num
    currency: str
    original_number: str | None = None
    deliveries: list[str] = []


class DocumentOut(BaseModel):
    kind: str
    filename: str
    size: int
    sha256: str


class AttachmentOut(BaseModel):
    """Begleitpapier (Nr. 82) – ohne Inhalt; Abruf über den eigenen Endpunkt."""

    id: uuid.UUID
    position: int
    filename: str
    content_type: str
    size: int
    sha256: str
    created_at: datetime
    created_by: str | None
    #: Kennung in der E-Rechnung (BT-122), erst nach dem Ausgeben
    reference: str | None = None


class AttachmentLimitsOut(BaseModel):
    max_files: int
    max_file_bytes: int
    max_total_bytes: int


class ReorderIn(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=100)


class InvoiceDetail(InvoiceSummary):
    contact_id: uuid.UUID | None
    form_id: uuid.UUID | None = None
    form_name: str | None = None
    contact_name: str | None
    customer_order_ref: str | None
    header_text: str | None
    footer_text: str | None
    note: str | None
    discount_percent: Num | None
    discount_amount: Num | None
    labor_template_id: uuid.UUID | None
    labor_text: str | None
    recipient_address: str
    payment_terms: str | None
    sales_order_id: uuid.UUID | None
    order_number: str | None
    version: int
    created_by: str | None
    issued_at: datetime | None
    issued_by: str | None
    cancelled_at: datetime | None
    cancelled_by: str | None
    cancel_reason: str | None
    totals: Totals
    lines: list[LineOut]
    problems: list[str]
    hints: list[str]
    delivery_refs: list[Ref] = []
    original: Ref | None = None
    corrections: list[Ref] = []
    return_ref: Ref | None = None
    #: Archiv (E5): Prüfsumme des ausgegebenen PDF
    archive_sha256: str | None = None
    archive_size: int | None = None
    #: Archivdateien der E-Rechnung (0.37.1): pdf, xml, xrechnung
    documents: list[DocumentOut] = []
    can_edit: bool = False
    can_issue: bool = False
    can_delete: bool = False
    can_cancel: bool = False
    can_credit: bool = False
    can_send: bool = False
    mail_to: str | None = None
    mails: list[MailOut] = []
    #: Begleitpapiere (0.3.0, Nr. 82)
    attachments: list[AttachmentOut] = []
    attachment_limits: AttachmentLimitsOut | None = None
    can_attach: bool = False


class OpenDelivery(BaseModel):
    id: uuid.UUID
    delivery_number: str
    delivery_date: date
    partner_id: uuid.UUID
    partner: str
    order_number: str | None
    customer_order_ref: str | None


class LaborTemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    text: str
    is_default: bool


# ===================================================================== Hilfen


def _ref(inv: ErpInvoice) -> Ref:
    return Ref(
        id=inv.id,
        number=inv.invoice_number,
        kind=inv.kind,
        kind_label=I.KIND_LABELS[inv.kind],
        status=inv.status,
        status_label=I.STATUS_LABELS[inv.status],
        date=inv.invoice_date,
        gross_total=inv.gross_total,
    )


def _summary(db: Session, inv: ErpInvoice, cls=InvoiceSummary, **extra):  # noqa: ANN001, ANN202
    original = db.get(ErpInvoice, inv.original_id) if inv.original_id else None
    return cls(
        id=inv.id,
        kind=inv.kind,
        kind_label=I.KIND_LABELS[inv.kind],
        invoice_number=inv.invoice_number,
        status=inv.status,
        status_label=I.STATUS_LABELS[inv.status],
        partner_id=inv.partner_id,
        partner=_partner_label(db.get(ErpPartner, inv.partner_id)),
        invoice_date=inv.invoice_date,
        service_date=inv.service_date,
        price_mode=inv.price_mode,
        net_total=inv.net_total,
        gross_total=inv.gross_total,
        labor_total=inv.labor_total,
        currency=inv.currency,
        original_number=original.invoice_number if original else None,
        deliveries=[n.delivery_number for n in I.deliveries(db, inv.id)],
        **extra,
    )


def _invoice(db: Session, invoice_id: uuid.UUID, lock: bool = False) -> ErpInvoice:
    inv = I.lock(db, invoice_id) if lock else db.get(ErpInvoice, invoice_id)
    if inv is None:
        raise not_found("Beleg")
    return inv


def _version(inv: ErpInvoice, version: int) -> None:
    if version != inv.version:
        raise conflict("Der Beleg wurde zwischenzeitlich geändert. Bitte neu laden.")


def _lines_out(db: Session, rows: list[ErpInvoiceLine], calc: I.Calc) -> list[LineOut]:
    numbers: dict[uuid.UUID, str] = {}
    keys = [r.delivery_line_id for r in rows if r.delivery_line_id]
    if keys:
        numbers = dict(
            db.execute(
                select(ErpDeliveryNoteLine.id, ErpDeliveryNote.delivery_number)
                .join(ErpDeliveryNote, ErpDeliveryNote.id == ErpDeliveryNoteLine.delivery_id)
                .where(ErpDeliveryNoteLine.id.in_(keys))
            ).all()
        )
    out = []
    for row, line in zip(rows, calc.result.lines, strict=True):
        out.append(
            LineOut(
                id=row.id,
                position=row.position,
                kind=row.kind,
                description=line.description or row.description,
                item_id=row.item_id,
                item_number=line.item_number or row.item_number,
                customer_item_number=line.customer_item_number,
                quantity=row.quantity,
                unit_code=line.unit_code or row.unit_code,
                unit_price=line.unit_price,
                per_quantity=line.per_quantity,
                discount_percent=row.discount_percent,
                discount_amount=row.discount_amount,
                tax_rate_id=line.tax_rate_id,
                tax_rate=line.tax_rate,
                line_total=line.line_total,
                price_source=line.price_source,
                price_fixed=row.price_fixed,
                labor_percent=row.labor_percent,
                contra_account=row.contra_account,
                cost_center=row.cost_center,
                delivery_number=numbers.get(row.delivery_line_id),
                delivery_line_id=row.delivery_line_id,
                return_line_id=row.return_line_id,
                source_line_id=row.source_line_id,
                problems=line.problems,
            )
        )
    return out


def _detail(db: Session, user: User, inv: ErpInvoice) -> InvoiceDetail:  # noqa: C901
    perms = permissions_of(db, user)
    edit = "erp.invoices.edit" in perms
    rows = I.lines(db, inv.id)
    calc = I.calculate(db, inv, rows)
    result = calc.result
    if inv.status == "draft":
        head = I.live_head(db, inv)
    else:
        head = {
            "contact_name": inv.contact_name,
            "recipient_address": inv.recipient_address or "",
            "payment_terms": inv.payment_terms,
        }
    problems = list(calc.problems)
    if inv.status == "draft":
        problems = I.company_problems(_company(db)) + problems
        if not any(r.kind == "item" for r in rows):
            problems.append("Der Beleg enthält noch keine Artikelposition.")
    names = _names(db, inv.created_by, inv.issued_by, inv.cancelled_by)
    order = db.get(ErpSalesOrder, inv.sales_order_id) if inv.sales_order_id else None
    original = db.get(ErpInvoice, inv.original_id) if inv.original_id else None
    corrections = I.corrections(db, inv.id)
    ret = db.get(ErpReturn, inv.return_id) if inv.return_id else None
    archive = I.archived(db, inv.id) if inv.status != "draft" else None
    open_credits = any(c.kind == "credit" and c.status != "cancelled" for c in corrections)
    partner = db.get(ErpPartner, inv.partner_id)
    supporting = A.listing(db, inv.id)
    uploaders = _names(db, *{a.created_by for a in supporting if a.created_by})
    lim = A.limits()
    return _summary(
        db,
        inv,
        InvoiceDetail,
        contact_id=inv.contact_id,
        form_id=inv.form_id,
        form_name=F.name_of(db, inv.form_id),
        contact_name=head["contact_name"],
        customer_order_ref=inv.customer_order_ref,
        header_text=inv.header_text,
        footer_text=inv.footer_text,
        note=inv.note,
        discount_percent=inv.discount_percent,
        discount_amount=inv.discount_amount,
        labor_template_id=inv.labor_template_id,
        labor_text=calc.labor_text,
        recipient_address=head["recipient_address"],
        payment_terms=head["payment_terms"],
        sales_order_id=inv.sales_order_id,
        order_number=order.order_number if order else None,
        version=inv.version,
        created_by=names.get(inv.created_by),
        issued_at=inv.issued_at,
        issued_by=names.get(inv.issued_by),
        cancelled_at=inv.cancelled_at,
        cancelled_by=names.get(inv.cancelled_by),
        cancel_reason=inv.cancel_reason,
        totals=Totals(
            subtotal=result.subtotal,
            discount_total=result.discount_total,
            net_total=result.net_total,
            tax_total=result.tax_total,
            gross_total=result.gross_total,
            labor_total=calc.labor_total,
            taxes=[TaxOut(rate=t.rate, net=t.net, tax=t.tax, gross=t.gross) for t in result.taxes],
        ),
        lines=_lines_out(db, rows, calc),
        problems=problems,
        hints=calc.hints if inv.status == "draft" else [],
        delivery_refs=[
            Ref(
                id=n.id,
                number=n.delivery_number,
                kind="delivery",
                kind_label="Lieferschein",
                status=n.status,
                status_label=n.status,
                date=n.delivery_date,
            )
            for n in I.deliveries(db, inv.id)
        ],
        original=_ref(original) if original else None,
        corrections=[_ref(c) for c in corrections],
        return_ref=Ref(
            id=ret.id,
            number=ret.return_number,
            kind="return",
            kind_label="Retoure",
            status=ret.status,
            status_label=ret.status,
            date=ret.return_date,
        )
        if ret
        else None,
        archive_sha256=archive.sha256 if archive else None,
        archive_size=archive.size_bytes if archive else None,
        documents=[
            DocumentOut(kind=d.kind, filename=d.filename, size=d.size_bytes, sha256=d.sha256)
            for d in I.documents(db, inv.id)
        ],
        can_edit=edit and inv.status == "draft",
        can_issue=edit and inv.status == "draft" and not problems,
        can_delete=edit and inv.status == "draft",
        can_cancel="erp.invoices.cancel" in perms
        and inv.status == "issued"
        and inv.kind != "cancellation"
        and not open_credits,
        can_credit=edit and inv.status == "issued" and inv.kind == "invoice",
        can_send=edit and inv.status != "draft",
        mail_to=M.default_recipient(db, partner, inv.contact_id),
        mails=mail_list(db, "invoice", inv.id),
        attachments=[
            AttachmentOut(
                id=a.id,
                position=a.position,
                filename=a.filename,
                content_type=a.content_type,
                size=a.size_bytes,
                sha256=a.sha256,
                created_at=a.created_at,
                created_by=uploaders.get(a.created_by),
                reference=A.reference_id(inv.invoice_number, a.position)
                if inv.status != "draft"
                else None,
            )
            for a in supporting
        ],
        attachment_limits=AttachmentLimitsOut(
            max_files=lim.max_files,
            max_file_bytes=lim.max_file_bytes,
            max_total_bytes=lim.max_total_bytes,
        ),
        can_attach=edit and inv.status == "draft",
    )


def _company(db: Session) -> dict:
    return S.company(db)


def _created(db: Session, user: User, make) -> InvoiceDetail:  # noqa: ANN001
    try:
        inv = make()
        db.commit()
    except I.InvoiceError as exc:
        db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        db.rollback()
        raise conflict(
            "Der Beleg wurde gleichzeitig an anderer Stelle angelegt. Bitte neu laden."
        ) from None
    return _detail(db, user, inv)


# ===================================================================== Lesen


@router.get("/invoices", response_model=list[InvoiceSummary], summary="Rechnungen")
def list_invoices(
    user: InvoiceRead,
    db: DbSession,
    status_filter: Literal["draft", "issued", "cancelled", "all"] = Query(
        default="all", alias="status"
    ),
    kind: Literal["invoice", "credit", "cancellation", "all"] = "all",
    partner_id: uuid.UUID | None = None,
    order_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[InvoiceSummary]:
    stmt = select(ErpInvoice)
    if status_filter != "all":
        stmt = stmt.where(ErpInvoice.status == status_filter)
    if kind != "all":
        stmt = stmt.where(ErpInvoice.kind == kind)
    if partner_id:
        stmt = stmt.where(ErpInvoice.partner_id == partner_id)
    if order_id:
        stmt = stmt.where(ErpInvoice.id.in_([i.id for i in I.invoices_of_order(db, order_id)]))
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpInvoice.invoice_number).contains(term, autoescape=True),
                func.lower(ErpInvoice.customer_order_ref).contains(term, autoescape=True),
                ErpInvoice.partner_id.in_(partners),
            )
        )
    rows = db.execute(
        stmt.order_by(
            (ErpInvoice.status == "draft").desc(),
            ErpInvoice.invoice_date.desc(),
            ErpInvoice.invoice_number.desc(),
            ErpInvoice.created_at.desc(),
        ).limit(limit)
    ).scalars()
    return [_summary(db, r) for r in rows]


@router.get(
    "/invoices/open-deliveries",
    response_model=list[OpenDelivery],
    summary="Gebuchte, noch nicht berechnete Lieferscheine",
)
def open_deliveries(
    user: InvoiceRead, db: DbSession, partner_id: uuid.UUID | None = None
) -> list[OpenDelivery]:
    out = []
    for note in I.open_deliveries(db, partner_id):
        numbers = sorted(db.get(ErpSalesOrder, i).order_number for i in D.note_orders(db, note))
        out.append(
            OpenDelivery(
                id=note.id,
                delivery_number=note.delivery_number,
                delivery_date=note.delivery_date,
                partner_id=note.partner_id,
                partner=_partner_label(db.get(ErpPartner, note.partner_id)),
                order_number=", ".join(numbers) or None,
                customer_order_ref=note.customer_order_ref,
            )
        )
    return out


@router.get(
    "/invoices/labor-templates",
    response_model=list[LaborTemplateOut],
    summary="Textvorlagen „Hinweis Lohnanteil“",
)
def labor_templates(user: InvoiceRead, db: DbSession) -> list[LaborTemplateOut]:
    return [
        LaborTemplateOut(id=t.id, name=t.name, text=t.text, is_default=t.is_default)
        for t in I.labor_templates(db)
    ]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetail, summary="Beleg")
def get_invoice(invoice_id: uuid.UUID, user: InvoiceRead, db: DbSession) -> InvoiceDetail:
    return _detail(db, user, _invoice(db, invoice_id))


# ===================================================================== Anlegen


@router.post(
    "/invoices",
    response_model=InvoiceDetail,
    status_code=201,
    summary="Rechnung ohne Lieferschein anlegen",
)
def create_invoice(body: InvoiceCreate, actor: InvoiceEdit, db: DbSession) -> InvoiceDetail:
    return _created(db, actor, lambda: I.create_free(db, actor, body.partner_id))


@router.post(
    "/invoices/from-deliveries",
    response_model=InvoiceDetail,
    status_code=201,
    summary="Rechnung aus Lieferscheinen (auch Sammelrechnung)",
)
def invoice_from_deliveries(
    body: FromDeliveries, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    return _created(db, actor, lambda: I.create_from_deliveries(db, actor, body.delivery_ids))


@router.post(
    "/invoices/from-return",
    response_model=InvoiceDetail,
    status_code=201,
    summary="Gutschrift aus einer Retoure",
)
def credit_from_return(body: FromReturn, actor: InvoiceEdit, db: DbSession) -> InvoiceDetail:
    ret = db.get(ErpReturn, body.return_id)
    if ret is None:
        raise not_found("Retoure")
    return _created(db, actor, lambda: I.create_credit_from_return(db, actor, ret))


@router.post(
    "/invoices/{invoice_id}/credit",
    response_model=InvoiceDetail,
    status_code=201,
    summary="Gutschrift zur Rechnung",
)
def credit_from_invoice(invoice_id: uuid.UUID, actor: InvoiceEdit, db: DbSession) -> InvoiceDetail:
    original = _invoice(db, invoice_id)
    return _created(db, actor, lambda: I.create_credit(db, actor, original))


# ===================================================================== Ändern, Ausgeben


@router.put("/invoices/{invoice_id}", response_model=InvoiceDetail, summary="Entwurf speichern")
def update_invoice(
    invoice_id: uuid.UUID, body: InvoiceBody, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    inv = _invoice(db, invoice_id, lock=True)
    _version(inv, body.version)
    _save_invoice(db, actor, inv, body)
    db.commit()
    return _detail(db, actor, inv)


@router.post(
    "/invoices/{invoice_id}/calculate",
    response_model=InvoiceDetail,
    summary="Entwurf berechnen, ohne zu speichern",
)
def calculate_invoice(
    invoice_id: uuid.UUID, body: InvoiceBody, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    """Preise, Steuersätze, Lohnanteil, Gegenkonto und Kostenstelle wie beim Speichern –
    danach wird alles verworfen (0.5.1)."""
    inv = _invoice(db, invoice_id)
    _version(inv, body.version)
    try:
        _save_invoice(db, actor, inv, body)
        db.flush()
        out = _detail(db, actor, inv)
    finally:
        db.rollback()
    out.version = body.version  # gespeichert ist weiterhin die bisherige Fassung
    return out


def _save_invoice(db: Session, actor: User, inv: ErpInvoice, body: InvoiceBody) -> None:
    for line in body.lines:
        if line.tax_rate_id is not None and db.get(ErpTaxRate, line.tax_rate_id) is None:
            raise HTTPException(422, detail="Unbekannter Steuersatz.")
    if "form_id" in body.model_fields_set and inv.status == "draft":
        try:
            F.check_choice(db, actor, inv.kind, body.form_id, inv.form_id)
        except F.FormError as exc:
            raise HTTPException(422, detail=str(exc)) from None
        inv.form_id = body.form_id
    data = I.InvoiceData(
        **body.model_dump(exclude={"version", "lines", "form_id"}),
        lines=[I.LineData(**line.model_dump()) for line in body.lines],
    )
    try:
        I.update(db, actor, inv, data)
    except I.InvoiceError as exc:
        db.rollback()
        raise _raise(exc) from None


@router.post(
    "/invoices/{invoice_id}/issue",
    response_model=InvoiceDetail,
    summary="Ausgeben (Nummer vergeben, festschreiben, archivieren)",
)
def issue_invoice(
    invoice_id: uuid.UUID, body: VersionIn, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    inv = _invoice(db, invoice_id, lock=True)
    _version(inv, body.version)
    try:
        I.issue(db, actor, inv)
        db.commit()
    except I.InvoiceError as exc:
        db.rollback()
        raise _raise(exc) from None
    return _detail(db, actor, inv)


@router.post(
    "/invoices/{invoice_id}/cancel",
    response_model=InvoiceDetail,
    summary="Stornieren (Stornorechnung)",
)
def cancel_invoice(
    invoice_id: uuid.UUID, body: CancelIn, actor: InvoiceCancel, db: DbSession
) -> InvoiceDetail:
    """Erzeugt und gibt die Stornorechnung aus; Antwort ist die Stornorechnung."""
    inv = _invoice(db, invoice_id, lock=True)
    try:
        storno = I.cancel(db, actor, inv, body.reason)
        db.commit()
    except I.InvoiceError as exc:
        db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        db.rollback()
        raise conflict("Der Beleg wurde gleichzeitig storniert. Bitte neu laden.") from None
    return _detail(db, actor, storno)


@router.delete("/invoices/{invoice_id}", status_code=204, summary="Entwurf löschen")
def delete_invoice(invoice_id: uuid.UUID, actor: InvoiceEdit, db: DbSession) -> Response:
    inv = _invoice(db, invoice_id, lock=True)
    try:
        I.delete_draft(db, actor, inv)
    except I.InvoiceError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ===================================================================== PDF und Versand


@router.get("/invoices/{invoice_id}/pdf", summary="Beleg als PDF")
def invoice_pdf(invoice_id: uuid.UUID, user: InvoiceRead, db: DbSession) -> Response:
    """Ausgegeben: das archivierte PDF (unverändert); Entwurf: Vorschau mit „ENTWURF“."""
    inv = _invoice(db, invoice_id)
    content, filename = I.pdf_bytes(db, inv)
    I._audit(db, user, inv, "erp.invoice.pdf", draft=inv.status == "draft")  # noqa: SLF001
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/invoices/{invoice_id}/xml", summary="E-Rechnung als XML")
def invoice_xml(
    invoice_id: uuid.UUID,
    user: InvoiceRead,
    db: DbSession,
    kind: Literal["xml", "xrechnung"] = "xml",
) -> Response:
    """Archivierte XML (ZUGFeRD/Factur-X EN 16931) oder XRechnung – nur ausgegebene Belege
    (E2, E5)."""
    inv = _invoice(db, invoice_id)
    doc = I.archived(db, inv.id, kind) if inv.status != "draft" else None
    if doc is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="XRechnung nur für Kunden mit Leitweg-ID."
            if kind == "xrechnung" and inv.status != "draft"
            else "Die XML gibt es erst, wenn der Beleg ausgegeben ist.",
        )
    I._audit(db, user, inv, f"erp.invoice.{kind}")  # noqa: SLF001
    db.commit()
    return Response(
        content=doc.content,
        media_type="application/xml",
        headers={
            "Content-Disposition": f'attachment; filename="{doc.filename}"',
            "Cache-Control": "private, no-store",
        },
    )


def _invoice_values(db: Session, inv: ErpInvoice, attachments: int) -> MT.Values:
    partner = db.get(ErpPartner, inv.partner_id)
    return MT.Values(
        number=inv.invoice_number or "",
        day=inv.invoice_date,
        partner=partner.name if partner else "",
        contact=inv.contact_name,
        firm=S.company(db).get("name"),
        attachments=attachments,
        gross=inv.gross_total,
        currency=inv.currency,
        terms=inv.payment_terms,
    )


@router.get(
    "/invoices/{invoice_id}/mail-draft",
    response_model=MailDraftOut,
    summary="Vorbelegung für den Versand",
)
def invoice_mail_draft(invoice_id: uuid.UUID, actor: InvoiceEdit, db: DbSession) -> MailDraftOut:
    inv = _invoice(db, invoice_id)
    if inv.status == "draft":
        raise conflict("Ein Entwurf wird nicht versendet – bitte zuerst ausgeben.")
    partner = db.get(ErpPartner, inv.partner_id)
    count = len(A.listing(db, inv.id))
    subject, text = MT.render(db, inv.kind, _invoice_values(db, inv, count))
    return MailDraftOut(
        to=M.default_recipient(db, partner, inv.contact_id), subject=subject, body=text
    )


@router.post(
    "/invoices/{invoice_id}/send", response_model=InvoiceDetail, summary="Per E-Mail senden"
)
def send_invoice(
    invoice_id: uuid.UUID, body: SendIn, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    """Nur ausgegebene Belege; Anhang ist das archivierte PDF (E3), danach die Begleitpapiere
    (Nr. 82)."""
    inv = _invoice(db, invoice_id)
    if inv.status == "draft":
        raise conflict("Ein Entwurf wird nicht versendet – bitte zuerst ausgeben.")
    content, filename = I.pdf_bytes(db, inv)
    supporting = A.with_content(db, inv.id)
    try:
        A.check_mail_size(len(content), sum(a.size_bytes for a in supporting))
    except A.AttachmentError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from None
    partner = db.get(ErpPartner, inv.partner_id)
    subject, text = MT.compose(
        db, inv.kind, _invoice_values(db, inv, len(supporting)), body.subject, body.body
    )
    try:
        M.send(
            db,
            actor,
            kind="invoice",
            document_id=inv.id,
            revision=None,
            to=body.to or M.default_recipient(db, partner, inv.contact_id),
            subject=subject,
            body=text,
            filename=filename,
            pdf=content,
            extra=[
                (A.mail_filename(a.position, a.filename), a.content_type, a.content)
                for a in supporting
            ],
        )
    except M.MailFailed as exc:
        raise HTTPException(exc.status, detail=exc.detail) from None
    return _detail(db, actor, inv)


# ===================================================================== Begleitpapiere (Nr. 82)


def _disposition(name: str) -> str:
    """Dateiname im Header: ASCII-Ersatz plus UTF-8 nach RFC 6266/5987 (Umlaute)."""
    fallback = name.encode("ascii", "replace").decode("ascii").replace("?", "_").replace('"', "")
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"


def _attachment_error(exc: A.AttachmentError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


@router.post(
    "/invoices/{invoice_id}/attachments",
    response_model=InvoiceDetail,
    status_code=201,
    summary="Begleitpapier hinzufügen (nur Entwurf)",
)
def add_attachment(
    invoice_id: uuid.UUID,
    file: Annotated[UploadFile, File(description="PDF, JPG oder PNG")],
    actor: InvoiceEdit,
    db: DbSession,
) -> InvoiceDetail:
    """Eine Datei je Anfrage. Geprüft werden Dateityp, Virenfreiheit und die Grenzen je Datei,
    Anzahl und Gesamtgröße der E-Mail. Nach dem Ausgeben nicht mehr möglich."""
    inv = _invoice(db, invoice_id)
    if inv.status != "draft":
        raise conflict(
            "Begleitpapiere lassen sich nur im Entwurf ändern – der Beleg ist bereits ausgegeben."
        )
    raw = read_upload(file, get_settings().invoice_attachment_max_bytes, "Die Datei")
    try:
        checked = FILES.check_upload(raw, file.filename)
    except FILES.UploadRejected as exc:
        audit.record(
            db,
            "erp.invoice.attachment_rejected",
            actor_id=actor.id,
            entity="erp_invoice",
            entity_id=inv.id,
            details={"reason": str(exc)[:120]},
        )
        db.commit()
        raise HTTPException(422, detail=str(exc)) from None
    except FILES.ScannerUnavailable:
        raise HTTPException(
            503,
            detail="Die Virenprüfung ist derzeit nicht erreichbar. Bitte später erneut versuchen.",
        ) from None
    inv = _invoice(db, invoice_id, lock=True)
    try:
        A.add(db, actor, inv, checked)
    except A.AttachmentError as exc:
        db.rollback()
        raise _attachment_error(exc) from None
    db.commit()
    return _detail(db, actor, inv)


@router.delete(
    "/invoices/{invoice_id}/attachments/{attachment_id}",
    response_model=InvoiceDetail,
    summary="Begleitpapier entfernen (nur Entwurf)",
)
def remove_attachment(
    invoice_id: uuid.UUID, attachment_id: uuid.UUID, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    inv = _invoice(db, invoice_id, lock=True)
    try:
        A.remove(db, actor, inv, attachment_id)
    except A.AttachmentError as exc:
        db.rollback()
        raise _attachment_error(exc) from None
    db.commit()
    return _detail(db, actor, inv)


@router.put(
    "/invoices/{invoice_id}/attachments/order",
    response_model=InvoiceDetail,
    summary="Reihenfolge der Begleitpapiere (nur Entwurf)",
)
def reorder_attachments(
    invoice_id: uuid.UUID, body: ReorderIn, actor: InvoiceEdit, db: DbSession
) -> InvoiceDetail:
    inv = _invoice(db, invoice_id, lock=True)
    try:
        A.reorder(db, actor, inv, body.ids)
    except A.AttachmentError as exc:
        db.rollback()
        raise _attachment_error(exc) from None
    db.commit()
    return _detail(db, actor, inv)


@router.get("/invoices/{invoice_id}/attachments/{attachment_id}", summary="Begleitpapier abrufen")
def download_attachment(
    invoice_id: uuid.UUID, attachment_id: uuid.UUID, user: InvoiceRead, db: DbSession
) -> Response:
    inv = _invoice(db, invoice_id)
    row = A.get(db, inv, attachment_id)
    if row is None:
        raise not_found("Begleitpapier")
    I._audit(db, user, inv, "erp.invoice.attachment_read", position=row.position)  # noqa: SLF001
    db.commit()
    name = A.mail_filename(row.position, row.filename)
    return Response(
        content=row.content,
        media_type=row.content_type,
        headers={
            "Content-Disposition": _disposition(name),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ===================================================================== Bezüge für andere Masken


class InvoiceRefOut(BaseModel):
    """Rechnungsbezug für Lieferschein, Auftrag und Retoure."""

    id: uuid.UUID
    number: str | None
    kind: str
    kind_label: str
    status: str
    status_label: str
    date: date
    gross_total: Num


def refs(invoices: list[ErpInvoice]) -> list[InvoiceRefOut]:
    return [InvoiceRefOut(**_ref(i).model_dump()) for i in invoices]
