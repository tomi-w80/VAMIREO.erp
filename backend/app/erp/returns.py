"""Retouren gegen gebuchte Lieferscheine (0.36.1, Nr. 60 L6, Entscheidungen r1–r3).

Erfassen: je Entnahme (Lagerplatz, Charge) des gebuchten Lieferscheins höchstens die gelieferte,
noch nicht zurückgegebene Menge; die Ware wird sofort in einen Platz eines **Sperrlagers**
gebucht (Buchungsart „return“). Mit „Ersatz liefern“ ist die Menge im Auftrag wieder offen und
zählt als Bedarf (r1); sonst bleibt sie geliefert (Gutschrift später mit der Rechnung).

Prüfen (r2): je Position **Freigabe** auf einen nutzbaren Lagerplatz (Vorschlag: Platz der
ursprünglichen Entnahme) oder **Ausschuss** in ein Ausschusslager – jeweils als Umlagerung aus dem
Sperrlager, Teilmengen möglich. Sind alle Positionen geprüft, ist die Retoure „geprüft“.

Storno: nur solange nichts geprüft ist – Gegenbuchung aus dem Sperrlager.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.erp import delivery as D
from app.erp import stock as core
from app.erp.models import (
    ErpBin,
    ErpDeliveryNote,
    ErpDeliveryNotePick,
    ErpInvoice,
    ErpInvoiceDelivery,
    ErpItem,
    ErpReturn,
    ErpReturnCheck,
    ErpReturnLine,
    ErpStockMovement,
    ErpWarehouse,
)
from app.models import User, utcnow

ZERO = Decimal(0)
NUMBER_CODE = "RT"
STATUS_LABELS = {"open": "In Prüfung", "checked": "Geprüft", "cancelled": "Storniert"}
DECISION_LABELS = {"release": "Freigabe", "scrap": "Ausschuss"}
#: Lagerarten, die als Ziel einer Freigabe nicht in Frage kommen
NOT_RELEASE_KINDS = ("quarantine", "scrap", "receiving")


class ReturnError(ValueError):
    """Fachlicher Fehler; `status` ist der HTTP-Status für die Schnittstelle."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


# ===================================================================== Lesen


def lines(db: Session, return_id: uuid.UUID) -> list[ErpReturnLine]:
    return list(
        db.execute(
            select(ErpReturnLine)
            .where(ErpReturnLine.return_id == return_id)
            .order_by(ErpReturnLine.position)
        ).scalars()
    )


def checks(db: Session, line_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ErpReturnCheck]]:
    out: dict[uuid.UUID, list[ErpReturnCheck]] = {i: [] for i in line_ids}
    if not line_ids:
        return out
    for row in db.execute(
        select(ErpReturnCheck)
        .where(ErpReturnCheck.line_id.in_(line_ids))
        .order_by(ErpReturnCheck.checked_at)
    ).scalars():
        out[row.line_id].append(row)
    return out


def returns_of_delivery(db: Session, delivery_id: uuid.UUID) -> list[ErpReturn]:
    return list(
        db.execute(
            select(ErpReturn)
            .where(ErpReturn.delivery_id == delivery_id)
            .order_by(ErpReturn.return_number)
        ).scalars()
    )


def returns_of_order(db: Session, order_id: uuid.UUID) -> list[ErpReturn]:
    return list(
        db.execute(
            select(ErpReturn)
            .where(ErpReturn.sales_order_id == order_id)
            .order_by(ErpReturn.return_number)
        ).scalars()
    )


