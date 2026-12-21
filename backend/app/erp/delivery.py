"""Lieferschein und Warenausgang mit Chargen (0.35.0, Nr. 60 L1–L8, CH-VK-001..003).

Ein Lieferschein entsteht aus einem bestätigten Kundenauftrag (Teillieferungen, je Position
höchstens die offene Menge) oder ohne Auftrag (Nr. 60 L1, a). Der Entwurf lässt sich als
Packzettel drucken (L4); erst das Buchen nimmt die Ware vom Lager – mit Lagerplatz und Charge je
Entnahme, nur aus freigegebenen Chargen (L3). Ein gebuchter Lieferschein ist unveränderlich;
das Storno bucht auf dieselben Plätze und Chargen zurück (L7).

Offene Menge einer Auftragsposition = bestellt − gebucht geliefert + zurückgegeben mit „Ersatz
liefern“ (Retoure, 0.36.1) − gestrichen („Rest streichen“, L2). Diese Menge ist zugleich der
Bedarf in der Planung.

Seit 0.7.0 (Nr. 88) trägt jede Artikelposition ihren Auftrag selbst (``sales_order_id``), damit
ein Sammellieferschein Positionen mehrerer Aufträge eines Kunden enthalten kann. Lieferscheine
aus Aufträgen schlagen je Position höchstens den freien Bestand in den sichtbaren Lagern vor;
der Rest bleibt offen.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.erp import batches as B
from app.erp import forms as F
from app.erp import items as IT
from app.erp import production as PR
from app.erp import sales as S
from app.erp import stock as core
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpDeliveryNote,
    ErpDeliveryNoteLine,
    ErpDeliveryNotePick,
    ErpInvoiceDelivery,
    ErpItem,
    ErpPartner,
    ErpPartnerAddress,
    ErpPartnerContact,
    ErpPartnerTerm,
    ErpReturn,
    ErpReturnLine,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesOrderLineClosure,
    ErpStockBalance,
    ErpStockMovement,
    ErpUnit,
    ErpWarehouse,
)
from app.models import User, utcnow

ZERO = Decimal(0)
NUMBER_CODE = "LS"
STATUS_LABELS = {"draft": "Entwurf", "posted": "Gebucht", "cancelled": "Storniert"}


class DeliveryError(ValueError):
    """Fachlicher Fehler; `status` ist der HTTP-Status für die Schnittstelle."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


# ===================================================================== Lesen


def lines(db: Session, delivery_id: uuid.UUID) -> list[ErpDeliveryNoteLine]:
    return list(
        db.execute(
            select(ErpDeliveryNoteLine)
            .where(ErpDeliveryNoteLine.delivery_id == delivery_id)
            .order_by(ErpDeliveryNoteLine.position)
        ).scalars()
    )


def picks(db: Session, line_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ErpDeliveryNotePick]]:
    out: dict[uuid.UUID, list[ErpDeliveryNotePick]] = {i: [] for i in line_ids}
    if not line_ids:
        return out
    rows = db.execute(
        select(ErpDeliveryNotePick)
        .where(ErpDeliveryNotePick.line_id.in_(line_ids))
        .order_by(ErpDeliveryNotePick.quantity.desc(), ErpDeliveryNotePick.id)
    ).scalars()
    for row in rows:
        out[row.line_id].append(row)
    return out


def note_for_movement(db: Session, movement_id: uuid.UUID) -> ErpDeliveryNote | None:
    """Lieferschein zu einem Buchungsbeleg (Warenausgang oder dessen Storno)."""
    return db.execute(
        select(ErpDeliveryNote).where(
            (ErpDeliveryNote.movement_id == movement_id)
            | (ErpDeliveryNote.reversal_movement_id == movement_id)
        )
    ).scalar()


def notes_with_order(order_ids: list[uuid.UUID]):  # noqa: ANN201
    """Unterabfrage: Lieferscheine, die (über den Kopf oder eine Position) zu den Aufträgen
    gehören – auch Sammellieferscheine."""
    by_line = select(ErpDeliveryNoteLine.delivery_id).where(
        ErpDeliveryNoteLine.sales_order_id.in_(order_ids)
    )
    return select(ErpDeliveryNote.id).where(
        ErpDeliveryNote.sales_order_id.in_(order_ids) | ErpDeliveryNote.id.in_(by_line)
    )


def notes_of_order(db: Session, order_id: uuid.UUID) -> list[ErpDeliveryNote]:
    return list(
        db.execute(
            select(ErpDeliveryNote)
            .where(ErpDeliveryNote.id.in_(notes_with_order([order_id])))
            .order_by(ErpDeliveryNote.delivery_number)
        ).scalars()
    )


def note_orders(db: Session, note: ErpDeliveryNote) -> list[uuid.UUID]:
    """Aufträge eines Lieferscheins: der Auftrag im Kopf bzw. die der Positionen
    (Sammellieferschein), sortiert (feste Sperrreihenfolge)."""
    ids = set(
        db.execute(
            select(ErpDeliveryNoteLine.sales_order_id).where(
                ErpDeliveryNoteLine.delivery_id == note.id,
                ErpDeliveryNoteLine.sales_order_id.is_not(None),
            )
        ).scalars()
    )
    if note.sales_order_id:
        ids.add(note.sales_order_id)
    return sorted(ids, key=str)


def order_bound(note: ErpDeliveryNote) -> bool:
    """Lieferschein zu einem Auftrag oder Sammellieferschein (Artikel nur aus Aufträgen)."""
    return note.sales_order_id is not None or note.collective


# ===================================================================== Auftrag: offene Mengen


