"""Geschäftspartner: Kunden und Lieferanten (PARTY-001, PARTY-004, E-03).

Getrennt von den Kontaktpersonen der Klientenakte: Das ERP sieht keine Betreuungsdaten.
"""

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from sqlalchemy import func, or_, select

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp.models import (
    ErpPartner,
    ErpPartnerAddress,
    ErpPartnerContact,
    ErpPartnerTerm,
    ErpPriceGroup,
)
from app.erp.values import NUMBER_RE, clean_debtor_account, clean_leitweg_id
from app.permissions import Perm

router = APIRouter(tags=["ERP – Geschäftspartner"])
PartnersRead = Perm("erp.partners.read", "erp.prices.edit")
PartnersEdit = Perm("erp.partners.edit")
PartnersCsv = Perm("erp.items.csv")


BILLING_FIELDS = (
    "billing_name",
    "billing_name2",
    "billing_street",
    "billing_house_number",
    "billing_postal_code",
    "billing_city",
    "billing_district",
)


class PartnerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    partner_number: str
    name: str
    name2: str | None
    name3: str | None
    is_customer: bool
    is_supplier: bool
    street: str | None
    house_number: str | None
    postal_code: str | None
    city: str | None
    district: str | None
    email: str | None
    phone: str | None
    contact: str | None
    #: abweichende Rechnungsanschrift (Nr. 66 F6) und Leitweg-ID (Nr. 60 E2, 0.37.1)
    billing_name: str | None = None
    billing_name2: str | None = None
    billing_street: str | None = None
    billing_house_number: str | None = None
    billing_postal_code: str | None = None
    billing_city: str | None = None
    billing_district: str | None = None
    leitweg_id: str | None = None
    #: Debitorenkonto für den DATEV-Export (Nr. 86)
    debtor_account: str | None = None
    payment_terms_id: uuid.UUID | None
    shipping_terms_id: uuid.UUID | None
    payment_method_id: uuid.UUID | None
    price_display: str = "net"
    default_discount_percent: Num | None = None
    price_group_id: uuid.UUID | None = None
    note: str | None
    is_active: bool


class PartnerIn(BaseModel):
    partner_number: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    name2: str | None = Field(default=None, max_length=200)
    name3: str | None = Field(default=None, max_length=200)
    is_customer: bool = False
    is_supplier: bool = False
    street: str | None = Field(default=None, max_length=200)
    house_number: str | None = Field(default=None, max_length=20)
    postal_code: str | None = Field(default=None, max_length=10)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=50)
    contact: str | None = Field(default=None, max_length=200)
    #: abweichende Rechnungsanschrift für Rechnungen, Gutschriften, Stornos (Nr. 66 F6, v3)
    billing_name: str | None = Field(default=None, max_length=200)
    billing_name2: str | None = Field(default=None, max_length=200)
    billing_street: str | None = Field(default=None, max_length=200)
    billing_house_number: str | None = Field(default=None, max_length=20)
    billing_postal_code: str | None = Field(default=None, max_length=10)
    billing_city: str | None = Field(default=None, max_length=100)
    billing_district: str | None = Field(default=None, max_length=100)
    #: öffentliche Auftraggeber: XRechnung (Nr. 60 E2)
    leitweg_id: str | None = Field(default=None, max_length=46)
    #: Debitorenkonto in der Fibu (DATEV, Nr. 86) – Text, nur Ziffern
    debtor_account: str | None = Field(default=None, max_length=20)
    #: nur Einträge aus dem Katalog „Konditionen“ (Nr. 45)
    payment_terms_id: uuid.UUID | None = None
    shipping_terms_id: uuid.UUID | None = None
    payment_method_id: uuid.UUID | None = None
    #: Preisausweis auf Belegen und Standardrabatt (0.28.0)
    price_display: Literal["net", "gross"] = "net"
    default_discount_percent: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    price_group_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=5000)
    is_active: bool = True

    _clean = text_fields(
        "name",
        "name2",
        "name3",
        "street",
        "house_number",
        "postal_code",
        "city",
        "district",
        "phone",
        "contact",
        "note",
        *BILLING_FIELDS,
    )
    _leitweg = field_validator("leitweg_id")(clean_leitweg_id)
    _debtor = field_validator("debtor_account")(clean_debtor_account)

    @model_validator(mode="after")
    def _check(self) -> "PartnerIn":
        if not NUMBER_RE.match(self.partner_number):
            raise ValueError("Partnernummer enthält unzulässige Zeichen.")
        if not (self.is_customer or self.is_supplier):
            raise ValueError("Bitte angeben: Kunde, Lieferant oder beides.")
        billing = [getattr(self, name) for name in BILLING_FIELDS]
        if any(billing):
            if not self.billing_name:
                raise ValueError("Rechnungsanschrift: Bitte einen Namen angeben.")
            if not (self.billing_postal_code and self.billing_city):
                raise ValueError("Rechnungsanschrift: Bitte Postleitzahl und Ort angeben.")
        return self


