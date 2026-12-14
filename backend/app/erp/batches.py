"""Chargen (0.30.0, docs/erp/chargenverwaltung.md): Nummernvergabe, Anlage, Status, Historie.

Bestand einer Charge steht nie in der Charge selbst: er ergibt sich aus den gebuchten Bewegungen
(`erp_stock_balances` / `erp_stock_movement_lines` mit `batch_id`, CH-STAMM-003). Alle Funktionen
schreiben ohne COMMIT – das übernimmt der Aufrufer zusammen mit der Buchung.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.erp import stock as core
from app.erp.models import (
    ErpBatch,
    ErpBatchCounter,
    ErpBatchEvent,
    ErpBatchType,
    ErpItem,
    ErpStockBalance,
    ErpWarehouse,
)
from app.models import User

STATUS_LABELS = {
    "released": "Freigegeben",
    "quarantine": "In Quarantäne",
    "blocked": "Gesperrt",
    "recalled": "Zurückgerufen",
}
STOCK_LABELS = {
    "available": "Verfügbar",
    "reserved": "Vollständig reserviert",
    "empty": "Aufgebraucht",
}
#: Vorbelegung der Chargenart nach Artikelart (änderbar am Artikel)
DEFAULT_TYPE_BY_ITEM = {
    "purchased": "RM",
    "consumable": "RM",
    "semi_finished": "FE",
    "manufactured": "VP",
}
#: Stammdaten, die nach der Anlage geändert werden dürfen (CH-RECHT-002: protokolliert)
EDITABLE = ("supplier_batch_number", "origin_country", "produced_on", "best_before", "note")


class BatchError(ValueError):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class NewBatch:
    """Angaben für eine neue Charge (Wareneingang oder Einlagern)."""

    batch_number: str | None = None  # nur bei manueller Vergabe
    supplier_batch_number: str | None = None
    origin_country: str | None = None
    produced_on: date | None = None
    best_before: date | None = None
    note: str | None = None


# ------------------------------------------------------------------ Nummern


def next_number(db: Session, prefix: str, day: date) -> str:
    """`[Präfix]-[JJJJMMTT]-[laufende Nummer]` je Präfix und Tag (CH-NR-002), parallel sicher."""
    stmt = select(ErpBatchCounter).where(
        ErpBatchCounter.prefix == prefix, ErpBatchCounter.day == day
    )
    if core._locking(db):
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar()
    if row is None:
        row = ErpBatchCounter(prefix=prefix, day=day, next_value=1)
        db.add(row)
        db.flush()
    value = row.next_value
    row.next_value = value + 1
    return f"{prefix}-{day:%Y%m%d}-{value:04d}"


#: Vorbelegte Chargenarten (CH-NR-001); Rohmaterial bis zur Prüfung in Quarantäne (Nr. 55).
#: Migration 0028 legt sie an; fehlt eine (z. B. frische Testdatenbank), entsteht sie bei Bedarf.
DEFAULT_TYPES = (
    ("RM", "Rohmaterialcharge", "quarantine"),
    ("RO", "Röstcharge", "released"),
    ("MI", "Mischcharge", "released"),
    ("VP", "Verpackungscharge", "released"),
    ("FE", "Allgemeine Fertigungscharge", "released"),
)


def default_type(db: Session, prefix: str) -> ErpBatchType:
    found = db.execute(select(ErpBatchType).where(ErpBatchType.prefix == prefix)).scalar()
    if found is not None:
        return found
    name, status = next((n, st) for p, n, st in DEFAULT_TYPES if p == prefix)
    if db.execute(select(ErpBatchType.id).where(ErpBatchType.name == name)).first():
        name = f"{name} ({prefix})"
    row = ErpBatchType(name=name, prefix=prefix, initial_status=status, is_active=True)
    db.add(row)
    db.flush()
    return row


def ensure_defaults(db: Session) -> bool:
    """Fehlende Standard-Chargenarten nachtragen (weder Präfix noch Bezeichnung vorhanden)."""
    added = False
    for prefix, name, _ in DEFAULT_TYPES:
        exists = db.execute(
            select(ErpBatchType.id).where(
                (ErpBatchType.prefix == prefix) | (ErpBatchType.name == name)
            )
        ).first()
        if exists is None:
            default_type(db, prefix)
            added = True
    return added


def batch_type_of(db: Session, item: ErpItem) -> ErpBatchType:
    if item.batch_type_id:
        found = db.get(ErpBatchType, item.batch_type_id)
        if found is not None:
            return found
    return default_type(db, DEFAULT_TYPE_BY_ITEM.get(item.item_type, "FE"))


# ------------------------------------------------------------------ Anlage


def create(  # noqa: PLR0913
    db: Session,
    user: User,
    item: ErpItem,
    data: NewBatch,
    *,
    received_on: date | None = None,
    supplier_id: uuid.UUID | None = None,
    quantity: Decimal = Decimal(0),
    legacy: bool = False,
) -> ErpBatch:
    """Neue Charge anlegen (CH-WE-001/002, CH-NR-002/004). Kein Bestand – der entsteht erst mit
    der Zugangsbuchung."""
    if not item.lot_managed:
        raise BatchError(f"{item.item_number} ist nicht chargenpflichtig.")
    kind = batch_type_of(db, item)
    if not kind.is_active:
        raise BatchError(f"Die Chargenart „{kind.name}“ ist deaktiviert.")
    day = core.today_berlin()
    number = (data.batch_number or "").strip()
    if item.batch_numbering == "manual":
        if not number:
            raise BatchError(
                f"Für {item.item_number} wird die Chargennummer von Hand vergeben – "
                "bitte eintragen."
            )
    elif number:
        raise BatchError(
            f"Für {item.item_number} wird die Chargennummer automatisch vergeben – "
            "bitte leer lassen."
        )
    else:
        number = next_number(db, kind.prefix, day)
    if len(number) > 40:
        raise BatchError("Die Chargennummer ist zu lang (höchstens 40 Zeichen).")
    if db.execute(select(ErpBatch.id).where(ErpBatch.batch_number == number)).first():
        raise BatchError(f"Die Chargennummer {number} ist bereits vergeben.", 409)
    best_before = data.best_before
    base = data.produced_on or received_on or day
    if best_before is None and item.shelf_life_days:
        best_before = base + timedelta(days=item.shelf_life_days)
    if item.best_before_required and best_before is None:
        raise BatchError(f"Für {item.item_number} ist ein Mindesthaltbarkeitsdatum erforderlich.")
    if best_before is not None and best_before < base:
        raise BatchError("Das Mindesthaltbarkeitsdatum liegt vor dem Eingangs-/Herstellungsdatum.")
    batch = ErpBatch(
        batch_number=number,
        item_id=item.id,
        batch_type_id=kind.id,
        supplier_batch_number=_clean(data.supplier_batch_number),
        supplier_id=supplier_id,
        origin_country=_clean(data.origin_country),
        received_on=received_on,
        produced_on=data.produced_on,
        best_before=best_before,
        initial_quantity=quantity,
        quality_status=kind.initial_status,
        is_legacy=legacy,
        note=_clean(data.note),
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(batch)
    db.flush()
    db.add(
        ErpBatchEvent(
            batch_id=batch.id,
            kind="created",
            to_status=batch.quality_status,
            created_by=user.id,
        )
    )
    audit.record(
        db,
        "erp.batch.created",
        actor_id=user.id,
        entity="erp_batch",
        entity_id=batch.id,
        details={"batch_number": number, "status": batch.quality_status},
    )
    return batch


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# ------------------------------------------------------------------ Status und Stammdaten

#: erlaubte Wechsel und das nötige Recht
TRANSITIONS = {
    "released": "erp.batches.release",
    "quarantine": "erp.batches.block",
    "blocked": "erp.batches.block",
    "recalled": "erp.batches.block",
}


def change_status(
    db: Session, user: User, batch: ErpBatch, status: str, reason: str | None
) -> None:
    """Qualitätsstatus wechseln (CH-QS-001). Sperren/Rückruf brauchen einen Grund."""
    if status not in STATUS_LABELS:
        raise BatchError("Unbekannter Status.")
    if status == batch.quality_status:
        raise BatchError(f"Die Charge ist bereits {STATUS_LABELS[status].lower()}.", 409)
    if status in ("blocked", "recalled") and not (reason or "").strip():
        raise BatchError("Bitte einen Grund angeben.")
    previous = batch.quality_status
    batch.quality_status = status
    batch.version += 1
    batch.updated_by = user.id
    db.add(
        ErpBatchEvent(
            batch_id=batch.id,
            kind="status",
            from_status=previous,
            to_status=status,
            reason=_clean(reason),
            created_by=user.id,
        )
    )
    audit.record(
        db,
        "erp.batch.status",
        actor_id=user.id,
        entity="erp_batch",
        entity_id=batch.id,
        details={"from": previous, "to": status},
    )


def update(db: Session, user: User, batch: ErpBatch, values: dict) -> dict:
    """Stammdaten ändern – nie Bestand (CH-STAMM-003). Gibt die Änderungen zurück."""
    item = db.get(ErpItem, batch.item_id)
    changes = {}
    for key in EDITABLE:
        if key not in values:
            continue
        new = values[key]
        if isinstance(new, str):
            new = _clean(new)
        old = getattr(batch, key)
        if new != old:
            changes[key] = [_text(old), _text(new)]
            setattr(batch, key, new)
    if item.best_before_required and batch.best_before is None:
        raise BatchError(f"Für {item.item_number} ist ein Mindesthaltbarkeitsdatum erforderlich.")
    if not changes:
        return {}
    batch.version += 1
    batch.updated_by = user.id
    db.add(
        ErpBatchEvent(
            batch_id=batch.id,
            kind="edited",
            changes=json.dumps(changes, ensure_ascii=False),
            created_by=user.id,
        )
    )
    # Prüfprotokoll nur mit Feldnamen (keine Inhalte, SEC-003)
    audit.record(
        db,
        "erp.batch.updated",
        actor_id=user.id,
        entity="erp_batch",
        entity_id=batch.id,
        details={"fields": sorted(changes)},
    )
    return changes


def _text(value) -> str | None:  # noqa: ANN001
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


# ------------------------------------------------------------------ Bestand und Vorschlag


def stock_of(
    db: Session, batch_ids: list[uuid.UUID], allowed: set[uuid.UUID] | None = None
) -> dict[uuid.UUID, Decimal]:
    """Bestand je Charge (in den sichtbaren Lagern)."""
    if not batch_ids:
        return {}
    stmt = (
        select(ErpStockBalance.batch_id, func.sum(ErpStockBalance.quantity))
        .where(ErpStockBalance.batch_id.in_(batch_ids))
        .group_by(ErpStockBalance.batch_id)
    )
    if allowed is not None:
        stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed or [uuid.UUID(int=0)]))
    return {k: Decimal(v or 0) for k, v in db.execute(stmt).all()}


def stock_state(quantity: Decimal) -> str:
    """Bestandsstatus (CH-QS-002); „vollständig reserviert“ kommt mit den Reservierungen."""
    return "available" if quantity > 0 else "empty"


def suggest(
    db: Session, item: ErpItem, bin_id: uuid.UUID | None, allowed: set[uuid.UUID] | None
) -> list[tuple[ErpBatch, ErpStockBalance]]:
    """Chargen mit Bestand in der Reihenfolge der Entnahmestrategie (CH-ART-005):
    FIFO = älteste zuerst, FEFO = kürzestes MHD zuerst; manuell = nach Nummer.
    Nicht freigegebene Chargen stehen am Ende (zum Umlagern/Korrigieren)."""
    stmt = (
        select(ErpBatch, ErpStockBalance)
        .join(ErpStockBalance, ErpStockBalance.batch_id == ErpBatch.id)
        .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
        .where(ErpBatch.item_id == item.id, ErpStockBalance.quantity > 0)
    )
    if bin_id is not None:
        stmt = stmt.where(ErpStockBalance.bin_id == bin_id)
    if allowed is not None:
        stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed or [uuid.UUID(int=0)]))
    rows = list(db.execute(stmt).all())
    far = date.max

    def order(row):  # noqa: ANN001, ANN202
        batch: ErpBatch = row[0]
        usable = batch.quality_status in core.USABLE_BATCH
        received = batch.received_on or batch.produced_on or batch.created_at.date()
        if item.pick_strategy == "fefo":
            key = (batch.best_before or far, received, batch.batch_number)
        elif item.pick_strategy == "fifo":
            key = (received, batch.batch_number)
        else:
            key = (batch.batch_number,)
        return (not usable, *key)

    return sorted(rows, key=order)


# ---------------------------------------------------- nach der Prüfung umbuchen (0.33.0)

#: Organisationseinstellung: Lagerplatz, in den geprüfte Wareneingänge gebucht werden (Nr. 58 (5))
RELEASE_TARGET_BIN = "erp_release_target_bin"


def move_after_release(
    db: Session,
    user: User,
    batch: ErpBatch,
    allowed: set[uuid.UUID] | None,
) -> list[str]:
    """Nach der Freigabe: Bestand der Charge aus Wareneingangslagern (Lagerart „Wareneingang“)
    in den eingestellten Lagerplatz umbuchen – je Platz eine Umlagerung. Gibt die Belege zurück.
    Ohne Einstellung oder ohne Bestand im Wareneingang geschieht nichts."""
    from app.erp.models import ErpBin  # noqa: PLC0415
    from app.files import organization as ORG  # noqa: PLC0415

    raw = ORG.get(db, RELEASE_TARGET_BIN)
    if not raw:
        return []
    try:
        target = db.get(ErpBin, uuid.UUID(raw))
    except ValueError:
        return []
    if target is None or not target.is_active:
        return []
    target_wh = db.get(ErpWarehouse, target.warehouse_id)
    if target_wh is None or not target_wh.is_active or target_wh.kind == "receiving":
        return []
    if allowed is not None and target_wh.id not in allowed:
        return []
    docs = []
    rows = db.execute(
        select(ErpStockBalance, ErpWarehouse)
        .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
        .where(
            ErpStockBalance.batch_id == batch.id,
            ErpStockBalance.quantity > 0,
            ErpWarehouse.kind == "receiving",
        )
    ).all()
    for balance, warehouse in rows:
        if allowed is not None and warehouse.id not in allowed:
            continue
        quantity = balance.quantity
        movement = core.post(
            db,
            user,
            movement_type="transfer",
            lines=[
                core.Line(
                    batch.item_id, warehouse.id, balance.bin_id, -quantity, batch_id=batch.id
                ),
                core.Line(batch.item_id, target_wh.id, target.id, quantity, batch_id=batch.id),
            ],
            booking_date=core.today_berlin(),
            reference=batch.batch_number,
            note="Wareneingang geprüft – ins Rohmateriallager umgebucht",
            describe={"after_release": True},
        )
        docs.append(movement.doc_number)
    return docs