def delivered(
    db: Session, order_ids: list[uuid.UUID]
) -> dict[tuple[uuid.UUID, uuid.UUID], Decimal]:
    """Gelieferte Menge je (Auftrag, Positionsschlüssel), die als erledigt zählt: gebucht
    geliefert abzüglich Retouren mit „Ersatz liefern“ (diese Menge ist wieder offen)."""
    out = shipped(db, order_ids)
    for key, (_, replaced) in returned(db, order_ids).items():
        out[key] = out.get(key, ZERO) - replaced
    return out


def returned(
    db: Session, order_ids: list[uuid.UUID]
) -> dict[tuple[uuid.UUID, uuid.UUID], tuple[Decimal, Decimal]]:
    """Retouren je (Auftrag, Positionsschlüssel): (zurückgegeben gesamt, davon mit Ersatz)."""
    if not order_ids:
        return {}
    rows = db.execute(
        select(
            ErpReturn.sales_order_id,
            ErpReturnLine.order_line_key,
            ErpReturn.replacement,
            func.sum(ErpReturnLine.quantity),
        )
        .join(ErpReturn, ErpReturn.id == ErpReturnLine.return_id)
        .where(
            ErpReturn.sales_order_id.in_(order_ids),
            ErpReturn.status != "cancelled",
            ErpReturnLine.order_line_key.is_not(None),
        )
        .group_by(ErpReturn.sales_order_id, ErpReturnLine.order_line_key, ErpReturn.replacement)
    ).all()
    out: dict[tuple[uuid.UUID, uuid.UUID], tuple[Decimal, Decimal]] = {}
    for order_id, key, replacement, quantity in rows:
        total, replaced = out.get((order_id, key), (ZERO, ZERO))
        quantity = Decimal(quantity or 0)
        out[(order_id, key)] = (total + quantity, replaced + (quantity if replacement else ZERO))
    return out


def shipped(db: Session, order_ids: list[uuid.UUID]) -> dict[tuple[uuid.UUID, uuid.UUID], Decimal]:
    """Gebucht gelieferte Menge je (Auftrag, Positionsschlüssel) – ohne Retouren."""
    if not order_ids:
        return {}
    rows = db.execute(
        select(
            ErpDeliveryNoteLine.sales_order_id,
            ErpDeliveryNoteLine.order_line_key,
            func.sum(ErpDeliveryNoteLine.quantity),
        )
        .join(ErpDeliveryNote, ErpDeliveryNote.id == ErpDeliveryNoteLine.delivery_id)
        .where(
            ErpDeliveryNoteLine.sales_order_id.in_(order_ids),
            ErpDeliveryNote.status == "posted",
            ErpDeliveryNoteLine.order_line_key.is_not(None),
        )
        .group_by(ErpDeliveryNoteLine.sales_order_id, ErpDeliveryNoteLine.order_line_key)
    ).all()
    return {(o, k): Decimal(q or 0) for o, k, q in rows}


def closures(
    db: Session, order_ids: list[uuid.UUID]
) -> dict[tuple[uuid.UUID, uuid.UUID], ErpSalesOrderLineClosure]:
    if not order_ids:
        return {}
    rows = db.execute(
        select(ErpSalesOrderLineClosure).where(ErpSalesOrderLineClosure.order_id.in_(order_ids))
    ).scalars()
    return {(r.order_id, r.line_key): r for r in rows}


def fulfilled(
    db: Session, order_ids: list[uuid.UUID]
) -> dict[tuple[uuid.UUID, uuid.UUID], Decimal]:
    """Geliefert + gestrichen je Position – mindert den Bedarf in der Planung."""
    out = dict(delivered(db, order_ids))
    for key, closure in closures(db, order_ids).items():
        out[key] = out.get(key, ZERO) + closure.quantity
    return out


@dataclass
class LineState:
    line: ErpSalesOrderLine
    ordered: Decimal
    #: gebucht geliefert (ohne Abzug von Retouren)
    delivered: Decimal
    closed: Decimal
    closure: ErpSalesOrderLineClosure | None
    #: zurückgegeben (Retouren) und davon mit „Ersatz liefern“ – wieder offen
    returned: Decimal = ZERO
    replaced: Decimal = ZERO

    @property
    def open(self) -> Decimal:
        return max(self.ordered - self.delivered + self.replaced - self.closed, ZERO)


def order_lines(db: Session, order_id: uuid.UUID) -> list[ErpSalesOrderLine]:
    return list(
        db.execute(
            select(ErpSalesOrderLine)
            .where(ErpSalesOrderLine.order_id == order_id)
            .order_by(ErpSalesOrderLine.position)
        ).scalars()
    )


def order_state(db: Session, order: ErpSalesOrder) -> list[LineState]:
    """Je Artikelposition: bestellt, geliefert, zurückgegeben, gestrichen, offen."""
    done = shipped(db, [order.id])
    back = returned(db, [order.id])
    closed = closures(db, [order.id])
    out = []
    for row in order_lines(db, order.id):
        if row.kind != "item" or row.item_id is None:
            continue
        closure = closed.get((order.id, row.line_key))
        out.append(
            LineState(
                line=row,
                ordered=row.quantity or ZERO,
                delivered=done.get((order.id, row.line_key), ZERO),
                closed=closure.quantity if closure else ZERO,
                closure=closure,
                returned=back.get((order.id, row.line_key), (ZERO, ZERO))[0],
                replaced=back.get((order.id, row.line_key), (ZERO, ZERO))[1],
            )
        )
    return out


def delivery_status(states: list[LineState]) -> str:
    """none = noch nichts geliefert, partial = teilweise, complete = nichts mehr offen."""
    if not states or not any(s.delivered > 0 for s in states):
        return "none"
    return "complete" if all(s.open <= 0 for s in states) else "partial"


def has_posted(db: Session, order_id: uuid.UUID) -> bool:
    return (
        db.execute(
            select(ErpDeliveryNote.id).where(
                ErpDeliveryNote.id.in_(notes_with_order([order_id])),
                ErpDeliveryNote.status == "posted",
            )
        ).first()
        is not None
    )


