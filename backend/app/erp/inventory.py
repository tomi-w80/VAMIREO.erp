"""Inventur (0.4.0, Nr. 85; INV-001 … INV-010, AT-14 … AT-17, AT-21).

Ablauf einer Stichtagsinventur nach HGB §§ 240/241:

1. **Vorbereitet** – Stichtag, Art (Voll-, Teil- oder Erstinventur), Lager, bei der Teilinventur
   die Artikelgruppen.
2. **Zählung** – beim Start werden die Buchbestände je Artikel × Lagerplatz × Charge
   festgehalten und die Lager für alle anderen Buchungen gesperrt (INV-004). Gezählt wird blind
   (die Erfassung zeigt den Buchbestand nicht); Funde lassen sich ergänzen.
3. **Prüfung** – Differenzliste; Abweichungen ab der eingestellten Schwelle sind markiert. Ein
   Kommentar ist freiwillig, außer die Pflicht ist in den Einstellungen eingeschaltet (0.8.1). Die
   Prüfung kann Nachzählungen anfordern (zurück in die Zählung).
4. **Gebucht** – Freigabe und Buchung in einem Schritt, nur mit „Inventur freigeben“ und nicht
   durch jemanden, der in dieser Inventur gezählt hat (Vier-Augen-Prinzip). Gebucht wird genau
   die Differenz als Buchungsart „Inventurdifferenz“ (bei der Erstinventur als Anfangsbestand),
   der Inventurbericht wird mit Prüfsumme festgeschrieben, die Sperre endet.

Abbrechen ist bis zur Buchung möglich; dann wird nichts gebucht und die Sperre endet.
"""

import csv
import hashlib
import io
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.erp import batches as batch_core
from app.erp import organic
from app.erp import stock as core
from app.erp.models import (
    INVENTORY_LOCKING,
    ErpBatch,
    ErpBin,
    ErpInventory,
    ErpInventoryItemGroup,
    ErpInventoryLine,
    ErpInventoryWarehouse,
    ErpItem,
    ErpItemPrice,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpStockBalance,
    ErpStockReason,
    ErpWarehouse,
)
from app.files import organization as ORG
from app.models import User

#: Einstellung: Schwelle für den Pflichtkommentar in Prozent (INV-007)
THRESHOLD_KEY = "erp.inventory.threshold_percent"
DEFAULT_THRESHOLD = Decimal(5)
#: Kommentar bei auffälligen Abweichungen verlangen (0.8.1, Nr. 85 d); ohne Eintrag: freiwillig
COMMENT_REQUIRED_KEY = "erp.inventory.comment_required"
KIND_LABELS = {"full": "Vollinventur", "partial": "Teilinventur", "initial": "Erstinventur"}
STATUS_LABELS = {
    "prepared": "Vorbereitet",
    "counting": "Zählung läuft",
    "review": "Zur Prüfung",
    "booked": "Gebucht",
    "cancelled": "Abgebrochen",
}
CENT = Decimal("0.01")


