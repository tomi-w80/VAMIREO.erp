"""E-Rechnung: ZUGFeRD/Factur-X (Profil EN 16931) und XRechnung (CII) – Nr. 60 E1/E2, ADR 0013.

Die XML entsteht beim Ausgeben aus den festgeschriebenen Werten des Belegs und den Firmendaten
(F10). Rechnung = Typ 380, Gutschrift und Stornorechnung = Typ 381 mit Bezug auf die berichtigte
Rechnung (BT-25). Beträge sind positiv; bei Bruttopreisen werden die Nettobeträge je Position so
verteilt, dass sie je Steuersatz die Nettosumme des Belegs ergeben (BR-S-08).

Grenzen (offene Fragen, `docs/offene-fragen.md`): nur Inland (Ländercode DE), nur Umsatzsteuer
mit Regelsatz/ermäßigtem Satz (Kategorie S, kein 0 %), keine Umkehr der Steuerschuldnerschaft.
"""

import base64
import io
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from drafthorse.models.accounting import (
    ApplicableTradeTax,
    CategoryTradeTax,
    TradeAllowanceCharge,
)
from drafthorse.models.document import Document
from drafthorse.models.note import IncludedNote
from drafthorse.models.party import TaxRegistration
from drafthorse.models.payment import PaymentMeans, PaymentTerms
from drafthorse.models.references import AdditionalReferencedDocument
from drafthorse.models.tradelines import LineItem
from drafthorse.pdf import attach_xml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp import sales as S
from app.erp.models import ErpInvoice, ErpPartner, ErpSalesOrder, ErpUnit
from app.reports.pdfa import with_file_id, with_output_intent

ZERO = Decimal(0)
CENT = Decimal("0.01")
PRICE = Decimal("0.0001")
HUNDRED = Decimal(100)
COUNTRY = "DE"
FALLBACK_UNIT = "C62"  # „Einheit“ (UN/ECE Rec. 20)
TYPE_CODES = {"invoice": "380", "credit": "381", "cancellation": "381"}
EN16931 = "urn:cen.eu:en16931:2017"
XRECHNUNG = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
#: Geschäftsprozess (BT-23) – in der XRechnung Pflicht
PROCESS = "urn:fdc:peppol.eu:2017:poacc:billing:01.0"
SCHEMA = "FACTUR-X_EN16931"
LEITWEG_SCHEME = "0204"


def cents(value: Decimal) -> Decimal:
    return S.cents(value)


def _amount(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT)


def _plain(value: Decimal) -> Decimal:
    """Menge ohne Exponentenschreibweise (z. B. 10 statt 1E+1)."""
    return Decimal(format(Decimal(value).normalize(), "f"))


@dataclass
class Party:
    name: str
    street: str | None
    postal_code: str | None
    city: str | None
    line_two: str | None = None


def buyer(partner: ErpPartner) -> Party:
    """Rechnungsanschrift (Nr. 66 F6, v3) – sonst die Hauptanschrift."""
    if partner.billing_name:
        street = " ".join(x for x in (partner.billing_street, partner.billing_house_number) if x)
        return Party(
            partner.billing_name,
            street or None,
            partner.billing_postal_code,
            partner.billing_city,
            partner.billing_name2,
        )
    street = " ".join(x for x in (partner.street, partner.house_number) if x)
    return Party(partner.name, street or None, partner.postal_code, partner.city, partner.name2)


# ===================================================================== Prüfungen