TERM_FIELDS = {
    "payment_terms_id": ("payment_terms", "Zahlungsbedingung"),
    "shipping_terms_id": ("shipping_terms", "Versandbedingung"),
    "payment_method_id": ("payment_method", "Zahlungsart"),
}


def _check_terms(db: DbSession, body: "PartnerIn", partner: ErpPartner | None) -> None:
    """Konditionen nur aus dem passenden Katalog; inaktive nur, wenn schon gesetzt."""
    for field, (kind, label) in TERM_FIELDS.items():
        term_id = getattr(body, field)
        if term_id is None:
            continue
        term = db.get(ErpPartnerTerm, term_id)
        if term is None or term.kind != kind:
            raise HTTPException(422, detail=f"{label}: unbekannter Eintrag.")
        if not term.is_active and (partner is None or getattr(partner, field) != term_id):
            raise HTTPException(422, detail=f"{label} „{term.name}“ ist nicht mehr aktiv.")


def _check_price_group(db: DbSession, body: "PartnerIn", partner: ErpPartner | None) -> None:
    if body.price_group_id is None:
        return
    group = db.get(ErpPriceGroup, body.price_group_id)
    if group is None or group.kind != "sale":
        raise HTTPException(422, detail="Bitte eine Preisgruppe für Verkaufspreise wählen.")
    if not group.is_active and (partner is None or partner.price_group_id != group.id):
        raise HTTPException(422, detail=f"Preisgruppe „{group.name}“ ist nicht mehr aktiv.")


def _get(db: DbSession, partner_id: uuid.UUID) -> ErpPartner:
    partner = db.get(ErpPartner, partner_id)
    if partner is None:
        raise not_found("Geschäftspartner")
    return partner


@router.get("/partners", response_model=list[PartnerOut], summary="Kunden und Lieferanten")
def list_partners(
    user: PartnersRead,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100),
    kind: Literal["customer", "supplier", "all"] = "all",
    include_inactive: bool = False,
) -> list[ErpPartner]:
    stmt = select(ErpPartner)
    if q and q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(
            or_(
                func.lower(ErpPartner.partner_number).like(like),
                func.lower(ErpPartner.name).like(like),
                func.lower(ErpPartner.city).like(like),
            )
        )
    if kind == "customer":
        stmt = stmt.where(ErpPartner.is_customer.is_(True))
    elif kind == "supplier":
        stmt = stmt.where(ErpPartner.is_supplier.is_(True))
    if not include_inactive:
        stmt = stmt.where(ErpPartner.is_active.is_(True))
    return list(db.execute(stmt.order_by(ErpPartner.name).limit(1000)).scalars())


@router.get("/partners/export", summary="Geschäftspartner als CSV")
def export_partners(actor: PartnersCsv, db: DbSession) -> Response:
    from app.erp.csv_import import SPECS, export_rows

    content = export_rows(db, SPECS["partners"])
    audit.record(db, "erp.partners.exported", actor_id=actor.id)
    db.commit()
    return Response(
        content="﻿" + content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="geschaeftspartner.csv"'},
    )


@router.get("/partners/{partner_id}", response_model=PartnerOut, summary="Geschäftspartner")
def get_partner(partner_id: uuid.UUID, user: PartnersRead, db: DbSession) -> ErpPartner:
    return _get(db, partner_id)


@router.post("/partners", response_model=PartnerOut, status_code=201, summary="Partner anlegen")
def create_partner(body: PartnerIn, actor: PartnersEdit, db: DbSession) -> ErpPartner:
    if db.execute(
        select(ErpPartner.id).where(ErpPartner.partner_number == body.partner_number)
    ).first():
        raise conflict("Diese Partnernummer ist bereits vergeben.")
    _check_terms(db, body, None)
    _check_price_group(db, body, None)
    partner = ErpPartner(**{**body.model_dump(), "email": str(body.email) if body.email else None})
    db.add(partner)
    db.flush()
    audit.record(
        db, "erp.partner.created", actor_id=actor.id, entity="erp_partner", entity_id=partner.id
    )
    db.commit()
    return partner


