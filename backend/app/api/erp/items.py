"""Artikelstamm und Preistabelle (ART-001 ff., Nr. 41)."""

import contextlib
import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, fibu_fields, not_found, text_fields
from app.api.erp.work_groups import work_group_label
from app.auth.deps import DbSession
from app.erp import batches, fibu_lists, item_photos, organic, purchase
from app.erp import items as rules
from app.erp.models import (
    ErpBatchType,
    ErpItem,
    ErpItemCustomerNumber,
    ErpItemGroup,
    ErpItemPrice,
    ErpPartner,
    ErpPriceGroup,
    ErpTaxRate,
    ErpUnit,
    ErpWorkGroup,
)
from app.erp.values import NUMBER_RE
from app.models import User
from app.permissions import Perm, has_permission

router = APIRouter(tags=["ERP – Artikel"])
ItemsRead = Perm("erp.items.read")
ItemsEdit = Perm("erp.items.edit")
ItemsCsv = Perm("erp.items.csv")
PricesRead = Perm("erp.prices.read")
PricesEdit = Perm("erp.prices.edit")
#: Änderungen, nach denen der Bestellbedarf neu geprüft wird (EK-004/EK-005)
DEMAND_FIELDS = {
    "min_lot",
    "lot_rounding",
    "min_stock",
    "target_stock",
    "item_type",
    "stock_managed",
    "is_passive",
    "passive_since",
}
ShareBasis = Literal["material_percent", "labor_percent", "material_amount", "labor_amount"]
ItemType = Literal[
    "manufactured", "semi_finished", "purchased", "consumable", "service", "supplied"
]
QtyField = Field(default=None, ge=0, max_digits=18, decimal_places=6)


class ItemSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_number: str
    name1: str
    name2: str | None
    item_type: str
    unit: str = ""
    pack_quantity: Num | None
    pack_unit: str | None = None
    barcode: str | None
    group: str | None = None
    #: Bio-Artikel (0.37.3, Nr. 68): Einlagern nur ins Biolager
    is_organic: bool = False
    is_passive: bool
    passive_since: date | None
    #: Passiv und Datum erreicht – keine neuen Vorgänge
    passive_now: bool = False
    #: Chargenpflicht und Nummernvergabe (0.30.0) – für Buchen und Wareneingang
    lot_managed: bool = False
    batch_numbering: str = "auto"
    best_before_required: bool = False
    #: Beistellung (0.6.0, Nr. 64): Kunde, dem die Teile gehören
    owner_partner_id: uuid.UUID | None = None
    owner: str | None = None
    #: nur bei der Suche für einen Kunden (`partner_id`): seine Artikelnummer (0.7.0, Nr. 88)
    customer_item_number: str | None = None
    #: Hauptfoto (1.1.0, Nr. 90), für Vorschaubilder
    photo_id: uuid.UUID | None = None


class CustomerNumberOut(BaseModel):
    id: uuid.UUID
    partner_id: uuid.UUID
    partner: str
    customer_item_number: str


class CustomerNumberIn(BaseModel):
    partner_id: uuid.UUID
    customer_item_number: str = Field(min_length=1, max_length=60)


class CustomerNumbersIn(BaseModel):
    entries: list[CustomerNumberIn] = Field(default_factory=list, max_length=500)


class PriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    price_group_id: uuid.UUID | None
    price_group: str | None = None
    partner_id: uuid.UUID | None
    partner: str | None = None
    price: Num
    currency: str
    tax_mode: str
    per_quantity: Num
    min_quantity: Num | None
    valid_from: date
    valid_until: date | None
    supplier_item_number: str | None
    note: str | None
    #: Material- und Lohnanteil (0.36.0, Nr. 65) – nur Verkaufspreise; share_basis = Eingabe
    share_basis: str | None = None
    material_percent: Num | None = None
    labor_percent: Num | None = None
    material_amount: Num | None = None
    labor_amount: Num | None = None
    #: Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84) – nur Verkaufspreise
    contra_account: str | None = None
    cost_center: str | None = None
    #: heute gültig
    current: bool = False


