"""Auftragsbearbeitung in VAMIREO.erp (0.28.0): Angebote – Preisfindung, Rabatte, Steuer.

Rechenregeln (für alle späteren Belegarten gleich):
- Positionsbetrag = Menge / Preiseinheit × Einzelpreis, auf Cent gerundet; davon zuerst der
  Positionsrabatt in %, dann der Positionsrabatt als Betrag.
- Gesamtrabatt in % und als Betrag auf die Summe der Positionen; er wird anteilig auf die
  Steuersätze verteilt (Rest-Cent beim größten Anteil), damit die Umsatzsteuer stimmt.
- Netto-Belege: USt. = Nettosumme je Satz × Satz. Brutto-Belege: Netto = Brutto / (1 + Satz),
  USt. = Brutto − Netto.
- Gerundet wird kaufmännisch (0,005 → 0,01).

Keine Funktion hier schreibt ein COMMIT.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp.models import (
    ErpItem,
    ErpItemPrice,
    ErpPartner,
    ErpPartnerAddress,
    ErpPriceGroup,
    ErpTaxRate,
    ErpUnit,
)
from app.files import organization as ORG

CENT = Decimal("0.01")
PRICE = Decimal("0.0001")
ZERO = Decimal(0)
HUNDRED = Decimal(100)

#: Einstellung (app_settings): Firmendaten für Belege als JSON
COMPANY_KEY = "erp_company"
COMPANY_FIELDS = (
    "name",
    "name2",
    "street",
    "postal_code",
    "city",
    "phone",
    "email",
    "website",
    "bank_name",
    "iban",
    "bic",
    "vat_id",
    "tax_number",
    "register_court",
    "register_number",
    "managing_directors",
    "footer_note",
    #: Ansprechpartner für Rechnungen (XRechnung BT-41, 0.37.1)
    "invoice_contact",
)
DEFAULT_VALIDITY_DAYS = 30


class SalesError(ValueError):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ Firmendaten


def company(db: Session) -> dict:
    raw = ORG.get(db, COMPANY_KEY)
    data = json.loads(raw) if raw else {}
    out = {key: data.get(key) for key in COMPANY_FIELDS}
    out["quote_validity_days"] = int(data.get("quote_validity_days") or DEFAULT_VALIDITY_DAYS)
    if not out["name"]:
        out["name"] = ORG.get(db, ORG.ORG_NAME)
    return out


def save_company(db: Session, values: dict, actor: uuid.UUID) -> None:
    clean = {k: (values.get(k) or None) for k in COMPANY_FIELDS}
    clean["quote_validity_days"] = values.get("quote_validity_days") or DEFAULT_VALIDITY_DAYS
    ORG.put(db, COMPANY_KEY, json.dumps(clean, ensure_ascii=False), actor)


def sender_line(data: dict) -> str:
    """Absenderzeile über dem Anschriftfeld."""
    city = " ".join(x for x in (data.get("postal_code"), data.get("city")) if x)
    return " · ".join(x for x in (data.get("name"), data.get("street"), city) if x)


# ------------------------------------------------------------------ Preisfindung


@dataclass
class PriceFound:
    unit_price: Decimal
    per_quantity: Decimal
    source: str
    #: Lohnanteil in % laut Preiszeile (0.36.0, Nr. 65) – für die Rechnung (0.37.0)
    labor_percent: Decimal | None = None
    #: Gegenkonto und Kostenstelle laut Preiszeile (0.3.2, Nr. 84) – für die Rechnung
    contra_account: str | None = None
    cost_center: str | None = None


def default_price_group(db: Session) -> ErpPriceGroup | None:
    """Verkaufs-Preisgruppe für Kunden ohne eigene Preisgruppe (0.3.2, Nr. 84)."""
    return db.execute(
        select(ErpPriceGroup).where(
            ErpPriceGroup.is_default,
            ErpPriceGroup.kind == "sale",
            ErpPriceGroup.is_active,
        )
    ).scalar_one_or_none()


def _best(rows: list[ErpItemPrice], quantity: Decimal) -> ErpItemPrice | None | str:
    eligible = [r for r in rows if (r.min_quantity or ZERO) <= quantity]
    if not eligible:
        return None
    top = max(r.min_quantity or ZERO for r in eligible)
    best = [r for r in eligible if (r.min_quantity or ZERO) == top]
    return best[0] if len(best) == 1 else "ambiguous"


def convert(price: Decimal, from_mode: str, to_mode: str, rate: Decimal | None) -> Decimal | None:
    if from_mode == to_mode:
        return price
    if rate is None:
        return None
    factor = 1 + rate / HUNDRED
    value = price * factor if to_mode == "gross" else price / factor
    return value.quantize(PRICE, rounding=ROUND_HALF_UP)


def sale_price(  # noqa: PLR0913
    db: Session,
    item: ErpItem,
    partner: ErpPartner,
    quantity: Decimal,
    day: date,
    price_mode: str,
    rate: Decimal | None,
) -> tuple[PriceFound | None, str | None]:
    """Verkaufspreis am Belegdatum: Kundenpreis vor Preisgruppe des Kunden vor Standardpreis,
    jeweils die Staffel mit der höchsten erreichten Mindestmenge. Gibt (Preis, Hinweis).

    Hat der Kunde keine Preisgruppe, gilt die Standard-Preisgruppe (0.3.2, Nr. 84)."""
    rows = list(
        db.execute(
            select(ErpItemPrice).where(
                ErpItemPrice.item_id == item.id,
                ErpItemPrice.kind == "sale",
                ErpItemPrice.valid_from <= day,
                (ErpItemPrice.valid_until.is_(None)) | (ErpItemPrice.valid_until >= day),
            )
        ).scalars()
    )
    group = db.get(ErpPriceGroup, partner.price_group_id) if partner.price_group_id else None
    group_label = f"Preisgruppe {group.name}" if group else ""
    if group is None:
        group = default_price_group(db)
        group_label = f"Preisgruppe {group.name} (Standard)" if group else ""
    levels = [
        ("Kundenpreis", [r for r in rows if r.partner_id == partner.id]),
        (
            group_label,
            [r for r in rows if group and r.price_group_id == group.id and r.partner_id is None],
        ),
        (
            "Standardpreis",
            [r for r in rows if r.price_group_id is None and r.partner_id is None],
        ),
    ]
    for label, candidates in levels:
        if not candidates:
            continue
        best = _best(candidates, quantity)
        if best is None:
            continue
        if best == "ambiguous":
            return None, f"{label}: mehrere gleichrangige Staffeln – bitte Preis eingeben."
        price = convert(best.price, best.tax_mode, price_mode, rate)
        if price is None:
            return None, "Preis lässt sich ohne Steuersatz nicht umrechnen – bitte eingeben."
        return (
            PriceFound(
                price,
                best.per_quantity,
                label,
                best.labor_percent,
                best.contra_account,
                best.cost_center,
            ),
            None,
        )
    return None, _no_price_hint(db, rows, group)


def _no_price_hint(db: Session, rows: list[ErpItemPrice], group: ErpPriceGroup | None) -> str:
    """Hinweis ohne Preis – nennt Preisgruppen, in denen der Artikel einen Preis hat (Nr. 84)."""
    others = sorted(
        {
            g.name
            for r in rows
            if r.price_group_id
            and r.partner_id is None
            and (group is None or r.price_group_id != group.id)
            and (g := db.get(ErpPriceGroup, r.price_group_id)) is not None
        }
    )
    if others:
        names = ", ".join(f"„{n}“" for n in others)
        return (
            "Kein Verkaufspreis für diesen Kunden – Preise gibt es nur in der Preisgruppe "
            f"{names}. Den Kunden dieser Preisgruppe zuordnen oder den Preis eingeben."
        )
    return "Kein Verkaufspreis hinterlegt – bitte Preis eingeben."


# ------------------------------------------------------------------ Berechnung


@dataclass
class LineIn:
    kind: str  # item | text
    description: str
    item_id: uuid.UUID | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    discount_percent: Decimal | None = None
    discount_amount: Decimal | None = None
    tax_rate_id: uuid.UUID | None = None


@dataclass
class LineOut:
    position: int
    kind: str
    description: str
    item_id: uuid.UUID | None = None
    item_number: str | None = None
    #: Kundenartikelnummer (0.7.0, Nr. 88)
    customer_item_number: str | None = None
    quantity: Decimal | None = None
    unit_id: uuid.UUID | None = None
    unit_code: str | None = None
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    discount_percent: Decimal | None = None
    discount_amount: Decimal | None = None
    tax_rate_id: uuid.UUID | None = None
    tax_rate: Decimal | None = None
    base_total: Decimal | None = None
    line_total: Decimal | None = None
    price_source: str | None = None
    #: Lohnanteil in % laut Preistabelle (Nr. 65) – auch bei festem Preis aus der Tabelle
    labor_percent: Decimal | None = None
    problems: list[str] = field(default_factory=list)


@dataclass
class TaxGroup:
    rate: Decimal
    net: Decimal
    tax: Decimal
    gross: Decimal
    #: Summe der Positionen (im Preisausweis des Belegs) und Anteil am Gesamtrabatt – für die
    #: E-Rechnung (0.37.1), die beides je Steuersatz getrennt ausweist
    lines: Decimal = ZERO
    discount: Decimal = ZERO


@dataclass
class Result:
    lines: list[LineOut]
    subtotal: Decimal
    discount_total: Decimal
    net_total: Decimal
    tax_total: Decimal
    gross_total: Decimal
    taxes: list[TaxGroup]
    problems: list[str]


def _line_amount(line: LineOut) -> Decimal:
    base = cents(line.quantity / line.per_quantity * line.unit_price)
    line.base_total = base
    amount = base
    if line.discount_percent:
        amount = cents(amount * (1 - line.discount_percent / HUNDRED))
    if line.discount_amount:
        if line.discount_amount > amount:
            line.problems.append("Der Rabattbetrag ist größer als der Positionsbetrag.")
            return ZERO
        amount -= line.discount_amount
    return amount


SUPPLIED_HINT = (
    "Eine Beistellung gehört dem Kunden und wird nicht verkauft – "
    "bitte den gefertigten Artikel wählen."
)


def calculate(  # noqa: C901, PLR0912, PLR0913
    db: Session,
    partner: ErpPartner,
    day: date,
    price_mode: str,
    lines: list[LineIn],
    discount_percent: Decimal | None,
    discount_amount: Decimal | None,
) -> Result:
    """Positionen ergänzen (Artikeldaten, Preis, Steuersatz) und Summen berechnen."""
    out: list[LineOut] = []
    rates = {r.id: r for r in db.execute(select(ErpTaxRate)).scalars()}
    from app.erp import items as IT  # noqa: PLC0415 – items importiert sales nicht

    numbers = IT.customer_numbers(db, partner.id, {r.item_id for r in lines if r.item_id})
    units = dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())
    for position, raw in enumerate(lines, start=1):
        line = LineOut(
            position=position, kind=raw.kind, description=(raw.description or "").strip()
        )
        out.append(line)
        if raw.kind == "text":
            if not line.description:
                line.problems.append("Freitextzeile ohne Text.")
            continue
        item = db.get(ErpItem, raw.item_id) if raw.item_id else None
        if item is None:
            line.problems.append("Artikel nicht gefunden.")
            continue
        line.item_id, line.item_number = item.id, item.item_number
        line.customer_item_number = numbers.get(item.id)
        line.unit_id, line.unit_code = item.unit_id, units.get(item.unit_id)
        if item.item_type == "supplied":
            # Beistellung (0.6.0, Nr. 64): gehört dem Kunden, verkauft wird das Erzeugnis
            line.problems.append(SUPPLIED_HINT)
            continue
        if not line.description:
            line.description = item.name1 + (f"\n{item.name2}" if item.name2 else "")
        line.quantity = raw.quantity
        if raw.quantity is None or raw.quantity <= 0:
            line.problems.append("Menge fehlt.")
            continue
        rate_id = raw.tax_rate_id or item.tax_rate_id
        rate = rates.get(rate_id) if rate_id else None
        if rate is None:
            line.problems.append("Kein Steuersatz – bitte am Artikel oder in der Position wählen.")
        else:
            line.tax_rate_id, line.tax_rate = rate.id, rate.rate
        line.discount_percent = raw.discount_percent or None
        line.discount_amount = raw.discount_amount or None
        found, hint = sale_price(db, item, partner, raw.quantity, day, price_mode, line.tax_rate)
        line.labor_percent = found.labor_percent if found else None
        if raw.unit_price is not None:
            line.unit_price = raw.unit_price
            line.per_quantity = raw.per_quantity or Decimal(1)
            line.price_source = "manuell"
        else:
            if found is None:
                line.problems.append(hint)
                continue
            line.unit_price, line.per_quantity = found.unit_price, found.per_quantity
            line.price_source = found.source
        line.line_total = _line_amount(line)
    return summarize(out, price_mode, discount_percent, discount_amount)


def summarize(
    out: list[LineOut],
    price_mode: str,
    discount_percent: Decimal | None,
    discount_amount: Decimal | None,
) -> Result:
    """Summen, Gesamtrabatt und Steuer aus fertigen Positionen (auch für festgeschriebene)."""
    items = [line for line in out if line.kind == "item" and line.line_total is not None]
    subtotal = sum((line.line_total for line in items), ZERO)
    discount_total = ZERO
    problems: list[str] = []
    if discount_percent:
        discount_total += cents(subtotal * discount_percent / HUNDRED)
    if discount_amount:
        discount_total += discount_amount
    if discount_total > subtotal:
        problems.append("Der Gesamtrabatt ist größer als die Summe der Positionen.")
        discount_total = subtotal

    groups: dict[Decimal, Decimal] = {}
    for line in items:
        if line.tax_rate is not None:
            groups[line.tax_rate] = groups.get(line.tax_rate, ZERO) + line.line_total
    shares: dict[Decimal, Decimal] = dict.fromkeys(groups, ZERO)
    base = sum(groups.values(), ZERO)
    if discount_total and base:
        largest = max(groups, key=lambda r: groups[r])
        for rate_value, amount in groups.items():
            if rate_value != largest:
                shares[rate_value] = cents(discount_total * amount / base)
        shares[largest] = discount_total - sum((v for k, v in shares.items() if k != largest), ZERO)

    taxes: list[TaxGroup] = []
    for rate_value in sorted(groups, reverse=True):
        amount = groups[rate_value] - shares[rate_value]
        factor = rate_value / HUNDRED
        if price_mode == "gross":
            net = cents(amount / (1 + factor))
            group = TaxGroup(rate_value, net, amount - net, amount)
        else:
            tax = cents(amount * factor)
            group = TaxGroup(rate_value, amount, tax, amount + tax)
        group.lines, group.discount = groups[rate_value], shares[rate_value]
        taxes.append(group)
    for line in out:
        problems += [f"Pos. {line.position}: {p}" for p in line.problems]
    return Result(
        lines=out,
        subtotal=subtotal,
        discount_total=discount_total,
        net_total=sum((t.net for t in taxes), ZERO),
        tax_total=sum((t.tax for t in taxes), ZERO),
        gross_total=sum((t.gross for t in taxes), ZERO),
        taxes=taxes,
        problems=problems,
    )


def recipient_address(partner: ErpPartner, contact_name: str | None) -> str:
    """Anschrift für das Anschriftfeld (Name 1–3, z. Hd. Ansprechpartner, Straße, Ort)."""
    lines = [partner.name, partner.name2, partner.name3]
    if contact_name:
        lines.append(contact_name)
    lines.append(" ".join(x for x in (partner.street, partner.house_number) if x))
    city = " ".join(x for x in (partner.postal_code, partner.city) if x)
    if partner.district and city:
        city = f"{city} OT {partner.district}"
    lines.append(city)
    return "\n".join(x for x in lines if x)


def billing_address(partner: ErpPartner, contact_name: str | None) -> str:
    """Rechnungsanschrift (Nr. 66 F6, v3): die abweichende, sonst die Hauptanschrift."""
    if not partner.billing_name:
        return recipient_address(partner, contact_name)
    lines = [partner.billing_name, partner.billing_name2]
    if contact_name:
        lines.append(contact_name)
    lines.append(" ".join(x for x in (partner.billing_street, partner.billing_house_number) if x))
    city = " ".join(x for x in (partner.billing_postal_code, partner.billing_city) if x)
    if partner.billing_district and city:
        city = f"{city} OT {partner.billing_district}"
    lines.append(city)
    return "\n".join(x for x in lines if x)


def address_text(addr: ErpPartnerAddress) -> str:
    """Lieferanschrift als mehrzeiliger Text (Name, Straße, PLZ Ort OT Ortsteil)."""
    city = " ".join(x for x in (addr.postal_code, addr.city) if x)
    if addr.district and city:
        city = f"{city} OT {addr.district}"
    lines = [
        addr.name,
        addr.name2,
        " ".join(x for x in (addr.street, addr.house_number) if x),
        city,
    ]
    return "\n".join(x for x in lines if x)