class InventoryError(ValueError):
    """Fachlicher Fehler; `status` ist der HTTP-Status für die Schnittstelle."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ Einstellungen


def threshold(db: Session) -> Decimal:
    raw = ORG.get(db, THRESHOLD_KEY)
    try:
        value = Decimal(raw) if raw not in (None, "") else DEFAULT_THRESHOLD
    except ArithmeticError:
        return DEFAULT_THRESHOLD
    return value if 0 <= value <= 100 else DEFAULT_THRESHOLD


def comment_mandatory(db: Session) -> bool:
    """Gilt sofort, auch für laufende Inventuren."""
    return ORG.get(db, COMMENT_REQUIRED_KEY) == "1"


def set_threshold(
    db: Session, value: Decimal, actor: User, comment_required: bool | None = None
) -> None:
    if value < 0 or value > 100:
        raise InventoryError("Die Schwelle muss zwischen 0 und 100 % liegen.", 422)
    ORG.put(db, THRESHOLD_KEY, format(value.normalize(), "f"), actor.id)
    details = {"threshold": str(value)}
    if comment_required is not None:
        ORG.put(db, COMMENT_REQUIRED_KEY, "1" if comment_required else "0", actor.id)
        details["comment_required"] = comment_required
    audit.record(db, "erp.inventory.settings_changed", actor_id=actor.id, details=details)


# ------------------------------------------------------------------ Hilfen


def lock_row(db: Session, inventory_id: uuid.UUID) -> ErpInventory | None:
    """Inventur lesen und – auf PostgreSQL – für Statuswechsel sperren."""
    stmt = (
        select(ErpInventory)
        .where(ErpInventory.id == inventory_id)
        .execution_options(populate_existing=True)
    )
    if core._locking(db):  # noqa: SLF001 – gleiche Regel wie beim Buchen
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar_one_or_none()


def warehouse_ids(db: Session, inv: ErpInventory) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(ErpInventoryWarehouse.warehouse_id).where(
                ErpInventoryWarehouse.inventory_id == inv.id
            )
        )
    )


def group_ids(db: Session, inv: ErpInventory) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(ErpInventoryItemGroup.group_id).where(
                ErpInventoryItemGroup.inventory_id == inv.id
            )
        )
    )


def lines_of(db: Session, inv: ErpInventory) -> list[ErpInventoryLine]:
    return list(
        db.scalars(
            select(ErpInventoryLine)
            .where(ErpInventoryLine.inventory_id == inv.id)
            .order_by(ErpInventoryLine.position)
        )
    )


def difference(line: ErpInventoryLine) -> Decimal | None:
    if line.counted_qty is None:
        return None
    return (line.counted_qty - line.book_qty).quantize(core.SIX)


def notable(inv: ErpInventory, line: ErpInventoryLine) -> bool:
    """Auffällige Abweichung ab der Schwelle (INV-006); bei Buchbestand 0 jede Abweichung. Die
    Erstinventur hat keinen Vergleichswert – dort nie."""
    diff = difference(line)
    if inv.kind == "initial" or diff is None or diff == 0:
        return False
    if line.book_qty == 0:
        return True
    limit = inv.threshold_percent if inv.threshold_percent is not None else DEFAULT_THRESHOLD
    return abs(diff) * 100 >= limit * abs(line.book_qty)


def comment_required(inv: ErpInventory, line: ErpInventoryLine, mandatory: bool) -> bool:
    """Kommentar Pflicht nur, wenn eingeschaltet und die Abweichung auffällig ist."""
    return mandatory and notable(inv, line)


def _check_warehouses(db: Session, ids: list[uuid.UUID], allowed: set | None) -> None:
    if not ids:
        raise InventoryError("Bitte mindestens ein Lager auswählen.", 422)
    for wid in ids:
        warehouse = db.get(ErpWarehouse, wid)
        if warehouse is None or (allowed is not None and wid not in allowed):
            raise InventoryError("Lager nicht gefunden.", 404)
        if not warehouse.is_active:
            raise InventoryError(f"Lager {warehouse.code} ist deaktiviert.", 422)


# ------------------------------------------------------------------ Anlegen und ändern


@dataclass
class Header:
    kind: str
    count_date: date
    warehouse_ids: list[uuid.UUID]
    group_ids: list[uuid.UUID]
    responsible: str | None
    note: str | None


def _apply(db: Session, inv: ErpInventory, data: Header, allowed: set | None) -> None:
    if data.kind not in KIND_LABELS:
        raise InventoryError("Unbekannte Inventurart.", 422)
    wids = list(dict.fromkeys(data.warehouse_ids))
    gids = list(dict.fromkeys(data.group_ids))
    _check_warehouses(db, wids, allowed)
    if data.kind == "partial" and not gids:
        raise InventoryError(
            "Für eine Teilinventur bitte mindestens eine Artikelgruppe wählen.", 422
        )
    if data.kind != "partial":
        gids = []
    inv.kind = data.kind
    inv.count_date = data.count_date
    inv.responsible = data.responsible
    inv.note = data.note
    db.query(ErpInventoryWarehouse).filter(ErpInventoryWarehouse.inventory_id == inv.id).delete()
    db.query(ErpInventoryItemGroup).filter(ErpInventoryItemGroup.inventory_id == inv.id).delete()
    db.flush()
    for wid in wids:
        db.add(ErpInventoryWarehouse(inventory_id=inv.id, warehouse_id=wid))
    for gid in gids:
        db.add(ErpInventoryItemGroup(inventory_id=inv.id, group_id=gid))


def create(db: Session, user: User, data: Header, allowed: set | None) -> ErpInventory:
    inv = ErpInventory(
        id=uuid.uuid4(),
        number=core.next_number(db, code="IV", year=data.count_date.year),
        status="prepared",
        kind=data.kind,
        count_date=data.count_date,
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(inv)
    db.flush()
    _apply(db, inv, data, allowed)
    audit.record(
        db,
        "erp.inventory.created",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"number": inv.number, "kind": inv.kind, "warehouses": len(data.warehouse_ids)},
    )
    return inv


def update(db: Session, user: User, inv: ErpInventory, data: Header, allowed: set | None) -> None:
    if inv.status != "prepared":
        raise InventoryError("Nur eine vorbereitete Inventur lässt sich ändern.")
    _apply(db, inv, data, allowed)
    inv.updated_by = user.id
    inv.version += 1


# ------------------------------------------------------------------ Zählung starten


def _default_bin(db: Session, warehouse: ErpWarehouse) -> ErpBin:
    bins = list(
        db.scalars(
            select(ErpBin)
            .where(ErpBin.warehouse_id == warehouse.id, ErpBin.is_active.is_(True))
            .order_by(ErpBin.is_default.desc(), ErpBin.code)
        )
    )
    if not bins:
        raise InventoryError(f"Lager {warehouse.code} hat keinen aktiven Lagerplatz.", 422)
    return bins[0]


def _snapshot(db: Session, inv: ErpInventory, wids: list[uuid.UUID]) -> list[ErpInventoryLine]:
    """Buchbestände festhalten (INV-001, AT-14).

    Voll-/Teilinventur: alle Plätze mit Bestand ≠ 0, dazu die geführten Plätze mit Bestand 0 von
    aktiven, bestandsgeführten Artikeln ohne Charge (zählpflichtig, damit Ware dort auffällt).
    Leere Chargen-Plätze entfallen – eine aufgebrauchte Charge ist nicht zu zählen; neu
    aufgetauchte Ware wird als Fund erfasst. Erstinventur: alle bestandsgeführten, aktiven
    Artikel je Lager auf dem Standardplatz mit Bestand 0."""
    day = inv.count_date
    rows: list[tuple[ErpItem, ErpWarehouse, ErpBin, ErpBatch | None, Decimal]] = []
    if inv.kind == "initial":
        held = db.execute(
            select(func.count())
            .select_from(ErpStockBalance)
            .where(ErpStockBalance.warehouse_id.in_(wids), ErpStockBalance.quantity != 0)
        ).scalar_one()
        if held:
            raise InventoryError(
                "Eine Erstinventur ist nur für Lager ohne Bestand möglich. Für Lager mit Bestand "
                "bitte eine Vollinventur anlegen.",
                422,
            )
        items = [
            i
            for i in db.scalars(
                select(ErpItem).where(ErpItem.stock_managed.is_(True)).order_by(ErpItem.item_number)
            )
            if not i.passive_on(day)
        ]
        for wid in wids:
            warehouse = db.get(ErpWarehouse, wid)
            place = _default_bin(db, warehouse)
            rows += [(item, warehouse, place, None, Decimal(0)) for item in items]
    else:
        groups = set(group_ids(db, inv))
        stmt = (
            select(ErpStockBalance, ErpItem, ErpWarehouse, ErpBin)
            .join(ErpItem, ErpItem.id == ErpStockBalance.item_id)
            .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
            .join(ErpBin, ErpBin.id == ErpStockBalance.bin_id)
            .where(
                ErpStockBalance.warehouse_id.in_(wids),
                or_(ErpStockBalance.quantity != 0, ErpStockBalance.batch_id.is_(None)),
            )
        )
        if inv.kind == "partial":
            stmt = stmt.where(ErpItem.group_id.in_(groups))
        for balance, item, warehouse, place in db.execute(stmt):
            if balance.quantity == 0 and (
                not item.stock_managed or item.passive_on(day) or not place.is_active
            ):
                continue
            batch = db.get(ErpBatch, balance.batch_id) if balance.batch_id else None
            rows.append((item, warehouse, place, batch, balance.quantity))
    rows.sort(
        key=lambda r: (
            r[1].code,
            r[2].code,
            r[0].item_number,
            r[3].batch_number if r[3] else "",
        )
    )
    created = []
    for position, (item, warehouse, place, batch, qty) in enumerate(rows, start=1):
        line = ErpInventoryLine(
            inventory_id=inv.id,
            position=position,
            item_id=item.id,
            warehouse_id=warehouse.id,
            bin_id=place.id,
            batch_id=batch.id if batch else None,
            book_qty=qty,
            version=1,
        )
        db.add(line)
        created.append(line)
    return created


def start(db: Session, user: User, inv: ErpInventory) -> int:
    if inv.status != "prepared":
        raise InventoryError("Die Zählung ist bereits gestartet oder die Inventur beendet.")
    if inv.count_date > core.today_berlin():
        raise InventoryError(
            f"Die Zählung beginnt frühestens am Stichtag {inv.count_date.strftime('%d.%m.%Y')}.",
            422,
        )
    wids = warehouse_ids(db, inv)
    _check_warehouses(db, wids, None)
    if message := core.inventory_lock(db, set(wids), inv.id):
        raise InventoryError(message)
    lines = _snapshot(db, inv, wids)
    inv.status = "counting"
    inv.threshold_percent = threshold(db)
    inv.started_at = datetime.now(UTC)
    inv.started_by = user.id
    inv.updated_by = user.id
    inv.version += 1
    audit.record(
        db,
        "erp.inventory.started",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"number": inv.number, "lines": len(lines), "warehouses": len(wids)},
    )
    return len(lines)


# ------------------------------------------------------------------ Erfassen


def _may_count(inv: ErpInventory, line: ErpInventoryLine | None = None) -> None:
    if inv.status == "counting":
        return
    if inv.status == "review":
        raise InventoryError(
            "Die Inventur ist zur Prüfung übergeben. Erfassen ist erst wieder möglich, wenn die "
            "Prüfung eine Nachzählung anfordert."
        )
    raise InventoryError("Die Inventur ist nicht in der Zählung.")


def count(  # noqa: PLR0913
    db: Session,
    user: User,
    inv: ErpInventory,
    line: ErpInventoryLine,
    *,
    quantity: Decimal | None,
    comment: str | None,
    version: int,
) -> None:
    """Menge erfassen (oder mit `None` zurücknehmen). `version` muss dem gelesenen Stand
    entsprechen – sonst hat jemand anderes die Position inzwischen erfasst."""
    _may_count(inv, line)
    if line.version != version:
        raise InventoryError(
            "Die Position wurde inzwischen von jemand anderem erfasst. Bitte neu laden und prüfen."
        )
    if quantity is not None:
        if quantity < 0:
            raise InventoryError("Die gezählte Menge darf nicht negativ sein.", 422)
        item = db.get(ErpItem, line.item_id)
        if item.lot_managed and line.batch_id is None and quantity != 0:
            raise InventoryError(
                f"{item.item_number} ist chargenpflichtig. Bitte je Charge eine Position über "
                "„Fund hinzufügen“ erfassen; diese Position mit 0 bestätigen.",
                422,
            )
        line.counted_qty = quantity.quantize(core.SIX)
        line.counted_at = datetime.now(UTC)
        line.counted_by = user.id
    else:
        line.counted_qty = None
        line.counted_at = None
        line.counted_by = None
    line.comment = comment
    line.recount = False
    line.version += 1


@dataclass
class Found:
    item_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    new_batch: batch_core.NewBatch | None
    quantity: Decimal
    comment: str | None


def add_found(
    db: Session, user: User, inv: ErpInventory, data: Found, allowed: set | None
) -> ErpInventoryLine:
    """Fund: Position, die nicht auf der Liste steht (Artikel, Platz oder Charge)."""
    _may_count(inv)
    item = db.get(ErpItem, data.item_id)
    place = db.get(ErpBin, data.bin_id)
    if item is None:
        raise InventoryError("Artikel nicht gefunden.", 404)
    wids = set(warehouse_ids(db, inv))
    if (
        place is None
        or place.warehouse_id not in wids
        or (allowed is not None and place.warehouse_id not in allowed)
    ):
        raise InventoryError("Der Lagerplatz gehört nicht zu dieser Inventur.", 422)
    if not item.stock_managed or item.passive_on(inv.count_date):
        raise InventoryError(f"{item.item_number} ist nicht bestandsgeführt oder passiv.", 422)
    if inv.kind == "partial" and item.group_id not in set(group_ids(db, inv)):
        raise InventoryError(
            f"{item.item_number} gehört zu keiner Artikelgruppe dieser Teilinventur.", 422
        )
    if data.quantity < 0:
        raise InventoryError("Die gezählte Menge darf nicht negativ sein.", 422)
    warehouse = db.get(ErpWarehouse, place.warehouse_id)
    if data.quantity > 0 and (message := organic.violation(item, warehouse)):
        raise InventoryError(message, 422)
    batch_id = data.batch_id
    if item.lot_managed:
        if batch_id is None and data.new_batch is None:
            raise InventoryError(
                f"{item.item_number} ist chargenpflichtig – bitte eine Charge wählen oder neu "
                "anlegen.",
                422,
            )
        if batch_id is not None:
            batch = db.get(ErpBatch, batch_id)
            if batch is None or batch.item_id != item.id:
                raise InventoryError("Die Charge gehört nicht zu diesem Artikel.", 422)
    elif batch_id is not None or data.new_batch is not None:
        raise InventoryError(f"{item.item_number} ist nicht chargenpflichtig.", 422)
    if batch_id is not None or not item.lot_managed:
        existing = db.execute(
            select(ErpInventoryLine.position).where(
                ErpInventoryLine.inventory_id == inv.id,
                ErpInventoryLine.item_id == item.id,
                ErpInventoryLine.bin_id == place.id,
                ErpInventoryLine.batch_id.is_(None)
                if batch_id is None
                else ErpInventoryLine.batch_id == batch_id,
            )
        ).scalar()
        if existing is not None:
            raise InventoryError(
                f"Diese Position steht bereits auf der Liste (Pos. {existing}) – bitte dort "
                "erfassen."
            )
    if batch_id is None and data.new_batch is not None:
        try:
            batch = batch_core.create(
                db, user, item, data.new_batch, received_on=inv.count_date, legacy=True
            )
        except batch_core.BatchError as err:
            raise InventoryError(str(err), getattr(err, "status", 422)) from err
        batch_id = batch.id
    position = (
        db.execute(
            select(func.max(ErpInventoryLine.position)).where(
                ErpInventoryLine.inventory_id == inv.id
            )
        ).scalar()
        or 0
    ) + 1
    line = ErpInventoryLine(
        inventory_id=inv.id,
        position=position,
        item_id=item.id,
        warehouse_id=place.warehouse_id,
        bin_id=place.id,
        batch_id=batch_id,
        book_qty=Decimal(0),
        counted_qty=data.quantity.quantize(core.SIX),
        counted_at=datetime.now(UTC),
        counted_by=user.id,
        comment=data.comment,
        is_found=True,
        version=1,
    )
    db.add(line)
    db.flush()
    return line


# ------------------------------------------------------------------ Prüfung


def open_points(db: Session, inv: ErpInventory) -> list[str]:
    """Was vor der Übergabe zur Prüfung bzw. vor der Buchung noch fehlt."""
    lines = lines_of(db, inv)
    uncounted = [ln.position for ln in lines if ln.counted_qty is None]
    mandatory = comment_mandatory(db)
    missing = [
        ln.position for ln in lines if comment_required(inv, ln, mandatory) and not ln.comment
    ]
    points = []
    if uncounted:
        points.append(
            f"{len(uncounted)} Position(en) noch nicht gezählt (z. B. Pos. "
            f"{', '.join(map(str, uncounted[:5]))}). Leere Plätze bitte mit 0 bestätigen."
        )
    if missing:
        points.append(
            f"{len(missing)} Abweichung(en) ohne Kommentar (z. B. Pos. "
            f"{', '.join(map(str, missing[:5]))})."
        )
    return points


def submit(db: Session, user: User, inv: ErpInventory) -> None:
    if inv.status != "counting":
        raise InventoryError("Nur eine laufende Zählung lässt sich zur Prüfung übergeben.")
    if points := open_points(db, inv):
        raise InventoryError(" ".join(points), 422)
    inv.status = "review"
    inv.submitted_at = datetime.now(UTC)
    inv.submitted_by = user.id
    inv.updated_by = user.id
    inv.version += 1
    audit.record(
        db, "erp.inventory.submitted", actor_id=user.id, entity="erp_inventory", entity_id=inv.id
    )


def request_recount(db: Session, user: User, inv: ErpInventory, line_ids: list[uuid.UUID]) -> int:
    if inv.status != "review":
        raise InventoryError("Nachzählungen lassen sich nur in der Prüfung anfordern.")
    if not line_ids:
        raise InventoryError("Bitte mindestens eine Position auswählen.", 422)
    lines = {ln.id: ln for ln in lines_of(db, inv)}
    chosen = [lines.get(i) for i in dict.fromkeys(line_ids)]
    if any(ln is None for ln in chosen):
        raise InventoryError("Position nicht gefunden.", 404)
    for line in chosen:
        line.counted_qty = None
        line.counted_at = None
        line.counted_by = None
        line.recount = True
        line.version += 1
    inv.status = "counting"
    inv.updated_by = user.id
    inv.version += 1
    audit.record(
        db,
        "erp.inventory.recount_requested",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"lines": len(chosen)},
    )
    return len(chosen)


# ------------------------------------------------------------------ Bewertung (Hinweiswert)


def unit_value(db: Session, item: ErpItem, day: date) -> tuple[Decimal | None, str | None]:
    """Hinweiswert je Einheit: Preis der letzten eingegangenen Bestellung bis zum Stichtag,
    sonst der am Stichtag gültige Einkaufspreis. Keine Bilanzbewertung."""
    if item.item_type == "supplied":
        # Beistellung (0.6.0, Nr. 64): Eigentum des Kunden, kein Wert im eigenen Bestand
        return Decimal(0), "Kundeneigentum"
    stmt = (
        select(ErpPurchaseOrderLine)
        .join(ErpPurchaseOrder, ErpPurchaseOrder.id == ErpPurchaseOrderLine.order_id)
        .where(
            ErpPurchaseOrderLine.item_id == item.id,
            ErpPurchaseOrderLine.received_qty > 0,
            ErpPurchaseOrderLine.unit_price.is_not(None),
            ErpPurchaseOrder.order_date <= day,
        )
        .order_by(ErpPurchaseOrder.order_date.desc(), ErpPurchaseOrderLine.position.desc())
    )
    for line in db.scalars(stmt):
        per = line.per_quantity or Decimal(1)
        if line.unit_id == item.unit_id:
            return (line.unit_price / per), "Bestellung"
        if line.unit_id == item.pack_unit_id and item.pack_quantity:
            return (line.unit_price / per / item.pack_quantity), "Bestellung"
    price = db.scalars(
        select(ErpItemPrice)
        .where(
            ErpItemPrice.item_id == item.id,
            ErpItemPrice.kind == "purchase",
            ErpItemPrice.valid_from <= day,
            (ErpItemPrice.valid_until.is_(None)) | (ErpItemPrice.valid_until >= day),
        )
        .order_by(ErpItemPrice.valid_from.desc(), ErpItemPrice.price)
    ).first()
    if price is not None:
        return price.price / (price.per_quantity or Decimal(1)), "Einkaufspreis"
    return None, None


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ Buchen


def book(db: Session, user: User, inv: ErpInventory, may_backdate: bool = True) -> int:
    """Freigeben und buchen (INV-008/009, AT-21). Gibt die Zahl der Differenzzeilen zurück."""
    if inv.status == "booked":
        raise InventoryError("Die Inventur ist bereits gebucht.")
    if inv.status != "review":
        raise InventoryError("Gebucht werden kann nur eine Inventur in der Prüfung.")
    lines = lines_of(db, inv)
    counters = {ln.counted_by for ln in lines if ln.counted_by is not None}
    if user.id in counters:
        raise InventoryError(
            "Vier-Augen-Prinzip: Wer in dieser Inventur gezählt hat, darf sie nicht selbst "
            "freigeben.",
            403,
        )
    if points := open_points(db, inv):
        raise InventoryError(" ".join(points), 422)
    if inv.count_date > core.today_berlin():
        raise InventoryError("Gebucht wird frühestens am Stichtag.", 422)
    movement_type = "initial" if inv.kind == "initial" else "inventory"
    booking = [
        core.Line(
            item_id=ln.item_id,
            warehouse_id=ln.warehouse_id,
            bin_id=ln.bin_id,
            quantity=difference(ln),
            batch_id=ln.batch_id,
        )
        for ln in lines
        if difference(ln)
    ]
    for ln in lines:
        if ln.counted_qty:
            value, _ = unit_value(db, db.get(ErpItem, ln.item_id), inv.count_date)
            ln.unit_value = value.quantize(Decimal("0.0001")) if value is not None else None
    if booking:
        reason_id = None
        if movement_type == "initial":
            reason_id = db.execute(
                select(ErpStockReason.id).where(ErpStockReason.name == "Anfangsbestand")
            ).scalar()
        try:
            movement = core.post(
                db,
                user,
                movement_type=movement_type,
                lines=booking,
                booking_date=inv.count_date,
                reason_id=reason_id,
                reference=inv.number,
                note=f"{KIND_LABELS[inv.kind]} {inv.number}",
                idempotency_key=f"inventory:{inv.id}",
                describe={"inventory": inv.number},
                inventory_id=inv.id,
            )
        except core.StockError as err:
            raise InventoryError(str(err), err.status) from err
        inv.movement_id = movement.id
    inv.status = "booked"
    inv.booked_at = datetime.now(UTC)
    inv.booked_by = user.id
    inv.updated_by = user.id
    inv.version += 1
    audit.record(
        db,
        "erp.inventory.booked",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"number": inv.number, "lines": len(lines), "differences": len(booking)},
    )
    return len(booking)


def store_report(inv: ErpInventory, pdf: bytes) -> None:
    inv.report_pdf = pdf
    inv.report_sha256 = hashlib.sha256(pdf).hexdigest()


def cancel(db: Session, user: User, inv: ErpInventory) -> None:
    if inv.status not in ("prepared", *INVENTORY_LOCKING):
        raise InventoryError("Diese Inventur lässt sich nicht mehr abbrechen.")
    inv.status = "cancelled"
    inv.cancelled_at = datetime.now(UTC)
    inv.cancelled_by = user.id
    inv.updated_by = user.id
    inv.version += 1
    audit.record(
        db,
        "erp.inventory.cancelled",
        actor_id=user.id,
        entity="erp_inventory",
        entity_id=inv.id,
        details={"number": inv.number},
    )


# ------------------------------------------------------------------ Bericht


@dataclass
class ReportLine:
    position: int
    warehouse: str
    bin: str
    item_number: str
    name: str
    batch: str | None
    unit: str
    book_qty: Decimal
    counted_qty: Decimal | None
    diff: Decimal | None
    comment: str | None
    found: bool
    counted_by: str | None
    counted_at: datetime | None
    unit_value: Decimal | None

    @property
    def value(self) -> Decimal | None:
        if self.unit_value is None or self.counted_qty is None:
            return None
        return money(self.counted_qty * self.unit_value)

    @property
    def diff_value(self) -> Decimal | None:
        if self.unit_value is None or self.diff is None:
            return None
        return money(self.diff * self.unit_value)


def csv_report(rows: list[ReportLine]) -> bytes:
    """CSV (Semikolon, deutsche Zahlen) für Tabellenkalkulation; Formeln werden entschärft."""
    from app.reports.erp_pdf import de_num  # noqa: PLC0415

    def safe(text: str | None) -> str:
        text = text or ""
        return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text

    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(
        [
            "Pos",
            "Lager",
            "Lagerplatz",
            "Artikelnr",
            "Bezeichnung",
            "Charge",
            "Einheit",
            "Buchbestand",
            "Gezählt",
            "Differenz",
            "Wert je Einheit",
            "Wert",
            "Wert Differenz",
            "Fund",
            "Kommentar",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.position,
                safe(r.warehouse),
                safe(r.bin),
                safe(r.item_number),
                safe(r.name),
                safe(r.batch),
                safe(r.unit),
                de_num(r.book_qty),
                de_num(r.counted_qty),
                de_num(r.diff),
                de_num(r.unit_value) if r.unit_value is not None else "",
                de_num(r.value) if r.value is not None else "",
                de_num(r.diff_value) if r.diff_value is not None else "",
                "ja" if r.found else "",
                safe(r.comment),
            ]
        )
    return ("﻿" + out.getvalue()).encode("utf-8")
