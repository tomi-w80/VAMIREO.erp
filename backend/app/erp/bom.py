"""Stücklisten: Prüfregeln und Auflösung (BOM-002 … BOM-007, AT-07, AT-08, AT-10).

Reine Rechenlogik ohne HTTP. Mengen ausschließlich als `Decimal`.

- Einheiten: Eine Zeile darf die Einheit der Komponente oder eine Einheit **derselben Dimension**
  mit Umrechnungsfaktor verwenden (z. B. g für einen Artikel in kg). Alles andere wird abgewiesen.
- Ausschuss ist ein **Zuschlag**: Bedarf = Menge × (1 + Ausschuss % / 100).
- Unterstufen werden immer über ihre **freigegebene** Stückliste aufgelöst.
- Bedarfsmengen werden auf sechs Nachkommastellen **aufgerundet** (nie zu knapp planen).
"""

import uuid
from dataclasses import dataclass, field
from decimal import ROUND_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.erp import stock as core
from app.erp.models import (
    ErpBatch,
    ErpBom,
    ErpBomLine,
    ErpItem,
    ErpProductionReservation,
    ErpStockBalance,
    ErpUnit,
    ErpWarehouse,
)

#: Kopfartikel einer Stückliste (BOM-001: „fertigungsfähige Artikel“)
HEAD_TYPES = ("manufactured", "semi_finished")
#: Schutzgrenze gegen Endlosauflösung (BOM-002: ohne künstliche Tiefe, aber mit Grenze)
MAX_DEPTH = 25
STEP = Decimal("0.000001")
ZERO = Decimal(0)


class BomError(ValueError):
    """Fachlicher Fehler mit verständlicher Meldung."""


def released_bom(db: Session, item_id: uuid.UUID) -> ErpBom | None:
    return db.execute(
        select(ErpBom).where(ErpBom.item_id == item_id, ErpBom.status == "released")
    ).scalar_one_or_none()


def unit_factor(line_unit: ErpUnit, item_unit: ErpUnit) -> Decimal:
    """Faktor von der Zeileneinheit zur Einheit des Artikels (BOM-004: ungültige Einheiten
    abweisen)."""
    if line_unit.id == item_unit.id:
        return Decimal(1)
    if (
        line_unit.dimension != item_unit.dimension
        or line_unit.dimension == "package"
        or not line_unit.factor
        or not item_unit.factor
    ):
        raise BomError(
            f"Einheit „{line_unit.code}“ passt nicht zur Artikeleinheit „{item_unit.code}“."
        )
    return line_unit.factor / item_unit.factor


def round_up(value: Decimal) -> Decimal:
    return value.quantize(STEP, rounding=ROUND_UP)


def _label(db: Session, item_id: uuid.UUID) -> str:
    item = db.get(ErpItem, item_id)
    return item.item_number if item else str(item_id)


def find_cycle(db: Session, head_id: uuid.UUID, component_ids: list[uuid.UUID]) -> list[str] | None:
    """Weg vom Kopfartikel über freigegebene Stücklisten zurück zu ihm selbst (BOM-004, AT-08).

    Liefert die Artikelnummern des Kreises, z. B. ["A", "B", "A"], sonst `None`.
    """
    children_cache: dict[uuid.UUID, list[uuid.UUID]] = {}

    def children(item_id: uuid.UUID) -> list[uuid.UUID]:
        if item_id == head_id:
            return list(component_ids)
        if item_id not in children_cache:
            bom = released_bom(db, item_id)
            children_cache[item_id] = (
                list(
                    db.execute(
                        select(ErpBomLine.component_id).where(ErpBomLine.bom_id == bom.id)
                    ).scalars()
                )
                if bom
                else []
            )
        return children_cache[item_id]

    done: set[uuid.UUID] = set()

    def visit(item_id: uuid.UUID, path: list[uuid.UUID]) -> list[uuid.UUID] | None:
        for child in children(item_id):
            if child == head_id:
                return [*path, child]
            if child in done or child in path:
                continue
            found = visit(child, [*path, child])
            if found:
                return found
        done.add(item_id)
        return None

    found = visit(head_id, [head_id])
    return [_label(db, i) for i in found] if found else None


# ------------------------------------------------------------------ Auflösung


