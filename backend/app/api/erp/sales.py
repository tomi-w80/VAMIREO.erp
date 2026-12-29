"""Auftragsbearbeitung (0.28.0): Firmendaten für Belege, Textbausteine und Angebote.

Ein Angebot ist als Entwurf änderbar. Mit „Ausgeben“ werden Anschrift, Ansprechpartner,
Konditionen, Preise und Summen festgeschrieben; danach sind nur noch „angenommen“ oder
„abgelehnt“ möglich, Änderungen über „Als neues Angebot kopieren“. Jeder Endpunkt prüft das
passende Recht serverseitig (AUTH-001).
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import forms as F
from app.erp import invoices as I
from app.erp import mail_texts as MT
from app.erp import sales as S
from app.erp import sales_mail as M
from app.erp import stock as core
from app.erp.models import (
    TEXT_KINDS,
    ErpItem,
    ErpPartner,
    ErpPartnerContact,
    ErpPartnerTerm,
    ErpQuote,
    ErpQuoteLine,
    ErpSalesOrder,
    ErpTaxRate,
    ErpTextTemplate,
)
from app.files import organization as ORG
from app.models import User, utcnow
from app.permissions import Perm, permissions_of
from app.reports import sales_pdf

router = APIRouter(prefix="/sales", tags=["ERP – Auftragsbearbeitung"])
SalesRead = Perm("erp.sales.read")
QuotesEdit = Perm("erp.sales.quotes")
TextsEdit = Perm("erp.sales.texts")
CompanyRead = Perm("erp.sales.read", "erp.company.manage")
CompanyEdit = Perm("erp.company.manage")

STATUS_LABELS = {
    "draft": "Entwurf",
    "issued": "Ausgegeben",
    "accepted": "Angenommen",
    "rejected": "Abgelehnt",
    "expired": "Abgelaufen",
}
MoneyField = Field(default=None, ge=0, max_digits=18, decimal_places=4)
PercentField = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


def _raise(exc: S.SalesError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Firmendaten


class CompanyData(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    name2: str | None = Field(default=None, max_length=200)
    street: str | None = Field(default=None, max_length=200)
    postal_code: str | None = Field(default=None, max_length=10)
    city: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=200)
    bank_name: str | None = Field(default=None, max_length=100)
    iban: str | None = Field(default=None, max_length=34, pattern=r"^[A-Z]{2}[0-9A-Z ]{10,40}$")
    bic: str | None = Field(default=None, max_length=11, pattern=r"^[A-Z0-9]{8}([A-Z0-9]{3})?$")
    vat_id: str | None = Field(default=None, max_length=20)
    tax_number: str | None = Field(default=None, max_length=30)
    register_court: str | None = Field(default=None, max_length=100)
    register_number: str | None = Field(default=None, max_length=50)
    managing_directors: str | None = Field(default=None, max_length=300)
    footer_note: str | None = Field(default=None, max_length=500)
    #: Ansprechpartner für Rechnungen (XRechnung, 0.37.1)
    invoice_contact: str | None = Field(default=None, max_length=200)
    quote_validity_days: int = Field(default=S.DEFAULT_VALIDITY_DAYS, ge=1, le=365)

    _clean = text_fields(
        "name",
        "name2",
        "street",
        "postal_code",
        "city",
        "phone",
        "email",
        "website",
        "bank_name",
        "vat_id",
        "tax_number",
        "register_court",
        "register_number",
        "managing_directors",
        "footer_note",
        "invoice_contact",
    )


@router.get("/company", response_model=CompanyData, summary="Firmendaten für Belege")
def get_company(user: CompanyRead, db: DbSession) -> CompanyData:
    return CompanyData(**S.company(db))


@router.put("/company", response_model=CompanyData, summary="Firmendaten ändern")
def put_company(body: CompanyData, actor: CompanyEdit, db: DbSession) -> CompanyData:
    values = body.model_dump()
    if values.get("iban"):
        values["iban"] = values["iban"].replace(" ", "")
    S.save_company(db, values, actor.id)
    audit.record(db, "erp.company.updated", actor_id=actor.id)
    db.commit()
    return CompanyData(**S.company(db))


# ===================================================================== Textbausteine


class TextOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    name: str
    text: str
    is_active: bool
    is_default: bool = False


class TextIn(BaseModel):
    kind: Literal["header", "footer", "line", "labor"]
    name: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=5000)
    is_active: bool = True
    #: nur „Hinweis Lohnanteil“: Vorschlag für neue Rechnungen (höchstens eine Vorlage)
    is_default: bool = False

    _clean = text_fields("name", "text")


def _text_out(row: ErpTextTemplate) -> TextOut:
    return TextOut(
        id=row.id,
        kind=row.kind,
        kind_label=TEXT_KINDS[row.kind],
        name=row.name,
        text=row.text,
        is_active=row.is_active,
        is_default=row.is_default,
    )


@router.get("/texts", response_model=list[TextOut], summary="Textbausteine")
def list_texts(user: SalesRead, db: DbSession) -> list[TextOut]:
    rows = db.execute(
        select(ErpTextTemplate).order_by(ErpTextTemplate.kind, ErpTextTemplate.name)
    ).scalars()
    return [_text_out(r) for r in rows]


LABOR_PLACEHOLDER = "{lohnanteil}"


def _check_text(db: Session, body: TextIn, own: uuid.UUID | None) -> None:
    """Hinweis Lohnanteil: Platzhalter {lohnanteil} nötig; Vorschlag nur aktiv und nur einmal
    (eine andere Vorschlagsvorlage verliert die Markierung)."""
    if _text_clash(db, body, own):
        raise conflict("Diesen Namen gibt es für diese Textart schon.")
    if body.kind != "labor":
        if body.is_default:
            raise HTTPException(422, detail="Vorschlag gibt es nur für „Hinweis Lohnanteil“.")
        return
    if LABOR_PLACEHOLDER not in body.text:
        raise HTTPException(
            422,
            detail="Der Hinweis braucht den Platzhalter {lohnanteil} – dort steht auf der "
            "Rechnung die Summe Lohnanteil.",
        )
    if body.is_default and not body.is_active:
        raise HTTPException(422, detail="Eine inaktive Vorlage kann kein Vorschlag sein.")
    if body.is_default:
        stmt = select(ErpTextTemplate).where(
            ErpTextTemplate.kind == "labor", ErpTextTemplate.is_default
        )
        for other in db.execute(stmt).scalars():
            if other.id != own:
                other.is_default = False
        db.flush()


def _text_clash(db: Session, body: TextIn, own: uuid.UUID | None) -> bool:
    stmt = select(ErpTextTemplate.id).where(
        ErpTextTemplate.kind == body.kind, func.lower(ErpTextTemplate.name) == body.name.lower()
    )
    if own:
        stmt = stmt.where(ErpTextTemplate.id != own)
    return db.execute(stmt).first() is not None


@router.post("/texts", response_model=TextOut, status_code=201, summary="Textbaustein anlegen")
def create_text(body: TextIn, actor: TextsEdit, db: DbSession) -> TextOut:
    _check_text(db, body, None)
    row = ErpTextTemplate(**body.model_dump())
    db.add(row)
    db.flush()
    audit.record(db, "erp.text.created", actor_id=actor.id, entity="erp_text", entity_id=row.id)
    db.commit()
    return _text_out(row)


@router.put("/texts/{text_id}", response_model=TextOut, summary="Textbaustein ändern")
def update_text(text_id: uuid.UUID, body: TextIn, actor: TextsEdit, db: DbSession) -> TextOut:
    row = db.get(ErpTextTemplate, text_id)
    if row is None:
        raise not_found("Textbaustein")
    if body.kind != row.kind:
        raise HTTPException(422, detail="Die Textart lässt sich nicht ändern.")
    _check_text(db, body, row.id)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    audit.record(db, "erp.text.updated", actor_id=actor.id, entity="erp_text", entity_id=row.id)
    db.commit()
    return _text_out(row)


# ===================================================================== Angebote


class LineIn(BaseModel):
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

    _clean = text_fields("description")


class QuoteBody(BaseModel):
    """Kopf und Positionen eines Angebotsentwurfs (vollständig, Positionen in Reihenfolge)."""

    partner_id: uuid.UUID
    contact_id: uuid.UUID | None = None
    #: eigenes Formular (Nr. 66 F7); nicht gesendet = unverändert
    form_id: uuid.UUID | None = None
    quote_date: date
    valid_until: date
    price_mode: Literal["net", "gross"]
    customer_reference: str | None = Field(default=None, max_length=100)
    header_text: str | None = Field(default=None, max_length=5000)
    footer_text: str | None = Field(default=None, max_length=5000)
    discount_percent: Decimal | None = PercentField
    discount_amount: Decimal | None = MoneyField
    #: Hinweis Lohnanteil (1.1.0, Nr. 91); nicht gesendet = unverändert
    labor_template_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=5000)
    lines: list[LineIn] = Field(default_factory=list, max_length=500)

    _clean = text_fields("customer_reference", "header_text", "footer_text", "note")


class QuoteUpdate(QuoteBody):
    version: int


class QuoteCreate(BaseModel):
    partner_id: uuid.UUID


class LineOut(BaseModel):
    id: uuid.UUID | None = None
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
    price_source: str | None = None
    problems: list[str] = []


class TaxOut(BaseModel):
    rate: Num
    net: Num
    tax: Num
    gross: Num


class Totals(BaseModel):
    subtotal: Num
    discount_total: Num
    net_total: Num
    tax_total: Num
    gross_total: Num
    taxes: list[TaxOut]
    problems: list[str]
    #: Lohnanteil netto und Hinweistext (Angebot und Auftrag, 1.1.0, Nr. 91)
    labor_total: Num = Decimal(0)
    labor_text: str | None = None


class CalcOut(Totals):
    lines: list[LineOut]


class QuoteSummary(BaseModel):
    id: uuid.UUID
    quote_number: str
    status: str
    status_label: str
    partner_id: uuid.UUID
    partner: str
    quote_date: date
    valid_until: date
    price_mode: str
    net_total: Num
    gross_total: Num
    currency: str


class MailOut(BaseModel):
    sent_at: datetime
    status: str
    error: str | None
    recipient: str | None
    revision: int | None
    sent_by: str | None


def mail_list(db: Session, kind: str, document_id: uuid.UUID) -> list[MailOut]:
    return [MailOut(**vars(m)) for m in M.history(db, kind, document_id)]


class QuoteDetail(QuoteSummary):
    contact_id: uuid.UUID | None
    form_id: uuid.UUID | None = None
    form_name: str | None = None
    contact_name: str | None
    customer_reference: str | None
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
    issued_at: datetime | None
    issued_by: str | None
    decided_at: datetime | None
    decided_by: str | None
    decision_note: str | None
    totals: Totals
    lines: list[LineOut]
    can_edit: bool
    can_issue: bool
    can_decide: bool
    #: Auftrag, in den das Angebot übernommen wurde (0.29.0); bei Storno der stornierte
    order_id: uuid.UUID | None = None
    order_number: str | None = None
    order_cancelled: bool = False
    can_order: bool = False
    #: E-Mail-Versand (0.29.0)
    mail_to: str | None = None
    mails: list[MailOut] = []
    can_send: bool = False


def _display_status(quote: ErpQuote) -> str:
    if quote.status == "issued" and quote.valid_until < core.today_berlin():
        return "expired"
    return quote.status


def _partner_label(partner: ErpPartner | None) -> str:
    return f"{partner.partner_number} {partner.name}" if partner else ""


def _summary(db: Session, quote: ErpQuote, cls=QuoteSummary, **extra):  # noqa: ANN001, ANN202
    shown = _display_status(quote)
    return cls(
        id=quote.id,
        quote_number=quote.quote_number,
        status=shown,
        status_label=STATUS_LABELS[shown],
        partner_id=quote.partner_id,
        partner=_partner_label(db.get(ErpPartner, quote.partner_id)),
        quote_date=quote.quote_date,
        valid_until=quote.valid_until,
        price_mode=quote.price_mode,
        net_total=quote.net_total,
        gross_total=quote.gross_total,
        currency=quote.currency,
        **extra,
    )


def _lines_in(rows: list[ErpQuoteLine]) -> list[S.LineIn]:
    """Entwurf: von Hand gesetzte Preise bleiben, ermittelte werden neu ermittelt."""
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


def _rows(db: Session, quote_id: uuid.UUID) -> list[ErpQuoteLine]:
    return list(
        db.execute(
            select(ErpQuoteLine)
            .where(ErpQuoteLine.quote_id == quote_id)
            .order_by(ErpQuoteLine.position)
        ).scalars()
    )


def _calc(db: Session, quote: ErpQuote, lines: list[S.LineIn]) -> S.Result:
    partner = db.get(ErpPartner, quote.partner_id)
    return S.calculate(
        db,
        partner,
        quote.quote_date,
        quote.price_mode,
        lines,
        quote.discount_percent,
        quote.discount_amount,
    )


def _totals(result: S.Result, labor: tuple[Decimal, str | None] = (Decimal(0), None)) -> Totals:
    return Totals(
        labor_total=labor[0],
        labor_text=labor[1],
        subtotal=result.subtotal,
        discount_total=result.discount_total,
        net_total=result.net_total,
        tax_total=result.tax_total,
        gross_total=result.gross_total,
        taxes=[TaxOut(rate=t.rate, net=t.net, tax=t.tax, gross=t.gross) for t in result.taxes],
        problems=result.problems,
    )


def _line_out(line: S.LineOut, row_id: uuid.UUID | None = None) -> LineOut:
    return LineOut(
        id=row_id,
        position=line.position,
        kind=line.kind,
        description=line.description,
        item_id=line.item_id,
        item_number=line.item_number,
        customer_item_number=line.customer_item_number,
        quantity=line.quantity,
        unit_code=line.unit_code,
        unit_price=line.unit_price,
        per_quantity=line.per_quantity,
        discount_percent=line.discount_percent,
        discount_amount=line.discount_amount,
        tax_rate_id=line.tax_rate_id,
        tax_rate=line.tax_rate,
        line_total=line.line_total,
        price_source=line.price_source,
        problems=line.problems,
    )


def _stored_lines(rows: list[ErpQuoteLine]) -> list[LineOut]:
    return [
        LineOut(
            id=r.id,
            position=r.position,
            kind=r.kind,
            description=r.description,
            item_id=r.item_id,
            item_number=r.item_number,
            customer_item_number=r.customer_item_number,
            quantity=r.quantity,
            unit_code=r.unit_code,
            unit_price=r.unit_price,
            per_quantity=r.per_quantity,
            discount_percent=r.discount_percent,
            discount_amount=r.discount_amount,
            tax_rate_id=r.tax_rate_id,
            tax_rate=r.tax_rate,
            line_total=r.line_total,
        )
        for r in rows
    ]


def _names(db: Session, *ids: uuid.UUID | None) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return dict(db.execute(select(User.id, User.display_name).where(User.id.in_(wanted))).all())


def _contact(db: Session, quote: ErpQuote) -> ErpPartnerContact | None:
    return db.get(ErpPartnerContact, quote.contact_id) if quote.contact_id else None


def _term(db: Session, term_id: uuid.UUID | None) -> str | None:
    term = db.get(ErpPartnerTerm, term_id) if term_id else None
    return term.name if term else None


def _detail(db: Session, user: User, quote: ErpQuote) -> QuoteDetail:
    perms = permissions_of(db, user)
    rows = _rows(db, quote.id)
    partner = db.get(ErpPartner, quote.partner_id)
    contact = _contact(db, quote)
    if quote.status == "draft":
        # Entwurf: aktuelle Stammdaten und Live-Berechnung
        result = _calc(db, quote, _lines_in(rows))
        lines = [_line_out(line, row.id) for line, row in zip(result.lines, rows, strict=True)]
        totals = _totals(result, I.labor_of(db, quote.labor_template_id, result, quote.currency))
        contact_name = contact.full_name if contact else None
        address = S.recipient_address(partner, contact_name)
        payment, shipping = (
            _term(db, partner.payment_terms_id),
            _term(db, partner.shipping_terms_id),
        )
    else:
        # Ausgegeben: ausschließlich die festgeschriebenen Werte (Preis, Steuersatz, Betrag)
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
        totals = _totals(
            S.summarize(frozen, quote.price_mode, quote.discount_percent, quote.discount_amount),
            (quote.labor_total, quote.labor_text),
        )
        lines = _stored_lines(rows)
        contact_name, address = quote.contact_name, quote.recipient_address or ""
        payment, shipping = quote.payment_terms, quote.shipping_terms
    names = _names(db, quote.created_by, quote.issued_by, quote.decided_by)
    editable = quote.status == "draft" and "erp.sales.quotes" in perms
    # aktiver Auftrag vor dem zuletzt stornierten
    order = db.execute(
        select(ErpSalesOrder.id, ErpSalesOrder.order_number, ErpSalesOrder.status)
        .where(ErpSalesOrder.quote_id == quote.id)
        .order_by((ErpSalesOrder.status == "cancelled").asc(), ErpSalesOrder.created_at.desc())
    ).first()
    active = order is not None and order.status != "cancelled"
    return _summary(
        db,
        quote,
        QuoteDetail,
        contact_id=quote.contact_id,
        form_id=quote.form_id,
        form_name=F.name_of(db, quote.form_id),
        contact_name=contact_name,
        customer_reference=quote.customer_reference,
        header_text=quote.header_text,
        footer_text=quote.footer_text,
        discount_percent=quote.discount_percent,
        discount_amount=quote.discount_amount,
        labor_template_id=quote.labor_template_id,
        recipient_address=address,
        payment_terms=payment,
        shipping_terms=shipping,
        note=quote.note,
        version=quote.version,
        created_by=names.get(quote.created_by),
        issued_at=quote.issued_at,
        issued_by=names.get(quote.issued_by),
        decided_at=quote.decided_at,
        decided_by=names.get(quote.decided_by),
        decision_note=quote.decision_note,
        totals=totals,
        lines=lines,
        can_edit=editable,
        can_issue=editable and not totals.problems and any(r.kind == "item" for r in rows),
        can_decide=quote.status == "issued" and "erp.sales.quotes" in perms,
        order_id=order.id if order else None,
        order_number=order.order_number if order else None,
        order_cancelled=order is not None and not active,
        can_order=not active
        and quote.status in ("issued", "accepted")
        and "erp.sales.orders" in perms,
        mail_to=M.default_recipient(db, partner, quote.contact_id),
        mails=mail_list(db, "quote", quote.id),
        can_send=quote.status != "draft" and "erp.sales.quotes" in perms,
    )


def _quote(db: Session, quote_id: uuid.UUID) -> ErpQuote:
    quote = db.get(ErpQuote, quote_id)
    if quote is None:
        raise not_found("Angebot")
    return quote


def _customer(db: Session, partner_id: uuid.UUID) -> ErpPartner:
    partner = db.get(ErpPartner, partner_id)
    if partner is None or not partner.is_customer:
        raise HTTPException(422, detail="Bitte einen Kunden wählen.")
    return partner


@router.get("/quotes", response_model=list[QuoteSummary], summary="Angebote")
def list_quotes(
    user: SalesRead,
    db: DbSession,
    status_filter: Literal["open", "draft", "issued", "accepted", "rejected", "all"] = Query(
        default="open", alias="status"
    ),
    partner_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[QuoteSummary]:
    stmt = select(ErpQuote)
    if status_filter == "open":
        stmt = stmt.where(ErpQuote.status.in_(("draft", "issued")))
    elif status_filter != "all":
        stmt = stmt.where(ErpQuote.status == status_filter)
    if partner_id:
        stmt = stmt.where(ErpQuote.partner_id == partner_id)
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpQuote.quote_number).contains(term, autoescape=True),
                func.lower(ErpQuote.customer_reference).contains(term, autoescape=True),
                ErpQuote.partner_id.in_(partners),
            )
        )
    rows = db.execute(
        stmt.order_by(ErpQuote.quote_date.desc(), ErpQuote.quote_number.desc()).limit(limit)
    ).scalars()
    return [_summary(db, r) for r in rows]


@router.post("/quotes", response_model=QuoteDetail, status_code=201, summary="Angebot anlegen")
def create_quote(body: QuoteCreate, actor: QuotesEdit, db: DbSession) -> QuoteDetail:
    """Neuer Entwurf mit Vorschlägen aus dem Kunden: Standard-Ansprechpartner, Preisausweis,
    Standardrabatt; gültig bis = heute + Gültigkeitsdauer aus den Firmendaten."""
    partner = _customer(db, body.partner_id)
    if not partner.is_active:
        raise HTTPException(422, detail="Der Kunde ist nicht aktiv.")
    today = core.today_berlin()
    primary = db.execute(
        select(ErpPartnerContact.id).where(
            ErpPartnerContact.partner_id == partner.id,
            ErpPartnerContact.is_primary.is_(True),
            ErpPartnerContact.is_active.is_(True),
        )
    ).scalar()
    quote = ErpQuote(
        quote_number=core.next_number(db, "AN", today.year),
        status="draft",
        partner_id=partner.id,
        contact_id=primary,
        form_id=F.default_for(db, actor, "quote"),
        quote_date=today,
        valid_until=today + timedelta(days=S.company(db)["quote_validity_days"]),
        price_mode=partner.price_display,
        currency="EUR",
        discount_percent=partner.default_discount_percent,
        labor_template_id=I.default_labor_template(db),
        version=1,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(quote)
    db.flush()
    audit.record(
        db,
        "erp.quote.created",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"quote_number": quote.quote_number},
    )
    db.commit()
    return _detail(db, actor, quote)


@router.get("/quotes/{quote_id}", response_model=QuoteDetail, summary="Angebot")
def get_quote(quote_id: uuid.UUID, user: SalesRead, db: DbSession) -> QuoteDetail:
    return _detail(db, user, _quote(db, quote_id))


def _check_body(db: Session, body: QuoteBody) -> ErpPartner:
    partner = _customer(db, body.partner_id)
    if body.valid_until < body.quote_date:
        raise HTTPException(422, detail="„Gültig bis“ darf nicht vor dem Angebotsdatum liegen.")
    if body.contact_id is not None:
        contact = db.get(ErpPartnerContact, body.contact_id)
        if contact is None or contact.partner_id != partner.id:
            raise HTTPException(422, detail="Der Ansprechpartner gehört nicht zu diesem Kunden.")
    check_labor_template(db, body.labor_template_id)
    for line in body.lines:
        if line.kind == "item" and line.item_id is None:
            raise HTTPException(422, detail="Artikelposition ohne Artikel.")
        if line.tax_rate_id is not None and db.get(ErpTaxRate, line.tax_rate_id) is None:
            raise HTTPException(422, detail="Unbekannter Steuersatz.")
        if line.item_id is not None and db.get(ErpItem, line.item_id) is None:
            raise HTTPException(422, detail="Artikel nicht gefunden.")
    return partner


def check_labor_template(db: Session, template_id: uuid.UUID | None) -> None:
    """Nur Textbausteine der Art „Hinweis Lohnanteil“ (Angebot und Auftrag, 1.1.0, Nr. 91)."""
    if template_id is not None and not I.is_labor_template(db, template_id):
        raise HTTPException(422, detail="Unbekannte Textvorlage für den Lohnanteil.")


def _set_form(db: Session, actor: User, document, kind: str, form_id: uuid.UUID | None) -> None:  # noqa: ANN001
    """Formular im Belegkopf wählen (F7) – nur zugeordnete, passende Formulare."""
    try:
        F.check_choice(db, actor, kind, form_id, document.form_id)
    except F.FormError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    document.form_id = form_id


def _to_core(lines: list[LineIn]) -> list[S.LineIn]:
    return [S.LineIn(**line.model_dump()) for line in lines]


@router.post("/quotes/calculate", response_model=CalcOut, summary="Angebot berechnen (Vorschau)")
def calculate_quote(body: QuoteBody, user: QuotesEdit, db: DbSession) -> CalcOut:
    """Berechnet Preise, Rabatte und Steuer wie beim Speichern – ohne zu speichern."""
    partner = _check_body(db, body)
    result = S.calculate(
        db,
        partner,
        body.quote_date,
        body.price_mode,
        _to_core(body.lines),
        body.discount_percent,
        body.discount_amount,
    )
    labor = I.labor_of(db, body.labor_template_id, result, "EUR")
    return CalcOut(
        **_totals(result, labor).model_dump(), lines=[_line_out(x) for x in result.lines]
    )


@router.put("/quotes/{quote_id}", response_model=QuoteDetail, summary="Angebotsentwurf speichern")
def update_quote(
    quote_id: uuid.UUID, body: QuoteUpdate, actor: QuotesEdit, db: DbSession
) -> QuoteDetail:
    quote = _quote(db, quote_id)
    if quote.status != "draft":
        raise conflict("Ein ausgegebenes Angebot kann nicht mehr geändert werden.")
    if body.version != quote.version:
        raise conflict("Das Angebot wurde zwischenzeitlich geändert. Bitte neu laden.")
    partner = _check_body(db, body)
    if "form_id" in body.model_fields_set:
        _set_form(db, actor, quote, "quote", body.form_id)
    if "labor_template_id" in body.model_fields_set:
        quote.labor_template_id = body.labor_template_id
    for key in (
        "partner_id",
        "contact_id",
        "quote_date",
        "valid_until",
        "price_mode",
        "customer_reference",
        "header_text",
        "footer_text",
        "discount_percent",
        "discount_amount",
        "note",
    ):
        setattr(quote, key, getattr(body, key))
    result = S.calculate(
        db,
        partner,
        quote.quote_date,
        quote.price_mode,
        _to_core(body.lines),
        quote.discount_percent,
        quote.discount_amount,
    )
    for row in _rows(db, quote.id):
        db.delete(row)
    db.flush()
    for line in result.lines:
        db.add(
            ErpQuoteLine(
                quote_id=quote.id,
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
            )
        )
    quote.net_total, quote.tax_total, quote.gross_total = (
        result.net_total,
        result.tax_total,
        result.gross_total,
    )
    quote.version += 1
    quote.updated_by = actor.id
    audit.record(
        db,
        "erp.quote.updated",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"lines": len(result.lines)},
    )
    db.commit()
    return _detail(db, actor, quote)


@router.post("/quotes/{quote_id}/issue", response_model=QuoteDetail, summary="Angebot ausgeben")
def issue_quote(quote_id: uuid.UUID, actor: QuotesEdit, db: DbSession) -> QuoteDetail:
    quote = _quote(db, quote_id)
    if quote.status != "draft":
        raise conflict("Das Angebot ist bereits ausgegeben.")
    rows = _rows(db, quote.id)
    result = _calc(db, quote, _lines_in(rows))
    if not any(r.kind == "item" for r in rows):
        raise HTTPException(422, detail="Das Angebot enthält keine Artikelposition.")
    if result.problems:
        raise HTTPException(422, detail="Bitte zuerst klären: " + " ".join(result.problems[:5]))
    partner = db.get(ErpPartner, quote.partner_id)
    if not partner.is_active:
        raise HTTPException(422, detail="Der Kunde ist nicht aktiv.")
    # Preise, Steuersätze und Beträge festschreiben (auch ermittelte Preise)
    for row, line in zip(rows, result.lines, strict=True):
        row.unit_price, row.per_quantity = line.unit_price, line.per_quantity
        row.tax_rate_id, row.tax_rate = line.tax_rate_id, line.tax_rate
        row.line_total, row.description = line.line_total, line.description or row.description
        row.item_number, row.unit_code = line.item_number, line.unit_code
        row.price_source = line.price_source
    contact = _contact(db, quote)
    quote.contact_name = contact.full_name if contact else None
    quote.recipient_address = S.recipient_address(partner, quote.contact_name)
    quote.payment_terms = _term(db, partner.payment_terms_id)
    quote.shipping_terms = _term(db, partner.shipping_terms_id)
    quote.net_total, quote.tax_total, quote.gross_total = (
        result.net_total,
        result.tax_total,
        result.gross_total,
    )
    # Lohnanteil und Hinweistext festschreiben (1.1.0, Nr. 91)
    quote.labor_total, quote.labor_text = I.labor_of(
        db, quote.labor_template_id, result, quote.currency
    )
    quote.status = "issued"
    quote.issued_at = utcnow()
    quote.issued_by = actor.id
    quote.version += 1
    audit.record(
        db,
        "erp.quote.issued",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"quote_number": quote.quote_number},
    )
    db.commit()
    return _detail(db, actor, quote)


class DecisionIn(BaseModel):
    decision: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=300)

    _clean = text_fields("note")


@router.post(
    "/quotes/{quote_id}/decision",
    response_model=QuoteDetail,
    summary="Angebot angenommen oder abgelehnt",
)
def decide_quote(
    quote_id: uuid.UUID, body: DecisionIn, actor: QuotesEdit, db: DbSession
) -> QuoteDetail:
    quote = _quote(db, quote_id)
    if quote.status != "issued":
        raise conflict("Nur ausgegebene, noch offene Angebote lassen sich annehmen oder ablehnen.")
    quote.status = body.decision
    quote.decided_at = utcnow()
    quote.decided_by = actor.id
    quote.decision_note = body.note
    quote.version += 1
    audit.record(
        db,
        "erp.quote.decided",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"decision": body.decision},
    )
    db.commit()
    return _detail(db, actor, quote)


@router.post(
    "/quotes/{quote_id}/copy",
    response_model=QuoteDetail,
    status_code=201,
    summary="Als neues Angebot kopieren",
)
def copy_quote(quote_id: uuid.UUID, actor: QuotesEdit, db: DbSession) -> QuoteDetail:
    """Neuer Entwurf mit denselben Positionen; Datum heute, Preise werden übernommen."""
    source = _quote(db, quote_id)
    partner = _customer(db, source.partner_id)
    today = core.today_berlin()
    quote = ErpQuote(
        quote_number=core.next_number(db, "AN", today.year),
        status="draft",
        partner_id=partner.id,
        contact_id=source.contact_id,
        form_id=F.carry(db, actor, "quote", source.form_id),
        quote_date=today,
        valid_until=today + timedelta(days=S.company(db)["quote_validity_days"]),
        price_mode=source.price_mode,
        currency=source.currency,
        customer_reference=source.customer_reference,
        header_text=source.header_text,
        footer_text=source.footer_text,
        discount_percent=source.discount_percent,
        discount_amount=source.discount_amount,
        labor_template_id=source.labor_template_id,
        net_total=source.net_total,
        tax_total=source.tax_total,
        gross_total=source.gross_total,
        version=1,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(quote)
    db.flush()
    for row in _rows(db, source.id):
        db.add(
            ErpQuoteLine(
                quote_id=quote.id,
                **{
                    k: getattr(row, k)
                    for k in (
                        "position",
                        "kind",
                        "item_id",
                        "item_number",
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
                    )
                },
                # in der Kopie bleiben die Preise des Angebots fest
                price_source="manuell" if row.kind == "item" else None,
            )
        )
    audit.record(
        db,
        "erp.quote.copied",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"from": source.quote_number, "quote_number": quote.quote_number},
    )
    db.commit()
    return _detail(db, actor, quote)


@router.delete("/quotes/{quote_id}", status_code=204, summary="Angebotsentwurf löschen")
def delete_quote(quote_id: uuid.UUID, actor: QuotesEdit, db: DbSession) -> Response:
    quote = _quote(db, quote_id)
    if quote.status != "draft":
        raise conflict("Nur Entwürfe lassen sich löschen.")
    number = quote.quote_number
    for row in _rows(db, quote.id):
        db.delete(row)
    db.delete(quote)
    audit.record(
        db,
        "erp.quote.deleted",
        actor_id=actor.id,
        entity="erp_quote",
        entity_id=quote_id,
        details={"quote_number": number},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _quote_pdf(db: Session, user: User, quote: ErpQuote) -> bytes:
    detail = _detail(db, user, quote)
    partner = db.get(ErpPartner, quote.partner_id)
    data = S.company(db)
    creator = _names(db, quote.created_by).get(quote.created_by)
    meta = [
        ("Angebots-Nr.", quote.quote_number),
        ("Datum", sales_pdf.de_date(quote.quote_date)),
        ("Gültig bis", sales_pdf.de_date(quote.valid_until)),
        ("Kunden-Nr.", partner.partner_number),
    ]
    if quote.customer_reference:
        meta.append(("Ihr Zeichen", quote.customer_reference))
    if creator:
        meta.append(("Ansprechpartner", creator))
    if data.get("phone"):
        meta.append(("Telefon", data["phone"]))
    if data.get("email"):
        meta.append(("E-Mail", data["email"]))
    terms = [("Gültig bis", sales_pdf.de_date(quote.valid_until))]
    if detail.payment_terms:
        terms.append(("Zahlungsbedingung", detail.payment_terms))
    if detail.shipping_terms:
        terms.append(("Lieferbedingung", detail.shipping_terms))
    doc = sales_pdf.SalesDoc(
        title="Angebot",
        number=quote.quote_number,
        recipient_address=detail.recipient_address,
        meta=meta,
        lines=[
            sales_pdf.DocLine(
                kind=line.kind,
                description=line.description,
                item_number=line.item_number,
                customer_item_number=line.customer_item_number,
                quantity=line.quantity,
                unit=line.unit_code,
                unit_price=line.unit_price,
                per_quantity=line.per_quantity,
                discount_percent=line.discount_percent,
                discount_amount=line.discount_amount,
                tax_rate=line.tax_rate,
                line_total=line.line_total,
            )
            for line in detail.lines
            if line.kind == "text" or line.line_total is not None
        ],
        price_mode=quote.price_mode,
        currency=quote.currency,
        subtotal=detail.totals.subtotal,
        discount_percent=quote.discount_percent,
        discount_amount=quote.discount_amount,
        discount_total=detail.totals.discount_total,
        taxes=[(t.rate, t.net, t.tax) for t in detail.totals.taxes],
        net_total=detail.totals.net_total,
        tax_total=detail.totals.tax_total,
        gross_total=detail.totals.gross_total,
        header_text=quote.header_text,
        footer_text=quote.footer_text,
        terms=terms,
        labor_total=detail.totals.labor_total or None,
        labor_text=detail.totals.labor_text,
        draft=quote.status == "draft",
    )
    logo = ORG.logo_path()
    return sales_pdf.render(
        doc,
        data,
        logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        S.sender_line(data),
        F.pages_for(db, quote.form_id, quote.quote_date),
    )


@router.get("/quotes/{quote_id}/pdf", summary="Angebot als PDF")
def quote_pdf(quote_id: uuid.UUID, user: SalesRead, db: DbSession) -> Response:
    """Entwürfe tragen das Wasserzeichen „ENTWURF“. Jede Ausgabe wird protokolliert."""
    quote = _quote(db, quote_id)
    content = _quote_pdf(db, user, quote)
    audit.record(
        db,
        "erp.quote.pdf",
        actor_id=user.id,
        entity="erp_quote",
        entity_id=quote.id,
        details={"draft": quote.status == "draft"},
    )
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="angebot-{quote.quote_number}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


class SendIn(BaseModel):
    #: abweichende Empfängeradresse; leer = Ansprechpartner, sonst Kunde
    to: str | None = Field(default=None, max_length=254)
    #: Betreff und Text für diesen Versand; leer = aus der Vorlage (Nr. 86)
    subject: str | None = Field(default=None, max_length=MT.T.MAX_SUBJECT)
    body: str | None = Field(default=None, max_length=MT.T.MAX_BODY)


class MailDraftOut(BaseModel):
    """Vorbelegung des Versanddialogs (Nr. 86)."""

    to: str | None
    subject: str
    body: str


def _quote_values(db: Session, quote: ErpQuote) -> MT.Values:
    partner = db.get(ErpPartner, quote.partner_id)
    return MT.Values(
        number=quote.quote_number,
        day=quote.quote_date,
        partner=partner.name if partner else "",
        contact=quote.contact_name,
        firm=S.company(db).get("name"),
    )


@router.get(
    "/quotes/{quote_id}/mail-draft",
    response_model=MailDraftOut,
    summary="Vorbelegung für den Versand eines Angebots",
)
def quote_mail_draft(quote_id: uuid.UUID, actor: QuotesEdit, db: DbSession) -> MailDraftOut:
    quote = _quote(db, quote_id)
    if quote.status == "draft":
        raise conflict("Ein Entwurf wird nicht versendet – bitte zuerst ausgeben.")
    partner = db.get(ErpPartner, quote.partner_id)
    subject, text = MT.render(db, "quote", _quote_values(db, quote))
    return MailDraftOut(
        to=M.default_recipient(db, partner, quote.contact_id), subject=subject, body=text
    )


@router.post(
    "/quotes/{quote_id}/send", response_model=QuoteDetail, summary="Angebot per E-Mail senden"
)
def send_quote(quote_id: uuid.UUID, body: SendIn, actor: QuotesEdit, db: DbSession) -> QuoteDetail:
    """Nur ausgegebene Angebote (kein Entwurf). Jeder Versuch wird protokolliert."""
    quote = _quote(db, quote_id)
    if quote.status == "draft":
        raise conflict("Ein Entwurf wird nicht versendet – bitte zuerst ausgeben.")
    partner = db.get(ErpPartner, quote.partner_id)
    to = body.to or M.default_recipient(db, partner, quote.contact_id)
    subject, text = MT.compose(db, "quote", _quote_values(db, quote), body.subject, body.body)
    try:
        M.send(
            db,
            actor,
            kind="quote",
            document_id=quote.id,
            revision=None,
            to=to,
            subject=subject,
            body=text,
            filename=f"Angebot-{quote.quote_number}.pdf",
            pdf=_quote_pdf(db, actor, quote),
        )
    except M.MailFailed as exc:
        raise HTTPException(exc.status, detail=exc.detail) from None
    return _detail(db, actor, quote)