class ItemDetail(ItemSummary):
    unit_id: uuid.UUID
    pack_unit_id: uuid.UUID | None
    group_id: uuid.UUID | None
    #: Arbeitsgruppe (0.36.0, Nr. 65)
    work_group_id: uuid.UUID | None = None
    work_group: str | None = None
    stock_managed: bool
    batch_type_id: uuid.UUID | None = None
    batch_type: str | None = None
    batch_numbering: str = "auto"
    best_before_required: bool = False
    shelf_life_days: int | None = None
    pick_strategy: str = "fifo"
    #: Losgröße (0.32.0): Mindestlos und Rundung auf ein Vielfaches
    min_lot: Num | None = None
    lot_rounding: Num | None = None
    #: Fertigungsstufe und Einbrand-Richtwert (0.33.0)
    production_kind: str = "general"
    roast_loss_target: Num | None = None
    roast_loss_tolerance: Num | None = None
    min_stock: Num | None
    target_stock: Num | None
    tax_rate_id: uuid.UUID | None
    tax_rate: str | None = None
    note: str | None
    version: int
    #: Nur mit Recht „Preise ansehen“ (Nr. 41) – sonst None
    prices: list[PriceOut] | None = None
    #: nur nach dem Ändern von „Bio“: Bestand liegt in unpassenden Lagern (Nr. 68 B4)
    organic_hint: str | None = None
    #: Kundenartikelnummern (0.7.0, Nr. 88)
    customer_numbers: list[CustomerNumberOut] = []


class ItemPage(BaseModel):
    total: int
    items: list[ItemSummary]


class ItemIn(BaseModel):
    item_number: str = Field(min_length=1, max_length=50)
    name1: str = Field(min_length=1, max_length=200)
    name2: str | None = Field(default=None, max_length=200)
    item_type: ItemType
    unit_id: uuid.UUID
    pack_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    pack_unit_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    group_id: uuid.UUID | None = None
    work_group_id: uuid.UUID | None = None
    stock_managed: bool = True
    owner_partner_id: uuid.UUID | None = None
    lot_managed: bool = False
    is_organic: bool = False
    batch_type_id: uuid.UUID | None = None
    batch_numbering: Literal["auto", "manual"] = "auto"
    best_before_required: bool = False
    shelf_life_days: int | None = Field(default=None, ge=1, le=36500)
    pick_strategy: Literal["fifo", "fefo", "manual"] = "fifo"
    min_lot: Decimal | None = QtyField
    lot_rounding: Decimal | None = QtyField
    production_kind: Literal["general", "roasting", "blending", "packing"] = "general"
    roast_loss_target: Decimal | None = Field(default=None, ge=0, lt=100, decimal_places=2)
    roast_loss_tolerance: Decimal | None = Field(default=None, ge=0, le=50, decimal_places=2)
    min_stock: Decimal | None = QtyField
    target_stock: Decimal | None = QtyField
    tax_rate_id: uuid.UUID | None = None
    is_passive: bool = False
    passive_since: date | None = None
    note: str | None = Field(default=None, max_length=5000)

    _clean = text_fields("name1", "name2", "barcode", "note")


class ItemPatch(BaseModel):
    """Nur übermittelte Felder werden geändert; `version` verhindert stilles Überschreiben."""

    version: int
    item_number: str | None = Field(default=None, min_length=1, max_length=50)
    name1: str | None = Field(default=None, min_length=1, max_length=200)
    name2: str | None = Field(default=None, max_length=200)
    item_type: ItemType | None = None
    unit_id: uuid.UUID | None = None
    pack_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    pack_unit_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    group_id: uuid.UUID | None = None
    work_group_id: uuid.UUID | None = None
    stock_managed: bool | None = None
    owner_partner_id: uuid.UUID | None = None
    lot_managed: bool | None = None
    is_organic: bool | None = None
    batch_type_id: uuid.UUID | None = None
    batch_numbering: Literal["auto", "manual"] | None = None
    best_before_required: bool | None = None
    shelf_life_days: int | None = Field(default=None, ge=1, le=36500)
    pick_strategy: Literal["fifo", "fefo", "manual"] | None = None
    min_lot: Decimal | None = QtyField
    lot_rounding: Decimal | None = QtyField
    production_kind: Literal["general", "roasting", "blending", "packing"] | None = None
    roast_loss_target: Decimal | None = Field(default=None, ge=0, lt=100, decimal_places=2)
    roast_loss_tolerance: Decimal | None = Field(default=None, ge=0, le=50, decimal_places=2)
    min_stock: Decimal | None = QtyField
    target_stock: Decimal | None = QtyField
    tax_rate_id: uuid.UUID | None = None
    is_passive: bool | None = None
    passive_since: date | None = None
    note: str | None = Field(default=None, max_length=5000)

    _clean = text_fields("name1", "name2", "barcode", "note")


