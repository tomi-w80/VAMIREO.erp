"""Fachregeln für Artikel und Preise – gemeinsam für Formulare und CSV-Import (Nr. 41)."""

import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.erp.models import (
    ErpBatch,
    ErpBatchType,
    ErpBom,
    ErpBomLine,
    ErpDeliveryNoteLine,
    ErpInventoryLine,
    ErpInvoiceLine,
    ErpItem,
    ErpItemCustomerNumber,
    ErpItemGroup,
    ErpItemPhoto,
    ErpItemPrice,
    ErpItemSupplier,
    ErpPartner,
    ErpPriceGroup,
    ErpProductionComponent,
    ErpProductionOrder,
    ErpProductionProposal,
    ErpProductionReservation,
    ErpPurchaseOrderLine,
    ErpPurchaseProposal,
    ErpQuoteLine,
    ErpReturnLine,
    ErpSalesOrderLine,
    ErpStockBalance,
    ErpStockMovementLine,
    ErpTaxRate,
    ErpUnit,
    ErpWorkGroup,
)
from app.erp.values import NUMBER_HINT, NUMBER_RE

TYPE_LABELS: dict[str, str] = {
    "manufactured": "Fertigungsteil",
    "semi_finished": "Halbfertigteil",
    "purchased": "Einkaufsteil",
    "consumable": "Verbrauchsmaterial",
    "service": "Dienstleistung",
    "supplied": "Beistellung",
}
ITEM_FIELDS = (
    "item_number",
    "name1",
    "name2",
    "item_type",
    "unit_id",
    "pack_quantity",
    "pack_unit_id",
    "barcode",
    "group_id",
    "work_group_id",
    "stock_managed",
    "owner_partner_id",
    "lot_managed",
    "batch_type_id",
    "batch_numbering",
    "best_before_required",
    "shelf_life_days",
    "pick_strategy",
    "min_lot",
    "lot_rounding",
    "production_kind",
    "roast_loss_target",
    "roast_loss_tolerance",
    "min_stock",
    "target_stock",
    "tax_rate_id",
    "is_passive",
    "passive_since",
    "note",
)


class ItemError(ValueError):
    def __init__(self, message: str, *, conflict: bool = False) -> None:
        super().__init__(message)
        self.conflict = conflict


def check_item(db: Session, values: dict[str, Any], item: ErpItem | None) -> None:
    """Prüft die Werte, wie sie nach dem Speichern wären. Löst ItemError aus."""
    merged = {f: getattr(item, f) for f in ITEM_FIELDS} if item else {}
    merged.update(values)
    number = merged.get("item_number")
    if not number or not NUMBER_RE.match(number):
        raise ItemError(f"Artikelnummer ungültig ({NUMBER_HINT}).")
    same = select(ErpItem.id).where(ErpItem.item_number == number)
    if item:
        same = same.where(ErpItem.id != item.id)
    if db.execute(same).first():
        raise ItemError(f"Artikelnummer „{number}“ ist bereits vergeben.", conflict=True)
    if not merged.get("name1"):
        raise ItemError("Bezeichnung 1 fehlt.")
    if merged.get("item_type") not in TYPE_LABELS:
        raise ItemError("Artikelart ungültig.")

    unit = db.get(ErpUnit, merged["unit_id"]) if merged.get("unit_id") else None
    if unit is None:
        raise ItemError("Einheit fehlt oder ist unbekannt.")
    if not unit.is_active and (item is None or item.unit_id != unit.id):
        raise ItemError("Die Einheit ist deaktiviert.")
    pack_unit_id, pack_quantity = merged.get("pack_unit_id"), merged.get("pack_quantity")
    if (pack_unit_id is None) != (pack_quantity is None):
        raise ItemError("Verpackungsmenge und Verpackungseinheit gehören zusammen.")
    if pack_unit_id is not None:
        pack_unit = db.get(ErpUnit, pack_unit_id)
        if pack_unit is None:
            raise ItemError("Verpackungseinheit ist unbekannt.")
        if pack_quantity <= 0:
            raise ItemError("Die Verpackungsmenge muss größer als 0 sein.")

    tax_rate_id = merged.get("tax_rate_id")
    if tax_rate_id is not None:
        rate = db.get(ErpTaxRate, tax_rate_id)
        if rate is None or (
            not rate.is_active and (item is None or item.tax_rate_id != tax_rate_id)
        ):
            raise ItemError("Steuersatz ist unbekannt oder deaktiviert.")

    group_id = merged.get("group_id")
    if group_id is not None:
        group = db.get(ErpItemGroup, group_id)
        if group is None or (not group.is_active and (item is None or item.group_id != group_id)):
            raise ItemError("Artikelgruppe ist unbekannt oder deaktiviert.")

    work_group_id = merged.get("work_group_id")
    if work_group_id is not None:
        work = db.get(ErpWorkGroup, work_group_id)
        if work is None or (
            not work.is_active and (item is None or item.work_group_id != work_group_id)
        ):
            raise ItemError("Arbeitsgruppe ist unbekannt oder deaktiviert.")

    barcode = merged.get("barcode")
    if barcode:
        other = select(ErpItem.item_number).where(ErpItem.barcode == barcode)
        if item:
            other = other.where(ErpItem.id != item.id)
        taken = db.execute(other).scalar()
        if taken:
            raise ItemError(f"Barcode ist bereits Artikel „{taken}“ zugeordnet.", conflict=True)

    _check_owner(db, merged, item)
    managed = merged.get("stock_managed")
    if (
        item is not None
        and managed is not None
        and managed != item.stock_managed
        and _has_stock(db, item)
    ):
        raise ItemError("Die Lagerführung lässt sich erst ändern, wenn kein Bestand mehr da ist.")
    _check_batch_fields(db, merged, item)

    low, high = merged.get("min_stock"), merged.get("target_stock")
    for label, value in (("Mindestbestand", low), ("Zielbestand", high)):
        if value is not None and value < 0:
            raise ItemError(f"{label} darf nicht negativ sein.")
    if low is not None and high is not None and high < low:
        raise ItemError("Der Zielbestand darf nicht kleiner als der Mindestbestand sein.")