@dataclass
class TreeRow:
    level: int
    item_id: uuid.UUID
    item_number: str
    name1: str
    unit: str
    item_type: str
    #: Bruttobedarf auf dieser Stufe
    required: Decimal
    #: aus vorhandenem Bestand gedeckt (nur Halbfertig-/Fertigungsteile mit Stückliste)
    from_stock: Decimal
    #: selbst zu fertigen (Teile mit freigegebener Stückliste)
    to_make: Decimal
    has_bom: bool
    bom_version: int | None


@dataclass
class SumRow:
    item_id: uuid.UUID
    item_number: str
    name1: str
    unit: str
    item_type: str
    required: Decimal
    available: Decimal | None
    from_stock: Decimal
    shortage: Decimal | None
    #: buy = beschaffen, make = fertigen, supply = Beistellung vom Kunden, none = genug Bestand
    action: str
    has_bom: bool


@dataclass
class Explosion:
    item_id: uuid.UUID
    quantity: Decimal
    bom_id: uuid.UUID
    bom_version: int
    use_stock: bool
    stock_known: bool
    tree: list[TreeRow] = field(default_factory=list)
    summary: list[SumRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def available_stock(
    db: Session, item_ids: set[uuid.UUID], allowed: set[uuid.UUID] | None
) -> dict[uuid.UUID, Decimal]:
    """Freier Bestand je Artikel in den sichtbaren Lagern, ohne Sperr- und Ausschusslager."""
    if not item_ids:
        return {}
    stmt = (
        select(ErpStockBalance.item_id, func.sum(ErpStockBalance.quantity))
        .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
        .outerjoin(ErpBatch, ErpBatch.id == ErpStockBalance.batch_id)
        .where(
            ErpStockBalance.item_id.in_(item_ids),
            ErpWarehouse.kind.not_in(core.BLOCKED_KINDS),
            core.batch_ok(core.USABLE_BATCH),
        )
        .group_by(ErpStockBalance.item_id)
    )
    if allowed is not None:
        if not allowed:
            return {}
        stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed))
    found = {k: Decimal(v or 0) for k, v in db.execute(stmt).all()}
    # für Fertigungsaufträge reserviert = nicht frei (PROD-004)
    r = ErpProductionReservation
    held = select(r.item_id, func.sum(r.quantity)).where(r.item_id.in_(item_ids))
    if allowed is not None:
        held = held.where(r.warehouse_id.in_(allowed))
    for item_id, quantity in db.execute(held.group_by(r.item_id)).all():
        found[item_id] = found.get(item_id, ZERO) - Decimal(quantity or 0)
    return found


def _lines(db: Session, bom: ErpBom) -> list[ErpBomLine]:
    return list(
        db.execute(
            select(ErpBomLine).where(ErpBomLine.bom_id == bom.id).order_by(ErpBomLine.position)
        ).scalars()
    )