def problems(
    inv: ErpInvoice,
    partner: ErpPartner,
    company: dict,
    result: S.Result,
    payment_terms: str | None,
) -> list[str]:
    """Was das Ausgeben als E-Rechnung verhindert (zusätzlich zu den Pflichtangaben)."""
    out: list[str] = []
    if not company.get("postal_code"):
        out.append("Die Postleitzahl fehlt in den Firmendaten für Belege.")
    if not (company.get("vat_id") or company.get("register_number")):
        out.append(
            "Für die E-Rechnung braucht es in den Firmendaten die USt-IdNr. oder die "
            "Registernummer – die Steuernummer allein reicht nicht."
        )
    address = buyer(partner)
    if not (address.postal_code and address.city):
        out.append(
            "Die Anschrift des Kunden ist unvollständig (Postleitzahl und Ort) – bitte in den "
            "Stammdaten des Kunden ergänzen."
        )
    if any(
        line.kind == "item" and line.tax_rate is not None and line.tax_rate <= 0
        for line in result.lines
    ):
        out.append(
            "Positionen mit 0 % Umsatzsteuer lassen sich noch nicht als E-Rechnung ausgeben "
            "(Steuerbefreiung, offene Frage)."
        )
    if inv.kind == "invoice" and not payment_terms:
        out.append(
            "Der Kunde hat keine Zahlungsbedingung – die E-Rechnung braucht sie (bitte in den "
            "Stammdaten des Kunden wählen)."
        )
    if partner.leitweg_id:
        missing = [
            label
            for key, label in (
                ("invoice_contact", "Ansprechpartner für Rechnungen"),
                ("phone", "Telefon"),
                ("email", "E-Mail"),
            )
            if not company.get(key)
        ]
        if inv.kind == "invoice" and not company.get("iban"):
            missing.append("IBAN")
        if missing:
            out.append(
                "Für die XRechnung (Kunde mit Leitweg-ID) fehlen in den Firmendaten: "
                + ", ".join(missing)
                + "."
            )
    return out


def hints(db: Session, result: S.Result) -> list[str]:
    """Nur zur Information: Einheiten ohne UN/ECE-Code gehen als C62 („Einheit“) in die XML."""
    ids = {line.unit_id for line in result.lines if line.kind == "item" and line.unit_id}
    if not ids:
        return []
    rows = db.execute(select(ErpUnit.code, ErpUnit.unece_code).where(ErpUnit.id.in_(ids))).all()
    without = sorted(code for code, unece in rows if not unece)
    if not without:
        return []
    return [
        "Einheit ohne UN/ECE-Code ("
        + ", ".join(without)
        + ") – die E-Rechnung nennt dort „C62“ (Einheit). Der Code lässt sich unter "
        "Einheiten ergänzen."
    ]


# ===================================================================== Beträge


@dataclass
class Line:
    position: int
    description: str
    item_number: str | None
    quantity: Decimal
    unit: str
    rate: Decimal
    net_price: Decimal
    per_quantity: Decimal
    net: Decimal
    allowance: Decimal
    #: Artikelkennung des Käufers (BT-156) – Kundenartikelnummer (0.7.0, Nr. 88)
    buyer_item_number: str | None = None


@dataclass
class Amounts:
    lines: list[Line] = field(default_factory=list)
    #: je Steuersatz: Summe der Positionen (netto) und Nachlass auf Belegebene (netto)
    line_sums: dict[Decimal, Decimal] = field(default_factory=dict)
    allowances: dict[Decimal, Decimal] = field(default_factory=dict)


def _distribute(totals: list[Decimal], target: Decimal, factor: Decimal) -> list[Decimal]:
    """Bruttobeträge in Nettobeträge umrechnen; der größte Betrag gleicht die Rundung aus,
    damit die Summe genau `target` ergibt."""
    nets = [cents(t / factor) for t in totals]
    if nets:
        largest = max(range(len(nets)), key=lambda i: totals[i])
        nets[largest] += target - sum(nets, ZERO)
    return nets