def _check_owner(db: Session, merged: dict[str, Any], item: ErpItem | None) -> None:
    """Beistellung (0.6.0, Nr. 64): gehört genau einem Kunden; Wechsel nur ohne Bestand."""
    supplied = merged.get("item_type") == "supplied"
    owner_id = merged.get("owner_partner_id")
    if not supplied:
        if owner_id is not None:
            raise ItemError("Einen Eigentümer hat nur eine Beistellung.")
        if item is not None and item.item_type == "supplied" and _has_stock(db, item):
            raise ItemError("Die Artikelart lässt sich erst ändern, wenn kein Bestand mehr da ist.")
        return
    if owner_id is None:
        raise ItemError("Bei einer Beistellung bitte den Kunden wählen, dem die Teile gehören.")
    if item is not None and item.item_type == "supplied" and item.owner_partner_id == owner_id:
        return
    owner = db.get(ErpPartner, owner_id)
    if owner is None or not owner.is_customer:
        raise ItemError("Der Eigentümer einer Beistellung muss ein Kunde sein.")
    if not owner.is_active:
        raise ItemError("Der Kunde ist deaktiviert.")
    if item is not None and _has_stock(db, item):
        raise ItemError(
            "Eigentümer und Artikelart lassen sich erst ändern, wenn kein Bestand mehr da ist."
        )
    if item is not None and item.item_type != "supplied":
        has_price = db.execute(
            select(ErpItemPrice.id).where(ErpItemPrice.item_id == item.id).limit(1)
        ).first()
        if has_price:
            raise ItemError("Eine Beistellung hat keine Preise – bitte zuerst die Preise löschen.")


def _has_stock(db: Session, item: ErpItem) -> bool:
    return (
        db.execute(
            select(ErpStockBalance.item_id)
            .where(ErpStockBalance.item_id == item.id, ErpStockBalance.quantity != 0)
            .limit(1)
        ).first()
        is not None
    )