def returned_by_pick(db: Session, pick_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Bereits zurückgegebene Menge je Entnahme (ohne stornierte Retouren)."""
    if not pick_ids:
        return {}
    rows = db.execute(
        select(ErpReturnLine.pick_id, func.sum(ErpReturnLine.quantity))
        .join(ErpReturn, ErpReturn.id == ErpReturnLine.return_id)
        .where(ErpReturnLine.pick_id.in_(pick_ids), ErpReturn.status != "cancelled")
        .group_by(ErpReturnLine.pick_id)
    ).all()
    return {pick_id: Decimal(q or 0) for pick_id, q in rows}


def checked_quantity(entries: list[ErpReturnCheck]) -> Decimal:
    return sum((c.quantity for c in entries), ZERO)


@dataclass
class Target:
    warehouse: ErpWarehouse
    bin: ErpBin


def bins(db: Session, purpose: str, allowed: set[uuid.UUID] | None) -> list[Target]:
    """Lagerplätze für die Retoure: `quarantine` (Sperrlager, Erfassen), `release` (nutzbare
    Lager, Freigabe) oder `scrap` (Ausschusslager) – nur aktive und für die Person sichtbare."""
    stmt = (
        select(ErpWarehouse, ErpBin)
        .join(ErpBin, ErpBin.warehouse_id == ErpWarehouse.id)
        .where(ErpWarehouse.is_active.is_(True), ErpBin.is_active.is_(True))
        .order_by(ErpWarehouse.code, ErpBin.code)
    )
    if purpose == "release":
        stmt = stmt.where(ErpWarehouse.kind.not_in(NOT_RELEASE_KINDS))
    else:
        stmt = stmt.where(ErpWarehouse.kind == purpose)
    return [Target(w, b) for w, b in db.execute(stmt).all() if allowed is None or w.id in allowed]


def _target(db: Session, bin_id: uuid.UUID, purpose: str, allowed: set[uuid.UUID] | None) -> Target:
    for target in bins(db, purpose, allowed):
        if target.bin.id == bin_id:
            return target
    raise ReturnError(
        {
            "quarantine": "Bitte einen Lagerplatz in einem Ihnen zugeordneten Sperrlager wählen.",
            "release": "Bitte einen nutzbaren Lagerplatz in einem Ihnen zugeordneten Lager wählen "
            "(kein Sperr-, Ausschuss- oder Wareneingangslager).",
            "scrap": "Bitte einen Lagerplatz in einem Ihnen zugeordneten Ausschusslager wählen.",
        }[purpose],
        422,
    )


def lock(db: Session, return_id: uuid.UUID) -> ErpReturn | None:
    stmt = select(ErpReturn).where(ErpReturn.id == return_id)
    if core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar()


def _audit(db: Session, user: User, ret: ErpReturn, action: str, **details) -> None:
    audit.record(
        db,
        action,
        actor_id=user.id,
        entity="erp_return",
        entity_id=ret.id,
        details={"return_number": ret.return_number, **details},
    )


# ===================================================================== Erfassen


@dataclass
class LineData:
    pick_id: uuid.UUID
    quantity: Decimal


@dataclass
class ReturnData:
    return_date: date
    reason: str
    replacement: bool
    bin_id: uuid.UUID
    lines: list[LineData]
    note: str | None = None


def create(
    db: Session,
    user: User,
    note: ErpDeliveryNote,
    data: ReturnData,
    allowed: set[uuid.UUID] | None,
) -> ErpReturn:
    """Retoure erfassen und ins Sperrlager buchen. Der Aufrufer hat den Lieferschein gesperrt
    (zwei gleichzeitige Retouren dürfen zusammen nicht mehr als geliefert zurückgeben)."""
    if note.status != "posted":
        raise ReturnError(
            "Retouren gibt es nur zu gebuchten Lieferscheinen."
            if note.status == "draft"
            else "Der Lieferschein ist storniert."
        )
    if data.return_date > core.today_berlin():
        raise ReturnError("Das Rücksendedatum darf nicht in der Zukunft liegen.", 422)
    if data.return_date < note.delivery_date:
        raise ReturnError("Das Rücksendedatum liegt vor dem Lieferdatum.", 422)
    if data.replacement and not D.order_bound(note):
        raise ReturnError(
            "„Ersatz liefern“ gibt es nur bei einem Lieferschein zu einem Auftrag – sonst bitte "
            "einen neuen Lieferschein anlegen.",
            422,
        )
    wanted = [entry for entry in data.lines if entry.quantity > 0]
    if not wanted:
        raise ReturnError("Bitte mindestens eine Menge eintragen.", 422)
    if len({entry.pick_id for entry in wanted}) != len(wanted):
        raise ReturnError("Jede Entnahme nur einmal angeben.", 422)
    target = _target(db, data.bin_id, "quarantine", allowed)

    note_lines = {r.id: r for r in D.lines(db, note.id)}
    picks = {p.id: p for entries in D.picks(db, list(note_lines)).values() for p in entries}
    done = returned_by_pick(db, [entry.pick_id for entry in wanted])
    stock_lines, rows = [], []
    for entry in wanted:
        pick = picks.get(entry.pick_id)
        if pick is None:
            raise ReturnError("Die Entnahme gehört nicht zu diesem Lieferschein.", 422)
        line = note_lines[pick.line_id]
        left = pick.quantity - done.get(pick.id, ZERO)
        if entry.quantity > left:
            raise ReturnError(
                f"Position {line.position} ({line.item_number}): zurückgeben lassen sich "
                f"höchstens {core.num(left)} {line.unit_code or ''}.".replace(" .", "."),
                422,
            )
        item = db.get(ErpItem, line.item_id)
        stock_lines.append(
            core.Line(
                item.id, target.warehouse.id, target.bin.id, entry.quantity, batch_id=pick.batch_id
            )
        )
        rows.append((line, pick, entry.quantity))
    # Auftrag der Retoure: der des Lieferscheins bzw. beim Sammellieferschein der gemeinsame
    # Auftrag der zurückgegebenen Positionen (Nr. 88)
    line_orders = {line.sales_order_id for line, _, _ in rows if line.sales_order_id}
    order_id = note.sales_order_id or (line_orders.pop() if len(line_orders) == 1 else None)
    if data.replacement:
        if order_id is None:
            raise ReturnError(
                "„Ersatz liefern“ gibt es beim Sammellieferschein nur für Positionen eines "
                "Auftrags – bitte die Retoure je Auftrag erfassen.",
                422,
            )
        try:
            D._check_order(D._lock_order(db, order_id))  # noqa: SLF001
        except D.DeliveryError as exc:
            raise ReturnError(f"Ersatz liefern nicht möglich: {exc}", exc.status) from None

    number = core.next_number(db, NUMBER_CODE, core.today_berlin().year)
    try:
        movement = core.post(
            db,
            user,
            movement_type="return",
            lines=stock_lines,
            booking_date=data.return_date,
            reference=number,
            note=f"Retoure {number} zu Lieferschein {note.delivery_number}",
            describe={"return": number, "delivery": note.delivery_number},
        )
    except core.StockError as exc:
        raise ReturnError(str(exc), exc.status) from None
    ret = ErpReturn(
        return_number=number,
        status="open",
        delivery_id=note.id,
        partner_id=note.partner_id,
        sales_order_id=order_id,
        return_date=data.return_date,
        reason=data.reason,
        replacement=data.replacement,
        note=data.note,
        warehouse_id=target.warehouse.id,
        bin_id=target.bin.id,
        movement_id=movement.id,
        version=1,
        created_by=user.id,
    )
    db.add(ret)
    db.flush()
    for position, (line, pick, quantity) in enumerate(rows, start=1):
        db.add(
            ErpReturnLine(
                return_id=ret.id,
                position=position,
                delivery_line_id=line.id,
                pick_id=pick.id,
                item_id=line.item_id,
                item_number=line.item_number,
                description=line.description,
                unit_code=line.unit_code,
                batch_id=pick.batch_id,
                order_line_key=line.order_line_key,
                quantity=quantity,
            )
        )
    db.flush()
    _audit(
        db,
        user,
        ret,
        "erp.return.created",
        delivery_number=note.delivery_number,
        replacement=data.replacement,
        doc=movement.doc_number,
    )
    return ret


# ===================================================================== Prüfen


def check(  # noqa: PLR0913
    db: Session,
    user: User,
    ret: ErpReturn,
    line_id: uuid.UUID,
    decision: str,
    quantity: Decimal,
    bin_id: uuid.UUID,
    allowed: set[uuid.UUID] | None,
) -> ErpReturnCheck:
    """Prüfergebnis buchen: Umlagerung aus dem Sperrlager auf den Zielplatz. Der Aufrufer hat
    die Retoure gesperrt."""
    if ret.status != "open":
        raise ReturnError(
            "Die Retoure ist bereits vollständig geprüft."
            if ret.status == "checked"
            else "Die Retoure ist storniert."
        )
    if allowed is not None and ret.warehouse_id not in allowed:
        raise ReturnError("Die Retoure liegt in einem fremden Sperrlager.", 403)
    rows = {r.id: r for r in lines(db, ret.id)}
    line = rows.get(line_id)
    if line is None:
        raise ReturnError("Die Position gehört nicht zu dieser Retoure.", 422)
    done = checks(db, list(rows))
    left = line.quantity - checked_quantity(done[line.id])
    if quantity <= 0 or quantity > left:
        raise ReturnError(
            f"Position {line.position} ({line.item_number}): zu prüfen sind noch "
            f"{core.num(left)} {line.unit_code or ''}.".replace(" .", "."),
            422,
        )
    target = _target(db, bin_id, "release" if decision == "release" else "scrap", allowed)
    label = DECISION_LABELS[decision]
    try:
        movement = core.post(
            db,
            user,
            movement_type="transfer",
            lines=[
                core.Line(
                    line.item_id, ret.warehouse_id, ret.bin_id, -quantity, batch_id=line.batch_id
                ),
                core.Line(
                    line.item_id,
                    target.warehouse.id,
                    target.bin.id,
                    quantity,
                    batch_id=line.batch_id,
                ),
            ],
            booking_date=core.today_berlin(),
            reference=ret.return_number,
            note=f"Retoure {ret.return_number} geprüft – {label}",
            describe={"return": ret.return_number, "decision": decision},
        )
    except core.StockError as exc:
        raise ReturnError(str(exc), exc.status) from None
    entry = ErpReturnCheck(
        line_id=line.id,
        decision=decision,
        quantity=quantity,
        warehouse_id=target.warehouse.id,
        bin_id=target.bin.id,
        movement_id=movement.id,
        checked_at=utcnow(),
        checked_by=user.id,
    )
    db.add(entry)
    db.flush()
    done[line.id].append(entry)
    if all(checked_quantity(done[r.id]) >= r.quantity for r in rows.values()):
        ret.status = "checked"
    ret.version += 1
    _audit(
        db,
        user,
        ret,
        "erp.return.checked",
        position=line.position,
        decision=decision,
        doc=movement.doc_number,
    )
    return entry


# ===================================================================== Storno


def cancel(
    db: Session, user: User, ret: ErpReturn, reason: str, allowed: set[uuid.UUID] | None
) -> None:
    """Storno einer noch ungeprüften Retoure: Gegenbuchung aus dem Sperrlager. Mit „Ersatz
    liefern“ gilt die Menge im Auftrag danach wieder als geliefert."""
    if ret.status != "open":
        raise ReturnError(
            "Die Retoure ist bereits storniert."
            if ret.status == "cancelled"
            else "Eine geprüfte Retoure lässt sich nicht stornieren."
        )
    rows = lines(db, ret.id)
    if any(checks(db, [r.id for r in rows]).values()):
        raise ReturnError(
            "Für die Retoure ist schon ein Prüfergebnis gebucht – Stornieren ist nicht mehr "
            "möglich."
        )
    if allowed is not None and ret.warehouse_id not in allowed:
        raise ReturnError("Die Retoure liegt in einem fremden Sperrlager.", 403)
    _check_invoiced(db, ret)
    if ret.replacement and ret.sales_order_id:
        # Die Ersatzmenge darf nicht schon wieder geliefert sein, sonst wäre zu viel geliefert
        order = D._lock_order(db, ret.sales_order_id)  # noqa: SLF001
        states = {s.line.line_key: s for s in D.order_state(db, order)}
        for row in rows:
            state = states.get(row.order_line_key)
            if state is not None and state.open < row.quantity:
                raise ReturnError(
                    f"Position {row.position} ({row.item_number}): Der Ersatz ist schon "
                    "(teilweise) geliefert – Stornieren ist nicht mehr möglich."
                )
    try:
        reversal = core.reverse(db, user, db.get(ErpStockMovement, ret.movement_id))
    except core.StockError as exc:
        raise ReturnError(str(exc), exc.status) from None
    ret.status = "cancelled"
    ret.cancelled_at = utcnow()
    ret.cancelled_by = user.id
    ret.cancel_reason = reason
    ret.reversal_movement_id = reversal.id
    ret.version += 1
    _audit(db, user, ret, "erp.return.cancelled", doc=reversal.doc_number)


def _check_invoiced(db: Session, ret: ErpReturn) -> None:
    """Gutschrift zur Retoure oder Rechnung, die die Retoure schon abgezogen hat (0.37.0)."""
    if db.execute(
        select(ErpInvoice.id).where(
            ErpInvoice.return_id == ret.id, ErpInvoice.status != "cancelled"
        )
    ).first():
        raise ReturnError(
            "Zu dieser Retoure gibt es eine Gutschrift – Stornieren ist nicht mehr möglich."
        )
    if db.execute(
        select(ErpInvoice.id)
        .join(ErpInvoiceDelivery, ErpInvoiceDelivery.invoice_id == ErpInvoice.id)
        .where(
            ErpInvoiceDelivery.delivery_id == ret.delivery_id,
            ErpInvoiceDelivery.active,
            ErpInvoice.created_at > ret.created_at,
        )
    ).first():
        raise ReturnError(
            "Der Lieferschein ist nach der Retoure berechnet worden (ohne die zurückgegebene "
            "Menge) – Stornieren ist nicht mehr möglich."
        )


def delivery_of(db: Session, ret: ErpReturn) -> ErpDeliveryNote:
    return db.get(ErpDeliveryNote, ret.delivery_id)


def pick_of(db: Session, line: ErpReturnLine) -> ErpDeliveryNotePick | None:
    return db.get(ErpDeliveryNotePick, line.pick_id)