@router.put("/partners/{partner_id}", response_model=PartnerOut, summary="Partner ändern")
def update_partner(
    partner_id: uuid.UUID, body: PartnerIn, actor: PartnersEdit, db: DbSession
) -> ErpPartner:
    partner = _get(db, partner_id)
    if db.execute(
        select(ErpPartner.id).where(
            ErpPartner.partner_number == body.partner_number, ErpPartner.id != partner.id
        )
    ).first():
        raise conflict("Diese Partnernummer ist bereits vergeben.")
    _check_terms(db, body, partner)
    _check_price_group(db, body, partner)
    values = {**body.model_dump(), "email": str(body.email) if body.email else None}
    changed = sorted(k for k, v in values.items() if getattr(partner, k) != v)
    for key in changed:
        setattr(partner, key, values[key])
    if changed:
        audit.record(
            db,
            "erp.partner.updated",
            actor_id=actor.id,
            entity="erp_partner",
            entity_id=partner.id,
            details={"fields": changed},
        )
        db.commit()
    return partner


# ------------------------------------------------------------- Ansprechpartner (0.28.0)


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    partner_id: uuid.UUID
    salutation: str | None
    first_name: str | None
    last_name: str
    function: str | None
    phone: str | None
    email: str | None
    note: str | None
    is_primary: bool
    is_active: bool
    full_name: str


class ContactIn(BaseModel):
    salutation: str | None = Field(default=None, max_length=30)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    function: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = Field(default=None, max_length=254)
    note: str | None = Field(default=None, max_length=300)
    is_primary: bool = False
    is_active: bool = True

    _clean = text_fields("salutation", "first_name", "last_name", "function", "phone", "note")


def _contacts(db: DbSession, partner_id: uuid.UUID) -> list[ErpPartnerContact]:
    return list(
        db.execute(
            select(ErpPartnerContact)
            .where(ErpPartnerContact.partner_id == partner_id)
            .order_by(
                ErpPartnerContact.is_active.desc(),
                ErpPartnerContact.is_primary.desc(),
                ErpPartnerContact.last_name,
            )
        ).scalars()
    )


def _save_contact(db: DbSession, contact: ErpPartnerContact, body: ContactIn) -> None:
    values = {**body.model_dump(), "email": str(body.email) if body.email else None}
    if values["is_primary"] and not values["is_active"]:
        raise HTTPException(422, detail="Ein inaktiver Ansprechpartner kann nicht Standard sein.")
    for key, value in values.items():
        setattr(contact, key, value)
    if contact.is_primary:
        # höchstens ein Standard-Ansprechpartner je Partner
        for other in _contacts(db, contact.partner_id):
            if other.id != contact.id and other.is_primary:
                other.is_primary = False


@router.get(
    "/partners/{partner_id}/contacts",
    response_model=list[ContactOut],
    summary="Ansprechpartner eines Partners",
)
def list_contacts(partner_id: uuid.UUID, user: PartnersRead, db: DbSession) -> list:
    return _contacts(db, _get(db, partner_id).id)


@router.post(
    "/partners/{partner_id}/contacts",
    response_model=list[ContactOut],
    status_code=201,
    summary="Ansprechpartner anlegen",
)
def create_contact(
    partner_id: uuid.UUID, body: ContactIn, actor: PartnersEdit, db: DbSession
) -> list:
    partner = _get(db, partner_id)
    contact = ErpPartnerContact(partner_id=partner.id)
    db.add(contact)
    _save_contact(db, contact, body)
    db.flush()
    audit.record(
        db,
        "erp.partner.contact_created",
        actor_id=actor.id,
        entity="erp_partner",
        entity_id=partner.id,
        details={"contact": str(contact.id)},
    )
    db.commit()
    return _contacts(db, partner.id)


