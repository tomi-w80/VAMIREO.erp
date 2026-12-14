"""Bedarfsauflösung (0.32.0, VOR-003/004/007, BOM-003, EK-003, Nr. 54, Nr. 57).

Ein Planungslauf rechnet für alle lagergeführten Kauf- und Fertigungsteile, Stufe für Stufe
über die freigegebenen Stücklisten:

    ermittelter Bestand = Bestand + Zulauf − Bedarf
    Bestand  = Lagerbestand (ohne Sperr-/Ausschusslager; Chargen freigegeben oder in Quarantäne)
    Zulauf   = offene Bestellmengen (Kaufteile) bzw. Restmengen offener Fertigungsaufträge
    Bedarf   = bestätigte, nicht gelieferte Kundenaufträge
             + noch nicht verbrauchtes Material offener Fertigungsaufträge
             + Sekundärbedarf aus den Fertigungsvorschlägen der übergeordneten Stufen

Liegt der ermittelte Bestand unter dem Mindestbestand oder unter 0, entsteht ein Vorschlag:
Fertigungsvorschlag (Teile mit freigegebener Stückliste) oder Bestellvorschlag (Einkaufsteile,
Verbrauchsmaterial). Menge = Sollbestand (sonst Mindestbestand bzw. 0) − ermittelter Bestand,
dann Mindestlos und Rundung (Nr. 54 d). Reservierungen werden nicht zusätzlich abgezogen – sie
sind Teil des Materialbedarfs der Fertigungsaufträge (Nr. 57 (3)).

`sync` schreibt das Ergebnis in die Vorschläge (anlegen, aktualisieren, schließen); kein COMMIT.
"""

import json
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import audit
from app.erp import bom as BOM
from app.erp import delivery as DL
from app.erp import stock as core
from app.erp.models import (
    ACTIVE_ORDER_STATUSES,
    ErpBatch,
    ErpBom,
    ErpBomLine,
    ErpItem,
    ErpProductionComponent,
    ErpProductionOrder,
    ErpProductionProposal,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseProposal,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockBalance,
    ErpUnit,
    ErpWarehouse,
)
from app.models import utcnow

#: Kaufteile (Bestellvorschlag) und Fertigungsteile (Fertigungsvorschlag, mit Stückliste)
BUY = ("purchased", "consumable")
MAKE = BOM.HEAD_TYPES
#: Fertigungsaufträge, die als Zulauf bzw. Materialbedarf zählen (VOR-004)
OPEN_PRODUCTION = ("draft", "planned", "released", "in_progress", "partial")
ZERO = Decimal(0)
SIX = core.SIX
THOUSANDTH = Decimal("0.001")
#: feste Sperre, damit gleichzeitige Planungsläufe nacheinander laufen (PostgreSQL)
LOCK_KEY = 4_711_032


def lot_size(raw: Decimal, min_lot: Decimal | None, rounding: Decimal | None) -> Decimal:
    """Mindestlos und Rundung (Nr. 54 d): 130 mit Mindestlos 60 und Rundung 30 → 150."""
    quantity = raw
    if min_lot is not None and quantity < min_lot:
        quantity = min_lot
    if rounding is not None and rounding > 0:
        quantity = (quantity / rounding).to_integral_value(rounding=ROUND_CEILING) * rounding
    return quantity.quantize(SIX)


@dataclass
class Demand:
    """Bedarfslage eines Artikels; für Kaufteile ist `on_order` die offene Bestellmenge, für
    Fertigungsteile die Restmenge offener Fertigungsaufträge."""

    stock: Decimal
    on_order: Decimal
    min_stock: Decimal | None
    target_stock: Decimal | None
    demand: Decimal = ZERO
    min_lot: Decimal | None = None
    rounding: Decimal | None = None
    sources: list[dict] = field(default_factory=list)

    @property
    def effective(self) -> Decimal:
        return self.stock + self.on_order - self.demand

    @property
    def needed(self) -> bool:
        return (self.min_stock is not None and self.effective < self.min_stock) or (
            self.effective < 0
        )

    @property
    def raw_quantity(self) -> Decimal | None:
        """Menge vor Losgröße; leer, wenn nur der Mindestbestand unterschritten ist und kein
        Sollbestand gepflegt ist (Klärung „Kein Sollbestand“)."""
        if not self.needed:
            return None
        if self.target_stock is not None:
            goal = self.target_stock
        elif self.effective < 0:
            goal = self.min_stock if self.min_stock is not None else ZERO
        else:
            return None
        return max(goal - self.effective, ZERO)

    @property
    def quantity(self) -> Decimal | None:
        raw = self.raw_quantity
        if raw is None:
            return None
        # Vorschläge auf drei Nachkommastellen aufrunden (nie zu knapp, z. B. 161,604 kg)
        raw = raw.quantize(THOUSANDTH, rounding=ROUND_CEILING)
        return lot_size(raw, self.min_lot, self.rounding)


