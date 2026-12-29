"""Rechnung, Gutschrift und Stornorechnung (0.37.0, Nr. 60 R1–R4, E5; Nr. 65).

- Rechnung aus gebuchten Lieferscheinen eines Kunden – einzeln oder als Sammelrechnung (R2) –
  oder ohne Lieferschein (dann ohne Lagerbuchung). Berechnet wird je Lieferscheinposition die
  gelieferte Menge abzüglich nicht stornierter Retouren. Preise kommen aus der Auftragsposition
  (anteiliger Positionsrabatt als Betrag), ohne Auftrag aus der Preistabelle am Lieferdatum.
- Ein Lieferschein ist höchstens einer gültigen Rechnung zugeordnet (Entwurf oder ausgegeben);
  solange ist sein Storno gesperrt.
- Nummer erst beim Ausgeben, lückenlos und je Kreis chronologisch: RE-JJJJ-NNNNN für Rechnungen,
  GS-JJJJ-NNNNN für Gutschriften und Stornorechnungen (R1, R4). Das ausgegebene PDF wird mit
  Prüfsumme archiviert und ist danach unveränderlich (E5). Ab 0.37.1 ist es eine E-Rechnung
  (ZUGFeRD/Factur-X EN 16931, PDF/A-3 mit eingebetteter XML); die XML und bei Kunden mit
  Leitweg-ID die XRechnung liegen zusätzlich im Archiv (E1, E2, ADR 0013).
- Storno einer ausgegebenen Rechnung oder Gutschrift nur durch eine Stornorechnung; die
  Lieferscheine sind danach wieder frei. Gutschrift zu einer Rechnung (Mengen oder Preise
  teilweise) oder aus einer Retoure.
- Lohnanteil (Nr. 65): je Position Anteil in % laut Preistabelle; auf der Rechnung nur als
  Summe netto, bei Gesamtrabatt anteilig gekürzt, mit Hinweistext aus der Textvorlage
  „Hinweis Lohnanteil“ (Platzhalter ``{lohnanteil}``).

Keine Funktion hier schreibt ein COMMIT.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from app import audit
from app.erp import delivery as D
from app.erp import einvoice as E
from app.erp import fibu_lists
from app.erp import forms as F
from app.erp import invoice_attachments as A
from app.erp import sales as S
from app.erp import stock as core
from app.erp.models import (
    ErpDeliveryNote,
    ErpDeliveryNoteLine,
    ErpInvoice,
    ErpInvoiceDelivery,
    ErpInvoiceDocument,
    ErpInvoiceLine,
    ErpItem,
    ErpPartner,
    ErpPartnerContact,
    ErpPartnerTerm,
    ErpReturn,
    ErpReturnLine,
    ErpSalesOrder,
    ErpTaxRate,
    ErpTextTemplate,
)
from app.files import organization as ORG
from app.models import User, utcnow
from app.reports import sales_pdf
from app.reports.erp_pdf import money

ZERO = Decimal(0)
HUNDRED = Decimal(100)
NUMBER_CODES = {"invoice": "RE", "credit": "GS", "cancellation": "GS"}
KIND_LABELS = {"invoice": "Rechnung", "credit": "Gutschrift", "cancellation": "Stornorechnung"}
STATUS_LABELS = {"draft": "Entwurf", "issued": "Ausgegeben", "cancelled": "Storniert"}
PLACEHOLDER = "{lohnanteil}"


class InvoiceError(ValueError):
    """Fachlicher Fehler; `status` ist der HTTP-Status für die Schnittstelle."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


# ===================================================================== Lesen


def lines(db: Session, invoice_id: uuid.UUID) -> list[ErpInvoiceLine]:
    return list(
        db.execute(
            select(ErpInvoiceLine)
            .where(ErpInvoiceLine.invoice_id == invoice_id)
            .order_by(ErpInvoiceLine.position)
        ).scalars()
    )


def lock(db: Session, invoice_id: uuid.UUID) -> ErpInvoice | None:
    stmt = select(ErpInvoice).where(ErpInvoice.id == invoice_id)
    if core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def deliveries(db: Session, invoice_id: uuid.UUID) -> list[ErpDeliveryNote]:
    """Berechnete Lieferscheine der Rechnung (auch nach Storno, zur Anzeige)."""
    return list(
        db.execute(
            select(ErpDeliveryNote)
            .join(ErpInvoiceDelivery, ErpInvoiceDelivery.delivery_id == ErpDeliveryNote.id)
            .where(ErpInvoiceDelivery.invoice_id == invoice_id)
            .order_by(ErpDeliveryNote.delivery_number)
        ).scalars()
    )


def invoice_of_delivery(db: Session, delivery_id: uuid.UUID) -> ErpInvoice | None:
    """Gültige Rechnung (Entwurf oder ausgegeben), die den Lieferschein berechnet."""
    return db.execute(
        select(ErpInvoice)
        .join(ErpInvoiceDelivery, ErpInvoiceDelivery.invoice_id == ErpInvoice.id)
        .where(ErpInvoiceDelivery.delivery_id == delivery_id, ErpInvoiceDelivery.active)
    ).scalar()


def invoices_of_order(db: Session, order_id: uuid.UUID) -> list[ErpInvoice]:
    """Rechnungen zum Auftrag (über die Lieferscheine) samt ihren Gutschriften und Stornos."""
    notes = D.notes_with_order([order_id])
    base = select(ErpInvoiceDelivery.invoice_id).where(ErpInvoiceDelivery.delivery_id.in_(notes))
    own = select(ErpInvoice.id).where(ErpInvoice.sales_order_id == order_id)
    return list(
        db.execute(
            select(ErpInvoice)
            .where(
                ErpInvoice.id.in_(base)
                | ErpInvoice.id.in_(own)
                | ErpInvoice.original_id.in_(base)
                | ErpInvoice.original_id.in_(own)
            )
            .order_by(ErpInvoice.created_at)
        ).scalars()
    )


def corrections(db: Session, invoice_id: uuid.UUID) -> list[ErpInvoice]:
    """Gutschriften und Stornorechnung zu einem Beleg."""
    return list(
        db.execute(
            select(ErpInvoice)
            .where(ErpInvoice.original_id == invoice_id)
            .order_by(ErpInvoice.created_at)
        ).scalars()
    )


def credit_of_return(db: Session, return_id: uuid.UUID) -> ErpInvoice | None:
    return db.execute(
        select(ErpInvoice).where(
            ErpInvoice.return_id == return_id, ErpInvoice.status != "cancelled"
        )
    ).scalar()