def _codes(db: Session) -> dict[uuid.UUID, str]:
    return dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())


def _summary(db: Session, item: ErpItem, codes: dict[uuid.UUID, str], cls=ItemSummary):  # noqa: ANN001
    out = cls.model_validate(item)
    out.unit = codes.get(item.unit_id, "")
    out.pack_unit = codes.get(item.pack_unit_id) if item.pack_unit_id else None
    if item.group_id:
        group = db.get(ErpItemGroup, item.group_id)
        out.group = group.name if group else None
    out.passive_now = item.passive_on(date.today())
    if item.owner_partner_id:
        owner = db.get(ErpPartner, item.owner_partner_id)
        out.owner = f"{owner.partner_number} {owner.name}" if owner else None
    return out


def _prices(db: Session, item_id: uuid.UUID) -> list[PriceOut]:
    today = date.today()
    rows = db.execute(
        select(ErpItemPrice)
        .where(ErpItemPrice.item_id == item_id)
        .order_by(ErpItemPrice.kind.desc(), ErpItemPrice.valid_from.desc())
    ).scalars()
    out = []
    for row in rows:
        price = PriceOut.model_validate(row)
        if row.price_group_id:
            group = db.get(ErpPriceGroup, row.price_group_id)
            price.price_group = group.name if group else None
        if row.partner_id:
            partner = db.get(ErpPartner, row.partner_id)
            price.partner = f"{partner.partner_number} {partner.name}" if partner else None
        price.current = row.valid_from <= today and (
            row.valid_until is None or row.valid_until >= today
        )
        out.append(price)
    return out


def _default_batch_type(db: Session, item: ErpItem) -> None:
    """Chargenpflichtig ohne Chargenart → Vorbelegung nach Artikelart (z. B. Einkaufsteil: RM)."""
    if item.lot_managed and item.batch_type_id is None:
        with contextlib.suppress(batches.BatchError):
            item.batch_type_id = batches.batch_type_of(db, item).id


def _detail(db: Session, user: User, item: ErpItem) -> ItemDetail:
    out = _summary(db, item, _codes(db), ItemDetail)
    out.photo_id = item_photos.main_photo_ids(db, [item.id]).get(item.id)
    if item.batch_type_id:
        kind = db.get(ErpBatchType, item.batch_type_id)
        out.batch_type = f"{kind.name} ({kind.prefix})" if kind else None
    if item.tax_rate_id:
        rate = db.get(ErpTaxRate, item.tax_rate_id)
        out.tax_rate = rate.name if rate else None
    if item.work_group_id:
        work = db.get(ErpWorkGroup, item.work_group_id)
        out.work_group = work_group_label(work)
    if has_permission(db, user, "erp.prices.read"):
        out.prices = _prices(db, item.id)
    out.customer_numbers = _customer_numbers(db, item.id)
    return out


def _customer_numbers(db: Session, item_id: uuid.UUID) -> list[CustomerNumberOut]:
    rows = db.execute(
        select(ErpItemCustomerNumber, ErpPartner)
        .join(ErpPartner, ErpPartner.id == ErpItemCustomerNumber.partner_id)
        .where(ErpItemCustomerNumber.item_id == item_id)
        .order_by(ErpPartner.partner_number)
    ).all()
    return [
        CustomerNumberOut(
            id=row.id,
            partner_id=partner.id,
            partner=f"{partner.partner_number} {partner.name}",
            customer_item_number=row.customer_item_number,
        )
        for row, partner in rows
    ]


def _get(db: Session, item_id: uuid.UUID) -> ErpItem:
    item = db.get(ErpItem, item_id)
    if item is None:
        raise not_found("Artikel")
    return item