@dataclass
class ItemPlan:
    item: ErpItem
    kind: str  # buy | make
    demand: Demand
    level: int
    bom: ErpBom | None = None
    #: verwendete Menge für die Auflösung (Handmenge des offenen Vorschlags oder berechnet)
    planned: Decimal | None = None


def _sum(rows) -> dict[uuid.UUID, Decimal]:  # noqa: ANN001
    return {k: Decimal(v or 0) for k, v in rows}


def _stock(db: Session) -> dict[uuid.UUID, Decimal]:
    return _sum(
        db.execute(
            select(ErpStockBalance.item_id, func.sum(ErpStockBalance.quantity))
            .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
            .outerjoin(ErpBatch, ErpBatch.id == ErpStockBalance.batch_id)
            .where(
                ErpWarehouse.kind.not_in(core.BLOCKED_KINDS),
                # Quarantäne zählt für die Planung (Nr. 56 (8)), gesperrt/zurückgerufen nicht
                core.batch_ok(core.PLANNING_BATCH),
            )
            .group_by(ErpStockBalance.item_id)
        ).all()
    )


def on_order(db: Session) -> dict[uuid.UUID, Decimal]:
    line = ErpPurchaseOrderLine
    return _sum(
        db.execute(
            select(line.item_id, func.sum(line.quantity - line.received_qty - line.cancelled_qty))
            .join(ErpPurchaseOrder, ErpPurchaseOrder.id == line.order_id)
            .where(ErpPurchaseOrder.status.in_(ACTIVE_ORDER_STATUSES))
            .group_by(line.item_id)
        ).all()
    )


def _add(target: dict, item_id: uuid.UUID, quantity: Decimal, source: dict | None) -> None:
    entry = target.setdefault(item_id, {"quantity": ZERO, "sources": []})
    entry["quantity"] += quantity
    if source is not None:
        entry["sources"].append(source)


def _production(db: Session, needs: dict) -> dict[uuid.UUID, Decimal]:
    """Zulauf aus offenen Fertigungsaufträgen; deren offenes Material als Bedarf in `needs`."""
    supply: dict[uuid.UUID, Decimal] = {}
    orders = list(
        db.execute(
            select(ErpProductionOrder).where(ErpProductionOrder.status.in_(OPEN_PRODUCTION))
        ).scalars()
    )
    by_id = {o.id: o for o in orders}
    for order in orders:
        rest = max(order.quantity - order.produced_quantity, ZERO)
        supply[order.item_id] = supply.get(order.item_id, ZERO) + rest
    if not orders:
        return supply
    for comp in db.execute(
        select(ErpProductionComponent).where(ErpProductionComponent.order_id.in_(list(by_id)))
    ).scalars():
        order = by_id[comp.order_id]
        rest = max(order.quantity - order.produced_quantity, ZERO)
        need = (comp.per_unit * rest).quantize(SIX, rounding=ROUND_CEILING)
        if need > 0:
            _add(
                needs,
                comp.item_id,
                need,
                {
                    "kind": "production_order",
                    "id": str(order.id),
                    "label": order.order_number,
                    "quantity": core.num(need),
                },
            )
    return supply


def _sales(db: Session, needs: dict, items: dict[uuid.UUID, ErpItem], units: dict) -> None:
    """Bestätigte, nicht als geliefert gekennzeichnete Kundenaufträge (Nr. 53 i, Nr. 57 (1)) –
    nur die offene Menge je Position (bestellt − geliefert − gestrichen)."""
    rows = db.execute(
        select(ErpSalesOrderLine, ErpSalesOrder)
        .join(ErpSalesOrder, ErpSalesOrder.id == ErpSalesOrderLine.order_id)
        .where(
            # bestätigt – auch „in Änderung“ (Entwurf einer neuen Fassung) bleibt Bedarf
            (ErpSalesOrder.status == "confirmed")
            | ((ErpSalesOrder.status == "draft") & (ErpSalesOrder.revision > 0)),
            ErpSalesOrder.delivered_on.is_(None),
            ErpSalesOrderLine.kind == "item",
            ErpSalesOrderLine.item_id.is_not(None),
            ErpSalesOrderLine.quantity > 0,
        )
    ).all()
    # gebucht gelieferte und gestrichene Mengen sind kein Bedarf mehr (0.35.0, Nr. 60 L2)
    done = DL.fulfilled(db, list({order.id for _, order in rows}))
    for line, order in rows:
        item = items.get(line.item_id)
        if item is None:
            continue
        quantity = line.quantity - done.get((order.id, line.line_key), ZERO)
        if quantity <= 0:
            continue
        if line.unit_id and line.unit_id != item.unit_id:
            try:
                quantity = quantity * BOM.unit_factor(units[line.unit_id], units[item.unit_id])
            except (BOM.BomError, KeyError):
                continue
        _add(
            needs,
            item.id,
            quantity,
            {
                "kind": "sales_order",
                "id": str(order.id),
                "label": order.order_number,
                "quantity": core.num(quantity),
            },
        )


