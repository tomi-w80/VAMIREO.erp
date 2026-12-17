"""Buchungskern von VAMIREO.erp (LAG-003 … LAG-010, docs/erp/architektur.md §5).

Jede Bestandsänderung läuft hier durch – in einer Transaktion:
1. Idempotenzschlüssel prüfen (Doppelklick/Wiederholung bucht nicht doppelt, LAG-009),
2. Bestandszeilen in fester Reihenfolge sperren (SELECT … FOR UPDATE, LAG-008),
3. prüfen: kein Minusbestand (LAG-007),
4. Beleg und Zeilen ins Journal schreiben, Bestände fortschreiben,
5. Audit, ein gemeinsames COMMIT durch den Aufrufer.
Gebuchte Belege werden nie geändert; Fehler werden storniert (Gegenbuchung, LAG-004).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.erp import organic
from app.erp.models import (
    INVENTORY_LOCKING,
    ErpBatch,
    ErpInventory,
    ErpInventoryWarehouse,
    ErpItem,
    ErpNumberRange,
    ErpProductionReservation,
    ErpStockBalance,
    ErpStockMovement,
    ErpStockMovementLine,
    ErpWarehouse,
)
from app.models import User

BERLIN = ZoneInfo("Europe/Berlin")
SIX = Decimal("0.000001")
#: Lagerarten, deren Bestand nicht als verfügbar zählt (LAG-002)
BLOCKED_KINDS = ("quarantine", "scrap")
#: Qualitätsstatus von Chargen, deren Bestand verwendet werden darf (CH-QS-003)
USABLE_BATCH = ("released",)
#: … und die für die Bedarfsplanung als vorhanden zählen: Quarantäne = Wareneingang in Prüfung
PLANNING_BATCH = ("released", "quarantine")
#: Buchungsarten, die reservierten Bestand nicht wegnehmen dürfen (PROD-004, Nr. 56 (6))
RESERVATION_GUARDED = ("issue", "transfer", "production", "delivery")
QUALITY_LABELS = {
    "released": "freigegeben",
    "quarantine": "in Quarantäne",
    "blocked": "gesperrt",
    "recalled": "zurückgerufen",
}


def batch_ok(statuses: tuple[str, ...]):  # noqa: ANN201
    """SQL-Bedingung für Bestandszeilen: ohne Charge oder Charge in einem der Status.
    Erfordert einen OUTER JOIN auf ErpBatch über ErpStockBalance.batch_id."""
    return (ErpStockBalance.batch_id.is_(None)) | (ErpBatch.quality_status.in_(statuses))


class StockError(ValueError):
    """Fachlicher Fehler beim Buchen; `status` ist der HTTP-Status für die Schnittstelle."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Line:
    item_id: uuid.UUID
    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    quantity: Decimal  # mit Vorzeichen, in der Artikeleinheit
    entered_quantity: Decimal | None = None
    entered_unit_id: uuid.UUID | None = None
    #: Charge (0.30.0) – Pflicht bei chargenpflichtigen Artikeln (CH-ART-007)
    batch_id: uuid.UUID | None = None


def today_berlin() -> date:
    return datetime.now(UTC).astimezone(BERLIN).date()


def _locking(db: Session):  # noqa: ANN202
    """FOR UPDATE nur dort, wo die Datenbank es kann (PostgreSQL); SQLite sperrt ohnehin global."""
    return db.get_bind().dialect.name == "postgresql"


def next_number(db: Session, code: str = "LB", year: int | None = None) -> str:
    year = year or today_berlin().year
    stmt = select(ErpNumberRange).where(ErpNumberRange.code == code, ErpNumberRange.year == year)
    if _locking(db):
        # erster Beleg des Jahres: gleichzeitige Anlage der Zeile ohne Fehler (0.37.0)
        db.execute(
            pg_insert(ErpNumberRange)
            .values(code=code, year=year, next_value=1)
            .on_conflict_do_nothing()
        )
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar()
    if row is None:
        row = ErpNumberRange(code=code, year=year, next_value=1)
        db.add(row)
        db.flush()
    value = row.next_value
    row.next_value = value + 1
    return f"{code}-{year}-{value:05d}"


def _balance(
    db: Session,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    batch_id: uuid.UUID | None = None,
) -> ErpStockBalance:
    stmt = select(ErpStockBalance).where(
        ErpStockBalance.item_id == item_id,
        ErpStockBalance.bin_id == bin_id,
        ErpStockBalance.batch_id.is_(None)
        if batch_id is None
        else ErpStockBalance.batch_id == batch_id,
    )
    if _locking(db):
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar()
    if row is not None:
        return row
    # Erste Buchung auf diesem Platz: anlegen; legt eine andere Buchung gleichzeitig dieselbe
    # Zeile an, gewinnt die Eindeutigkeit – dann die vorhandene Zeile sperren.
    try:
        with db.begin_nested():
            row = ErpStockBalance(
                item_id=item_id,
                bin_id=bin_id,
                warehouse_id=warehouse_id,
                batch_id=batch_id,
                quantity=Decimal(0),
            )
            db.add(row)
            db.flush()
    except IntegrityError:
        row = db.execute(stmt).scalar_one()
    return row


