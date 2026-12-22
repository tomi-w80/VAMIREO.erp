"""Kataloge: Einheiten, Artikelgruppen, Preisgruppen (ART-003), Konditionen, Steuersätze,
Sachkonten (0.8.0, Nr. 89)."""

import re
import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp.access import ErpUser
from app.erp.models import (
    ErpGlAccount,
    ErpInvoiceLine,
    ErpItem,
    ErpItemGroup,
    ErpItemPrice,
    ErpPartner,
    ErpPartnerTerm,
    ErpPriceGroup,
    ErpTaxRate,
    ErpUnit,
)
from app.permissions import Perm

router = APIRouter(tags=["ERP – Kataloge"])
CatalogsManage = Perm("erp.catalogs.manage")
Dimension = Literal["count", "mass", "volume", "length", "package"]


# ------------------------------------------------------------------- Einheiten


UNECE_RE = re.compile(r"^[A-Z0-9]{2,3}$")


def _clean_unece(value: str | None) -> str | None:
    value = (value or "").strip().upper() or None
    if value is not None and not UNECE_RE.match(value):
        raise ValueError("UN/ECE-Code: zwei bis drei Buchstaben oder Ziffern, z. B. H87 oder KGM.")
    return value


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    dimension: str
    factor: Num | None
    #: Einheitencode nach UN/ECE Rec. 20/21 für die E-Rechnung (0.37.1)
    unece_code: str | None = None
    is_active: bool
    usage: int = 0


class UnitIn(BaseModel):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[^\s=+@][^\s]*$")
    name: str = Field(min_length=1, max_length=100)
    dimension: Dimension
    factor: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    unece_code: str | None = Field(default=None, max_length=3)

    _clean = text_fields("name")
    _unece = field_validator("unece_code")(_clean_unece)

    @model_validator(mode="after")
    def _factor(self) -> "UnitIn":
        if self.dimension == "package":
            self.factor = None
        elif self.factor is None:
            raise ValueError("Bitte den Faktor zur Basiseinheit angeben (z. B. g = 0,001 kg).")
        return self


class UnitPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None
    #: leer = kein Code (die E-Rechnung nutzt dann C62 „Einheit“)
    unece_code: str | None = Field(default=None, max_length=3)

    _clean = text_fields("name")
    _unece = field_validator("unece_code")(_clean_unece)


def _unit_usage(db: Session, unit_id: uuid.UUID) -> int:
    return db.execute(
        select(func.count())
        .select_from(ErpItem)
        .where(or_(ErpItem.unit_id == unit_id, ErpItem.pack_unit_id == unit_id))
    ).scalar_one()


@router.get("/units", response_model=list[UnitOut], summary="Einheiten")
def list_units(user: ErpUser, db: DbSession) -> list[UnitOut]:
    units = db.execute(select(ErpUnit).order_by(ErpUnit.dimension, ErpUnit.code)).scalars()
    out = []
    for unit in units:
        item = UnitOut.model_validate(unit)
        item.usage = _unit_usage(db, unit.id)
        out.append(item)
    return out


@router.post("/units", response_model=UnitOut, status_code=201, summary="Einheit anlegen")
def create_unit(body: UnitIn, actor: CatalogsManage, db: DbSession) -> UnitOut:
    if db.execute(select(ErpUnit.id).where(func.lower(ErpUnit.code) == body.code.lower())).first():
        raise conflict("Dieses Kürzel gibt es schon.")
    unit = ErpUnit(**body.model_dump(), is_active=True)
    db.add(unit)
    db.flush()
    audit.record(db, "erp.unit.created", actor_id=actor.id, entity="erp_unit", entity_id=unit.id)
    db.commit()
    return UnitOut.model_validate(unit)