@router.put(
    "/partner-contacts/{contact_id}",
    response_model=list[ContactOut],
    summary="Ansprechpartner ändern",
)
def update_contact(
    contact_id: uuid.UUID, body: ContactIn, actor: PartnersEdit, db: DbSession
) -> list:
    contact = db.get(ErpPartnerContact, contact_id)
    if contact is None:
        raise not_found("Ansprechpartner")
    _save_contact(db, contact, body)
    audit.record(
        db,
        "erp.partner.contact_updated",
        actor_id=actor.id,
        entity="erp_partner",
        entity_id=contact.partner_id,
        details={"contact": str(contact.id)},
    )
    db.commit()
    return _contacts(db, contact.partner_id)


# ------------------------------------------------------------- Lieferanschriften (0.29.0)


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    partner_id: uuid.UUID
    label: str
    name: str
    name2: str | None
    street: str | None
    house_number: str | None
    postal_code: str | None
    city: str | None
    district: str | None
    note: str | None
    is_default: bool
    is_active: bool


class AddressIn(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    name2: str | None = Field(default=None, max_length=200)
    street: str | None = Field(default=None, max_length=200)
    house_number: str | None = Field(default=None, max_length=20)
    postal_code: str | None = Field(default=None, max_length=10)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=300)
    is_default: bool = False
    is_active: bool = True

    _clean = text_fields(
        "label",
        "name",
        "name2",
        "street",
        "house_number",
        "postal_code",
        "city",
        "district",
        "note",
    )


def _addresses(db: DbSession, partner_id: uuid.UUID) -> list[ErpPartnerAddress]:
    return list(
        db.execute(
            select(ErpPartnerAddress)
            .where(ErpPartnerAddress.partner_id == partner_id)
            .order_by(
                ErpPartnerAddress.is_active.desc(),
                ErpPartnerAddress.is_default.desc(),
                ErpPartnerAddress.label,
            )
        ).scalars()
    )


def _save_address(db: DbSession, address: ErpPartnerAddress, body: AddressIn) -> None:
    values = body.model_dump()
    if values["is_default"] and not values["is_active"]:
        raise HTTPException(422, detail="Eine inaktive Lieferanschrift kann nicht Standard sein.")
    if not values["city"]:
        raise HTTPException(422, detail="Bitte mindestens den Ort angeben.")
    for other in _addresses(db, address.partner_id):
        if other.id != address.id and other.label.lower() == values["label"].lower():
            raise conflict("Diese Bezeichnung gibt es bei diesem Kunden schon.")
    for key, value in values.items():
        setattr(address, key, value)
    if address.is_default:
        # höchstens eine Standard-Lieferanschrift je Kunde
        for other in _addresses(db, address.partner_id):
            if other.id != address.id and other.is_default:
                other.is_default = False


@router.get(
    "/partners/{partner_id}/addresses",
    response_model=list[AddressOut],
    summary="Lieferanschriften eines Kunden",
)
def list_addresses(partner_id: uuid.UUID, user: PartnersRead, db: DbSession) -> list:
    return _addresses(db, _get(db, partner_id).id)


@router.post(
    "/partners/{partner_id}/addresses",
    response_model=list[AddressOut],
    status_code=201,
    summary="Lieferanschrift anlegen",
)
def create_address(
    partner_id: uuid.UUID, body: AddressIn, actor: PartnersEdit, db: DbSession
) -> list:
    partner = _get(db, partner_id)
    if not partner.is_customer:
        raise HTTPException(422, detail="Lieferanschriften gibt es nur bei Kunden.")
    address = ErpPartnerAddress(partner_id=partner.id)
    _save_address(db, address, body)
    db.add(address)
    db.flush()
    audit.record(
        db,
        "erp.partner.address_created",
        actor_id=actor.id,
        entity="erp_partner",
        entity_id=partner.id,
        details={"address": str(address.id)},
    )
    db.commit()
    return _addresses(db, partner.id)


@router.put(
    "/partner-addresses/{address_id}",
    response_model=list[AddressOut],
    summary="Lieferanschrift ändern",
)
def update_address(
    address_id: uuid.UUID, body: AddressIn, actor: PartnersEdit, db: DbSession
) -> list:
    address = db.get(ErpPartnerAddress, address_id)
    if address is None:
        raise not_found("Lieferanschrift")
    _save_address(db, address, body)
    audit.record(
        db,
        "erp.partner.address_updated",
        actor_id=actor.id,
        entity="erp_partner",
        entity_id=address.partner_id,
        details={"address": str(address.id)},
    )
    db.commit()
    return _addresses(db, address.partner_id)