def _raise(exc: rules.ItemError) -> HTTPException:
    code = status.HTTP_409_CONFLICT if exc.conflict else status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(code, detail=str(exc))


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/items", response_model=ItemPage, summary="Artikel suchen")
def list_items(
    user: ItemsRead,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100),
    item_type: ItemType | None = None,
    group_id: uuid.UUID | None = None,
    #: nur Artikel ohne Artikelgruppe
    no_group: bool = False,
    passive: Literal["active", "passive", "all"] = "active",
    #: Kunde (0.7.0, Nr. 88): findet auch seine Kundenartikelnummern und nennt sie
    partner_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> ItemPage:
    stmt = select(ErpItem)
    if q and q.strip():
        like = f"%{_escape_like(q.strip().lower())}%"
        conditions = [
            func.lower(ErpItem.item_number).like(like, escape="\\"),
            func.lower(ErpItem.name1).like(like, escape="\\"),
            func.lower(ErpItem.name2).like(like, escape="\\"),
            ErpItem.barcode == q.strip(),
        ]
        if partner_id:
            conditions.append(
                ErpItem.id.in_(
                    select(ErpItemCustomerNumber.item_id).where(
                        ErpItemCustomerNumber.partner_id == partner_id,
                        func.lower(ErpItemCustomerNumber.customer_item_number).like(
                            like, escape="\\"
                        ),
                    )
                )
            )
        stmt = stmt.where(or_(*conditions))
    if item_type:
        stmt = stmt.where(ErpItem.item_type == item_type)
    if group_id:
        stmt = stmt.where(ErpItem.group_id == group_id)
    elif no_group:
        stmt = stmt.where(ErpItem.group_id.is_(None))
    today = date.today()
    passive_now = ErpItem.is_passive.is_(True) & (
        ErpItem.passive_since.is_(None) | (ErpItem.passive_since <= today)
    )
    if passive == "active":
        stmt = stmt.where(~passive_now)
    elif passive == "passive":
        stmt = stmt.where(passive_now)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(ErpItem.item_number).limit(limit).offset(offset)).scalars()
    codes = _codes(db)
    items = [_summary(db, r, codes) for r in rows]
    found = rules.customer_numbers(db, partner_id, {i.id for i in items})
    photos = item_photos.main_photo_ids(db, [i.id for i in items])
    for entry in items:
        entry.customer_item_number = found.get(entry.id)
        entry.photo_id = photos.get(entry.id)
    return ItemPage(total=total, items=items)


@router.get("/items/export", summary="Artikel als CSV")
def export_items(actor: ItemsCsv, db: DbSession) -> Response:
    from app.erp.csv_import import SPECS, export_rows

    content = export_rows(db, SPECS["items"])
    audit.record(
        db, "erp.items.exported", actor_id=actor.id, details={"rows": content.count("\n") - 1}
    )
    db.commit()
    return Response(
        content="﻿" + content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="artikel.csv"'},
    )


@router.get("/items/{item_id}", response_model=ItemDetail, summary="Artikel")
def get_item(item_id: uuid.UUID, user: ItemsRead, db: DbSession) -> ItemDetail:
    return _detail(db, user, _get(db, item_id))


@router.post("/items", response_model=ItemDetail, status_code=201, summary="Artikel anlegen")
def create_item(body: ItemIn, actor: ItemsEdit, db: DbSession) -> ItemDetail:
    values = rules.normalize(body.model_dump(), date.today())
    try:
        rules.check_item(db, values, None)
    except rules.ItemError as exc:
        raise _raise(exc) from None
    item = ErpItem(**values, version=1, created_by=actor.id, updated_by=actor.id)
    _default_batch_type(db, item)
    db.add(item)
    db.flush()
    audit.record(db, "erp.item.created", actor_id=actor.id, entity="erp_item", entity_id=item.id)
    db.commit()
    return _detail(db, actor, item)