def find_idempotent(db: Session, user: User, key: str | None) -> ErpStockMovement | None:
    if not key:
        return None
    return db.execute(
        select(ErpStockMovement).where(
            ErpStockMovement.posted_by == user.id, ErpStockMovement.idempotency_key == key
        )
    ).scalar()


def inventory_lock(
    db: Session, warehouse_ids: set[uuid.UUID], own: uuid.UUID | None = None
) -> str | None:
    """Meldung, wenn eines der Lager in einer laufenden Inventur gesperrt ist (INV-004)."""
    if not warehouse_ids:
        return None
    stmt = (
        select(ErpInventory.number, ErpWarehouse.code)
        .join(ErpInventoryWarehouse, ErpInventoryWarehouse.inventory_id == ErpInventory.id)
        .join(ErpWarehouse, ErpWarehouse.id == ErpInventoryWarehouse.warehouse_id)
        .where(
            ErpInventory.status.in_(INVENTORY_LOCKING),
            ErpInventoryWarehouse.warehouse_id.in_(warehouse_ids),
        )
        .order_by(ErpInventory.number, ErpWarehouse.code)
    )
    if own is not None:
        stmt = stmt.where(ErpInventory.id != own)
    row = db.execute(stmt).first()
    if row is None:
        return None
    return (
        f"Lager {row.code} ist wegen der laufenden Inventur {row.number} gesperrt. "
        "Buchungen sind erst nach Abschluss oder Abbruch der Inventur möglich."
    )


def post(  # noqa: PLR0913
    db: Session,
    user: User,
    *,
    movement_type: str,
    lines: list[Line],
    booking_date: date,
    reason_id: uuid.UUID | None = None,
    reference: str | None = None,
    note: str | None = None,
    idempotency_key: str | None = None,
    reverses_id: uuid.UUID | None = None,
    describe: dict | None = None,
    reservation_owner: uuid.UUID | None = None,
    inventory_id: uuid.UUID | None = None,
) -> ErpStockMovement:
    """Bucht einen Beleg. Prüfungen der Eingaben (Rechte, Artikel, Plätze) macht der Aufrufer.

    Reservierter Bestand (Fertigungsaufträge) darf durch Auslagern, Umlagern und Verbrauch
    nicht unterschritten werden – außer durch den Auftrag `reservation_owner` selbst.

    Lager mit laufender Inventur sind für alle Buchungen gesperrt (INV-004) – außer für die
    Buchung der Inventur `inventory_id` selbst."""
    if not lines:
        raise StockError("Keine Buchungszeilen.", 422)
    if message := inventory_lock(db, {line.warehouse_id for line in lines}, inventory_id):
        raise StockError(message, 409)
    batches = _check_batches(db, lines, movement_type)
    # Biolager (0.37.3, Nr. 68): Bio-Artikel nur ins Biolager, ins Biolager nur Bio-Artikel
    if message := organic.check_lines(db, lines, movement_type):
        raise StockError(message, 422)
    # Feste Sperrreihenfolge verhindert Verklemmungen bei gleichzeitigen Buchungen
    ordered = sorted(
        lines, key=lambda line: (str(line.item_id), str(line.bin_id), str(line.batch_id))
    )
    balances = {}
    for line in ordered:
        key = (line.item_id, line.bin_id, line.batch_id)
        if key not in balances:
            balances[key] = _balance(
                db, line.item_id, line.bin_id, line.warehouse_id, line.batch_id
            )
    for line in ordered:
        row = balances[(line.item_id, line.bin_id, line.batch_id)]
        new = (row.quantity + line.quantity).quantize(SIX)
        if new < 0:
            where = (
                f"der Charge {batches[line.batch_id].batch_number} auf diesem Lagerplatz"
                if line.batch_id
                else "auf diesem Lagerplatz"
            )
            raise StockError(
                f"Nicht genug Bestand {where}: vorhanden {_plain(row.quantity)}.",
            )
        if line.quantity < 0 and movement_type in RESERVATION_GUARDED:
            held = _reserved(db, line, reservation_owner)
            if new < held:
                raise StockError(
                    f"{_plain(held)} davon sind für Fertigungsaufträge reserviert – frei sind "
                    f"nur {_plain(max(row.quantity - held, Decimal(0)))}.",
                )
        row.quantity = new
        row.updated_at = datetime.now(UTC)

    movement = ErpStockMovement(
        doc_number=next_number(db),
        movement_type=movement_type,
        reason_id=reason_id,
        reference=reference,
        note=note,
        booking_date=booking_date,
        posted_by=user.id,
        reverses_id=reverses_id,
        idempotency_key=idempotency_key,
    )
    db.add(movement)
    db.flush()
    for line in lines:
        db.add(
            ErpStockMovementLine(
                movement_id=movement.id,
                item_id=line.item_id,
                warehouse_id=line.warehouse_id,
                bin_id=line.bin_id,
                quantity=line.quantity.quantize(SIX),
                entered_quantity=line.entered_quantity,
                entered_unit_id=line.entered_unit_id,
                batch_id=line.batch_id,
            )
        )
    audit.record(
        db,
        "erp.stock.posted",
        actor_id=user.id,
        entity="erp_stock_movement",
        entity_id=movement.id,
        details={
            "doc": movement.doc_number,
            "type": movement_type,
            "lines": len(lines),
            "backdated": booking_date < today_berlin(),
            **(describe or {}),
        },
    )
    db.flush()
    return movement