@router.patch("/units/{unit_id}", response_model=UnitOut, summary="Einheit ändern")
def patch_unit(
    unit_id: uuid.UUID, body: UnitPatch, actor: CatalogsManage, db: DbSession
) -> UnitOut:
    unit = db.get(ErpUnit, unit_id)
    if unit is None:
        raise not_found("Einheit")
    sent = {
        key: value
        for key, value in body.model_dump(exclude_unset=True).items()
        if value is not None or key == "unece_code"
    }
    for key, value in sent.items():
        setattr(unit, key, value)
    if sent:
        audit.record(
            db,
            "erp.unit.updated",
            actor_id=actor.id,
            entity="erp_unit",
            entity_id=unit.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    out = UnitOut.model_validate(unit)
    out.usage = _unit_usage(db, unit.id)
    return out


# ------------------------------------------------- Artikel- und Preisgruppen


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_active: bool
    kind: str | None = None
    #: Standard-Preisgruppe für Kunden ohne eigene Preisgruppe (0.3.2, Nr. 84)
    is_default: bool = False
    usage: int = 0


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    _clean = text_fields("name")


class PriceGroupIn(GroupIn):
    kind: Literal["sale", "purchase"]


class GroupPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None

    _clean = text_fields("name")


def _group_out(db: Session, group: ErpItemGroup | ErpPriceGroup) -> GroupOut:
    out = GroupOut.model_validate(group)
    if isinstance(group, ErpItemGroup):
        stmt = select(func.count()).select_from(ErpItem).where(ErpItem.group_id == group.id)
    else:
        stmt = (
            select(func.count())
            .select_from(ErpItemPrice)
            .where(ErpItemPrice.price_group_id == group.id)
        )
    out.usage = db.execute(stmt).scalar_one()
    return out


def _catalog(model, path: str, label: str, entity: str, body_in) -> None:  # noqa: ANN001
    @router.get(f"/{path}", response_model=list[GroupOut], summary=label)
    def list_entries(user: ErpUser, db: DbSession) -> list[GroupOut]:
        rows = db.execute(select(model).order_by(model.name)).scalars()
        return [_group_out(db, r) for r in rows]

    @router.post(f"/{path}", response_model=GroupOut, status_code=201, summary=f"{label}: anlegen")
    def create_entry(body: body_in, actor: CatalogsManage, db: DbSession) -> GroupOut:  # type: ignore[valid-type]
        if db.execute(select(model.id).where(func.lower(model.name) == body.name.lower())).first():
            raise conflict("Diesen Namen gibt es schon.")
        row = model(**body.model_dump(), is_active=True)
        db.add(row)
        db.flush()
        audit.record(db, f"{entity}.created", actor_id=actor.id, entity=entity, entity_id=row.id)
        db.commit()
        return _group_out(db, row)

    @router.patch(f"/{path}/{{entry_id}}", response_model=GroupOut, summary=f"{label}: ändern")
    def patch_entry(
        entry_id: uuid.UUID, body: GroupPatch, actor: CatalogsManage, db: DbSession
    ) -> GroupOut:
        row = db.get(model, entry_id)
        if row is None:
            raise not_found()
        sent = body.model_dump(exclude_unset=True, exclude_none=True)
        if (
            "name" in sent
            and db.execute(
                select(model.id).where(
                    func.lower(model.name) == sent["name"].lower(), model.id != row.id
                )
            ).first()
        ):
            raise conflict("Diesen Namen gibt es schon.")
        for key, value in sent.items():
            setattr(row, key, value)
        if getattr(row, "is_default", False) and not row.is_active:
            row.is_default = False  # deaktivierte Gruppe ist kein Standard mehr (Nr. 84)
        if sent:
            audit.record(
                db,
                f"{entity}.updated",
                actor_id=actor.id,
                entity=entity,
                entity_id=row.id,
                details={"fields": sorted(sent)},
            )
            db.commit()
        return _group_out(db, row)


_catalog(ErpItemGroup, "item-groups", "Artikelgruppen", "erp_item_group", GroupIn)
_catalog(ErpPriceGroup, "price-groups", "Preisgruppen", "erp_price_group", PriceGroupIn)


class DefaultIn(BaseModel):
    is_default: bool


@router.put(
    "/price-groups/{entry_id}/default",
    response_model=list[GroupOut],
    summary="Standard-Preisgruppe festlegen (Nr. 84)",
)
def set_default_price_group(
    entry_id: uuid.UUID, body: DefaultIn, actor: CatalogsManage, db: DbSession
) -> list[GroupOut]:
    """Höchstens eine aktive Verkaufs-Preisgruppe ist Standard für Kunden ohne Preisgruppe."""
    row = db.get(ErpPriceGroup, entry_id)
    if row is None:
        raise not_found()
    if body.is_default and (row.kind != "sale" or not row.is_active):
        raise HTTPException(
            422, detail="Standard kann nur eine aktive Preisgruppe für den Verkauf sein."
        )
    if body.is_default:
        for other in db.execute(
            select(ErpPriceGroup).where(ErpPriceGroup.is_default, ErpPriceGroup.id != row.id)
        ).scalars():
            other.is_default = False
    if row.is_default != body.is_default:
        row.is_default = body.is_default
        audit.record(
            db,
            "erp_price_group.default",
            actor_id=actor.id,
            entity="erp_price_group",
            entity_id=row.id,
            details={"is_default": body.is_default},
        )
        db.commit()
    rows = db.execute(select(ErpPriceGroup).order_by(ErpPriceGroup.name)).scalars()
    return [_group_out(db, r) for r in rows]


# ------------------------------------- Konditionen für Kunden und Lieferanten (Nr. 45)

TermKind = Literal["payment_terms", "shipping_terms", "payment_method"]
TERM_LABELS = {
    "payment_terms": "Zahlungsbedingung",
    "shipping_terms": "Versandbedingung",
    "payment_method": "Zahlungsart",
}
TERM_COLUMN = {
    "payment_terms": ErpPartner.payment_terms_id,
    "shipping_terms": ErpPartner.shipping_terms_id,
    "payment_method": ErpPartner.payment_method_id,
}


class TermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    name: str
    code: str | None
    is_active: bool
    usage: int = 0


class TermIn(BaseModel):
    kind: TermKind
    name: str = Field(min_length=1, max_length=200)
    #: Kennung aus dem bisherigen System, z. B. „Z14“ – für den CSV-Import
    code: str | None = Field(default=None, max_length=30)

    _clean = text_fields("name", "code")


class TermPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=30)
    is_active: bool | None = None

    _clean = text_fields("name", "code")