def returned_by_line(db: Session, line_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Zurückgegebene Menge je Lieferscheinposition (nicht stornierte Retouren)."""
    if not line_ids:
        return {}
    rows = db.execute(
        select(ErpReturnLine.delivery_line_id, func.sum(ErpReturnLine.quantity))
        .join(ErpReturn, ErpReturn.id == ErpReturnLine.return_id)
        .where(ErpReturnLine.delivery_line_id.in_(line_ids), ErpReturn.status != "cancelled")
        .group_by(ErpReturnLine.delivery_line_id)
    ).all()
    return {key: Decimal(value or 0) for key, value in rows}


def billable(db: Session, rows: list[ErpDeliveryNoteLine]) -> dict[uuid.UUID, Decimal]:
    """Zu berechnende Menge je Lieferscheinposition: geliefert − zurückgegeben."""
    back = returned_by_line(db, [r.id for r in rows])
    return {
        r.id: max((r.quantity or ZERO) - back.get(r.id, ZERO), ZERO)
        for r in rows
        if r.kind == "item"
    }


def open_deliveries(db: Session, partner_id: uuid.UUID | None = None) -> list[ErpDeliveryNote]:
    """Gebuchte Lieferscheine, die noch keiner gültigen Rechnung zugeordnet sind."""
    linked = select(ErpInvoiceDelivery.delivery_id).where(ErpInvoiceDelivery.active)
    stmt = select(ErpDeliveryNote).where(
        ErpDeliveryNote.status == "posted", ErpDeliveryNote.id.not_in(linked)
    )
    if partner_id:
        stmt = stmt.where(ErpDeliveryNote.partner_id == partner_id)
    return list(
        db.execute(
            stmt.order_by(ErpDeliveryNote.delivery_date, ErpDeliveryNote.delivery_number)
        ).scalars()
    )


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def created_before(first, second) -> bool:  # noqa: ANN001
    """Ist ``first`` vor ``second`` angelegt? (SQLite liefert Zeitstempel ohne Zeitzone.)"""
    return _aware(first.created_at) < _aware(second.created_at)


def labor_templates(db: Session) -> list[ErpTextTemplate]:
    return list(
        db.execute(
            select(ErpTextTemplate)
            .where(ErpTextTemplate.kind == "labor", ErpTextTemplate.is_active)
            .order_by(ErpTextTemplate.name)
        ).scalars()
    )


def _default_labor_template(db: Session) -> uuid.UUID | None:
    return db.execute(
        select(ErpTextTemplate.id).where(
            ErpTextTemplate.kind == "labor",
            ErpTextTemplate.is_default,
            ErpTextTemplate.is_active,
        )
    ).scalar()


#: auch für Angebot und Auftrag (1.1.0, Nr. 91)
default_labor_template = _default_labor_template


def is_labor_template(db: Session, template_id: uuid.UUID) -> bool:
    template = db.get(ErpTextTemplate, template_id)
    return template is not None and template.kind == "labor"


def labor_of(
    db: Session, template_id: uuid.UUID | None, result: S.Result, currency: str
) -> tuple[Decimal, str | None]:
    """Lohnanteil eines Angebots oder Auftrags im Entwurf (1.1.0, Nr. 91): Summe netto aus den
    Anteilen der Preistabelle und der Hinweistext der Vorlage."""
    amount = labor_total(result, [line.labor_percent for line in result.lines])
    return amount, labor_text(db, template_id, amount, currency)


# ===================================================================== Berechnung


@dataclass
class Calc:
    """Ergebnis der Berechnung eines Belegs: Summen, Lohnanteil, Hinweise und Probleme."""

    result: S.Result
    labor_total: Decimal
    labor_text: str | None
    #: blockieren das Ausgeben
    problems: list[str] = field(default_factory=list)
    #: nur zur Information
    hints: list[str] = field(default_factory=list)


def labor_total(result: S.Result, percents: list[Decimal | None]) -> Decimal:
    """Summe Lohnanteil netto: je Steuersatz Σ Positionsbetrag × Anteil, gekürzt im Verhältnis
    des Nettobetrags nach Gesamtrabatt zur Summe der Positionen (Nr. 65, 8)."""
    shares: dict[Decimal, Decimal] = {}
    bases: dict[Decimal, Decimal] = {}
    for line, percent in zip(result.lines, percents, strict=True):
        if line.kind != "item" or line.line_total is None or line.tax_rate is None:
            continue
        bases[line.tax_rate] = bases.get(line.tax_rate, ZERO) + line.line_total
        if percent:
            shares[line.tax_rate] = (
                shares.get(line.tax_rate, ZERO) + line.line_total * percent / HUNDRED
            )
    total = ZERO
    for group in result.taxes:
        base = bases.get(group.rate, ZERO)
        if base and shares.get(group.rate):
            total += shares[group.rate] * group.net / base
    return S.cents(total)


def money_text(value: Decimal, currency: str = "EUR") -> str:
    return money(value, currency)


def labor_text(
    db: Session, template_id: uuid.UUID | None, amount: Decimal, currency: str
) -> str | None:
    template = db.get(ErpTextTemplate, template_id) if template_id else None
    if template is None or not amount:
        return None
    return template.text.replace(PLACEHOLDER, money_text(amount, currency))


def _line_in(row: ErpInvoiceLine) -> S.LineIn:
    fixed = row.kind == "item" and row.price_fixed and row.unit_price is not None
    return S.LineIn(
        kind=row.kind,
        description=row.description,
        item_id=row.item_id,
        quantity=row.quantity,
        unit_price=row.unit_price if fixed else None,
        per_quantity=row.per_quantity if fixed else None,
        discount_percent=row.discount_percent,
        discount_amount=row.discount_amount,
        tax_rate_id=row.tax_rate_id,
    )


def price_day(inv: ErpInvoice) -> date:
    return inv.service_date or inv.invoice_date


def calculate(db: Session, inv: ErpInvoice, rows: list[ErpInvoiceLine]) -> Calc:
    """Entwurf: Live-Berechnung (ermittelte Preise neu, feste bleiben). Ausgegeben: nur die
    festgeschriebenen Werte."""
    if inv.status != "draft":
        frozen = [
            S.LineOut(
                position=r.position,
                kind=r.kind,
                description=r.description,
                item_id=r.item_id,
                item_number=r.item_number,
                customer_item_number=r.customer_item_number,
                quantity=r.quantity,
                unit_id=r.unit_id,
                unit_code=r.unit_code,
                unit_price=r.unit_price,
                per_quantity=r.per_quantity,
                discount_percent=r.discount_percent,
                discount_amount=r.discount_amount,
                tax_rate_id=r.tax_rate_id,
                tax_rate=r.tax_rate,
                line_total=r.line_total,
                price_source=r.price_source,
            )
            for r in rows
        ]
        result = S.summarize(frozen, inv.price_mode, inv.discount_percent, inv.discount_amount)
        return Calc(result, inv.labor_total, inv.labor_text)
    partner = db.get(ErpPartner, inv.partner_id)
    result = S.calculate(
        db,
        partner,
        price_day(inv),
        inv.price_mode,
        [_line_in(r) for r in rows],
        inv.discount_percent,
        inv.discount_amount,
    )
    for line, row in zip(result.lines, rows, strict=True):
        if row.price_fixed and row.price_source and line.unit_price is not None:
            line.price_source = row.price_source
        # Entwurf: Kundenartikelnummer aus dem Artikel; beim Ausgeben festgeschrieben (Nr. 88)
        if row.kind == "item" and row.customer_item_number != line.customer_item_number:
            row.customer_item_number = line.customer_item_number
    amount = labor_total(result, [r.labor_percent for r in rows])
    calc = Calc(
        result,
        amount,
        labor_text(db, inv.labor_template_id, amount, inv.currency),
        problems=list(result.problems),
    )
    _check_quantities(db, inv, rows, calc)
    calc.problems += E.problems(
        inv, partner, S.company(db), result, _term(db, partner.payment_terms_id)
    )
    calc.hints += E.hints(db, result)
    if amount and inv.labor_template_id is None:
        calc.hints.append(
            "Ein Lohnanteil ist enthalten, aber kein Hinweistext gewählt – auf der Rechnung "
            "steht dann nur die Summe."
        )
    for order in _orders(db, inv):
        if order.discount_amount:
            calc.hints.append(
                f"Auftrag {order.order_number}: Der Gesamtrabatt als Betrag "
                f"({money_text(order.discount_amount, order.currency)}) wird nicht automatisch "
                "übernommen – bitte bei Bedarf im Rechnungskopf eintragen."
            )
    return calc


def _orders(db: Session, inv: ErpInvoice) -> list[ErpSalesOrder]:
    ids = {i for n in deliveries(db, inv.id) for i in D.note_orders(db, n)}
    return [db.get(ErpSalesOrder, i) for i in sorted(ids, key=str)]


def _check_quantities(db: Session, inv: ErpInvoice, rows: list[ErpInvoiceLine], calc: Calc) -> None:
    """Lieferscheinmengen (abzüglich Retouren) und bei Gutschriften die Mengen und den Betrag
    der berichtigten Rechnung einhalten."""
    note_lines = [
        db.get(ErpDeliveryNoteLine, r.delivery_line_id) for r in rows if r.delivery_line_id
    ]
    left = billable(db, [n for n in note_lines if n is not None])
    used: dict[uuid.UUID, Decimal] = {}
    for row in rows:
        if row.delivery_line_id and row.quantity:
            used[row.delivery_line_id] = used.get(row.delivery_line_id, ZERO) + row.quantity
    for key, quantity in used.items():
        if quantity > left.get(key, ZERO):
            line = db.get(ErpDeliveryNoteLine, key)
            unit = f" {line.unit_code}" if line.unit_code else ""
            calc.problems.append(
                f"{line.item_number}: berechnet werden können nur "
                f"{core.num(left.get(key, ZERO))}{unit} (geliefert abzüglich Retouren)."
            )
    if inv.kind != "credit" or inv.original_id is None:
        return
    original = db.get(ErpInvoice, inv.original_id)
    others = [
        c
        for c in corrections(db, original.id)
        if c.kind == "credit" and c.status == "issued" and c.id != inv.id
    ]
    credited: dict[uuid.UUID, Decimal] = {}
    for other in others:
        for row in lines(db, other.id):
            if row.source_line_id and row.quantity:
                credited[row.source_line_id] = credited.get(row.source_line_id, ZERO) + row.quantity
    for row in rows:
        if row.source_line_id and row.quantity:
            source = db.get(ErpInvoiceLine, row.source_line_id)
            rest = (source.quantity or ZERO) - credited.get(source.id, ZERO)
            if row.quantity > rest:
                calc.problems.append(
                    f"Pos. {row.position}: gutgeschrieben werden können höchstens "
                    f"{core.num(max(rest, ZERO))} {source.unit_code or ''}.".replace(" .", ".")
                )
    rest_total = original.gross_total - sum((o.gross_total for o in others), ZERO)
    if calc.result.gross_total > rest_total:
        calc.problems.append(
            "Die Gutschrift ist höher als der noch nicht gutgeschriebene Betrag der Rechnung "
            f"({money_text(max(rest_total, ZERO), inv.currency)})."
        )


def _apply_price_table(  # noqa: PLR0913
    db: Session,
    partner: ErpPartner,
    row: ErpInvoiceLine,
    day: date,
    price_mode: str,
    contra_account: str | None = None,
    cost_center: str | None = None,
) -> None:
    """Aus der Preistabelle (Kundenpreis vor Preisgruppe vor Standardpreis): Lohnanteil in %
    (Nr. 65) sowie Gegenkonto und Kostenstelle (0.3.2, Nr. 84). Von Hand eingetragene Werte für
    Gegenkonto und Kostenstelle gehen vor; leer = aus dem Preis."""
    found = None
    if row.kind == "item" and row.item_id is not None and row.quantity:
        item = db.get(ErpItem, row.item_id)
        rate = row.tax_rate
        if rate is None:
            # neue Position: Steuersatz der Position bzw. des Artikels – sonst findet die
            # Umrechnung brutto/netto keinen Preis und der Lohnanteil fehlt (0.3.2)
            tax = db.get(ErpTaxRate, row.tax_rate_id or item.tax_rate_id)
            rate = tax.rate if tax else None
        found, _ = S.sale_price(db, item, partner, row.quantity, day, price_mode, rate)
    row.labor_percent = found.labor_percent if found else None
    row.contra_account = contra_account or (found.contra_account if found else None)
    row.cost_center = cost_center or (found.cost_center if found else None)


# ===================================================================== Anlegen


def _audit(db: Session, user: User, inv: ErpInvoice, action: str, **details) -> None:
    audit.record(
        db,
        action,
        actor_id=user.id,
        entity="erp_invoice",
        entity_id=inv.id,
        details={"kind": inv.kind, "invoice_number": inv.invoice_number, **details},
    )


def _customer(db: Session, partner_id: uuid.UUID) -> ErpPartner:
    partner = db.get(ErpPartner, partner_id)
    if partner is None or not partner.is_customer:
        raise InvoiceError("Bitte einen Kunden wählen.", 422)
    if not partner.is_active:
        raise InvoiceError("Der Kunde ist nicht aktiv.", 422)
    return partner


def _new(db: Session, user: User, partner: ErpPartner, **values) -> ErpInvoice:
    today = core.today_berlin()
    inv = ErpInvoice(
        kind="invoice",
        status="draft",
        partner_id=partner.id,
        invoice_date=today,
        price_mode=partner.price_display,
        currency="EUR",
        labor_template_id=_default_labor_template(db),
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    for key, value in values.items():
        setattr(inv, key, value)
    if "form_id" not in values:
        order = db.get(ErpSalesOrder, inv.sales_order_id) if inv.sales_order_id else None
        inv.form_id = F.carry(db, user, "invoice", order.form_id if order else None)
    if inv.contact_id is None:
        inv.contact_id = D._default(db, ErpPartnerContact, partner.id, "is_primary")  # noqa: SLF001
    db.add(inv)
    db.flush()
    return inv


def _store_totals(db: Session, inv: ErpInvoice) -> Calc:
    rows = lines(db, inv.id)
    calc = calculate(db, inv, rows)
    for row, line in zip(rows, calc.result.lines, strict=True):
        row.line_total = line.line_total
        if inv.status == "draft" and row.kind == "item":
            row.item_number, row.unit_code = line.item_number, line.unit_code
            row.unit_id = line.unit_id
            if not row.price_fixed:
                row.unit_price, row.per_quantity = line.unit_price, line.per_quantity
                row.price_source = line.price_source
            row.tax_rate_id, row.tax_rate = line.tax_rate_id, line.tax_rate
    inv.net_total = calc.result.net_total
    inv.tax_total = calc.result.tax_total
    inv.gross_total = calc.result.gross_total
    inv.labor_total = calc.labor_total
    return calc


def create_free(db: Session, user: User, partner_id: uuid.UUID) -> ErpInvoice:
    """Rechnung ohne Lieferschein (z. B. Dienstleistung) – ohne Lagerbuchung."""
    partner = _customer(db, partner_id)
    inv = _new(
        db,
        user,
        partner,
        service_date=core.today_berlin(),
        discount_percent=partner.default_discount_percent,
    )
    _audit(db, user, inv, "erp.invoice.created")
    return inv


def _lock_notes(db: Session, note_ids: list[uuid.UUID]) -> list[ErpDeliveryNote]:
    notes = []
    for note_id in sorted(set(note_ids), key=str):
        note = D.lock(db, note_id)
        if note is None:
            raise InvoiceError("Lieferschein nicht gefunden.", 404)
        notes.append(note)
    return sorted(notes, key=lambda n: (n.delivery_date, n.delivery_number))


def create_from_deliveries(  # noqa: C901, PLR0912, PLR0915
    db: Session, user: User, note_ids: list[uuid.UUID]
) -> ErpInvoice:
    """Rechnungsentwurf aus gebuchten Lieferscheinen desselben Kunden (Sammelrechnung, R2).
    Je Lieferschein eine Textzeile „Lieferschein … vom …“, darunter die zu berechnenden
    Positionen mit dem Preis aus dem Auftrag bzw. am Lieferdatum."""
    if not note_ids:
        raise InvoiceError("Bitte mindestens einen Lieferschein wählen.", 422)
    notes = _lock_notes(db, note_ids)
    partners = {n.partner_id for n in notes}
    if len(partners) != 1:
        raise InvoiceError("Eine Sammelrechnung gibt es nur für Lieferscheine eines Kunden.", 422)
    for note in notes:
        if note.status != "posted":
            raise InvoiceError(
                f"Lieferschein {note.delivery_number} ist nicht gebucht"
                + (" (storniert)." if note.status == "cancelled" else ".")
            )
        other = invoice_of_delivery(db, note.id)
        if other is not None:
            raise InvoiceError(
                f"Lieferschein {note.delivery_number} ist bereits berechnet"
                + (f" ({other.invoice_number})." if other.invoice_number else " (Entwurf).")
            )
    partner = _customer(db, partners.pop())
    orders: dict[uuid.UUID, ErpSalesOrder] = {}
    note_orders = {n.id: D.note_orders(db, n) for n in notes}
    free = any(not ids for ids in note_orders.values())
    for note in notes:
        for order_id in note_orders[note.id]:
            if order_id in orders:
                continue
            order = db.get(ErpSalesOrder, order_id)
            if order.status == "draft" and order.revision > 0:
                raise InvoiceError(
                    f"Auftrag {order.order_number} ist in Änderung – bitte zuerst bestätigen "
                    "oder die Änderung verwerfen."
                )
            orders[order.id] = order
    modes = {o.price_mode for o in orders.values()}
    if free:
        modes.add(partner.price_display)
    if len(modes) > 1:
        raise InvoiceError(
            "Die Aufträge haben unterschiedliche Preisausweise (netto/brutto) – bitte getrennt "
            "berechnen.",
            422,
        )
    discounts = {o.discount_percent or ZERO for o in orders.values()}
    if free and orders:
        discounts.add(ZERO)
    if len(discounts) > 1:
        raise InvoiceError(
            "Die Aufträge haben unterschiedliche Gesamtrabatte – bitte getrennt berechnen.", 422
        )
    refs = {n.customer_order_ref for n in notes if n.customer_order_ref}
    contacts = {n.contact_id for n in notes if n.contact_id}
    inv = _new(
        db,
        user,
        partner,
        price_mode=modes.pop(),
        service_date=max(n.delivery_date for n in notes),
        sales_order_id=next(iter(orders)) if len(orders) == 1 else None,
        customer_order_ref=refs.pop() if len(refs) == 1 else None,
        contact_id=contacts.pop() if len(contacts) == 1 else None,
        discount_percent=(discounts.pop() or None) if discounts else None,
    )
    position = 0
    items = 0
    for note in notes:
        rows = [r for r in D.lines(db, note.id) if r.kind == "item"]
        left = billable(db, rows)
        order = orders.get(note.sales_order_id) if note.sales_order_id else None
        by_key = {
            r.line_key: (r, orders[order_id])
            for order_id in note_orders[note.id]
            for r in D.order_lines(db, order_id)
            if r.kind == "item"
        }
        wanted = [r for r in rows if left.get(r.id, ZERO) > 0]
        db.add(ErpInvoiceDelivery(invoice_id=inv.id, delivery_id=note.id, active=True))
        if not wanted:
            continue
        position += 1
        title = f"Lieferschein {note.delivery_number} vom {sales_pdf.de_date(note.delivery_date)}"
        if order is not None:
            title += f" zu Auftrag {order.order_number}"
        elif note_orders[note.id]:
            numbers = sorted(orders[i].order_number for i in note_orders[note.id])
            label = "Auftrag" if len(numbers) == 1 else "Aufträgen"
            title += f" zu {label} {', '.join(numbers)}"
        db.add(ErpInvoiceLine(invoice_id=inv.id, position=position, kind="text", description=title))
        for row in wanted:
            position += 1
            items += 1
            quantity = left[row.id]
            line = ErpInvoiceLine(
                invoice_id=inv.id,
                position=position,
                kind="item",
                item_id=row.item_id,
                item_number=row.item_number,
                description=row.description,
                quantity=quantity,
                unit_id=row.unit_id,
                unit_code=row.unit_code,
                delivery_line_id=row.id,
                price_fixed=False,
            )
            source, source_order = (
                by_key.get(row.order_line_key, (None, None)) if row.order_line_key else (None, None)
            )
            if source is not None and source.unit_price is not None:
                line.unit_price, line.per_quantity = source.unit_price, source.per_quantity
                line.discount_percent = source.discount_percent
                if source.discount_amount and source.quantity:
                    line.discount_amount = S.cents(
                        source.discount_amount * min(quantity / source.quantity, Decimal(1))
                    )
                line.tax_rate_id, line.tax_rate = source.tax_rate_id, source.tax_rate
                line.price_fixed = True
                line.price_source = f"Auftrag {source_order.order_number}"[:50]
            else:
                item = db.get(ErpItem, row.item_id)
                rate = S.calculate(
                    db,
                    partner,
                    note.delivery_date,
                    inv.price_mode,
                    [S.LineIn(kind="item", description="", item_id=item.id, quantity=quantity)],
                    None,
                    None,
                ).lines[0]
                line.tax_rate_id, line.tax_rate = rate.tax_rate_id, rate.tax_rate
                if rate.unit_price is not None:
                    line.unit_price, line.per_quantity = rate.unit_price, rate.per_quantity
                    line.price_fixed = True
                    line.price_source = f"{rate.price_source} am Lieferdatum"[:50]
            _apply_price_table(db, partner, line, note.delivery_date, inv.price_mode)
            db.add(line)
    if not items:
        raise InvoiceError(
            "Auf den Lieferscheinen ist nichts mehr zu berechnen (alles zurückgegeben).", 422
        )
    db.flush()
    _store_totals(db, inv)
    _audit(
        db,
        user,
        inv,
        "erp.invoice.created",
        deliveries=[n.delivery_number for n in notes],
    )
    return inv


def _copy_line(row: ErpInvoiceLine, invoice_id: uuid.UUID, position: int) -> ErpInvoiceLine:
    return ErpInvoiceLine(
        invoice_id=invoice_id,
        position=position,
        kind=row.kind,
        item_id=row.item_id,
        item_number=row.item_number,
        customer_item_number=row.customer_item_number,
        description=row.description,
        quantity=row.quantity,
        unit_id=row.unit_id,
        unit_code=row.unit_code,
        unit_price=row.unit_price,
        per_quantity=row.per_quantity,
        discount_percent=row.discount_percent,
        discount_amount=row.discount_amount,
        tax_rate_id=row.tax_rate_id,
        tax_rate=row.tax_rate,
        line_total=row.line_total,
        price_source=row.price_source,
        price_fixed=row.kind == "item",
        labor_percent=row.labor_percent,
        contra_account=row.contra_account,
        cost_center=row.cost_center,
        source_line_id=row.id if row.kind == "item" else None,
    )


def _correction_head(db: Session, user: User, original: ErpInvoice, kind: str) -> ErpInvoice:
    inv = ErpInvoice(
        kind=kind,
        status="draft",
        partner_id=original.partner_id,
        sales_order_id=original.sales_order_id,
        original_id=original.id,
        invoice_date=core.today_berlin(),
        service_date=original.service_date,
        contact_id=original.contact_id,
        form_id=F.carry(db, user, kind, original.form_id),
        customer_order_ref=original.customer_order_ref,
        price_mode=original.price_mode,
        currency=original.currency,
        discount_percent=original.discount_percent,
        discount_amount=original.discount_amount,
        labor_template_id=original.labor_template_id,
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(inv)
    db.flush()
    return inv


def _check_correctable(db: Session, original: ErpInvoice) -> None:
    if original.status != "issued":
        raise InvoiceError(
            "Nur ausgegebene Rechnungen lassen sich berichtigen."
            if original.status == "draft"
            else "Die Rechnung ist storniert."
        )
    if original.kind != "invoice":
        raise InvoiceError("Gutschriften gibt es nur zu Rechnungen.", 422)


def create_credit(db: Session, user: User, original: ErpInvoice) -> ErpInvoice:
    """Gutschrift zu einer ausgegebenen Rechnung: Entwurf mit allen Positionen – Mengen, Preise
    und Positionen lassen sich anpassen (Teilgutschrift, Preisnachlass)."""
    _check_correctable(db, original)
    inv = _correction_head(db, user, original, "credit")
    for row in lines(db, original.id):
        db.add(_copy_line(row, inv.id, row.position))
    db.flush()
    _store_totals(db, inv)
    _audit(db, user, inv, "erp.invoice.created", original=original.invoice_number)
    return inv


def create_credit_from_return(db: Session, user: User, ret: ErpReturn) -> ErpInvoice:
    """Gutschrift aus einer Retoure: die zurückgegebenen Mengen zum Preis der Rechnung, die den
    Lieferschein berechnet hat."""
    if ret.status == "cancelled":
        raise InvoiceError("Die Retoure ist storniert.")
    other = credit_of_return(db, ret.id)
    if other is not None:
        raise InvoiceError(
            "Zu dieser Retoure gibt es schon eine Gutschrift"
            + (f" ({other.invoice_number})." if other.invoice_number else " (Entwurf).")
        )
    original = invoice_of_delivery(db, ret.delivery_id)
    if original is None or original.status != "issued":
        raise InvoiceError(
            "Der Lieferschein ist noch nicht berechnet – die Retoure wird bei der Rechnung "
            "abgezogen."
            if original is None
            else "Die Rechnung zum Lieferschein ist noch ein Entwurf – die Retourenmenge bitte "
            "dort abziehen.",
            422,
        )
    _check_correctable(db, original)
    if not created_before(original, ret):
        raise InvoiceError(
            "Die Rechnung ist nach der Retoure entstanden – die zurückgegebene Menge ist dort "
            "schon abgezogen.",
            422,
        )
    source = {r.delivery_line_id: r for r in lines(db, original.id) if r.delivery_line_id}
    inv = _correction_head(db, user, original, "credit")
    inv.return_id = ret.id
    position = 1
    db.add(
        ErpInvoiceLine(
            invoice_id=inv.id,
            position=position,
            kind="text",
            description=f"Retoure {ret.return_number} vom {sales_pdf.de_date(ret.return_date)}",
        )
    )
    for back in db.execute(
        select(ErpReturnLine)
        .where(ErpReturnLine.return_id == ret.id)
        .order_by(ErpReturnLine.position)
    ).scalars():
        row = source.get(back.delivery_line_id)
        if row is None:
            continue
        position += 1
        line = _copy_line(row, inv.id, position)
        line.quantity = back.quantity
        line.return_line_id = back.id
        if row.discount_amount and row.quantity:
            line.discount_amount = S.cents(
                row.discount_amount * min(back.quantity / row.quantity, Decimal(1))
            )
        db.add(line)
    if position == 1:
        raise InvoiceError("Die Retoure betrifft keine berechnete Position.", 422)
    db.flush()
    _store_totals(db, inv)
    _audit(
        db,
        user,
        inv,
        "erp.invoice.created",
        original=original.invoice_number,
        return_number=ret.return_number,
    )
    return inv


# ===================================================================== Ändern


@dataclass
class LineData:
    kind: str
    description: str
    id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    quantity: Decimal | None = None
    #: leer = Preis aus der Preistabelle ermitteln
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    discount_percent: Decimal | None = None
    discount_amount: Decimal | None = None
    tax_rate_id: uuid.UUID | None = None
    #: Gegenkonto und Kostenstelle (0.3.2, Nr. 84); leer = aus dem Verkaufspreis
    contra_account: str | None = None
    cost_center: str | None = None


@dataclass
class InvoiceData:
    invoice_date: date
    service_date: date | None
    contact_id: uuid.UUID | None
    customer_order_ref: str | None
    price_mode: str
    header_text: str | None
    footer_text: str | None
    note: str | None
    discount_percent: Decimal | None
    discount_amount: Decimal | None
    labor_template_id: uuid.UUID | None
    lines: list[LineData]


def _check_head(db: Session, inv: ErpInvoice, data: InvoiceData) -> None:
    if data.contact_id is not None:
        contact = db.get(ErpPartnerContact, data.contact_id)
        if contact is None or contact.partner_id != inv.partner_id:
            raise InvoiceError("Der Ansprechpartner gehört nicht zu diesem Kunden.", 422)
    if data.labor_template_id is not None:
        template = db.get(ErpTextTemplate, data.labor_template_id)
        if template is None or template.kind != "labor":
            raise InvoiceError("Unbekannte Textvorlage für den Lohnanteil.", 422)
    if data.service_date and data.service_date > data.invoice_date:
        raise InvoiceError("Das Leistungsdatum liegt nach dem Rechnungsdatum.", 422)
    if inv.kind != "invoice" and data.price_mode != inv.price_mode:
        raise InvoiceError("Der Preisausweis der berichtigten Rechnung bleibt.", 422)


def update(db: Session, user: User, inv: ErpInvoice, data: InvoiceData) -> Calc:  # noqa: C901, PLR0912
    """Entwurf speichern (Kopf und Positionen vollständig, in Reihenfolge). Positionen mit `id`
    behalten ihre Bezüge (Lieferschein, Retoure, Rechnung); neue sind freie Positionen."""
    if inv.status != "draft":
        raise InvoiceError("Ein ausgegebener Beleg kann nicht mehr geändert werden.")
    _check_head(db, inv, data)
    old = {r.id: r for r in lines(db, inv.id)}
    if any(x.id is not None and x.id not in old for x in data.lines):
        raise InvoiceError("Die Position gehört nicht zu diesem Beleg – bitte neu laden.", 422)
    for number, x in enumerate(data.lines, start=1):
        if x.kind == "item" and x.item_id is None:
            raise InvoiceError("Artikelposition ohne Artikel.", 422)
        # Gegenkonto und Kostenstelle nur aus den Auswahllisten (0.8.0, Nr. 89)
        prior_row = old.get(x.id) if x.id else None
        try:
            fibu_lists.check_contra(
                db, x.contra_account, current=prior_row.contra_account if prior_row else None
            )
            fibu_lists.check_cost_center(
                db, x.cost_center, current=prior_row.cost_center if prior_row else None
            )
        except fibu_lists.FibuListError as exc:
            raise InvoiceError(f"Pos. {number}: {exc}", 422) from None
        if x.item_id is not None and db.get(ErpItem, x.item_id) is None:
            raise InvoiceError("Artikel nicht gefunden.", 422)
        if x.id is not None and old[x.id].kind != x.kind:
            raise InvoiceError("Die Art einer Position lässt sich nicht ändern.", 422)
        if x.id is not None and x.kind == "item":
            prior = old[x.id]
            linked = prior.delivery_line_id or prior.return_line_id or prior.source_line_id
            if linked and x.item_id != prior.item_id:
                raise InvoiceError(
                    f"Pos. {prior.position}: Der Artikel einer übernommenen Position bleibt.",
                    422,
                )
    for key in (
        "invoice_date",
        "service_date",
        "contact_id",
        "customer_order_ref",
        "price_mode",
        "header_text",
        "footer_text",
        "note",
        "discount_percent",
        "discount_amount",
        "labor_template_id",
    ):
        setattr(inv, key, getattr(data, key))
    keep = {x.id for x in data.lines if x.id is not None}
    for row_id, row in old.items():
        if row_id not in keep:
            db.delete(row)
    # Positionen umnummerieren, ohne die Eindeutigkeit (Beleg, Position) zu verletzen
    for row in old.values():
        if row.id in keep:
            row.position = -row.position
    db.flush()
    partner = db.get(ErpPartner, inv.partner_id)
    for position, x in enumerate(data.lines, start=1):
        row = old.get(x.id) if x.id else None
        if row is None:
            row = ErpInvoiceLine(invoice_id=inv.id, kind=x.kind, price_fixed=False)
            db.add(row)
        row.position = position
        row.description = (x.description or "").strip()
        if x.kind == "text":
            continue
        row.item_id = x.item_id
        row.quantity = x.quantity
        row.discount_percent = x.discount_percent or None
        row.discount_amount = x.discount_amount or None
        if x.tax_rate_id is not None:
            row.tax_rate_id = x.tax_rate_id
        elif not (row.delivery_line_id or row.source_line_id):
            row.tax_rate_id = None
        if x.unit_price is None:
            row.price_fixed = False
            row.unit_price = row.per_quantity = None
        else:
            changed = x.unit_price != row.unit_price or (x.per_quantity or Decimal(1)) != (
                row.per_quantity or Decimal(1)
            )
            row.unit_price, row.per_quantity = x.unit_price, x.per_quantity or Decimal(1)
            if changed or not row.price_fixed:
                row.price_source = "manuell"
            row.price_fixed = True
        contra, cost = x.contra_account, x.cost_center
        if inv.kind == "invoice" and not row.source_line_id:
            _apply_price_table(db, partner, row, price_day(inv), inv.price_mode, contra, cost)
        else:
            # Gutschrift und Storno: übernommene Werte bleiben, außer sie werden geändert
            row.contra_account = contra or row.contra_account
            row.cost_center = cost or row.cost_center
    db.flush()
    _drop_unused_links(db, inv)
    calc = _store_totals(db, inv)
    inv.version += 1
    inv.updated_by = user.id
    _audit(db, user, inv, "erp.invoice.updated", lines=len(data.lines))
    return calc


def _drop_unused_links(db: Session, inv: ErpInvoice) -> None:
    """Lieferscheine ohne verbliebene Position sind wieder frei."""
    used = {
        r.delivery_id
        for r in db.execute(
            select(ErpDeliveryNoteLine.delivery_id)
            .join(ErpInvoiceLine, ErpInvoiceLine.delivery_line_id == ErpDeliveryNoteLine.id)
            .where(ErpInvoiceLine.invoice_id == inv.id)
        )
    }
    for link in db.execute(
        select(ErpInvoiceDelivery).where(ErpInvoiceDelivery.invoice_id == inv.id)
    ).scalars():
        if link.delivery_id not in used:
            db.delete(link)
    db.flush()


# ===================================================================== Ausgeben


def _term(db: Session, term_id: uuid.UUID | None) -> str | None:
    term = db.get(ErpPartnerTerm, term_id) if term_id else None
    return term.name if term else None


def live_head(db: Session, inv: ErpInvoice) -> dict:
    partner = db.get(ErpPartner, inv.partner_id)
    contact = db.get(ErpPartnerContact, inv.contact_id) if inv.contact_id else None
    contact_name = contact.full_name if contact else None
    return {
        "contact_name": contact_name,
        "recipient_address": S.billing_address(partner, contact_name),
        "payment_terms": _term(db, partner.payment_terms_id),
    }


def company_problems(company: dict) -> list[str]:
    """Pflichtangaben des leistenden Unternehmers (§ 14 Abs. 4 UStG)."""
    out = []
    if not company.get("name") or not company.get("street") or not company.get("city"):
        out.append("Firmenname und Anschrift fehlen in den Firmendaten für Belege.")
    if not company.get("vat_id") and not company.get("tax_number"):
        out.append("Steuernummer oder USt-IdNr. fehlt in den Firmendaten für Belege.")
    return out


def _lock_links(db: Session, inv: ErpInvoice) -> None:
    """Lieferscheine sperren – gleichzeitige Retouren ändern sonst die berechenbare Menge."""
    for note in deliveries(db, inv.id):
        D.lock(db, note.id)


def _number(db: Session, inv: ErpInvoice) -> str:
    """Nächste Nummer des Kreises (sperrt den Nummernkreis) – das Rechnungsdatum darf nicht vor
    dem letzten ausgegebenen Beleg desselben Kreises liegen (chronologisch, R1)."""
    code = NUMBER_CODES[inv.kind]
    number = core.next_number(db, code, inv.invoice_date.year)
    latest = db.execute(
        select(func.max(ErpInvoice.invoice_date)).where(
            ErpInvoice.invoice_number.like(f"{code}-{inv.invoice_date.year}-%"),
            ErpInvoice.id != inv.id,
        )
    ).scalar()
    if latest is not None and inv.invoice_date < latest:
        raise InvoiceError(
            f"Das Datum liegt vor dem letzten ausgegebenen Beleg ({sales_pdf.de_date(latest)}) – "
            "Nummern und Datum müssen fortlaufend sein.",
            422,
        )
    return number


def issue(db: Session, user: User, inv: ErpInvoice) -> None:
    """Ausgeben: Werte festschreiben, Nummer vergeben, PDF erzeugen und archivieren. Der
    Aufrufer hat den Beleg gesperrt und committet."""
    if inv.status != "draft":
        raise InvoiceError("Der Beleg ist bereits ausgegeben.")
    if inv.invoice_date > core.today_berlin():
        raise InvoiceError("Das Rechnungsdatum darf nicht in der Zukunft liegen.", 422)
    if inv.kind == "credit" and inv.original_id:
        original = lock(db, inv.original_id)
        if original.status != "issued":
            raise InvoiceError("Die berichtigte Rechnung ist storniert.")
    _lock_links(db, inv)
    rows = lines(db, inv.id)
    if not any(r.kind == "item" for r in rows):
        raise InvoiceError("Der Beleg enthält keine Artikelposition.", 422)
    company = S.company(db)
    calc = _store_totals(db, inv)
    problems = company_problems(company) + calc.problems
    if problems:
        raise InvoiceError("Bitte zuerst klären: " + " ".join(problems[:5]), 422)
    for key, value in live_head(db, inv).items():
        setattr(inv, key, value)
    for row, line in zip(rows, calc.result.lines, strict=True):
        row.price_fixed = row.kind == "item"
        # ohne eigenen Text: Artikelbezeichnung festschreiben (PDF und E-Rechnung)
        if row.kind == "item" and not row.description:
            row.description = line.description
    inv.labor_text = calc.labor_text
    inv.invoice_number = _number(db, inv)
    inv.status = "issued"
    inv.issued_at = utcnow()
    inv.issued_by = user.id
    inv.version += 1
    db.flush()
    archive(db, user, inv)
    _audit(db, user, inv, "erp.invoice.issued", gross=str(inv.gross_total))


def _service_period(db: Session, inv: ErpInvoice) -> tuple[date, date] | None:
    notes = deliveries(db, inv.id)
    if len(notes) > 1 and inv.service_date:
        first = min(n.delivery_date for n in notes)
        if first != inv.service_date:
            return first, inv.service_date
    return None


def einvoice_context(db: Session, inv: ErpInvoice) -> E.Context:
    """Daten für die XML aus dem festgeschriebenen Beleg (nur ausgegebene Belege)."""
    calc = calculate(db, inv, lines(db, inv.id))
    notes = [x for x in (inv.header_text, inv.labor_text, inv.footer_text) if x]
    return E.Context(
        inv=inv,
        partner=db.get(ErpPartner, inv.partner_id),
        company=S.company(db),
        result=calc.result,
        units=E.units(db),
        notes=notes,
        service_period=_service_period(db, inv),
        original=db.get(ErpInvoice, inv.original_id) if inv.original_id else None,
        order=db.get(ErpSalesOrder, inv.sales_order_id) if inv.sales_order_id else None,
        terms_text=inv.payment_terms if inv.kind == "invoice" else _notice(db, inv),
        supporting=[
            E.Supporting(
                reference=A.reference_id(inv.invoice_number, row.position),
                name=row.filename,
                filename=A.mail_filename(row.position, row.filename),
                mime=row.content_type,
                content=row.content,
            )
            for row in A.with_content(db, inv.id)
        ],
    )


def _document(
    user: User, inv: ErpInvoice, kind: str, filename: str, content_type: str, content: bytes
) -> ErpInvoiceDocument:
    return ErpInvoiceDocument(
        invoice_id=inv.id,
        kind=kind,
        filename=filename,
        content_type=content_type,
        content=content,
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        created_by=user.id,
    )


def archive(db: Session, user: User, inv: ErpInvoice) -> ErpInvoiceDocument:
    """E-Rechnung erzeugen und archivieren: PDF/A-3 mit eingebetteter XML, die XML und bei
    Kunden mit Leitweg-ID die XRechnung (E5). Die XML wird gegen die XSD geprüft – schlägt das
    fehl, wird der Beleg nicht ausgegeben."""
    ctx = einvoice_context(db, inv)
    base = f"{KIND_LABELS[inv.kind]}-{inv.invoice_number}"
    try:
        xml = E.build(ctx)
        xrechnung = E.build(ctx, xrechnung=True) if ctx.partner.leitweg_id else None
    except Exception as exc:  # XSD-Prüfung in drafthorse
        raise InvoiceError(
            "Die E-Rechnung ließ sich nicht erzeugen – bitte die Daten des Belegs prüfen.", 422
        ) from exc
    title = f"{KIND_LABELS[inv.kind]} {inv.invoice_number}"
    content = E.pdf_a3(render(db, inv), xml, title, ctx.company.get("name") or "")
    # Rechnung und Begleitpapiere müssen zusammen in eine E-Mail passen (Nr. 82)
    try:
        A.check_mail_size(len(content), sum(len(s.content) for s in ctx.supporting))
    except A.AttachmentError as exc:
        raise InvoiceError(str(exc), exc.status) from exc
    doc = _document(user, inv, "pdf", f"{base}.pdf", "application/pdf", content)
    db.add(doc)
    db.add(_document(user, inv, "xml", f"{base}.xml", "application/xml", xml))
    if xrechnung is not None:
        db.add(
            _document(user, inv, "xrechnung", f"{base}-xrechnung.xml", "application/xml", xrechnung)
        )
    db.flush()
    return doc


def documents(db: Session, invoice_id: uuid.UUID) -> list[ErpInvoiceDocument]:
    order = {"pdf": 0, "xml": 1, "xrechnung": 2}
    rows = db.execute(
        select(ErpInvoiceDocument)
        .options(defer(ErpInvoiceDocument.content))
        .where(ErpInvoiceDocument.invoice_id == invoice_id)
    ).scalars()
    return sorted(rows, key=lambda d: order.get(d.kind, 9))


def archived(db: Session, invoice_id: uuid.UUID, kind: str = "pdf") -> ErpInvoiceDocument | None:
    return db.execute(
        select(ErpInvoiceDocument).where(
            ErpInvoiceDocument.invoice_id == invoice_id, ErpInvoiceDocument.kind == kind
        )
    ).scalar()


# ===================================================================== Stornieren, Löschen


def cancel(db: Session, user: User, inv: ErpInvoice, reason: str) -> ErpInvoice:
    """Storno durch eine Stornorechnung (GS-…) mit denselben Positionen und Beträgen. Der
    Aufrufer hat den Beleg gesperrt. Berechnete Lieferscheine sind danach wieder frei."""
    if inv.status != "issued":
        raise InvoiceError(
            "Ein Entwurf wird gelöscht, nicht storniert."
            if inv.status == "draft"
            else "Der Beleg ist bereits storniert."
        )
    if inv.kind == "cancellation":
        raise InvoiceError("Eine Stornorechnung lässt sich nicht stornieren.", 422)
    open_credits = [
        c for c in corrections(db, inv.id) if c.kind == "credit" and c.status != "cancelled"
    ]
    if open_credits:
        raise InvoiceError(
            "Zu dieser Rechnung gibt es Gutschriften – bitte zuerst diese stornieren bzw. "
            "Entwürfe löschen."
        )
    storno = _correction_head(db, user, inv, "cancellation")
    storno.service_date = inv.service_date
    storno.header_text = f"Storno der {KIND_LABELS[inv.kind]} {inv.invoice_number}: {reason}"
    for row in lines(db, inv.id):
        db.add(_copy_line(row, storno.id, row.position))
    db.flush()
    storno.labor_template_id = inv.labor_template_id
    issue(db, user, storno)
    inv.status = "cancelled"
    inv.cancelled_at = utcnow()
    inv.cancelled_by = user.id
    inv.cancel_reason = reason
    inv.version += 1
    for link in db.execute(
        select(ErpInvoiceDelivery).where(ErpInvoiceDelivery.invoice_id == inv.id)
    ).scalars():
        link.active = False
    db.flush()
    _audit(db, user, inv, "erp.invoice.cancelled", cancellation=storno.invoice_number)
    return storno


def delete_draft(db: Session, user: User, inv: ErpInvoice) -> None:
    if inv.status != "draft":
        raise InvoiceError("Nur Entwürfe lassen sich löschen – sonst stornieren.")
    for row in lines(db, inv.id):
        db.delete(row)
    for link in db.execute(
        select(ErpInvoiceDelivery).where(ErpInvoiceDelivery.invoice_id == inv.id)
    ).scalars():
        db.delete(link)
    A.delete_all(db, inv.id)
    db.flush()
    audit.record(
        db,
        "erp.invoice.deleted",
        actor_id=user.id,
        entity="erp_invoice",
        entity_id=inv.id,
        details={"kind": inv.kind},
    )
    db.delete(inv)
    db.flush()


# ===================================================================== PDF


def _meta(db: Session, inv: ErpInvoice, partner: ErpPartner, company: dict) -> list:
    number_label = {
        "invoice": "Rechnungs-Nr.",
        "credit": "Gutschrift-Nr.",
        "cancellation": "Storno-Nr.",
    }[inv.kind]
    meta = [
        (number_label, inv.invoice_number or "–"),
        ("Datum", sales_pdf.de_date(inv.invoice_date)),
    ]
    if inv.service_date:
        period = _service_period(db, inv)
        if period:
            first, last = period
            meta.append(
                ("Lieferzeitraum", f"{sales_pdf.de_date(first)} – {sales_pdf.de_date(last)}")
            )
        else:
            label = "Lieferdatum" if deliveries(db, inv.id) else "Leistungsdatum"
            meta.append((label, sales_pdf.de_date(inv.service_date)))
    if partner.leitweg_id:
        meta.append(("Leitweg-ID", partner.leitweg_id))
    meta.append(("Kunden-Nr.", partner.partner_number))
    if inv.customer_order_ref:
        meta.append(("Ihre Bestellung", inv.customer_order_ref))
    if inv.sales_order_id:
        order = db.get(ErpSalesOrder, inv.sales_order_id)
        meta.append(("Auftrag", order.order_number))
    if company.get("phone"):
        meta.append(("Telefon", company["phone"]))
    if company.get("email"):
        meta.append(("E-Mail", company["email"]))
    return meta


def _notice(db: Session, inv: ErpInvoice) -> str | None:
    if inv.original_id is None:
        return None
    original = db.get(ErpInvoice, inv.original_id)
    ref = (
        f"{KIND_LABELS[original.kind]} {original.invoice_number} vom "
        f"{sales_pdf.de_date(original.invoice_date)}"
    )
    if inv.kind == "cancellation":
        return f"Diese Stornorechnung hebt die {ref} vollständig auf."
    return f"Gutschrift zur {ref}. Der Betrag wird Ihnen gutgeschrieben."


def render(db: Session, inv: ErpInvoice) -> bytes:
    """PDF des Belegs. Entwurf: Live-Werte mit Wasserzeichen; ausgegeben: festgeschriebene
    Werte (das Archiv-PDF entsteht beim Ausgeben)."""
    rows = lines(db, inv.id)
    calc = calculate(db, inv, rows)
    partner = db.get(ErpPartner, inv.partner_id)
    company = S.company(db)
    head = (
        live_head(db, inv)
        if inv.status == "draft"
        else {
            "recipient_address": inv.recipient_address or "",
            "payment_terms": inv.payment_terms,
        }
    )
    result = calc.result
    terms = []
    if head["payment_terms"] and inv.kind == "invoice":
        terms.append(("Zahlungsbedingung", head["payment_terms"]))
    total_label = (
        "Gesamtbetrag"
        if inv.kind == "invoice"
        else ("Gutschriftsbetrag" if inv.kind == "credit" else "Stornobetrag")
    )
    doc = sales_pdf.SalesDoc(
        title=KIND_LABELS[inv.kind],
        number=inv.invoice_number or "",
        recipient_address=head["recipient_address"],
        meta=_meta(db, inv, partner, company),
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
            for line in result.lines
            if line.kind == "text" or line.line_total is not None
        ],
        price_mode=inv.price_mode,
        currency=inv.currency,
        subtotal=result.subtotal,
        discount_percent=inv.discount_percent,
        discount_amount=inv.discount_amount,
        discount_total=result.discount_total,
        taxes=[(t.rate, t.net, t.tax) for t in result.taxes],
        net_total=result.net_total,
        tax_total=result.tax_total,
        gross_total=result.gross_total,
        header_text=inv.header_text,
        footer_text=inv.footer_text,
        terms=terms,
        draft=inv.status == "draft",
        notice=_notice(db, inv),
        labor_total=calc.labor_total or None,
        labor_text=calc.labor_text,
        total_label=total_label,
    )
    logo = ORG.logo_path()
    return sales_pdf.render(
        doc,
        company,
        logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        S.sender_line(company),
        F.pages_for(db, inv.form_id, inv.invoice_date),
    )


def pdf_bytes(db: Session, inv: ErpInvoice) -> tuple[bytes, str]:
    """Ausgegebene Belege: das archivierte PDF (unverändert); Entwurf: Vorschau."""
    if inv.status != "draft":
        doc = archived(db, inv.id)
        if doc is not None:
            return doc.content, doc.filename
    return render(db, inv), f"{KIND_LABELS[inv.kind]}-Entwurf.pdf"