def _audit_order(db: Session, user: User, order: ErpSalesOrder, action: str, **details) -> None:
    audit.record(
        db,
        action,
        actor_id=user.id,
        entity="erp_sales_order",
        entity_id=order.id,
        details={"order_number": order.order_number, **details},
    )


def close_rest(
    db: Session, user: User, order: ErpSalesOrder, line_key: uuid.UUID, reason: str
) -> None:
    """„Rest streichen“: Die offene Menge ist danach weder Bedarf noch lieferbar (L2)."""
    if order.status != "confirmed":
        raise DeliveryError("Restmengen lassen sich nur bei bestätigten Aufträgen streichen.")
    state = next((s for s in order_state(db, order) if s.line.line_key == line_key), None)
    if state is None:
        raise DeliveryError("Position nicht gefunden.", 404)
    if state.closure is not None:
        raise DeliveryError("Der Rest dieser Position ist bereits gestrichen.")
    if state.open <= 0:
        raise DeliveryError("Diese Position hat keine offene Menge.")
    db.add(
        ErpSalesOrderLineClosure(
            order_id=order.id,
            line_key=line_key,
            quantity=state.open,
            reason=reason,
            closed_by=user.id,
        )
    )
    order.version += 1
    _audit_order(
        db,
        user,
        order,
        "erp.order.rest_closed",
        position=state.line.position,
        quantity=core.num(state.open),
    )


def reopen_rest(db: Session, user: User, order: ErpSalesOrder, line_key: uuid.UUID) -> None:
    if order.status != "confirmed":
        raise DeliveryError("Nur bei bestätigten Aufträgen möglich.")
    closure = closures(db, [order.id]).get((order.id, line_key))
    if closure is None:
        raise DeliveryError("Der Rest dieser Position ist nicht gestrichen.", 404)
    db.delete(closure)
    order.version += 1
    _audit_order(db, user, order, "erp.order.rest_reopened")


# ===================================================================== Entnahmeplätze


@dataclass
class Place:
    """Freier, lieferbarer Bestand auf einem Platz (je Charge)."""

    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    free: Decimal


def _usable_warehouses(db: Session) -> dict[uuid.UUID, ErpWarehouse]:
    return {
        w.id: w
        for w in db.execute(select(ErpWarehouse)).scalars()
        if w.is_active and w.kind not in core.BLOCKED_KINDS
    }


def places(db: Session, item: ErpItem, allowed: set[uuid.UUID] | None) -> list[Place]:
    """Plätze in der Reihenfolge der Entnahmestrategie des Artikels (FIFO/FEFO, L3): nur
    freigegebene Chargen, keine Sperr-/Ausschusslager, ohne Reservierungen für die Fertigung."""
    usable = _usable_warehouses(db)
    if item.lot_managed:
        rows = [
            (batch, balance)
            for batch, balance in B.suggest(db, item, None, allowed)
            if batch.quality_status in core.USABLE_BATCH
        ]
    else:
        stmt = select(ErpStockBalance).where(
            ErpStockBalance.item_id == item.id,
            ErpStockBalance.batch_id.is_(None),
            ErpStockBalance.quantity > 0,
        )
        if allowed is not None:
            stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed or [uuid.UUID(int=0)]))
        rows = [(None, b) for b in db.execute(stmt.order_by(ErpStockBalance.bin_id)).scalars()]
    out = []
    for batch, balance in rows:
        if balance.warehouse_id not in usable:
            continue
        batch_id = batch.id if batch else None
        free = balance.quantity - PR.reserved(db, item.id, balance.bin_id, batch_id)
        if free > 0:
            out.append(Place(balance.warehouse_id, balance.bin_id, batch_id, free))
    return out


def suggest(
    db: Session, item: ErpItem, quantity: Decimal, allowed: set[uuid.UUID] | None
) -> list[Place]:
    """Entnahmevorschlag für eine Menge; reicht der Bestand nicht, bleibt ein Rest offen."""
    rest, out = quantity, []
    for place in places(db, item, allowed):
        if rest <= 0:
            break
        take = min(rest, place.free)
        out.append(Place(place.warehouse_id, place.bin_id, place.batch_id, take))
        rest -= take
    return out


class Allocator:
    """Entnahmevorschläge für mehrere Positionen eines Lieferscheins: was eine Position nimmt,
    steht der nächsten nicht mehr zur Verfügung (auch bei gleichem Artikel)."""

    def __init__(self, db: Session, allowed: set[uuid.UUID] | None) -> None:
        self.db = db
        self.allowed = allowed
        self._places: dict[uuid.UUID, list[Place]] = {}

    def free(self, item: ErpItem) -> Decimal:
        if item.id not in self._places:
            self._places[item.id] = places(self.db, item, self.allowed)
        return sum((p.free for p in self._places[item.id]), ZERO)

    def take(self, item: ErpItem, quantity: Decimal) -> list[Place]:
        self.free(item)
        rest, out = quantity, []
        for place in self._places[item.id]:
            if rest <= 0:
                break
            take = min(rest, place.free)
            if take <= 0:
                continue
            out.append(Place(place.warehouse_id, place.bin_id, place.batch_id, take))
            place.free -= take
            rest -= take
        return out


# ===================================================================== Anlegen und Ändern


def _number(db: Session) -> str:
    return core.next_number(db, NUMBER_CODE, core.today_berlin().year)


def _item_name(item: ErpItem) -> str:
    return f"{item.name1} {item.name2}".strip() if item.name2 else item.name1


def _fill_picks(
    db: Session, line: ErpDeliveryNoteLine, item: ErpItem, allowed: set[uuid.UUID] | None
) -> None:
    if not item.stock_managed or not line.quantity:
        return
    for place in suggest(db, item, line.quantity, allowed):
        db.add(
            ErpDeliveryNotePick(
                line_id=line.id,
                warehouse_id=place.warehouse_id,
                bin_id=place.bin_id,
                batch_id=place.batch_id,
                quantity=place.free,
            )
        )