def _term_out(db: Session, term: ErpPartnerTerm) -> TermOut:
    out = TermOut.model_validate(term)
    column = TERM_COLUMN[term.kind]
    out.usage = db.execute(
        select(func.count()).select_from(ErpPartner).where(column == term.id)
    ).scalar_one()
    return out


def _term_clash(db: Session, kind: str, field, value: str | None, own: uuid.UUID | None) -> bool:  # noqa: ANN001
    if not value:
        return False
    stmt = select(ErpPartnerTerm.id).where(
        ErpPartnerTerm.kind == kind, func.lower(field) == value.lower()
    )
    if own:
        stmt = stmt.where(ErpPartnerTerm.id != own)
    return db.execute(stmt).first() is not None


@router.get("/partner-terms", response_model=list[TermOut], summary="Konditionen")
def list_terms(user: ErpUser, db: DbSession, kind: TermKind | None = None) -> list[TermOut]:
    stmt = select(ErpPartnerTerm).order_by(ErpPartnerTerm.kind, ErpPartnerTerm.name)
    if kind:
        stmt = stmt.where(ErpPartnerTerm.kind == kind)
    return [_term_out(db, t) for t in db.execute(stmt).scalars()]


@router.post("/partner-terms", response_model=TermOut, status_code=201, summary="Kondition anlegen")
def create_term(body: TermIn, actor: CatalogsManage, db: DbSession) -> TermOut:
    if _term_clash(db, body.kind, ErpPartnerTerm.name, body.name, None):
        raise conflict("Diesen Namen gibt es schon.")
    if _term_clash(db, body.kind, ErpPartnerTerm.code, body.code, None):
        raise conflict("Diese Kennung gibt es schon.")
    term = ErpPartnerTerm(kind=body.kind, name=body.name, code=body.code or None, is_active=True)
    db.add(term)
    db.flush()
    audit.record(
        db,
        "erp_partner_term.created",
        actor_id=actor.id,
        entity="erp_partner_term",
        entity_id=term.id,
    )
    db.commit()
    return _term_out(db, term)