def amounts(result: S.Result, price_mode: str, units: dict) -> Amounts:
    """Nettobeträge je Position und Nachlass je Steuersatz – passend zu den Summen des Belegs."""
    out = Amounts()
    items = [x for x in result.lines if x.kind == "item" and x.line_total is not None]
    by_rate: dict[Decimal, list] = {}
    for line in items:
        by_rate.setdefault(line.tax_rate, []).append(line)
    groups = {g.rate: g for g in result.taxes}
    nets: dict[int, Decimal] = {}
    for rate, rows in by_rate.items():
        factor = 1 + rate / HUNDRED
        if price_mode == "gross":
            target = cents(sum((x.line_total for x in rows), ZERO) / factor)
            values = _distribute([x.line_total for x in rows], target, factor)
        else:
            values = [x.line_total for x in rows]
        for line, value in zip(rows, values, strict=True):
            nets[line.position] = value
        out.line_sums[rate] = sum(values, ZERO)
        out.allowances[rate] = out.line_sums[rate] - groups[rate].net
    for line in items:
        factor = 1 + line.tax_rate / HUNDRED if price_mode == "gross" else Decimal(1)
        net_price = (line.unit_price / factor).quantize(PRICE)
        base = cents(line.quantity / line.per_quantity * net_price)
        net = nets[line.position]
        discounted = bool(line.discount_percent or line.discount_amount)
        out.lines.append(
            Line(
                position=line.position,
                description=line.description,
                item_number=line.item_number,
                buyer_item_number=line.customer_item_number,
                quantity=line.quantity,
                unit=units.get(line.unit_id) or FALLBACK_UNIT,
                rate=line.tax_rate,
                net_price=net_price,
                per_quantity=line.per_quantity,
                net=net,
                allowance=max(base - net, ZERO) if discounted else ZERO,
            )
        )
    return out


# ===================================================================== XML


@dataclass
class Context:
    """Alles, was die XML braucht – aus dem festgeschriebenen Beleg und den Firmendaten."""

    inv: ErpInvoice
    partner: ErpPartner
    company: dict
    result: S.Result
    units: dict
    notes: list[str]
    service_period: tuple[date, date] | None = None
    original: ErpInvoice | None = None
    order: ErpSalesOrder | None = None
    terms_text: str | None = None
    #: Begleitpapiere (Nr. 82) als zusätzliche Belege (BG-24)
    supporting: list["Supporting"] = field(default_factory=list)


@dataclass
class Supporting:
    """Ein Begleitpapier: Kennung (BT-122), Bezeichnung (BT-123), Datei (BT-125)."""

    reference: str
    name: str
    filename: str
    mime: str
    content: bytes


def _supporting(doc: Document, ctx: Context, xrechnung: bool) -> None:
    """Zusätzliche Belege (BG-24). In der XRechnung mit eingebetteter Datei, in der XML der
    ZUGFeRD-Rechnung nur als Verweis – die Dateien liegen der E-Mail bei."""
    for item in ctx.supporting:
        ref = AdditionalReferencedDocument()
        ref.issuer_assigned_id = item.reference
        ref.type_code = "916"
        ref.name = item.name[:100]
        if xrechnung:
            ref.attached_object = (
                item.mime,
                item.filename,
                base64.b64encode(item.content).decode("ascii"),
            )
        doc.trade.agreement.additional_references.add(ref)


def _address(target, party: Party) -> None:  # noqa: ANN001
    if party.street:
        target.line_one = party.street
    if party.line_two:
        target.line_two = party.line_two
    if party.postal_code:
        target.postcode = party.postal_code
    if party.city:
        target.city_name = party.city
    target.country_id = COUNTRY