def _audit(db: Session, user: User, note: ErpDeliveryNote, action: str, **details) -> None:
    audit.record(
        db,
        action,
        actor_id=user.id,
        entity="erp_delivery_note",
        entity_id=note.id,
        details={"delivery_number": note.delivery_number, **details},
    )


def _customer(db: Session, partner_id: uuid.UUID) -> ErpPartner:
    partner = db.get(ErpPartner, partner_id)
    if partner is None or not partner.is_customer:
        raise DeliveryError("Bitte einen Kunden wählen.", 422)
    return partner


def _default(db: Session, model, partner_id: uuid.UUID, flag: str):  # noqa: ANN001, ANN202
    return db.execute(
        select(model.id).where(
            model.partner_id == partner_id,
            getattr(model, flag).is_(True),
            model.is_active.is_(True),
        )
    ).scalar()


def _order_line(
    db: Session,
    note: ErpDeliveryNote,
    position: int,
    state: "LineState",
    stock: Allocator,
    alloc: Allocator,
) -> ErpDeliveryNoteLine | None:
    """Lieferscheinposition aus einer offenen Auftragsposition: höchstens der freie Bestand in
    allen lieferbaren Lagern (Nr. 88) – auch wenn die Person (z. B. die Auftragsbearbeitung)
    diese Lager nicht sieht; ohne Bestand keine Position (der Rest bleibt offen). Entnahmen
    werden nur in den sichtbaren Lagern vorgeschlagen."""
    row = state.line
    item = db.get(ErpItem, row.item_id)
    if item.stock_managed:
        quantity = sum((p.free for p in stock.take(item, state.open)), ZERO)
        if quantity <= 0:
            return None
        taken = alloc.take(item, quantity)
    else:
        taken, quantity = [], state.open
    line = ErpDeliveryNoteLine(
        delivery_id=note.id,
        position=position,
        kind="item",
        item_id=item.id,
        item_number=item.item_number,
        customer_item_number=row.customer_item_number,
        description=row.description or _item_name(item),
        quantity=quantity,
        unit_id=item.unit_id,
        unit_code=_unit_code(db, item.unit_id),
        order_line_key=row.line_key,
        order_position=row.position,
        sales_order_id=row.order_id,
    )
    db.add(line)
    db.flush()
    for place in taken:
        db.add(
            ErpDeliveryNotePick(
                line_id=line.id,
                warehouse_id=place.warehouse_id,
                bin_id=place.bin_id,
                batch_id=place.batch_id,
                quantity=place.free,
            )
        )
    return line


NO_STOCK = "Für die offenen Positionen ist kein freier Bestand in den lieferbaren Lagern."


