"""Einkauf in VAMIREO.erp (EK-001 … EK-010).

Ablauf: Lieferanten je Einkaufsteil pflegen → Bedarfsprüfung nach jeder Lagerbuchung erzeugt
oder schließt einen offenen Bestellvorschlag → Freigabe erzeugt die Bestellung mit
festgeschriebenen Konditionen → Ausgabe als PDF und/oder E-Mail → Wareneingang bucht Bestand und
offene Restmenge in einer Transaktion.

Bestandsebene für Lagerbestand, Mindest-, Sollbestand und offene Bestellmengen ist durchgehend
der **verfügbare Bestand über alle Lager** (ohne Sperr- und Ausschusslager) in der
Artikeleinheit – dieselbe Ebene wie die Meldebestands-Anzeige der Bestandsübersicht.

Keine Funktion hier schreibt ein COMMIT; das übernimmt der Aufrufer. Ausnahme:
`check_items_after_commit` läuft bewusst in eigenen Transaktionen *nach* einer Buchung.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.erp import forms as F
from app.erp import planning
from app.erp import stock as core
from app.erp.models import (
    ACTIVE_ORDER_STATUSES,
    ErpGoodsReceipt,
    ErpGoodsReceiptLine,
    ErpItem,
    ErpItemPrice,
    ErpItemSupplier,
    ErpPartner,
    ErpPartnerTerm,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseProposal,
    ErpStockMovement,
    ErpStockReason,
    ErpTaxRate,
)
from app.files import organization as ORG
from app.models import User, utcnow

log = logging.getLogger(__name__)

#: Einstellung (app_settings): Lieferadresse für Bestellungen
DELIVERY_ADDRESS = "erp_delivery_address"
MAX_ADDRESS = 500

ZERO = Decimal(0)

#: Klärungsgründe – sperren die Freigabe
ISSUES = {
    "no_target": "Kein Sollbestand (Zielbestand) gepflegt – die Menge lässt sich nicht berechnen.",
    "no_supplier": "Kein gültiger Lieferant zugeordnet.",
    "supplier_ambiguous": "Mehrere gültige Lieferanten, aber keiner eindeutig als bevorzugt "
    "markiert – bitte Lieferant wählen.",
    "manual_supplier_invalid": "Der gewählte Lieferant ist am Bestelldatum nicht mehr gültig.",
    "no_price": "Kein gültiger Einkaufspreis des Lieferanten für diese Menge am Bestelldatum.",
    "price_ambiguous": "Mehrere gültige Preisstaffeln mit derselben Mindestmenge – bitte die "
    "Preise des Lieferanten klären.",
    "item_passive": "Der Artikel ist passiv.",
    "no_tax_rate": "Am Artikel ist kein Steuersatz hinterlegt – er wird auf der Bestellung "
    "angedruckt.",
}

STATUS_LABELS = {
    "draft": "Entwurf",
    "ordered": "Bestellt",
    "partial": "Teilweise geliefert",
    "received": "Vollständig geliefert",
    "closed": "Abgeschlossen, Rest storniert",
}


class PurchaseError(ValueError):
    """Fachlicher Fehler; `status` = HTTP-Status. `keep=True`: bis dahin geschriebene
    Änderungen (z. B. aktualisierter Vorschlag) sollen trotzdem gespeichert werden."""

    def __init__(
        self,
        message: str,
        status: int = 409,
        *,
        keep: bool = False,
        changes: list[dict] | None = None,
        issues: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.keep = keep
        self.changes = changes or []
        self.issues = issues or []


# ------------------------------------------------------------------ Kalender


def add_workdays(start: date, days: int) -> date:
    """Liefertermin = Bestelldatum + Wiederbeschaffungszeit in Arbeitstagen (Montag bis Freitag).
    Einen Betriebskalender mit Feiertagen gibt es in VAMIREO noch nicht (offene Frage Nr. 50)."""
    day, left = start, days
    while left > 0:
        day += timedelta(days=1)
        if day.weekday() < 5:
            left -= 1
    return day


# ------------------------------------------------------------------ Bedarf


#: Bedarfslage – berechnet im Planungslauf (0.32.0, app/erp/planning.py)
Demand = planning.Demand


def open_order_quantity(db: Session, item_id: uuid.UUID) -> Decimal:
    """Offene Restmengen wirksamer Bestellungen eines Artikels."""
    return planning.on_order(db).get(item_id, ZERO)


def demand_of(db: Session, item: ErpItem, plans: dict | None = None) -> Demand:
    return planning.demand_for(db, item, plans)


def _open_proposal(db: Session, item_id: uuid.UUID) -> ErpPurchaseProposal | None:
    stmt = select(ErpPurchaseProposal).where(
        ErpPurchaseProposal.item_id == item_id, ErpPurchaseProposal.status == "open"
    )
    if core._locking(db):
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def _lock_item(db: Session, item_id: uuid.UUID) -> ErpItem | None:
    """Serialisiert Bedarfsprüfung und Freigabe je Artikel (PostgreSQL: Zeilensperre)."""
    stmt = select(ErpItem).where(ErpItem.id == item_id)
    if core._locking(db):
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def check_demand(db: Session, item_id: uuid.UUID) -> ErpPurchaseProposal | None:
    """Planungslauf (alle Artikel, Stücklistenauflösung) und den offenen Bestellvorschlag des
    Artikels zurückgeben (oder None). Kein COMMIT."""
    planning.sync(db)
    return _open_proposal(db, item_id)


def check_items_after_commit(db: Session, item_ids=None) -> None:  # noqa: ANN001, ARG001
    """Nach einer erfolgreich gebuchten Änderung: Planungslauf in eigener Transaktion, damit ein
    Fehler hier die Buchung nicht rückgängig macht. Die Artikel sind nur noch Hinweis – die
    Stücklistenauflösung betrifft auch übergeordnete und untergeordnete Artikel."""
    for attempt in (1, 2):
        try:
            planning.sync(db)
            db.commit()
            return
        except IntegrityError:
            # Gleichzeitiger Lauf hat einen Vorschlag eben angelegt → erneut, dann Update
            db.rollback()
            if attempt == 2:
                log.warning("Planungslauf kollidierte zweimal")
        except Exception:  # noqa: BLE001 – die Buchung selbst ist bereits gespeichert
            db.rollback()
            log.exception("Planungslauf fehlgeschlagen")
            return


def check_all(db: Session) -> dict[str, int]:
    """Bedarf aller Artikel prüfen (Knopf „Bedarf prüfen“). Kein COMMIT."""
    return planning.sync(db)


# ------------------------------------------------------------------ Lieferant und Preis


def valid_suppliers(db: Session, item_id: uuid.UUID, day: date) -> list[ErpItemSupplier]:
    """Am Stichtag gültige Zuordnungen zu aktiven Lieferanten (beide Grenztage zählen)."""
    rows = db.execute(
        select(ErpItemSupplier)
        .join(ErpPartner, ErpPartner.id == ErpItemSupplier.partner_id)
        .where(
            ErpItemSupplier.item_id == item_id,
            ErpItemSupplier.valid_from <= day,
            (ErpItemSupplier.valid_until.is_(None)) | (ErpItemSupplier.valid_until >= day),
            ErpPartner.is_active.is_(True),
            ErpPartner.is_supplier.is_(True),
        )
        .order_by(ErpItemSupplier.valid_from)
    ).scalars()
    return list(rows)


def choose_supplier(
    valid: list[ErpItemSupplier], manual_partner_id: uuid.UUID | None
) -> tuple[ErpItemSupplier | None, str | None]:
    if manual_partner_id is not None:
        match = [v for v in valid if v.partner_id == manual_partner_id]
        return (match[0], None) if match else (None, "manual_supplier_invalid")
    if not valid:
        return None, "no_supplier"
    if len(valid) == 1:
        return valid[0], None
    preferred = [v for v in valid if v.preferred]
    if len(preferred) == 1:
        return preferred[0], None
    return None, "supplier_ambiguous"


def choose_price(
    db: Session, item_id: uuid.UUID, partner_id: uuid.UUID, quantity: Decimal, day: date
) -> tuple[ErpItemPrice | None, str | None]:
    """Am Bestelldatum gültige Staffel mit der höchsten Mindestmenge, die die Bestellmenge
    erreicht (ohne Mindestmenge = ab 0). Gleichrangige Staffeln → Klärung."""
    rows = db.execute(
        select(ErpItemPrice).where(
            ErpItemPrice.item_id == item_id,
            ErpItemPrice.kind == "purchase",
            ErpItemPrice.partner_id == partner_id,
            ErpItemPrice.valid_from <= day,
            (ErpItemPrice.valid_until.is_(None)) | (ErpItemPrice.valid_until >= day),
        )
    ).scalars()
    eligible = [r for r in rows if (r.min_quantity or ZERO) <= quantity]
    if not eligible:
        return None, "no_price"
    top = max(r.min_quantity or ZERO for r in eligible)
    best = [r for r in eligible if (r.min_quantity or ZERO) == top]
    if len(best) > 1:
        return None, "price_ambiguous"
    return best[0], None


@dataclass
class Evaluation:
    """Aktueller Stand eines Vorschlags – Grundlage für Anzeige und Freigabe."""

    demand: Demand
    order_date: date
    candidates: list[ErpItemSupplier] = field(default_factory=list)
    supplier: ErpItemSupplier | None = None
    price: ErpItemPrice | None = None
    tax_rate: ErpTaxRate | None = None
    issues: list[str] = field(default_factory=list)

    @property
    def expected_date(self) -> date | None:
        if self.supplier is None:
            return None
        return add_workdays(self.order_date, self.supplier.lead_time_days)

    #: von Hand eingetragene Menge (0.29.1), sonst die berechnete
    manual_quantity: Decimal | None = None

    @property
    def quantity(self) -> Decimal | None:
        return self.manual_quantity if self.manual_quantity is not None else self.demand.quantity

    def snapshot(self) -> dict[str, str | None]:
        """Was die Freigabe entscheidet – zum Vergleich „angezeigt“ ↔ „jetzt“."""

        def num(value: Decimal | None) -> str | None:
            return None if value is None else core._plain(value)

        price = self.price
        return {
            "quantity": num(self.quantity),
            "stock": num(self.demand.stock),
            "on_order": num(self.demand.on_order),
            "demand": num(self.demand.demand),
            "partner_id": str(self.supplier.partner_id) if self.supplier else None,
            "unit_price": num(price.price) if price else None,
            "per_quantity": num(price.per_quantity) if price else None,
            "currency": price.currency if price else None,
            "lead_time_days": str(self.supplier.lead_time_days) if self.supplier else None,
            "tax_rate": num(self.tax_rate.rate) if self.tax_rate else None,
        }


SNAPSHOT_LABELS = {
    "quantity": "Bestellmenge",
    "stock": "Lagerbestand",
    "on_order": "Offen bestellt",
    "demand": "Bedarf aus Aufträgen und Fertigung",
    "partner_id": "Lieferant",
    "unit_price": "Preis",
    "per_quantity": "Preiseinheit",
    "currency": "Währung",
    "lead_time_days": "Wiederbeschaffungszeit (Arbeitstage)",
    "tax_rate": "Steuersatz (%)",
}


def evaluate(
    db: Session,
    item: ErpItem,
    proposal: ErpPurchaseProposal | None,
    day: date,
    plans: dict | None = None,
) -> Evaluation:
    ev = Evaluation(
        demand=demand_of(db, item, plans),
        order_date=day,
        manual_quantity=proposal.manual_quantity if proposal else None,
    )
    if item.passive_on(day):
        ev.issues.append("item_passive")
    if ev.demand.needed and ev.demand.target_stock is None and ev.manual_quantity is None:
        ev.issues.append("no_target")
    ev.tax_rate = db.get(ErpTaxRate, item.tax_rate_id) if item.tax_rate_id else None
    if ev.tax_rate is None:
        ev.issues.append("no_tax_rate")
    ev.candidates = valid_suppliers(db, item.id, day)
    manual = proposal.manual_partner_id if proposal else None
    ev.supplier, issue = choose_supplier(ev.candidates, manual)
    if issue:
        ev.issues.append(issue)
    quantity = ev.quantity
    if ev.supplier is not None and quantity is not None and quantity > 0:
        ev.price, issue = choose_price(db, item.id, ev.supplier.partner_id, quantity, day)
        if issue:
            ev.issues.append(issue)
    return ev


def diff(seen: dict | None, now: dict) -> list[dict]:
    seen = seen or {}
    return [
        {"field": k, "label": SNAPSHOT_LABELS[k], "before": seen.get(k), "after": now[k]}
        for k in now
        if seen.get(k) != now[k]
    ]


# ------------------------------------------------------------------ Freigabe


def partner_address(partner: ErpPartner) -> str:
    lines = [partner.name, partner.name2, partner.name3]
    street = " ".join(x for x in (partner.street, partner.house_number) if x)
    city = " ".join(x for x in (partner.postal_code, partner.city) if x)
    if partner.district and city:
        city = f"{city} ({partner.district})"
    lines += [street, city]
    return "\n".join(x for x in lines if x)


def _term(db: Session, term_id: uuid.UUID | None) -> str | None:
    term = db.get(ErpPartnerTerm, term_id) if term_id else None
    return term.name if term else None


def order_for_proposal(db: Session, proposal_id: uuid.UUID) -> ErpPurchaseOrder | None:
    return db.execute(
        select(ErpPurchaseOrder).where(ErpPurchaseOrder.proposal_id == proposal_id)
    ).scalar()


def release(
    db: Session, user: User, proposal_id: uuid.UUID, seen: dict | None
) -> tuple[ErpPurchaseOrder, bool]:
    """Vorschlag freigeben → Bestellung. Gibt (Bestellung, neu angelegt) zurück.

    - bereits freigegeben: vorhandene Bestellung, keine zweite (Doppelklick, Wiederholung)
    - Bedarf entfallen: Vorschlag wird erledigt (`keep`), Fehler 409
    - Klärung nötig: Fehler 409 mit Gründen
    - seit der Anzeige geändert (`seen` ≠ jetzt): Fehler 409 mit Änderungsliste (`keep`)
    """
    stmt = select(ErpPurchaseProposal).where(ErpPurchaseProposal.id == proposal_id)
    if core._locking(db):
        stmt = stmt.with_for_update()
    proposal = db.execute(stmt).scalar()
    if proposal is None:
        raise PurchaseError("Bestellvorschlag nicht gefunden.", 404)
    if proposal.status == "released":
        order = order_for_proposal(db, proposal.id)
        if order is not None:
            return order, False
    if proposal.status != "open":
        raise PurchaseError("Der Vorschlag ist bereits erledigt – es besteht kein Bedarf mehr.")

    item = _lock_item(db, proposal.item_id)
    current = check_demand(db, item.id)
    if current is None:
        raise PurchaseError(
            "Der Bedarf ist inzwischen entfallen. Der Vorschlag wurde als erledigt geschlossen.",
            keep=True,
        )
    today = core.today_berlin()
    ev = evaluate(db, item, current, today)
    if ev.issues:
        raise PurchaseError(
            "Der Vorschlag muss erst geklärt werden: " + " ".join(ISSUES[i] for i in ev.issues),
            keep=True,
            issues=ev.issues,
        )
    now_snapshot = ev.snapshot()
    changes = diff(seen, now_snapshot)
    if changes:
        raise PurchaseError(
            "Seit der Anzeige hat sich etwas geändert. Bitte prüfen und erneut freigeben.",
            keep=True,
            changes=changes,
        )

    partner = db.get(ErpPartner, ev.supplier.partner_id)
    price = ev.price
    order = ErpPurchaseOrder(
        order_number=core.next_number(db, "BE", today.year),
        partner_id=partner.id,
        order_date=today,
        status="ordered",
        proposal_id=proposal.id,
        supplier_address=partner_address(partner),
        supplier_email=partner.email,
        delivery_address=ORG.get(db, DELIVERY_ADDRESS),
        payment_terms=_term(db, partner.payment_terms_id),
        shipping_terms=_term(db, partner.shipping_terms_id),
        payment_method=_term(db, partner.payment_method_id),
        created_by=user.id,
        # Formular (0.37.5, Nr. 70 B2): vorbelegt, wenn genau eines zur Wahl steht
        form_id=F.default_for(db, user, "purchase"),
    )
    db.add(order)
    db.flush()
    db.add(
        ErpPurchaseOrderLine(
            order_id=order.id,
            position=1,
            item_id=item.id,
            quantity=ev.quantity,
            unit_id=item.unit_id,
            unit_price=price.price,
            per_quantity=price.per_quantity,
            currency=price.currency,
            tax_mode=price.tax_mode,
            tax_rate=ev.tax_rate.rate,
            supplier_item_number=price.supplier_item_number or ev.supplier.supplier_item_number,
            expected_date=ev.expected_date,
            price_source="Lieferantenpreis",
            received_qty=ZERO,
            cancelled_qty=ZERO,
        )
    )
    order.released_at, order.released_by = utcnow(), user.id
    proposal.status = "released"
    proposal.partner_id = partner.id
    proposal.released_at = utcnow()
    proposal.released_by = user.id
    db.flush()  # eindeutige proposal_id: gleichzeitige Freigabe → IntegrityError beim Aufrufer
    audit.record(
        db,
        "erp.purchase.released",
        actor_id=user.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"order_number": order.order_number, "proposal_id": str(proposal.id)},
    )
    return order, True


# ------------------------------------------------------------------ Bestellstatus


def order_lines(db: Session, order_id: uuid.UUID, lock: bool = False) -> list[ErpPurchaseOrderLine]:
    stmt = (
        select(ErpPurchaseOrderLine)
        .where(ErpPurchaseOrderLine.order_id == order_id)
        .order_by(ErpPurchaseOrderLine.position)
    )
    if lock and core._locking(db):
        stmt = stmt.with_for_update()
    return list(db.execute(stmt).scalars())


def refresh_status(order: ErpPurchaseOrder, lines: list[ErpPurchaseOrderLine]) -> None:
    if any(line.open_qty > 0 for line in lines):
        received = any(line.received_qty > 0 for line in lines)
        order.status = "partial" if received else "ordered"
        order.closed_at = None
        order.closed_by = None
    elif any(line.cancelled_qty > 0 for line in lines):
        order.status = "closed"
    else:
        order.status = "received"


def lock_order(db: Session, order_id: uuid.UUID) -> ErpPurchaseOrder | None:
    stmt = select(ErpPurchaseOrder).where(ErpPurchaseOrder.id == order_id)
    if core._locking(db):
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def cancel_remainder(db: Session, user: User, order: ErpPurchaseOrder) -> list[uuid.UUID]:
    """Offene Restmengen stornieren: zählen danach nicht mehr als bestellt."""
    if order.status not in ACTIVE_ORDER_STATUSES:
        raise PurchaseError("Die Bestellung hat keine offene Restmenge.")
    lines = order_lines(db, order.id, lock=True)
    for line in lines:
        line.cancelled_qty += line.open_qty
    refresh_status(order, lines)
    order.closed_at = utcnow()
    order.closed_by = user.id
    audit.record(
        db,
        "erp.purchase.remainder_cancelled",
        actor_id=user.id,
        entity="erp_purchase_order",
        entity_id=order.id,
    )
    return [line.item_id for line in lines]


# ------------------------------------------------------------------ Wareneingang


@dataclass(frozen=True)
class ReceiptLine:
    order_line_id: uuid.UUID
    quantity: Decimal
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    #: Charge (0.30.0) – bei chargenpflichtigen Artikeln je Charge eine Zeile
    batch_id: uuid.UUID | None = None


def find_receipt(db: Session, user: User, key: str | None) -> ErpGoodsReceipt | None:
    if not key:
        return None
    return db.execute(
        select(ErpGoodsReceipt).where(
            ErpGoodsReceipt.posted_by == user.id, ErpGoodsReceipt.idempotency_key == key
        )
    ).scalar()


def _receipt_reason(db: Session) -> uuid.UUID | None:
    return db.execute(
        select(ErpStockReason.id).where(ErpStockReason.name == "Wareneingang")
    ).scalar()


def receive(  # noqa: PLR0913
    db: Session,
    user: User,
    order: ErpPurchaseOrder,
    *,
    delivery_date: date,
    delivery_note: str,
    lines: list[ReceiptLine],
    idempotency_key: str | None,
) -> ErpGoodsReceipt:
    """Wareneingang buchen: Lagerbeleg, gelieferte Menge und Bestellstatus in derselben
    Transaktion (kein COMMIT hier). Mehrmengen werden abgewiesen (erste Version)."""
    if order.status not in ACTIVE_ORDER_STATUSES:
        raise PurchaseError("Die Bestellung ist nicht mehr offen.")
    by_id = {line.id: line for line in order_lines(db, order.id, lock=True)}
    wanted: dict[uuid.UUID, Decimal] = {}
    for entry in lines:
        if entry.order_line_id not in by_id:
            raise PurchaseError("Die Position gehört nicht zu dieser Bestellung.", 422)
        if entry.quantity <= 0:
            raise PurchaseError("Mengen müssen größer als 0 sein.", 422)
        wanted[entry.order_line_id] = wanted.get(entry.order_line_id, ZERO) + entry.quantity
    if not wanted:
        raise PurchaseError("Bitte mindestens eine eingegangene Menge erfassen.", 422)
    for line_id, quantity in wanted.items():
        line = by_id[line_id]
        if quantity > line.open_qty:
            item = db.get(ErpItem, line.item_id)
            raise PurchaseError(
                f"Position {line.position} ({item.item_number}): Es sind nur noch "
                f"{core._plain(line.open_qty)} offen, erfasst sind {core._plain(quantity)}. "
                "Mehrmengen über die offene Bestellmenge hinaus können in dieser Version nicht "
                "gebucht werden – bitte nur die offene Menge buchen und die Mehrmenge mit der "
                "Einkaufsleitung klären.",
                422,
            )

    reference = f"{order.order_number} LS {delivery_note}"[:100]
    movement = core.post(
        db,
        user,
        movement_type="receipt",
        lines=[
            core.Line(
                by_id[e.order_line_id].item_id,
                e.warehouse_id,
                e.bin_id,
                e.quantity,
                batch_id=e.batch_id,
            )
            for e in lines
        ],
        booking_date=delivery_date,
        reason_id=_receipt_reason(db),
        reference=reference,
        note=None,
    )
    receipt = ErpGoodsReceipt(
        receipt_number=core.next_number(db, "WE", delivery_date.year),
        order_id=order.id,
        delivery_date=delivery_date,
        delivery_note=delivery_note,
        movement_id=movement.id,
        posted_by=user.id,
        idempotency_key=idempotency_key,
    )
    db.add(receipt)
    db.flush()
    for entry in lines:
        db.add(
            ErpGoodsReceiptLine(
                receipt_id=receipt.id,
                order_line_id=entry.order_line_id,
                quantity=entry.quantity,
                warehouse_id=entry.warehouse_id,
                bin_id=entry.bin_id,
                batch_id=entry.batch_id,
            )
        )
    for line_id, quantity in wanted.items():
        by_id[line_id].received_qty += quantity
    refresh_status(order, list(by_id.values()))
    db.flush()
    audit.record(
        db,
        "erp.purchase.received",
        actor_id=user.id,
        entity="erp_goods_receipt",
        entity_id=receipt.id,
        details={
            "receipt_number": receipt.receipt_number,
            "order_number": order.order_number,
            "status": order.status,
        },
    )
    return receipt


def reverse_receipt(db: Session, user: User, receipt: ErpGoodsReceipt) -> list[uuid.UUID]:
    """Wareneingang stornieren: Gegenbuchung im Lager, gelieferte Menge wieder offen."""
    if receipt.reversed_at is not None:
        raise PurchaseError("Dieser Wareneingang ist bereits storniert.")
    order = lock_order(db, receipt.order_id)
    lines = {line.id: line for line in order_lines(db, order.id, lock=True)}
    original = db.get(ErpStockMovement, receipt.movement_id)
    core.reverse(db, user, original)
    rows = db.execute(
        select(ErpGoodsReceiptLine).where(ErpGoodsReceiptLine.receipt_id == receipt.id)
    ).scalars()
    for row in rows:
        lines[row.order_line_id].received_qty -= row.quantity
    receipt.reversed_at = utcnow()
    receipt.reversed_by = user.id
    refresh_status(order, list(lines.values()))
    db.flush()
    audit.record(
        db,
        "erp.purchase.receipt_reversed",
        actor_id=user.id,
        entity="erp_goods_receipt",
        entity_id=receipt.id,
        details={"receipt_number": receipt.receipt_number},
    )
    return [line.item_id for line in lines.values()]


def receipt_for_movement(db: Session, movement_id: uuid.UUID) -> ErpGoodsReceipt | None:
    return db.execute(
        select(ErpGoodsReceipt).where(ErpGoodsReceipt.movement_id == movement_id)
    ).scalar()


# ------------------------------------------------------- Bestellung ohne Vorschlag (0.29.1)


@dataclass
class DraftLineIn:
    item_id: uuid.UUID
    quantity: Decimal
    #: leer = Preis aus den Lieferantenkonditionen
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    #: leer = Bestelldatum + Wiederbeschaffungszeit des Lieferanten
    expected_date: date | None = None


@dataclass
class DraftLine:
    """Berechnete Position eines Entwurfs mit Klärungsbedarf (sperrt) und Hinweisen."""

    item: ErpItem
    quantity: Decimal
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    currency: str | None = None
    tax_mode: str | None = None
    tax_rate: Decimal | None = None
    supplier_item_number: str | None = None
    expected_date: date | None = None
    price_source: str | None = None
    problems: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)


def price_draft_line(db: Session, partner_id: uuid.UUID, raw: DraftLineIn, day: date) -> DraftLine:
    """Preis aus der Staffel des Lieferanten vorschlagen (überschreibbar); Artikel ohne
    Zuordnung zum Lieferanten sind erlaubt, brauchen aber einen Preis von Hand."""
    item = db.get(ErpItem, raw.item_id)
    line = DraftLine(item=item, quantity=raw.quantity)
    if item.item_type == "supplied":
        # Beistellung (0.6.0, Nr. 64): kommt vom Kunden, wird nicht bestellt
        line.problems.append("Eine Beistellung stellt der Kunde bei; sie wird nicht bestellt.")
    if item.passive_on(day):
        line.problems.append("Der Artikel ist passiv.")
    rate = db.get(ErpTaxRate, item.tax_rate_id) if item.tax_rate_id else None
    if rate is None:
        line.problems.append("Am Artikel ist kein Steuersatz hinterlegt.")
    else:
        line.tax_rate = rate.rate
    assignment = next(
        (s for s in valid_suppliers(db, item.id, day) if s.partner_id == partner_id), None
    )
    if assignment is None:
        line.hints.append("Der Artikel ist diesem Lieferanten nicht zugeordnet.")
    else:
        line.supplier_item_number = assignment.supplier_item_number
    if raw.unit_price is not None:
        line.unit_price = raw.unit_price
        line.per_quantity = raw.per_quantity or Decimal(1)
        line.currency, line.tax_mode, line.price_source = "EUR", "net", "manuell"
    else:
        price, issue = choose_price(db, item.id, partner_id, raw.quantity, day)
        if price is None:
            line.problems.append(
                "Kein Lieferantenpreis für diese Menge – bitte Preis eintragen."
                if issue == "no_price"
                else ISSUES[issue]
            )
        else:
            line.unit_price, line.per_quantity = price.price, price.per_quantity
            line.currency, line.tax_mode = price.currency, price.tax_mode
            line.price_source = "Lieferantenpreis"
            line.supplier_item_number = price.supplier_item_number or line.supplier_item_number
    if raw.expected_date is not None:
        line.expected_date = raw.expected_date
    elif assignment is not None:
        line.expected_date = add_workdays(day, assignment.lead_time_days)
    else:
        line.problems.append("Bitte einen Liefertermin eintragen.")
    if line.expected_date is not None and line.expected_date < day:
        line.problems.append("Der Liefertermin liegt vor dem Bestelldatum.")
    return line


def draft_problems(db: Session, order: ErpPurchaseOrder) -> list[str]:
    """Was die Freigabe eines Entwurfs verhindert (leer = freigabefähig)."""
    partner = db.get(ErpPartner, order.partner_id)
    problems = []
    if partner is None or not partner.is_active or not partner.is_supplier:
        problems.append("Der Lieferant ist nicht (mehr) aktiv.")
    lines = order_lines(db, order.id)
    if not lines:
        problems.append("Die Bestellung enthält keine Position.")
    for line in lines:
        if line.unit_price is None or line.tax_rate is None or line.expected_date is None:
            problems.append(f"Pos. {line.position}: Preis, Steuersatz oder Liefertermin fehlt.")
    return problems


def release_draft(db: Session, user: User, order: ErpPurchaseOrder) -> list[uuid.UUID]:
    """Entwurf freigeben: Preise neu bewerten (Stichtag heute), Lieferanten- und
    Lieferadresse sowie Konditionen festschreiben. Gibt die Artikel zurück. Kein COMMIT."""
    if order.status != "draft":
        raise PurchaseError("Die Bestellung ist bereits freigegeben.")
    today = core.today_berlin()
    lines = order_lines(db, order.id, lock=True)
    for row in lines:
        raw = DraftLineIn(
            item_id=row.item_id,
            quantity=row.quantity,
            unit_price=row.unit_price if row.price_source == "manuell" else None,
            per_quantity=row.per_quantity if row.price_source == "manuell" else None,
            expected_date=row.expected_date,
        )
        priced = price_draft_line(db, order.partner_id, raw, today)
        if priced.problems:
            raise PurchaseError(f"Pos. {row.position}: " + " ".join(priced.problems), 422)
        apply_draft_line(row, priced)
    problems = draft_problems(db, order)
    if problems:
        raise PurchaseError(" ".join(problems), 422)
    partner = db.get(ErpPartner, order.partner_id)
    order.order_date = today
    order.status = "ordered"
    order.supplier_address = partner_address(partner)
    order.supplier_email = partner.email
    order.delivery_address = ORG.get(db, DELIVERY_ADDRESS)
    order.payment_terms = _term(db, partner.payment_terms_id)
    order.shipping_terms = _term(db, partner.shipping_terms_id)
    order.payment_method = _term(db, partner.payment_method_id)
    order.released_at, order.released_by = utcnow(), user.id
    order.version += 1
    audit.record(
        db,
        "erp.purchase.order_released",
        actor_id=user.id,
        entity="erp_purchase_order",
        entity_id=order.id,
        details={"order_number": order.order_number, "lines": len(lines)},
    )
    return [row.item_id for row in lines]


def apply_draft_line(row: ErpPurchaseOrderLine, line: DraftLine) -> None:
    row.unit_price, row.per_quantity = line.unit_price, line.per_quantity
    row.currency, row.tax_mode, row.tax_rate = line.currency, line.tax_mode, line.tax_rate
    row.supplier_item_number, row.expected_date = line.supplier_item_number, line.expected_date
    row.price_source = line.price_source