def _reserved(db: Session, line: Line, owner: uuid.UUID | None) -> Decimal:
    r = ErpProductionReservation
    stmt = select(func.coalesce(func.sum(r.quantity), 0)).where(
        r.item_id == line.item_id,
        r.bin_id == line.bin_id,
        r.batch_id.is_(None) if line.batch_id is None else r.batch_id == line.batch_id,
    )
    if owner is not None:
        stmt = stmt.where(r.order_id != owner)
    return Decimal(db.execute(stmt).scalar_one())


def _check_batches(db: Session, lines: list[Line], movement_type: str) -> dict[uuid.UUID, ErpBatch]:
    """Chargenregeln (CH-ART-007, CH-QS-003): Chargenpflicht ↔ Charge, Charge passt zum Artikel,
    Entnahme (Auslagern) nur aus freigegebenen Chargen. Storno bucht exakt zurück."""
    batches: dict[uuid.UUID, ErpBatch] = {}
    items: dict[uuid.UUID, ErpItem] = {}
    for line in lines:
        item = items.get(line.item_id) or db.get(ErpItem, line.item_id)
        items[line.item_id] = item
        if line.batch_id is None:
            if item.lot_managed and movement_type != "reversal":
                raise StockError(
                    f"{item.item_number} ist chargenpflichtig – bitte eine Charge angeben.", 422
                )
            continue
        batch = batches.get(line.batch_id) or db.get(ErpBatch, line.batch_id)
        if batch is None or batch.item_id != item.id:
            raise StockError("Die Charge gehört nicht zu diesem Artikel.", 422)
        if not item.lot_managed and movement_type != "reversal":
            raise StockError(f"{item.item_number} ist nicht chargenpflichtig.", 422)
        batches[batch.id] = batch
        if (
            movement_type in ("issue", "production", "delivery")
            and line.quantity < 0
            and batch.quality_status != "released"
        ):
            raise StockError(
                f"Die Charge {batch.batch_number} ist "
                f"{QUALITY_LABELS[batch.quality_status]} – keine Entnahme möglich.",
            )
    return batches


def reverse(db: Session, user: User, original: ErpStockMovement) -> ErpStockMovement:
    """Storno als Gegenbuchung mit eigenem Beleg; der Originalbeleg bleibt unverändert."""
    if original.movement_type == "reversal":
        raise StockError("Ein Storno kann nicht storniert werden.")
    if db.execute(
        select(ErpStockMovement.id).where(ErpStockMovement.reverses_id == original.id)
    ).first():
        raise StockError("Dieser Beleg ist bereits storniert.")
    lines = [
        Line(row.item_id, row.warehouse_id, row.bin_id, -row.quantity, batch_id=row.batch_id)
        for row in db.execute(
            select(ErpStockMovementLine).where(ErpStockMovementLine.movement_id == original.id)
        ).scalars()
    ]
    return post(
        db,
        user,
        movement_type="reversal",
        lines=lines,
        booking_date=today_berlin(),
        reason_id=original.reason_id,
        reference=original.doc_number,
        note=f"Storno von {original.doc_number}",
        reverses_id=original.id,
        describe={"reverses": original.doc_number},
    )


def check_consistency(db: Session) -> list[dict]:
    """Prüflauf (DB-ERP-005): Summe der Journalzeilen je Artikel/Platz/Charge = Bestand?"""
    journal = dict(
        ((item, bin_, batch), total)
        for item, bin_, batch, total in db.execute(
            select(
                ErpStockMovementLine.item_id,
                ErpStockMovementLine.bin_id,
                ErpStockMovementLine.batch_id,
                func.sum(ErpStockMovementLine.quantity),
            ).group_by(
                ErpStockMovementLine.item_id,
                ErpStockMovementLine.bin_id,
                ErpStockMovementLine.batch_id,
            )
        ).all()
    )
    stored = {
        (b.item_id, b.bin_id, b.batch_id): b.quantity
        for b in db.execute(select(ErpStockBalance)).scalars()
    }
    differences = []
    for key in sorted(set(journal) | set(stored), key=str):
        a = Decimal(journal.get(key) or 0).quantize(SIX)
        b = Decimal(stored.get(key) or 0).quantize(SIX)
        if a != b:
            differences.append(
                {
                    "item_id": key[0],
                    "bin_id": key[1],
                    "journal": a,
                    "balance": b,
                    "batch_id": key[2],
                }
            )
    return differences


def num(value: Decimal) -> str:
    """Zahl für Daten und Schnittstelle (Punkt, ohne überflüssige Nullen): 12, 6.9, 0.001."""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _plain(value: Decimal) -> str:
    """Zahl für deutsche Meldungen (Komma)."""
    text = format(value, "f")
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return text.replace(".", ",")