@router.delete(
    "/items/{item_id}", status_code=204, summary="Unbenutzten Artikel löschen (0.7.1, ART-005)"
)
def delete_item(item_id: uuid.UUID, actor: ItemsEdit, db: DbSession) -> Response:
    item = db.get(ErpItem, item_id, with_for_update=True)
    if item is None:
        raise not_found("Artikel")
    try:
        removed = rules.delete(db, item)
    except rules.ItemError as exc:
        raise _raise(exc) from None
    # Nur Anzahlen, keine Bezeichnungen (SEC-003)
    audit.record(
        db,
        "erp.item.deleted",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item_id,
        details={
            "prices": removed["erp_item_prices"],
            "suppliers": removed["erp_item_suppliers"],
            "customer_numbers": removed["erp_item_customer_numbers"],
            "photos": removed["erp_item_photos"],
        },
    )
    db.commit()
    return Response(status_code=204)


@router.patch("/items/{item_id}", response_model=ItemDetail, summary="Artikel ändern")
def patch_item(item_id: uuid.UUID, body: ItemPatch, actor: ItemsEdit, db: DbSession) -> ItemDetail:
    item = _get(db, item_id)
    if body.version != item.version:
        raise conflict("Der Artikel wurde zwischenzeitlich geändert. Bitte neu laden.")
    sent = body.model_dump(exclude={"version"}, exclude_unset=True)
    for required in ("item_number", "name1", "item_type", "unit_id"):
        if required in sent and sent[required] is None:
            raise HTTPException(422, detail="Pflichtfelder dürfen nicht leer sein.")
    for flag in (
        "stock_managed",
        "lot_managed",
        "is_organic",
        "is_passive",
        "best_before_required",
        "batch_numbering",
        "pick_strategy",
        "production_kind",
    ):
        if flag in sent and sent[flag] is None:
            sent.pop(flag)
    values = rules.normalize(
        {**sent, "item_type": sent.get("item_type", item.item_type)}, date.today()
    )
    if "is_passive" not in sent and "passive_since" not in sent:
        values.pop("passive_since", None)
    if "is_passive" not in sent and "passive_since" in sent and not item.is_passive:
        raise HTTPException(422, detail="Ein Passivdatum gibt es nur bei passiven Artikeln.")
    try:
        rules.check_item(db, values, item)
    except rules.ItemError as exc:
        raise _raise(exc) from None
    changes = rules.changed_fields(item, values)
    if changes:
        for key, (_, new) in changes.items():
            setattr(item, key, new)
        _default_batch_type(db, item)
        item.version += 1
        item.updated_by = actor.id
        audit.record(
            db,
            "erp.item.updated",
            actor_id=actor.id,
            entity="erp_item",
            entity_id=item.id,
            details={"fields": sorted(changes)},
        )
        db.commit()
        if changes.keys() & DEMAND_FIELDS:
            purchase.check_items_after_commit(db, [item.id])
    out = _detail(db, actor, item)
    if "is_organic" in changes:
        out.organic_hint = organic.item_hint(db, item)
    return out


# --------------------------------------------------------- Kundenartikelnummern


@router.put(
    "/items/{item_id}/customer-numbers",
    response_model=list[CustomerNumberOut],
    summary="Kundenartikelnummern ersetzen",
)
def put_customer_numbers(
    item_id: uuid.UUID, body: CustomerNumbersIn, actor: ItemsEdit, db: DbSession
) -> list[CustomerNumberOut]:
    item = _get(db, item_id)
    try:
        rules.set_customer_numbers(
            db, item, [(e.partner_id, e.customer_item_number) for e in body.entries]
        )
    except rules.ItemError as exc:
        db.rollback()
        raise _raise(exc) from None
    audit.record(
        db,
        "erp.item.customer_numbers_updated",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item.id,
        details={"count": len(body.entries)},
    )
    db.commit()
    return _customer_numbers(db, item.id)


# ----------------------------------------------------------------------- Preise


class PriceIn(BaseModel):
    kind: Literal["sale", "purchase"]
    price_group_id: uuid.UUID | None = None
    partner_id: uuid.UUID | None = None
    price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    tax_mode: Literal["net", "gross"] = "net"
    per_quantity: Decimal = Field(default=Decimal(1), gt=0, max_digits=18, decimal_places=6)
    min_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    valid_from: date
    valid_until: date | None = None
    supplier_item_number: str | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=300)
    #: eine Angabe zum Material- oder Lohnanteil; die übrigen drei rechnet VAMIREO (Nr. 65)
    share_basis: ShareBasis | None = None
    share_value: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    #: Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84) – nur Verkaufspreise, Text
    contra_account: str | None = Field(default=None, max_length=20)
    cost_center: str | None = Field(default=None, max_length=20)

    _clean = text_fields("supplier_item_number", "note", "contra_account", "cost_center")

    def values(self) -> dict:
        return self.model_dump(exclude={"share_basis", "share_value"})