def explode(  # noqa: C901, PLR0913, PLR0915
    db: Session,
    head: ErpItem,
    quantity: Decimal,
    *,
    bom: ErpBom | None = None,
    use_stock: bool = True,
    allowed: set[uuid.UUID] | None = None,
    stock_known: bool = True,
) -> Explosion:
    """Mehrstufige Auflösung bis zu den Einkaufsteilen (BOM-003, BOM-006, BOM-007).

    Mit `use_stock` wird vorhandener Bestand von Teilen mit eigener Stückliste zuerst
    verwendet; nur der Rest wird gefertigt und weiter aufgelöst (AT-10, keine Doppelrechnung).
    """
    if quantity <= 0:
        raise BomError("Die Menge muss größer als 0 sein.")
    bom = bom or released_bom(db, head.id)
    if bom is None:
        raise BomError(f"Für {head.item_number} gibt es keine freigegebene Stückliste.")
    use_stock = use_stock and stock_known
    units = {u.id: u for u in db.execute(select(ErpUnit)).scalars()}
    items: dict[uuid.UUID, ErpItem] = {head.id: head}
    boms: dict[uuid.UUID, ErpBom | None] = {head.id: bom}
    result = Explosion(
        item_id=head.id,
        quantity=quantity,
        bom_id=bom.id,
        bom_version=bom.version,
        use_stock=use_stock,
        stock_known=stock_known,
    )
    today = core.today_berlin()
    warned: set[tuple[str, uuid.UUID]] = set()

    def warn(kind: str, item: ErpItem, text: str) -> None:
        if (kind, item.id) not in warned:
            warned.add((kind, item.id))
            result.warnings.append(text)

    def item(item_id: uuid.UUID) -> ErpItem:
        if item_id not in items:
            items[item_id] = db.get(ErpItem, item_id)
        return items[item_id]

    def bom_of(item_id: uuid.UUID) -> ErpBom | None:
        if item_id not in boms:
            boms[item_id] = released_bom(db, item_id)
        return boms[item_id]

    # Freier Bestand je Artikel; `remaining` wird beim Verwenden heruntergezählt (AT-10)
    stock: dict[uuid.UUID, Decimal] = {}
    remaining: dict[uuid.UUID, Decimal] = {}

    def free(item_id: uuid.UUID) -> Decimal:
        if item_id not in remaining:
            stock[item_id] = available_stock(db, {item_id}, allowed).get(item_id, ZERO)
            remaining[item_id] = stock[item_id]
        return remaining[item_id]

    totals: dict[uuid.UUID, dict[str, Decimal]] = {}

    def add_total(item_id: uuid.UUID, required: Decimal, from_stock: Decimal) -> None:
        entry = totals.setdefault(item_id, {"required": ZERO, "from_stock": ZERO})
        entry["required"] += required
        entry["from_stock"] += from_stock

    def walk(current: ErpBom, make_qty: Decimal, level: int, path: tuple[uuid.UUID, ...]) -> None:
        if level > MAX_DEPTH:
            raise BomError(f"Mehr als {MAX_DEPTH} Stufen – bitte Stücklisten prüfen.")
        factor = make_qty / current.base_quantity
        for line in _lines(db, current):
            comp = item(line.component_id)
            if comp.id in path:
                raise BomError(
                    "Kreisbezug: " + " → ".join(item(i).item_number for i in (*path, comp.id))
                )
            need = round_up(
                line.quantity
                * unit_factor(units[line.unit_id], units[comp.unit_id])
                * (1 + line.scrap_percent / 100)
                * factor
            )
            sub = bom_of(comp.id)
            if comp.passive_on(today):
                warn("passive", comp, f"{comp.item_number} ist passiv gesetzt.")
            if sub is None and comp.item_type in HEAD_TYPES:
                warn(
                    "nobom",
                    comp,
                    f"{comp.item_number} ist ein Fertigungsteil ohne freigegebene Stückliste.",
                )
            taken = ZERO
            if sub is not None and use_stock:
                taken = min(free(comp.id), need)
                remaining[comp.id] -= taken
            to_make = need - taken if sub is not None else ZERO
            result.tree.append(
                TreeRow(
                    level=level,
                    item_id=comp.id,
                    item_number=comp.item_number,
                    name1=comp.name1,
                    unit=units[comp.unit_id].code,
                    item_type=comp.item_type,
                    required=need,
                    from_stock=taken,
                    to_make=to_make,
                    has_bom=sub is not None,
                    bom_version=sub.version if sub else None,
                )
            )
            add_total(comp.id, need, taken)
            if sub is not None and to_make > 0:
                walk(sub, to_make, level + 1, (*path, comp.id))

    walk(bom, quantity, 1, (head.id,))

    for item_id, entry in totals.items():
        comp = item(item_id)
        has_bom = bom_of(item_id) is not None
        required, taken = entry["required"], entry["from_stock"]
        avail = None
        if stock_known:
            free(item_id)  # lädt den Bestand, falls noch nicht geschehen
            avail = stock[item_id]
        if has_bom:
            to_make = required - taken
            shortage = to_make
            action = "make" if to_make > 0 else "none"
        else:
            shortage = max(required - avail, ZERO) if avail is not None else None
            if shortage is None or shortage > 0:
                if comp.item_type in HEAD_TYPES:
                    action = "make"
                elif comp.item_type == "supplied":
                    # Beistellung (0.6.0, Nr. 64): kommt vom Kunden, wird nicht bestellt
                    action = "supply"
                else:
                    action = "buy"
            else:
                action = "none"
        result.summary.append(
            SumRow(
                item_id=item_id,
                item_number=comp.item_number,
                name1=comp.name1,
                unit=units[comp.unit_id].code,
                item_type=comp.item_type,
                required=required,
                available=avail,
                from_stock=taken,
                shortage=shortage,
                action=action,
                has_bom=has_bom,
            )
        )
    result.summary.sort(key=lambda r: (not r.has_bom, r.item_number))
    return result