def _seller(doc: Document, ctx: Context, xrechnung: bool) -> None:
    company = ctx.company
    seller = doc.trade.agreement.seller
    seller.name = company["name"]
    own = Party(company["name"], company.get("street"), company.get("postal_code"), None)
    own.city = company.get("city")
    _address(seller.address, own)
    if company.get("vat_id"):
        reg = TaxRegistration()
        reg.id = ("VA", company["vat_id"])
        seller.tax_registrations.add(reg)
    if company.get("tax_number"):
        reg = TaxRegistration()
        reg.id = ("FC", company["tax_number"])
        seller.tax_registrations.add(reg)
    if company.get("email"):
        seller.electronic_address.uri_ID = ("EM", company["email"])
    if xrechnung or company.get("invoice_contact"):
        contact = seller.contact
        contact.person_name = company.get("invoice_contact") or company["name"]
        if company.get("phone"):
            contact.telephone.number = company["phone"]
        if company.get("email"):
            contact.email.address = company["email"]
    register = (company.get("register_court"), company.get("register_number"))
    if company.get("register_number"):
        # BT-30: Registereintrag (BR-CO-26 verlangt BT-29, BT-30 oder BT-31)
        seller.legal_organization.id = " ".join(x for x in register if x)
    legal = [" ".join(x for x in register if x)]
    if company.get("managing_directors"):
        legal.append(f"Geschäftsführung: {company['managing_directors']}")
    legal = [x for x in legal if x]
    if legal:
        seller.description = " · ".join(legal)


def _buyer(doc: Document, ctx: Context, xrechnung: bool) -> None:
    partner = ctx.partner
    party = buyer(partner)
    target = doc.trade.agreement.buyer
    target.id = partner.partner_number
    target.name = party.name
    _address(target.address, party)
    if xrechnung:
        target.electronic_address.uri_ID = (LEITWEG_SCHEME, partner.leitweg_id)
    elif partner.email:
        target.electronic_address.uri_ID = ("EM", partner.email)
    if ctx.inv.contact_name:
        target.contact.person_name = ctx.inv.contact_name


def _tax(target, rate: Decimal) -> None:  # noqa: ANN001
    target.type_code = "VAT"
    target.category_code = "S"
    target.rate_applicable_percent = _amount(rate)


def _lines(doc: Document, ctx: Context, values: Amounts) -> None:
    for line in values.lines:
        li = LineItem()
        li.document.line_id = str(line.position)
        if line.item_number:
            li.product.seller_assigned_id = line.item_number
        if line.buyer_item_number:
            li.product.buyer_assigned_id = line.buyer_item_number
        name, _, rest = line.description.partition("\n")
        li.product.name = name.strip() or line.item_number or f"Position {line.position}"
        if rest.strip():
            li.product.description = rest.strip()
        li.agreement.net.amount = line.net_price
        if line.per_quantity != 1:
            li.agreement.net.basis_quantity = (_plain(line.per_quantity), line.unit)
        li.delivery.billed_quantity = (_plain(line.quantity), line.unit)
        _tax(li.settlement.trade_tax, line.rate)
        if line.allowance:
            charge = TradeAllowanceCharge()
            charge.indicator = False
            charge.actual_amount = _amount(line.allowance)
            charge.reason = "Rabatt"
            li.settlement.allowance_charge.add(charge)
        li.settlement.monetary_summation.total_amount = _amount(line.net)
        doc.trade.items.add(li)