def _levels(boms: dict[uuid.UUID, ErpBom], lines: dict[uuid.UUID, list[ErpBomLine]]) -> dict:
    """Dispositionsstufe: ein Artikel wird erst nach allen Artikeln geplant, in deren
    Stückliste er vorkommt (tiefste Verwendung)."""
    level: dict[uuid.UUID, int] = {}
    for _ in range(BOM.MAX_DEPTH + 1):
        changed = False
        for head_id, bom in boms.items():
            base = level.get(head_id, 0)
            for line in lines.get(bom.id, []):
                if level.get(line.component_id, 0) < base + 1:
                    level[line.component_id] = base + 1
                    changed = True
        if not changed:
            break
    return level


def compute(db: Session) -> dict[uuid.UUID, ItemPlan]:
    """Planungslauf im Speicher (ohne Schreiben)."""
    today = core.today_berlin()
    items = {
        i.id: i
        for i in db.execute(
            select(ErpItem).where(
                ErpItem.stock_managed.is_(True), ErpItem.item_type.in_((*BUY, *MAKE))
            )
        ).scalars()
    }
    units = {u.id: u for u in db.execute(select(ErpUnit)).scalars()}
    boms = {
        b.item_id: b
        for b in db.execute(select(ErpBom).where(ErpBom.status == "released")).scalars()
        if b.item_id in items
    }
    lines: dict[uuid.UUID, list[ErpBomLine]] = {}
    if boms:
        for line in db.execute(
            select(ErpBomLine)
            .where(ErpBomLine.bom_id.in_([b.id for b in boms.values()]))
            .order_by(ErpBomLine.position)
        ).scalars():
            lines.setdefault(line.bom_id, []).append(line)
    level = _levels(boms, lines)
    stock = _stock(db)
    ordered = on_order(db)
    needs: dict = {}
    in_production = _production(db, needs)
    _sales(db, needs, items, units)
    manual = dict(
        db.execute(
            select(ErpProductionProposal.item_id, ErpProductionProposal.manual_quantity).where(
                ErpProductionProposal.status == "open",
                ErpProductionProposal.manual_quantity.is_not(None),
            )
        ).all()
    )

    plans: dict[uuid.UUID, ItemPlan] = {}
    for item in sorted(items.values(), key=lambda i: (level.get(i.id, 0), i.item_number)):
        bom = boms.get(item.id)
        kind = "make" if item.item_type in MAKE else "buy"
        entry = needs.get(item.id, {"quantity": ZERO, "sources": []})
        passive = item.passive_on(today)
        demand = Demand(
            stock=stock.get(item.id, ZERO),
            on_order=in_production.get(item.id, ZERO)
            if kind == "make"
            else ordered.get(item.id, ZERO),
            # Passive Artikel: kein Mindestbestand mehr, nur noch echter Bedarf
            min_stock=None if passive else item.min_stock,
            target_stock=None if passive else item.target_stock,
            demand=entry["quantity"],
            min_lot=item.min_lot,
            rounding=item.lot_rounding,
            sources=list(entry["sources"]),
        )
        if demand.min_stock is not None and demand.effective < demand.min_stock:
            demand.sources.append(
                {
                    "kind": "min_stock",
                    "label": "Mindestbestand",
                    "quantity": core.num(demand.min_stock),
                }
            )
        plan = ItemPlan(item=item, kind=kind, demand=demand, level=level.get(item.id, 0), bom=bom)
        plans[item.id] = plan
        if kind != "make" or bom is None or not demand.needed:
            continue
        planned = manual.get(item.id) or demand.quantity
        plan.planned = planned
        if not planned:
            continue
        factor = planned / bom.base_quantity
        for line in lines.get(bom.id, []):
            comp = items.get(line.component_id)
            if comp is None:
                continue
            try:
                per = BOM.unit_factor(units[line.unit_id], units[comp.unit_id])
            except BOM.BomError:
                continue
            need = BOM.round_up(line.quantity * per * (1 + line.scrap_percent / 100) * factor)
            _add(
                needs,
                comp.id,
                need,
                {
                    "kind": "proposal",
                    "id": str(item.id),
                    "label": f"{item.item_number} {item.name1}",
                    "quantity": core.num(need),
                },
            )
    return plans