def create_from_order(
    db: Session, user: User, order: ErpSalesOrder, allowed: set[uuid.UUID] | None
) -> ErpDeliveryNote:
    """Neuer Entwurf mit den offenen Artikelpositionen – je Position höchstens der freie Bestand
    in den lieferbaren Lagern (Nr. 88); Entnahmen nach FIFO/FEFO aus den für die Person
    sichtbaren Lagern vorgeschlagen (von Hand änderbar). Positionen ohne Bestand bleiben offen."""
    _check_order(order)
    open_lines = [s for s in order_state(db, order) if s.open > 0]
    if not open_lines:
        raise DeliveryError("Der Auftrag hat keine offenen Mengen mehr.")
    note = ErpDeliveryNote(
        delivery_number=_number(db),
        status="draft",
        partner_id=order.partner_id,
        sales_order_id=order.id,
        contact_id=order.contact_id,
        form_id=F.carry(db, user, "delivery", order.form_id),
        delivery_address_id=order.delivery_address_id,
        delivery_date=core.today_berlin(),
        customer_order_ref=order.customer_order_ref,
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(note)
    db.flush()
    stock, alloc = Allocator(db, None), Allocator(db, allowed)
    position = 0
    for state in open_lines:
        if _order_line(db, note, position + 1, state, stock, alloc) is not None:
            position += 1
    if not position:
        raise DeliveryError(NO_STOCK, 422)
    _audit(db, user, note, "erp.delivery.created", order_number=order.order_number)
    return note


@dataclass
class CollectiveGroup:
    """Offene Aufträge eines Kunden mit derselben Lieferanschrift."""

    delivery_address_id: uuid.UUID | None
    orders: list[ErpSalesOrder]


def collective_groups(db: Session, partner_id: uuid.UUID) -> list[CollectiveGroup]:
    """Bestätigte Aufträge des Kunden mit offenen Mengen, nach Lieferanschrift gruppiert."""
    orders = db.execute(
        select(ErpSalesOrder)
        .where(
            ErpSalesOrder.partner_id == partner_id,
            ErpSalesOrder.status == "confirmed",
            ErpSalesOrder.delivered_on.is_(None),
        )
        .order_by(ErpSalesOrder.order_number)
    ).scalars()
    groups: dict[uuid.UUID | None, CollectiveGroup] = {}
    for order in orders:
        if not any(s.open > 0 for s in order_state(db, order)):
            continue
        key = order.delivery_address_id
        groups.setdefault(key, CollectiveGroup(key, [])).orders.append(order)
    return list(groups.values())


def create_collective(
    db: Session,
    user: User,
    partner_id: uuid.UUID,
    order_ids: list[uuid.UUID],
    allowed: set[uuid.UUID] | None,
) -> ErpDeliveryNote:
    """Sammellieferschein (Nr. 88): offene Positionen mehrerer bestätigter Aufträge eines Kunden
    mit derselben Lieferanschrift, je Auftrag eine Textzeile, je Position höchstens der freie
    Bestand. Positionen ohne Bestand und Aufträge ohne lieferbare Position entfallen."""
    partner = _customer(db, partner_id)
    if not partner.is_active:
        raise DeliveryError("Der Kunde ist nicht aktiv.", 422)
    if not order_ids:
        raise DeliveryError("Bitte mindestens einen Auftrag wählen.", 422)
    if len(set(order_ids)) != len(order_ids):
        raise DeliveryError("Ein Auftrag ist doppelt gewählt.", 422)
    orders = []
    for order_id in sorted(set(order_ids), key=str):
        order = db.execute(
            select(ErpSalesOrder).where(ErpSalesOrder.id == order_id)
        ).scalar_one_or_none()
        if order is None or order.partner_id != partner.id:
            raise DeliveryError("Der Auftrag gehört nicht zu diesem Kunden.", 422)
        _check_order(order)
        orders.append(order)
    orders.sort(key=lambda o: o.order_number)
    if len({o.delivery_address_id for o in orders}) > 1:
        raise DeliveryError(
            "Die Aufträge haben verschiedene Lieferanschriften – ein Sammellieferschein gilt "
            "nur für eine Lieferanschrift.",
            422,
        )
    contacts = {o.contact_id for o in orders}
    refs = {o.customer_order_ref for o in orders}
    note = ErpDeliveryNote(
        delivery_number=_number(db),
        status="draft",
        partner_id=partner.id,
        collective=True,
        contact_id=(
            contacts.pop()
            if len(contacts) == 1
            else _default(db, ErpPartnerContact, partner.id, "is_primary")
        ),
        form_id=F.default_for(db, user, "delivery"),
        delivery_address_id=orders[0].delivery_address_id,
        delivery_date=core.today_berlin(),
        customer_order_ref=refs.pop() if len(refs) == 1 else None,
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(note)
    db.flush()
    stock, alloc = Allocator(db, None), Allocator(db, allowed)
    position, items, used = 0, 0, []
    for order in orders:
        states = [s for s in order_state(db, order) if s.open > 0]
        title = ErpDeliveryNoteLine(
            delivery_id=note.id,
            position=position + 1,
            kind="text",
            description=_order_title(order),
        )
        db.add(title)
        db.flush()
        count = 0
        for state in states:
            if _order_line(db, note, position + 2 + count, state, stock, alloc) is not None:
                count += 1
        if count:
            position += 1 + count
            items += count
            used.append(order.order_number)
        else:
            db.delete(title)
            db.flush()
    if not items:
        raise DeliveryError(NO_STOCK, 422)
    _audit(db, user, note, "erp.delivery.created", collective=True, orders=len(used))
    return note


def _order_title(order: ErpSalesOrder) -> str:
    text = f"Auftrag {order.order_number} vom {order.order_date.strftime('%d.%m.%Y')}"
    if order.customer_order_ref:
        text += f" · Ihre Bestellung {order.customer_order_ref}"
    return text


def create_free(db: Session, user: User, partner_id: uuid.UUID) -> ErpDeliveryNote:
    """Lieferschein ohne Auftrag (Nr. 60 L1, a): Kunde, Lieferanschrift, Positionen von Hand."""
    partner = _customer(db, partner_id)
    if not partner.is_active:
        raise DeliveryError("Der Kunde ist nicht aktiv.", 422)
    note = ErpDeliveryNote(
        delivery_number=_number(db),
        status="draft",
        partner_id=partner.id,
        contact_id=_default(db, ErpPartnerContact, partner.id, "is_primary"),
        form_id=F.default_for(db, user, "delivery"),
        delivery_address_id=_default(db, ErpPartnerAddress, partner.id, "is_default"),
        delivery_date=core.today_berlin(),
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(note)
    db.flush()
    _audit(db, user, note, "erp.delivery.created")
    return note


def _unit_code(db: Session, unit_id: uuid.UUID | None) -> str | None:
    unit = db.get(ErpUnit, unit_id) if unit_id else None
    return unit.code if unit else None


def _check_order(order: ErpSalesOrder) -> None:
    if order.status == "draft":
        raise DeliveryError(
            "Der Auftrag ist in Änderung – bitte zuerst bestätigen oder die Änderung verwerfen."
            if order.revision > 0
            else "Der Auftrag ist noch nicht bestätigt."
        )
    if order.status == "cancelled":
        raise DeliveryError("Der Auftrag ist storniert.")
    if order.delivered_on is not None:
        raise DeliveryError(
            "Der Auftrag ist als geliefert gekennzeichnet – bitte zuerst zurücknehmen."
        )


@dataclass
class PickData:
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    quantity: Decimal


@dataclass
class LineData:
    kind: str
    description: str = ""
    item_id: uuid.UUID | None = None
    quantity: Decimal | None = None
    order_line_key: uuid.UUID | None = None
    #: vorhandene Position (Entnahmen bleiben erhalten, wenn ``picks`` None ist)
    id: uuid.UUID | None = None
    picks: list[PickData] | None = None


@dataclass
class NoteData:
    contact_id: uuid.UUID | None
    delivery_address_id: uuid.UUID | None
    delivery_date: date
    customer_order_ref: str | None
    packages: int | None
    weight_kg: Decimal | None
    header_text: str | None
    footer_text: str | None
    note: str | None
    lines: list[LineData] = field(default_factory=list)


def _check_head(db: Session, note: ErpDeliveryNote, data: NoteData) -> None:
    if data.contact_id is not None:
        contact = db.get(ErpPartnerContact, data.contact_id)
        if contact is None or contact.partner_id != note.partner_id:
            raise DeliveryError("Der Ansprechpartner gehört nicht zu diesem Kunden.", 422)
    if data.delivery_address_id is not None:
        address = db.get(ErpPartnerAddress, data.delivery_address_id)
        if address is None or address.partner_id != note.partner_id:
            raise DeliveryError("Die Lieferanschrift gehört nicht zu diesem Kunden.", 422)
        if not address.is_active and note.delivery_address_id != address.id:
            raise DeliveryError("Die Lieferanschrift ist nicht mehr aktiv.", 422)
    if data.delivery_date > core.today_berlin():
        raise DeliveryError("Das Lieferdatum darf nicht in der Zukunft liegen.", 422)


def update(
    db: Session,
    user: User,
    note: ErpDeliveryNote,
    data: NoteData,
    allowed: set[uuid.UUID] | None,
) -> None:
    """Entwurf speichern (Kopf und Positionen). Entnahmen vorhandener Positionen bleiben, wenn
    keine neuen mitgeschickt werden; neue Artikelpositionen erhalten einen Vorschlag."""
    if note.status != "draft":
        raise DeliveryError("Ein gebuchter Lieferschein ist unveränderlich.")
    _check_head(db, note, data)
    bound = order_bound(note)
    states = {
        s.line.line_key: s
        for order_id in note_orders(db, note)
        for s in order_state(db, db.get(ErpSalesOrder, order_id))
    }
    old = {row.id: row for row in lines(db, note.id)}
    old_picks = picks(db, list(old))
    keys: set[uuid.UUID] = set()
    prepared = []
    for raw in data.lines:
        if raw.kind == "text":
            if not (raw.description or "").strip():
                raise DeliveryError("Eine Textposition braucht einen Text.", 422)
            prepared.append((raw, None, None))
            continue
        if bound:
            if raw.order_line_key is None or raw.order_line_key not in states:
                raise DeliveryError(
                    "Bei einem Sammellieferschein stammen alle Artikelpositionen aus den Aufträgen."
                    if note.collective
                    else "Bei einem Lieferschein zum Auftrag stammen alle Artikelpositionen aus "
                    "dem Auftrag.",
                    422,
                )
            if raw.order_line_key in keys:
                raise DeliveryError("Eine Auftragsposition steht doppelt im Lieferschein.", 422)
            keys.add(raw.order_line_key)
            state = states[raw.order_line_key]
            item = db.get(ErpItem, state.line.item_id)
        else:
            if raw.order_line_key is not None:
                raise DeliveryError("Dieser Lieferschein gehört zu keinem Auftrag.", 422)
            item = db.get(ErpItem, raw.item_id) if raw.item_id else None
            if item is None:
                raise DeliveryError("Artikel nicht gefunden.", 422)
            if item.item_type == "supplied":
                raise DeliveryError(
                    f"{item.item_number} ist eine Beistellung des Kunden. Auf den Lieferschein "
                    "kommt der gefertigte Artikel.",
                    422,
                )
            if item.is_passive and not any(r.item_id == item.id for r in old.values()):
                raise DeliveryError(f"Der Artikel {item.item_number} ist passiv.", 422)
            state = None
        if raw.quantity is None or raw.quantity <= 0:
            raise DeliveryError(f"Bitte für {item.item_number} eine Menge größer 0 angeben.", 422)
        prepared.append((raw, item, state))

    for row in old.values():
        db.delete(row)
    db.flush()
    for position, (raw, item, state) in enumerate(prepared, start=1):
        if item is None:
            db.add(
                ErpDeliveryNoteLine(
                    delivery_id=note.id,
                    position=position,
                    kind="text",
                    description=(raw.description or "").strip(),
                )
            )
            continue
        line = ErpDeliveryNoteLine(
            delivery_id=note.id,
            position=position,
            kind="item",
            item_id=item.id,
            item_number=item.item_number,
            description=(raw.description or "").strip() or _item_name(item),
            quantity=raw.quantity,
            unit_id=item.unit_id,
            unit_code=_unit_code(db, item.unit_id),
            order_line_key=state.line.line_key if state else None,
            order_position=state.line.position if state else None,
            sales_order_id=state.line.order_id if state else None,
            customer_item_number=(
                state.line.customer_item_number
                if state
                else IT.customer_numbers(db, note.partner_id, {item.id}).get(item.id)
            ),
        )
        db.add(line)
        db.flush()
        previous = old.get(raw.id) if raw.id else None
        if raw.picks is not None:
            _write_picks(db, line, item, raw.picks, allowed)
        elif previous is not None and previous.item_id == item.id:
            for p in old_picks.get(previous.id, []):
                db.add(
                    ErpDeliveryNotePick(
                        line_id=line.id,
                        warehouse_id=p.warehouse_id,
                        bin_id=p.bin_id,
                        batch_id=p.batch_id,
                        quantity=p.quantity,
                    )
                )
        else:
            _fill_picks(db, line, item, allowed)
    for key in ("contact_id", "delivery_address_id", "delivery_date", "customer_order_ref"):
        setattr(note, key, getattr(data, key))
    for key in ("packages", "weight_kg", "header_text", "footer_text", "note"):
        setattr(note, key, getattr(data, key))
    note.version += 1
    note.updated_by = user.id
    _audit(db, user, note, "erp.delivery.updated", lines=len(prepared))


def _write_picks(
    db: Session,
    line: ErpDeliveryNoteLine,
    item: ErpItem,
    data: list[PickData],
    allowed: set[uuid.UUID] | None,
) -> None:
    if data and not item.stock_managed:
        raise DeliveryError(f"{item.item_number} wird nicht im Lager geführt.", 422)
    usable = _usable_warehouses(db)
    for p in data:
        if p.quantity <= 0:
            raise DeliveryError("Entnahmemengen müssen größer 0 sein.", 422)
        bin_ = db.get(ErpBin, p.bin_id)
        if bin_ is None:
            raise DeliveryError("Lagerplatz nicht gefunden.", 422)
        if allowed is not None and bin_.warehouse_id not in allowed:
            raise DeliveryError("Der Lagerplatz liegt in einem fremden Lager.", 403)
        if bin_.warehouse_id not in usable:
            raise DeliveryError(
                "Aus Sperr- und Ausschusslagern und inaktiven Lagern wird nicht geliefert.", 422
            )
        if item.lot_managed and p.batch_id is None:
            raise DeliveryError(
                f"{item.item_number} ist chargenpflichtig – bitte eine Charge angeben.", 422
            )
        if p.batch_id is not None:
            batch = db.get(ErpBatch, p.batch_id)
            if batch is None or batch.item_id != item.id:
                raise DeliveryError("Die Charge gehört nicht zu diesem Artikel.", 422)
            if not item.lot_managed:
                raise DeliveryError(f"{item.item_number} ist nicht chargenpflichtig.", 422)
        db.add(
            ErpDeliveryNotePick(
                line_id=line.id,
                warehouse_id=bin_.warehouse_id,
                bin_id=bin_.id,
                batch_id=p.batch_id,
                quantity=p.quantity,
            )
        )


def set_picks(
    db: Session,
    user: User,
    note: ErpDeliveryNote,
    data: dict[uuid.UUID, list[PickData]],
    allowed: set[uuid.UUID] | None,
) -> None:
    """Entnahmen (Lagerplatz, Charge, Menge) je Position ersetzen – auch für das Lager, das den
    Lieferschein nicht bearbeiten darf (L4). Nur in den sichtbaren Lagern."""
    if note.status != "draft":
        raise DeliveryError("Ein gebuchter Lieferschein ist unveränderlich.")
    rows = {r.id: r for r in lines(db, note.id) if r.kind == "item"}
    unknown = set(data) - set(rows)
    if unknown:
        raise DeliveryError("Position nicht gefunden.", 422)
    current = picks(db, list(data))
    for line_id in data:
        if allowed is not None and any(p.warehouse_id not in allowed for p in current[line_id]):
            raise DeliveryError("Die Position enthält Entnahmen aus fremden Lagern.", 403)
        for p in current[line_id]:
            db.delete(p)
    db.flush()
    for line_id, entries in data.items():
        line = rows[line_id]
        _write_picks(db, line, db.get(ErpItem, line.item_id), entries, allowed)
    note.version += 1
    note.updated_by = user.id
    _audit(db, user, note, "erp.delivery.picks", lines=len(data))


def refill_picks(
    db: Session, user: User, note: ErpDeliveryNote, allowed: set[uuid.UUID] | None
) -> None:
    """Entnahmen aller Positionen neu vorschlagen (FIFO/FEFO) – nur in sichtbaren Lagern."""
    if note.status != "draft":
        raise DeliveryError("Ein gebuchter Lieferschein ist unveränderlich.")
    rows = [r for r in lines(db, note.id) if r.kind == "item"]
    current = picks(db, [r.id for r in rows])
    for row in rows:
        if allowed is not None and any(p.warehouse_id not in allowed for p in current[row.id]):
            raise DeliveryError("Der Lieferschein enthält Entnahmen aus fremden Lagern.", 403)
    for row in rows:
        for p in current[row.id]:
            db.delete(p)
    db.flush()
    for row in rows:
        _fill_picks(db, row, db.get(ErpItem, row.item_id), allowed)
    note.version += 1
    note.updated_by = user.id
    _audit(db, user, note, "erp.delivery.picks", suggested=True)


# ===================================================================== Buchen und Storno


def _term(db: Session, term_id: uuid.UUID | None) -> str | None:
    term = db.get(ErpPartnerTerm, term_id) if term_id else None
    return term.name if term else None


def live_head(db: Session, note: ErpDeliveryNote) -> dict:
    """Anschrift, Ansprechpartner, Lieferanschrift und Lieferbedingung aus den Stammdaten."""
    partner = db.get(ErpPartner, note.partner_id)
    contact = db.get(ErpPartnerContact, note.contact_id) if note.contact_id else None
    contact_name = contact.full_name if contact else None
    address = (
        db.get(ErpPartnerAddress, note.delivery_address_id) if note.delivery_address_id else None
    )
    return {
        "contact_name": contact_name,
        "recipient_address": S.recipient_address(partner, contact_name),
        "delivery_address": S.address_text(address) if address else None,
        "shipping_terms": _term(db, partner.shipping_terms_id),
    }


def lock(db: Session, note_id: uuid.UUID) -> ErpDeliveryNote | None:
    stmt = select(ErpDeliveryNote).where(ErpDeliveryNote.id == note_id)
    if core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def _lock_order(db: Session, order_id: uuid.UUID) -> ErpSalesOrder:
    stmt = select(ErpSalesOrder).where(ErpSalesOrder.id == order_id)
    if core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar_one()


def post(db: Session, user: User, note: ErpDeliveryNote, allowed: set[uuid.UUID] | None) -> None:
    """Warenausgang buchen. Der Aufrufer hat den Lieferschein gesperrt und committet.

    Prüft: Entnahmen = Liefermenge je Position, nur sichtbare und lieferbare Lager, je
    Auftragsposition höchstens die offene Menge (unter Sperre des Auftrags, damit zwei
    gleichzeitige Lieferscheine nicht zusammen zu viel liefern)."""
    if note.status != "draft":
        raise DeliveryError(
            "Der Lieferschein ist bereits gebucht."
            if note.status == "posted"
            else "Der Lieferschein ist storniert."
        )
    if note.delivery_date > core.today_berlin():
        raise DeliveryError("Das Lieferdatum darf nicht in der Zukunft liegen.", 422)
    partner = db.get(ErpPartner, note.partner_id)
    if not partner.is_active:
        raise DeliveryError("Der Kunde ist nicht aktiv.", 422)
    orders = [_lock_order(db, order_id) for order_id in note_orders(db, note)]
    for order in orders:
        _check_order(order)
    rows = [r for r in lines(db, note.id) if r.kind == "item"]
    if not rows:
        raise DeliveryError("Der Lieferschein enthält keine Artikelposition.", 422)
    taken = picks(db, [r.id for r in rows])
    if order_bound(note):
        states = {s.line.line_key: s for order in orders for s in order_state(db, order)}
        for row in rows:
            state = states.get(row.order_line_key)
            if state is None:
                raise DeliveryError(
                    f"Position {row.position}: Die Auftragsposition gibt es nicht mehr – bitte "
                    "den Lieferschein neu anlegen."
                )
            if state.line.item_id != row.item_id:
                raise DeliveryError(
                    f"Position {row.position}: Der Artikel wurde im Auftrag geändert."
                )
            if row.quantity > state.open:
                raise DeliveryError(
                    f"Position {row.position} ({row.item_number}): offen sind nur noch "
                    f"{core.num(state.open)} {row.unit_code or ''}.".replace(" .", ".")
                )
    usable = _usable_warehouses(db)
    stock_lines = []
    for row in rows:
        item = db.get(ErpItem, row.item_id)
        entries = taken[row.id]
        if not item.stock_managed:
            if entries:
                raise DeliveryError(f"{item.item_number} wird nicht im Lager geführt.", 422)
            continue
        total = sum((p.quantity for p in entries), ZERO)
        if total != row.quantity:
            raise DeliveryError(
                f"Position {row.position} ({row.item_number}): Entnahmen "
                f"{core.num(total)} statt {core.num(row.quantity)} – bitte Lagerplätze und "
                "Chargen vollständig zuordnen.",
                422,
            )
        for p in entries:
            if allowed is not None and p.warehouse_id not in allowed:
                raise DeliveryError("Entnahme aus einem fremden Lager.", 403)
            if p.warehouse_id not in usable:
                raise DeliveryError(
                    "Aus Sperr- und Ausschusslagern und inaktiven Lagern wird nicht geliefert.",
                    422,
                )
            stock_lines.append(
                core.Line(item.id, p.warehouse_id, p.bin_id, -p.quantity, batch_id=p.batch_id)
            )
    movement = None
    if stock_lines:
        try:
            movement = core.post(
                db,
                user,
                movement_type="delivery",
                lines=stock_lines,
                booking_date=note.delivery_date,
                reference=note.delivery_number,
                note=f"Lieferschein {note.delivery_number}",
                describe={"delivery": note.delivery_number},
            )
        except core.StockError as exc:
            raise DeliveryError(str(exc), exc.status) from None
    else:
        raise DeliveryError("Der Lieferschein enthält keine Lagerentnahme.", 422)
    for key, value in live_head(db, note).items():
        setattr(note, key, value)
    note.status = "posted"
    note.posted_at = utcnow()
    note.posted_by = user.id
    note.movement_id = movement.id
    note.version += 1
    _audit(
        db,
        user,
        note,
        "erp.delivery.posted",
        order_number=orders[0].order_number if len(orders) == 1 else None,
        orders=len(orders) if note.collective else None,
        doc=movement.doc_number,
    )


def cancel(
    db: Session, user: User, note: ErpDeliveryNote, reason: str, allowed: set[uuid.UUID] | None
) -> None:
    """Storno (L7): Gegenbuchung auf dieselben Plätze und Chargen; die Mengen sind im Auftrag
    wieder offen. Nur solange keine gültige Rechnung den Lieferschein berechnet (0.37.0)."""
    if note.status != "posted":
        raise DeliveryError(
            "Nur gebuchte Lieferscheine lassen sich stornieren – ein Entwurf wird gelöscht."
            if note.status == "draft"
            else "Der Lieferschein ist bereits storniert."
        )
    if db.execute(
        select(ErpReturn.id).where(
            ErpReturn.delivery_id == note.id, ErpReturn.status != "cancelled"
        )
    ).first():
        raise DeliveryError(
            "Zu diesem Lieferschein gibt es eine Retoure – Stornieren ist nicht mehr möglich."
        )
    if db.execute(
        select(ErpInvoiceDelivery.id).where(
            ErpInvoiceDelivery.delivery_id == note.id, ErpInvoiceDelivery.active
        )
    ).first():
        raise DeliveryError(
            "Der Lieferschein ist berechnet – bitte zuerst die Rechnung stornieren bzw. den "
            "Rechnungsentwurf löschen."
        )
    for order_id in note_orders(db, note):
        _lock_order(db, order_id)
    movement = db.get(ErpStockMovement, note.movement_id)
    if allowed is not None:
        warehouses = {
            p.warehouse_id
            for entries in picks(db, [r.id for r in lines(db, note.id)]).values()
            for p in entries
        }
        if not warehouses <= allowed:
            raise DeliveryError("Der Lieferschein betrifft fremde Lager.", 403)
    try:
        reversal = core.reverse(db, user, movement)
    except core.StockError as exc:
        raise DeliveryError(str(exc), exc.status) from None
    note.status = "cancelled"
    note.cancelled_at = utcnow()
    note.cancelled_by = user.id
    note.cancel_reason = reason
    note.reversal_movement_id = reversal.id
    note.version += 1
    _audit(db, user, note, "erp.delivery.cancelled", doc=reversal.doc_number)


def delete_draft(db: Session, user: User, note: ErpDeliveryNote) -> None:
    if note.status != "draft":
        raise DeliveryError("Nur Entwürfe lassen sich löschen – sonst stornieren.")
    number = note.delivery_number
    for row in lines(db, note.id):
        db.delete(row)
    db.flush()
    db.delete(note)
    audit.record(
        db,
        "erp.delivery.deleted",
        actor_id=user.id,
        entity="erp_delivery_note",
        entity_id=note.id,
        details={"delivery_number": number},
    )