@router.get(
    "/items/{item_id}/prices", response_model=list[PriceOut], summary="Preise eines Artikels"
)
def list_prices(item_id: uuid.UUID, user: PricesRead, db: DbSession) -> list[PriceOut]:
    return _prices(db, _get(db, item_id).id)


def _check_price(
    db: Session, body: PriceIn, item: ErpItem, current: ErpItemPrice | None = None
) -> dict:
    """Prüft den Preis und liefert die zu speichernden Werte samt Material- und Lohnanteil.
    Gegenkonto und Kostenstelle kommen aus den Auswahllisten (0.8.0, Nr. 89); ein unveränderter
    Wert bleibt auch dann gültig, wenn der Listeneintrag inzwischen deaktiviert ist."""
    try:
        rules.check_price(
            db,
            kind=body.kind,
            price_group_id=body.price_group_id,
            partner_id=body.partner_id,
            valid_from=body.valid_from,
            valid_until=body.valid_until,
            item_type=item.item_type,
        )
        share_values = rules.shares(body.kind, body.price, body.share_basis, body.share_value)
    except rules.ItemError as exc:
        raise _raise(exc) from None
    if body.supplier_item_number and not NUMBER_RE.match(body.supplier_item_number):
        raise HTTPException(422, detail="Lieferanten-Artikelnummer enthält unzulässige Zeichen.")
    fibu = fibu_fields(body.contra_account, body.cost_center)
    if body.kind != "sale" and any(fibu.values()):
        raise HTTPException(
            422, detail="Gegenkonto und Kostenstelle gibt es nur bei Verkaufspreisen."
        )
    try:
        fibu_lists.check_contra(
            db, fibu["contra_account"], current=current.contra_account if current else None
        )
        fibu_lists.check_cost_center(
            db, fibu["cost_center"], current=current.cost_center if current else None
        )
    except fibu_lists.FibuListError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    return {**body.values(), **share_values, **fibu}


@router.post(
    "/items/{item_id}/prices",
    response_model=list[PriceOut],
    status_code=201,
    summary="Preis anlegen",
)
def create_price(
    item_id: uuid.UUID, body: PriceIn, actor: PricesEdit, db: DbSession
) -> list[PriceOut]:
    item = _get(db, item_id)
    values = _check_price(db, body, item)
    price = ErpItemPrice(item_id=item.id, created_by=actor.id, **values)
    db.add(price)
    db.flush()
    audit.record(
        db,
        "erp.price.created",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item.id,
        details={"kind": body.kind, "share_basis": body.share_basis},
    )
    db.commit()
    return _prices(db, item.id)


@router.put("/prices/{price_id}", response_model=list[PriceOut], summary="Preis ändern")
def update_price(
    price_id: uuid.UUID, body: PriceIn, actor: PricesEdit, db: DbSession
) -> list[PriceOut]:
    price = db.get(ErpItemPrice, price_id)
    if price is None:
        raise not_found("Preis")
    values = _check_price(db, body, _get(db, price.item_id), price)
    for key, value in values.items():
        setattr(price, key, value)
    audit.record(
        db,
        "erp.price.updated",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=price.item_id,
        details={"kind": body.kind, "share_basis": body.share_basis},
    )
    db.commit()
    return _prices(db, price.item_id)


@router.delete("/prices/{price_id}", response_model=list[PriceOut], summary="Preis löschen")
def delete_price(price_id: uuid.UUID, actor: PricesEdit, db: DbSession) -> list[PriceOut]:
    price = db.get(ErpItemPrice, price_id)
    if price is None:
        raise not_found("Preis")
    item_id = price.item_id
    db.delete(price)
    audit.record(
        db,
        "erp.price.deleted",
        actor_id=actor.id,
        entity="erp_item",
        entity_id=item_id,
        details={"kind": price.kind},
    )
    db.commit()
    return _prices(db, item_id)