def _check_batch_fields(db: Session, merged: dict[str, Any], item: ErpItem | None) -> None:
    """Chargenfelder (CH-ART-001 … 005). Chargenpflicht nur bei Bestand 0 änderbar (Nr. 55)."""
    if merged.get("batch_numbering", "auto") not in ("auto", "manual"):
        raise ItemError("Chargennummernvergabe: automatisch oder manuell.")
    if merged.get("pick_strategy", "fifo") not in ("fifo", "fefo", "manual"):
        raise ItemError("Entnahmestrategie: FIFO, FEFO oder manuell.")
    if merged.get("production_kind", "general") not in (
        "general",
        "roasting",
        "blending",
        "packing",
    ):
        raise ItemError("Fertigungsstufe: allgemein, Röstung, Mischung oder Verpackung.")
    target = merged.get("roast_loss_target")
    if target is not None and not 0 <= target < 100:
        raise ItemError("Der Richtwert Einbrand muss zwischen 0 und 100 % liegen.")
    tolerance = merged.get("roast_loss_tolerance")
    if tolerance is not None and not 0 <= tolerance <= 50:
        raise ItemError("Die Toleranz muss zwischen 0 und 50 Prozentpunkten liegen.")
    for key, label in (("min_lot", "Mindestlos"), ("lot_rounding", "Rundungswert")):
        value = merged.get(key)
        if value is not None and value <= 0:
            raise ItemError(f"{label} muss größer als 0 sein (leer = keine Vorgabe).")
    days = merged.get("shelf_life_days")
    if days is not None and not 1 <= days <= 36500:
        raise ItemError("Die Standardhaltbarkeit muss zwischen 1 und 36500 Tagen liegen.")
    type_id = merged.get("batch_type_id")
    if type_id is not None:
        kind = db.get(ErpBatchType, type_id)
        if kind is None or (not kind.is_active and (item is None or item.batch_type_id != type_id)):
            raise ItemError("Chargenart ist unbekannt oder deaktiviert.")
    lot = bool(merged.get("lot_managed"))
    if lot and not merged.get("stock_managed", True):
        raise ItemError("Chargenpflichtig geht nur bei lagergeführten Artikeln.")
    if item is not None and lot != bool(item.lot_managed):
        stock = db.execute(
            select(func.coalesce(func.sum(func.abs(ErpStockBalance.quantity)), 0)).where(
                ErpStockBalance.item_id == item.id
            )
        ).scalar_one()
        if stock:
            raise ItemError(
                "Die Chargenpflicht lässt sich nur ändern, wenn der Artikel keinen Bestand hat "
                "– bitte zuerst den Bestand ausbuchen.",
                conflict=True,
            )


def normalize(values: dict[str, Any], today: date) -> dict[str, Any]:
    """Abgeleitete Regeln: Dienstleistungen sind nicht lagergeführt; passiv ohne Datum = heute."""
    out = dict(values)
    if out.get("item_type") == "service":
        out["stock_managed"] = False
    if "item_type" in out and out["item_type"] != "supplied":
        out["owner_partner_id"] = None
    if out.get("is_passive") is True and not out.get("passive_since"):
        out["passive_since"] = today
    if out.get("is_passive") is False:
        out["passive_since"] = None
    if isinstance(out.get("barcode"), str):
        out["barcode"] = out["barcode"].strip() or None
    return out