# ------------------------------------------------------------------ Vorschläge schreiben


def _lock(db: Session) -> None:
    if core._locking(db):  # noqa: SLF001
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})


def store_purchase(proposal: ErpPurchaseProposal, demand: Demand) -> None:
    proposal.stock_qty = demand.stock
    proposal.on_order_qty = demand.on_order
    proposal.demand_qty = demand.demand
    proposal.min_stock = demand.min_stock if demand.min_stock is not None else ZERO
    proposal.target_stock = demand.target_stock
    proposal.quantity = demand.quantity
    proposal.sources = json.dumps(demand.sources, ensure_ascii=False)


def store_production(proposal: ErpProductionProposal, demand: Demand) -> None:
    proposal.stock_qty = demand.stock
    proposal.in_production_qty = demand.on_order
    proposal.demand_qty = demand.demand
    proposal.min_stock = demand.min_stock
    proposal.target_stock = demand.target_stock
    proposal.quantity = demand.quantity
    proposal.sources = json.dumps(demand.sources, ensure_ascii=False)


def sync(db: Session) -> dict[str, int]:
    """Planungslauf und Vorschläge fortschreiben (EK-004/005, VOR-003/007). Kein COMMIT."""
    _lock(db)
    plans = compute(db)
    now = utcnow()
    stats = {"checked": len(plans), "open": 0, "created": 0, "closed": 0}
    purchase_open = {
        p.item_id: p
        for p in db.execute(
            select(ErpPurchaseProposal).where(ErpPurchaseProposal.status == "open")
        ).scalars()
    }
    production_open = {
        p.item_id: p
        for p in db.execute(
            select(ErpProductionProposal).where(ErpProductionProposal.status == "open")
        ).scalars()
    }
    for item_id, plan in plans.items():
        if plan.kind == "buy":
            _sync_one(db, ErpPurchaseProposal, purchase_open.get(item_id), plan, now, stats)
        elif plan.bom is not None:
            _sync_one(db, ErpProductionProposal, production_open.get(item_id), plan, now, stats)
    # Vorschläge für Artikel, die nicht mehr geplant werden (z. B. nicht mehr lagergeführt)
    for table, open_rows in (
        (ErpPurchaseProposal, purchase_open),
        (ErpProductionProposal, production_open),
    ):
        for item_id, proposal in open_rows.items():
            plan = plans.get(item_id)
            planned_here = plan is not None and (
                (table is ErpPurchaseProposal and plan.kind == "buy")
                or (table is ErpProductionProposal and plan.bom is not None)
            )
            if not planned_here:
                _close(db, proposal, now, stats)
    db.flush()
    return stats


def _close(db: Session, proposal, now, stats: dict) -> None:  # noqa: ANN001
    proposal.status = "done"
    proposal.closed_at = now
    proposal.checked_at = now
    stats["closed"] += 1
    audit.record(
        db,
        "erp.purchase.proposal_closed"
        if isinstance(proposal, ErpPurchaseProposal)
        else "erp.production.proposal_closed",
        entity=proposal.__tablename__.removesuffix("s"),
        entity_id=proposal.id,
        details={"reason": "no_demand"},
    )


def _sync_one(db: Session, table, proposal, plan: ItemPlan, now, stats: dict) -> None:  # noqa: ANN001
    store = store_purchase if table is ErpPurchaseProposal else store_production
    demand = plan.demand
    if not demand.needed:
        if proposal is not None:
            store(proposal, demand)
            _close(db, proposal, now, stats)
        return
    stats["open"] += 1
    if proposal is None:
        proposal = table(item_id=plan.item.id, status="open")
        db.add(proposal)
        store(proposal, demand)
        proposal.checked_at = now
        db.flush()  # Teilindex: gleichzeitig angelegt → IntegrityError beim Aufrufer
        stats["created"] += 1
        audit.record(
            db,
            "erp.purchase.proposal_created"
            if table is ErpPurchaseProposal
            else "erp.production.proposal_created",
            entity=table.__tablename__.removesuffix("s"),
            entity_id=proposal.id,
            details={"item_id": str(plan.item.id)},
        )
        return
    store(proposal, demand)
    proposal.checked_at = now


def demand_for(db: Session, item: ErpItem, plans: dict | None = None) -> Demand:
    """Aktuelle Bedarfslage eines Artikels (für Anzeige und Freigabe)."""
    plans = plans if plans is not None else compute(db)
    plan = plans.get(item.id)
    if plan is not None:
        return plan.demand
    return Demand(stock=ZERO, on_order=ZERO, min_stock=None, target_stock=None)


def sources_of(raw: str | None) -> list[dict]:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return value if isinstance(value, list) else []
