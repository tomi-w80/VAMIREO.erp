"""Biolager und Bio-Artikel (0.37.3, Nr. 68).

Regeln beim Einlagern – Anfangsbestand, Wareneingang, Korrektur als Zugang und Ziel einer
Umlagerung (auch Freigabe aus dem Sperrlager):

* Ein Bio-Artikel darf nur in ein Biolager.
* In ein Biolager dürfen nur Bio-Artikel (B3).

Ausgenommen sind Sperr-, Ausschuss- und Produktionslager: Das Sperrlager bleibt Zwischenstation
(B1), Produktion und Versand sind nicht betroffen. Auslagern, Fertigung, Lieferung, Retoure ins
Sperrlager und Storno werden nicht geprüft.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.erp.models import ErpItem, ErpStockBalance, ErpWarehouse

if TYPE_CHECKING:
    from app.erp.stock import Line

#: Buchungsarten, deren Zugänge als „Einlagern“ gelten
CHECKED_TYPES = ("initial", "receipt", "correction", "transfer", "inventory")
#: Lagerarten ohne Bio-Prüfung
EXEMPT_KINDS = ("quarantine", "scrap", "production")


def _label(warehouse: ErpWarehouse) -> str:
    return f"{warehouse.code} {warehouse.name}"


def violation(item: ErpItem, warehouse: ErpWarehouse) -> str | None:
    """Meldung, wenn `item` nicht in `warehouse` eingelagert werden darf – sonst None."""
    if warehouse.kind in EXEMPT_KINDS or item.is_organic == warehouse.is_organic:
        return None
    if item.is_organic:
        return (
            f"{item.item_number} ist ein Bio-Artikel und darf nur in ein Biolager eingelagert "
            f"werden – {_label(warehouse)} ist kein Biolager."
        )
    return (
        f"{_label(warehouse)} ist ein Biolager – dort dürfen nur Bio-Artikel eingelagert werden; "
        f"{item.item_number} ist nicht als Bio gekennzeichnet."
    )


def check_lines(db: Session, lines: Iterable[Line], movement_type: str) -> str | None:
    """Erste Verletzung der Bio-Regeln in den Zugangszeilen eines Belegs (oder None)."""
    if movement_type not in CHECKED_TYPES:
        return None
    for line in lines:
        if line.quantity <= 0:
            continue
        item = db.get(ErpItem, line.item_id)
        warehouse = db.get(ErpWarehouse, line.warehouse_id)
        if item is None or warehouse is None:
            continue
        message = violation(item, warehouse)
        if message:
            return message
    return None


def _stock_rows(db: Session, **where: uuid.UUID):  # noqa: ANN202
    stmt = (
        select(ErpItem, ErpWarehouse, func.sum(ErpStockBalance.quantity))
        .join(ErpItem, ErpItem.id == ErpStockBalance.item_id)
        .join(ErpWarehouse, ErpWarehouse.id == ErpStockBalance.warehouse_id)
        .group_by(ErpItem.id, ErpWarehouse.id)
        .having(func.sum(ErpStockBalance.quantity) > Decimal(0))
    )
    if "item_id" in where:
        stmt = stmt.where(ErpStockBalance.item_id == where["item_id"])
    if "warehouse_id" in where:
        stmt = stmt.where(ErpStockBalance.warehouse_id == where["warehouse_id"])
    return db.execute(stmt).all()


def item_hint(db: Session, item: ErpItem) -> str | None:
    """Hinweis nach dem Ändern des Bio-Kennzeichens (B4): Bestand liegt in unpassenden Lagern.
    Der Bestand bleibt; neue Einlagerungen folgen den Regeln."""
    places = sorted(
        _label(warehouse)
        for found, warehouse, _qty in _stock_rows(db, item_id=item.id)
        if violation(found, warehouse)
    )
    if not places:
        return None
    if item.is_organic:
        return (
            f"Bestand dieses Bio-Artikels liegt noch in Lagern ohne Bio-Kennzeichen: "
            f"{', '.join(places)}. Der Bestand bleibt; neue Einlagerungen nur ins Biolager."
        )
    return (
        f"Bestand dieses Artikels liegt noch in einem Biolager: {', '.join(places)}. Der Bestand "
        "bleibt; neue Einlagerungen nur in Lager ohne Bio-Kennzeichen."
    )


def warehouse_hint(db: Session, warehouse: ErpWarehouse) -> str | None:
    """Hinweis nach dem Ändern des Kennzeichens „Biolager“ (B4)."""
    if warehouse.kind in EXEMPT_KINDS:
        return None
    items = sorted(
        found.item_number
        for found, place, _qty in _stock_rows(db, warehouse_id=warehouse.id)
        if violation(found, place)
    )
    if not items:
        return None
    shown = ", ".join(items[:10]) + (f" und {len(items) - 10} weitere" if len(items) > 10 else "")
    if warehouse.is_organic:
        return (
            f"Im Lager liegt noch Bestand von Artikeln ohne Bio-Kennzeichen: {shown}. Der Bestand "
            "bleibt; neue Einlagerungen nur für Bio-Artikel."
        )
    return (
        f"Im Lager liegt noch Bestand von Bio-Artikeln: {shown}. Der Bestand bleibt; Bio-Artikel "
        "werden künftig nur in ein Biolager eingelagert."
    )