def _settlement(doc: Document, ctx: Context, values: Amounts, xrechnung: bool) -> None:
    inv, company, result = ctx.inv, ctx.company, ctx.result
    settlement = doc.trade.settlement
    settlement.currency_code = inv.currency
    settlement.payment_reference = inv.invoice_number
    if inv.kind == "invoice" and company.get("iban"):
        means = PaymentMeans()
        means.type_code = "58"  # SEPA-Überweisung
        means.payee_account.iban = company["iban"].replace(" ", "")
        means.payee_account.account_name = company["name"]
        if company.get("bic"):
            means.payee_institution.bic = company["bic"].replace(" ", "")
        settlement.payment_means.add(means)
    elif xrechnung:
        means = PaymentMeans()
        means.type_code = "1"  # nicht festgelegt – Gutschrift, Erstattung nach Absprache
        settlement.payment_means.add(means)
    for group in result.taxes:
        tax = ApplicableTradeTax()
        tax.calculated_amount = _amount(group.tax)
        tax.basis_amount = _amount(group.net)
        _tax(tax, group.rate)
        settlement.trade_tax.add(tax)
    if ctx.service_period:
        settlement.period.start = ctx.service_period[0]
        settlement.period.end = ctx.service_period[1]
    for rate in sorted(values.allowances, reverse=True):
        allowance = values.allowances[rate]
        if allowance <= 0:
            continue
        charge = TradeAllowanceCharge()
        charge.indicator = False
        charge.actual_amount = _amount(allowance)
        charge.reason = "Rabatt"
        trade_tax = CategoryTradeTax()
        _tax(trade_tax, rate)
        charge.trade_tax.add(trade_tax)
        settlement.allowance_charge.add(charge)
    if ctx.terms_text:
        terms = PaymentTerms()
        terms.description = ctx.terms_text
        settlement.terms.add(terms)
    total = settlement.monetary_summation
    total.line_total = _amount(sum(values.line_sums.values(), ZERO))
    total.charge_total = _amount(ZERO)
    total.allowance_total = _amount(sum(values.allowances.values(), ZERO))
    total.tax_basis_total = _amount(result.net_total)
    total.tax_total = (_amount(result.tax_total), inv.currency)
    total.grand_total = _amount(result.gross_total)
    total.due_amount = _amount(result.gross_total)
    if ctx.original is not None:
        ref = settlement.invoice_referenced_document
        ref.issuer_assigned_id = ctx.original.invoice_number
        ref.issue_date_time = ctx.original.invoice_date


def build(ctx: Context, xrechnung: bool = False) -> bytes:
    """XML im Profil EN 16931 bzw. als XRechnung; prüft gegen die XSD (wirft bei Fehlern)."""
    inv = ctx.inv
    doc = Document()
    if xrechnung:
        doc.context.business_parameter.id = PROCESS
    doc.context.guideline_parameter.id = XRECHNUNG if xrechnung else EN16931
    doc.header.id = inv.invoice_number
    doc.header.type_code = TYPE_CODES[inv.kind]
    doc.header.issue_date_time = inv.invoice_date
    for text in ctx.notes:
        note = IncludedNote()
        note.content = text
        doc.header.notes.add(note)
    agreement = doc.trade.agreement
    if xrechnung:
        agreement.buyer_reference = ctx.partner.leitweg_id
    _seller(doc, ctx, xrechnung)
    _buyer(doc, ctx, xrechnung)
    if inv.customer_order_ref:
        agreement.buyer_order.issuer_assigned_id = inv.customer_order_ref
    if ctx.order is not None:
        agreement.seller_order.issuer_assigned_id = ctx.order.order_number
    _supporting(doc, ctx, xrechnung)
    if inv.service_date and not ctx.service_period:
        doc.trade.delivery.event.occurrence = inv.service_date
    values = amounts(ctx.result, inv.price_mode, ctx.units)
    _lines(doc, ctx, values)
    _settlement(doc, ctx, values, xrechnung)
    return doc.serialize(schema=SCHEMA)


def units(db: Session) -> dict:
    return dict(db.execute(select(ErpUnit.id, ErpUnit.unece_code)).all())


def pdf_a3(pdf: bytes, xml: bytes, title: str, author: str) -> bytes:
    """PDF/A-3b mit eingebetteter `factur-x.xml` (Profil EN 16931)."""
    combined = attach_xml(
        with_output_intent(pdf),
        xml,
        level="EN 16931",
        metadata={
            "title": title,
            "subject": title,
            "author": author,
            "keywords": "Factur-X, ZUGFeRD, E-Rechnung",
            "creator": "VAMIREO",
            "producer": "VAMIREO",
        },
        lang="de-DE",
    )
    return with_file_id(combined)


def embedded_xml(pdf: bytes) -> bytes | None:
    """Die eingebettete `factur-x.xml` eines PDF (für Tests und Prüfungen)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf))
    files = reader.attachments.get("factur-x.xml")
    return files[0] if files else None