def changed_fields(item: ErpItem | None, values: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    changes = {}
    for key, new in values.items():
        old = getattr(item, key) if item else None
        if isinstance(old, Decimal) and isinstance(new, Decimal):
            if old.compare(new) == 0:
                continue
        elif old == new:
            continue
        changes[key] = (old, new)
    return changes


def unit_by_code(db: Session, code: str) -> ErpUnit | None:
    return db.execute(select(ErpUnit).where(func.lower(ErpUnit.code) == code.lower())).scalar()


def check_price(
    db: Session,
    *,
    kind: str,
    price_group_id: uuid.UUID | None,
    partner_id: uuid.UUID | None,
    valid_from: date,
    valid_until: date | None,
    item_type: str | None = None,
) -> None:
    if item_type == "supplied":
        raise ItemError(
            "Eine Beistellung gehört dem Kunden und hat keine Preise; "
            "den Preis bekommt der Artikel, der verkauft wird."
        )
    if price_group_id is not None:
        group = db.get(ErpPriceGroup, price_group_id)
        if group is None or not group.is_active:
            raise ItemError("Preisgruppe ist unbekannt oder deaktiviert.")
        if group.kind != kind:
            raise ItemError("Die Preisgruppe passt nicht zur Preisart (Einkauf/Verkauf).")
    if partner_id is not None:
        partner = db.get(ErpPartner, partner_id)
        if partner is None or not partner.is_active:
            raise ItemError("Geschäftspartner ist unbekannt oder deaktiviert.")
        if kind == "purchase" and not partner.is_supplier:
            raise ItemError("Einkaufspreise gehören zu einem Lieferanten.")
        if kind == "sale" and not partner.is_customer:
            raise ItemError("Kundenpreise gehören zu einem Kunden.")
    if valid_until is not None and valid_until < valid_from:
        raise ItemError("„Gültig bis“ liegt vor „Gültig ab“.")


# ------------------------------------------------- Material- und Lohnanteil (0.36.0, Nr. 65)

SHARE_FIELDS = ("material_percent", "labor_percent", "material_amount", "labor_amount")
HUNDRED = Decimal(100)
PERCENT_STEP = Decimal("0.01")
MONEY_STEP = Decimal("0.0001")


def shares(kind: str, price: Decimal, basis: str | None, value: Decimal | None) -> dict[str, Any]:
    """Aus einer eingegebenen Angabe die vier Anteile errechnen.

    Material % + Lohn % = 100 und Material + Lohn absolut = Preis gelten immer; die eingegebene
    Angabe bleibt unverändert (Prozent auf 2, Beträge auf 4 Nachkommastellen wie der Preis).
    Ohne Angabe sind alle Anteile leer.
    """
    if basis is None:
        return dict.fromkeys(("share_basis", *SHARE_FIELDS))
    if basis not in SHARE_FIELDS:
        raise ItemError("Unbekannte Angabe zum Material- oder Lohnanteil.")
    if kind != "sale":
        raise ItemError("Material- und Lohnanteil gibt es nur bei Verkaufspreisen.")
    if value is None or value < 0:
        raise ItemError("Bitte den Anteil angeben (mindestens 0).")
    if basis.endswith("_percent"):
        if value > HUNDRED:
            raise ItemError("Ein Anteil in Prozent liegt zwischen 0 und 100.")
        given = value.quantize(PERCENT_STEP, ROUND_HALF_UP)
        labor_percent = given if basis == "labor_percent" else HUNDRED - given
        labor_amount = (price * labor_percent / HUNDRED).quantize(MONEY_STEP, ROUND_HALF_UP)
    else:
        if price == 0:
            raise ItemError("Bei einem Preis von 0 den Anteil bitte in Prozent angeben.")
        given = value.quantize(MONEY_STEP, ROUND_HALF_UP)
        if given > price:
            raise ItemError("Der Anteil darf nicht größer als der Preis sein.")
        labor_amount = given if basis == "labor_amount" else price - given
        labor_percent = (labor_amount * HUNDRED / price).quantize(PERCENT_STEP, ROUND_HALF_UP)
    return {
        "share_basis": basis,
        "labor_percent": labor_percent,
        "material_percent": HUNDRED - labor_percent,
        "labor_amount": labor_amount,
        "material_amount": price - labor_amount,
    }


# ------------------------------------------------------------ Kundenartikelnummern (0.7.0)

CUSTOMER_NUMBER_MAX = 60


def customer_numbers(
    db: Session, partner_id: uuid.UUID | None, item_ids: set[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """Kundenartikelnummern eines Kunden für die genannten Artikel (Nr. 88)."""
    if partner_id is None or not item_ids:
        return {}
    rows = db.execute(
        select(ErpItemCustomerNumber.item_id, ErpItemCustomerNumber.customer_item_number).where(
            ErpItemCustomerNumber.partner_id == partner_id,
            ErpItemCustomerNumber.item_id.in_(item_ids),
        )
    ).all()
    return dict(rows)


def stamp_customer_numbers(db: Session, partner_id: uuid.UUID | None, rows: list) -> None:
    """Belegzeilen eines Entwurfs: Kundenartikelnummer aus dem Artikel übernehmen."""
    found = customer_numbers(db, partner_id, {r.item_id for r in rows if r.item_id})
    for row in rows:
        row.customer_item_number = found.get(row.item_id) if row.item_id else None


def set_customer_numbers(
    db: Session, item: ErpItem, entries: list[tuple[uuid.UUID, str]]
) -> list[ErpItemCustomerNumber]:
    """Kundenartikelnummern eines Artikels ersetzen (je Kunde eine, beim Kunden eindeutig)."""
    wanted: dict[uuid.UUID, str] = {}
    for partner_id, raw in entries:
        number = (raw or "").strip()
        if not number:
            raise ItemError("Bitte die Kundenartikelnummer eintragen.")
        if len(number) > CUSTOMER_NUMBER_MAX or any(ord(c) < 32 for c in number):
            raise ItemError(
                f"Die Kundenartikelnummer darf höchstens {CUSTOMER_NUMBER_MAX} Zeichen haben."
            )
        partner = db.get(ErpPartner, partner_id)
        if partner is None or not partner.is_customer:
            raise ItemError("Bitte einen Kunden wählen.")
        if partner_id in wanted:
            raise ItemError(f"Für {partner.name} ist nur eine Kundenartikelnummer möglich.")
        other = db.execute(
            select(ErpItem.item_number)
            .join(ErpItemCustomerNumber, ErpItemCustomerNumber.item_id == ErpItem.id)
            .where(
                ErpItemCustomerNumber.partner_id == partner_id,
                func.lower(ErpItemCustomerNumber.customer_item_number) == number.lower(),
                ErpItemCustomerNumber.item_id != item.id,
            )
        ).scalar()
        if other is not None:
            raise ItemError(
                f"Die Kundenartikelnummer „{number}“ hat {partner.name} schon für Artikel {other}.",
                conflict=True,
            )
        wanted[partner_id] = number
    existing = {
        r.partner_id: r
        for r in db.execute(
            select(ErpItemCustomerNumber).where(ErpItemCustomerNumber.item_id == item.id)
        ).scalars()
    }
    for partner_id, row in existing.items():
        if partner_id not in wanted:
            db.delete(row)
    db.flush()
    for partner_id, number in wanted.items():
        row = existing.get(partner_id)
        if row is None:
            db.add(
                ErpItemCustomerNumber(
                    item_id=item.id, partner_id=partner_id, customer_item_number=number
                )
            )
        else:
            row.customer_item_number = number
    db.flush()
    return list(
        db.execute(
            select(ErpItemCustomerNumber).where(ErpItemCustomerNumber.item_id == item.id)
        ).scalars()
    )


# ===================================================================== Löschen (0.7.1, ART-005)

# Verwendungen, die das Löschen verhindern (ART-005: Artikel mit Buchungen nur passiv setzen).
USAGES = (
    (ErpStockMovementLine, ErpStockMovementLine.item_id, "Buchungen"),
    (ErpStockBalance, ErpStockBalance.item_id, "Bestände"),
    (ErpBatch, ErpBatch.item_id, "Chargen"),
    (ErpBom, ErpBom.item_id, "Stücklisten (als Kopf)"),
    (ErpBomLine, ErpBomLine.component_id, "Stücklisten (als Material)"),
    (ErpProductionOrder, ErpProductionOrder.item_id, "Fertigungsaufträge"),
    (ErpProductionComponent, ErpProductionComponent.item_id, "Fertigungsaufträge (als Material)"),
    (ErpProductionReservation, ErpProductionReservation.item_id, "Reservierungen"),
    (ErpPurchaseOrderLine, ErpPurchaseOrderLine.item_id, "Bestellungen"),
    (ErpQuoteLine, ErpQuoteLine.item_id, "Angebote"),
    (ErpSalesOrderLine, ErpSalesOrderLine.item_id, "Aufträge"),
    (ErpDeliveryNoteLine, ErpDeliveryNoteLine.item_id, "Lieferscheine"),
    (ErpReturnLine, ErpReturnLine.item_id, "Retouren"),
    (ErpInvoiceLine, ErpInvoiceLine.item_id, "Rechnungen"),
    (ErpInventoryLine, ErpInventoryLine.item_id, "Inventuren"),
)

# Gehören nur zum Artikel und werden mit ihm entfernt (Planungsvorschläge entstehen neu).
OWNED = (
    ErpItemPhoto,
    ErpItemPrice,
    ErpItemSupplier,
    ErpItemCustomerNumber,
    ErpPurchaseProposal,
    ErpProductionProposal,
)


def usages(db: Session, item_id: uuid.UUID) -> list[str]:
    """Wo der Artikel verwendet wird – leer heißt: er darf gelöscht werden."""
    return [
        label
        for _model, column, label in USAGES
        if db.execute(select(column).where(column == item_id).limit(1)).first() is not None
    ]


def delete(db: Session, item: ErpItem) -> dict[str, int]:
    """Unbenutzten Artikel mit Fotos, Preisen, Lieferanten, Kundenartikelnummern und Vorschlägen
    löschen.

    Wirft ItemError (409), wenn er schon verwendet wird; dann bleibt nur „passiv setzen“."""
    used = usages(db, item.id)
    if used:
        raise ItemError(
            f"{item.item_number} wird schon verwendet ({', '.join(used)}) und lässt sich nicht "
            "löschen. Setzen Sie den Artikel stattdessen passiv.",
            conflict=True,
        )
    removed: dict[str, int] = {}
    for model in OWNED:
        rows = db.execute(select(model).where(model.item_id == item.id)).scalars().all()
        for row in rows:
            db.delete(row)
        removed[model.__tablename__] = len(rows)
    db.flush()
    db.delete(item)
    db.flush()
    return removed