@router.patch("/partner-terms/{term_id}", response_model=TermOut, summary="Kondition ändern")
def patch_term(
    term_id: uuid.UUID, body: TermPatch, actor: CatalogsManage, db: DbSession
) -> TermOut:
    term = db.get(ErpPartnerTerm, term_id)
    if term is None:
        raise not_found()
    sent = body.model_dump(exclude_unset=True)
    if sent.get("name") is None:
        sent.pop("name", None)
    if sent.get("is_active") is None:
        sent.pop("is_active", None)
    if "code" in sent:
        sent["code"] = sent["code"] or None
    if _term_clash(db, term.kind, ErpPartnerTerm.name, sent.get("name"), term.id):
        raise conflict("Diesen Namen gibt es schon.")
    if _term_clash(db, term.kind, ErpPartnerTerm.code, sent.get("code"), term.id):
        raise conflict("Diese Kennung gibt es schon.")
    for key, value in sent.items():
        setattr(term, key, value)
    if sent:
        audit.record(
            db,
            "erp_partner_term.updated",
            actor_id=actor.id,
            entity="erp_partner_term",
            entity_id=term.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return _term_out(db, term)


# ------------------------------------------------------------- Steuersätze (0.27.0)


class TaxRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    rate: Num
    code: str | None
    #: BU-Schlüssel für den DATEV-Export (Nr. 86); leer = Erlöskonto ist Automatikkonto
    datev_bu_key: str | None = None
    is_active: bool
    usage: int = 0


#: DATEV-BU-Schlüssel: 1 bis 4 Ziffern (Nr. 86)
BU_KEY = r"^([0-9]{1,4})?$"


class TaxRateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    rate: Decimal = Field(ge=0, lt=100, max_digits=5, decimal_places=2)
    code: str | None = Field(default=None, max_length=30)
    datev_bu_key: str | None = Field(default=None, pattern=BU_KEY)

    _clean = text_fields("name", "code")


class TaxRatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    rate: Decimal | None = Field(default=None, ge=0, lt=100, max_digits=5, decimal_places=2)
    code: str | None = Field(default=None, max_length=30)
    datev_bu_key: str | None = Field(default=None, pattern=BU_KEY)
    is_active: bool | None = None

    _clean = text_fields("name", "code")


def _rate_out(db: Session, rate: ErpTaxRate) -> TaxRateOut:
    out = TaxRateOut.model_validate(rate)
    out.usage = db.execute(
        select(func.count()).select_from(ErpItem).where(ErpItem.tax_rate_id == rate.id)
    ).scalar_one()
    return out


def _rate_clash(db: Session, field, value: str | None, own: uuid.UUID | None) -> bool:  # noqa: ANN001
    if not value:
        return False
    stmt = select(ErpTaxRate.id).where(or_(func.lower(field) == value.lower(), field == value))
    if own:
        stmt = stmt.where(ErpTaxRate.id != own)
    return db.execute(stmt).first() is not None


@router.get("/tax-rates", response_model=list[TaxRateOut], summary="Steuersätze")
def list_tax_rates(user: ErpUser, db: DbSession) -> list[TaxRateOut]:
    rows = db.execute(select(ErpTaxRate).order_by(ErpTaxRate.rate.desc(), ErpTaxRate.name))
    return [_rate_out(db, r) for r in rows.scalars()]


@router.post("/tax-rates", response_model=TaxRateOut, status_code=201, summary="Steuersatz anlegen")
def create_tax_rate(body: TaxRateIn, actor: CatalogsManage, db: DbSession) -> TaxRateOut:
    if _rate_clash(db, ErpTaxRate.name, body.name, None):
        raise conflict("Diesen Namen gibt es schon.")
    if _rate_clash(db, ErpTaxRate.code, body.code, None):
        raise conflict("Diese Kennung gibt es schon.")
    rate = ErpTaxRate(
        name=body.name,
        rate=body.rate,
        code=body.code or None,
        datev_bu_key=body.datev_bu_key or None,
        is_active=True,
    )
    db.add(rate)
    db.flush()
    audit.record(
        db, "erp_tax_rate.created", actor_id=actor.id, entity="erp_tax_rate", entity_id=rate.id
    )
    db.commit()
    return _rate_out(db, rate)


@router.patch("/tax-rates/{rate_id}", response_model=TaxRateOut, summary="Steuersatz ändern")
def patch_tax_rate(
    rate_id: uuid.UUID, body: TaxRatePatch, actor: CatalogsManage, db: DbSession
) -> TaxRateOut:
    """Eine Änderung des Prozentsatzes gilt für künftige Bestellungen; bestehende Bestellungen
    behalten den bei der Freigabe übernommenen Satz."""
    rate = db.get(ErpTaxRate, rate_id)
    if rate is None:
        raise not_found()
    sent = {
        k: v
        for k, v in body.model_dump(exclude_unset=True).items()
        if k in ("code", "datev_bu_key") or v is not None
    }
    for key in ("code", "datev_bu_key"):
        if key in sent:
            sent[key] = sent[key] or None
    if _rate_clash(db, ErpTaxRate.name, sent.get("name"), rate.id):
        raise conflict("Diesen Namen gibt es schon.")
    if _rate_clash(db, ErpTaxRate.code, sent.get("code"), rate.id):
        raise conflict("Diese Kennung gibt es schon.")
    for key, value in sent.items():
        setattr(rate, key, value)
    if sent:
        audit.record(
            db,
            "erp_tax_rate.updated",
            actor_id=actor.id,
            entity="erp_tax_rate",
            entity_id=rate.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return _rate_out(db, rate)


# ------------------------------------------------------------- Sachkonten (0.8.0, Nr. 89)

#: Kontonummer: nur Ziffern, Text (führende Nullen bleiben)
GL_NUMBER = r"^[0-9]{1,20}$"


class GlAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: str
    name: str
    is_active: bool
    #: Verkaufspreise mit diesem Gegenkonto
    usage: int = 0
    #: Kontonummer änderbar, solange weder Preis noch Rechnungsposition sie nutzt
    number_locked: bool = False


class GlAccountIn(BaseModel):
    number: str = Field(pattern=GL_NUMBER)
    name: str = Field(min_length=1, max_length=100)

    _clean = text_fields("name")


class GlAccountPatch(BaseModel):
    number: str | None = Field(default=None, pattern=GL_NUMBER)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None

    _clean = text_fields("name")


def _gl_out(db: Session, account: ErpGlAccount) -> GlAccountOut:
    out = GlAccountOut.model_validate(account)
    out.usage = db.execute(
        select(func.count())
        .select_from(ErpItemPrice)
        .where(ErpItemPrice.contra_account == account.number)
    ).scalar_one()
    on_lines = db.execute(
        select(ErpInvoiceLine.id).where(ErpInvoiceLine.contra_account == account.number).limit(1)
    ).first()
    out.number_locked = bool(out.usage or on_lines)
    return out


def _gl_clash(db: Session, number: str | None, own: uuid.UUID | None) -> bool:
    if not number:
        return False
    stmt = select(ErpGlAccount.id).where(ErpGlAccount.number == number)
    if own:
        stmt = stmt.where(ErpGlAccount.id != own)
    return db.execute(stmt).first() is not None


@router.get("/gl-accounts", response_model=list[GlAccountOut], summary="Sachkonten")
def list_gl_accounts(user: ErpUser, db: DbSession) -> list[GlAccountOut]:
    rows = db.execute(select(ErpGlAccount).order_by(ErpGlAccount.number)).scalars()
    return [_gl_out(db, a) for a in rows]


@router.post(
    "/gl-accounts", response_model=GlAccountOut, status_code=201, summary="Sachkonto anlegen"
)
def create_gl_account(body: GlAccountIn, actor: CatalogsManage, db: DbSession) -> GlAccountOut:
    if _gl_clash(db, body.number, None):
        raise conflict("Diese Kontonummer gibt es schon.")
    account = ErpGlAccount(number=body.number, name=body.name, is_active=True)
    db.add(account)
    db.flush()
    audit.record(
        db,
        "erp.gl_account.created",
        actor_id=actor.id,
        entity="erp_gl_account",
        entity_id=account.id,
    )
    db.commit()
    return _gl_out(db, account)


@router.patch("/gl-accounts/{account_id}", response_model=GlAccountOut, summary="Sachkonto ändern")
def patch_gl_account(
    account_id: uuid.UUID, body: GlAccountPatch, actor: CatalogsManage, db: DbSession
) -> GlAccountOut:
    account = db.get(ErpGlAccount, account_id)
    if account is None:
        raise not_found("Sachkonto")
    sent = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if sent.get("number") == account.number:
        sent.pop("number")
    if "number" in sent:
        if _gl_out(db, account).number_locked:
            raise conflict(
                "Die Kontonummer wird schon in Preisen oder Rechnungen verwendet und lässt sich "
                "nicht mehr ändern. Legen Sie ein neues Sachkonto an und deaktivieren Sie dieses."
            )
        if _gl_clash(db, sent["number"], account.id):
            raise conflict("Diese Kontonummer gibt es schon.")
    for key, value in sent.items():
        setattr(account, key, value)
    if sent:
        audit.record(
            db,
            "erp.gl_account.updated",
            actor_id=actor.id,
            entity="erp_gl_account",
            entity_id=account.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return _gl_out(db, account)
