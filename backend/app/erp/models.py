"""Tabellen von VAMIREO.erp (Präfix erp_). Keine Fremdschlüssel in Doku-Tabellen außer users und
departments (docs/erp/architektur.md). Mengen und Preise als NUMERIC, nie als Gleitkommazahl."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models import TimestampMixin, utcnow

QTY = Numeric(18, 6)
MONEY = Numeric(18, 4)

#: Artikelarten (Nr. 41): Fertigungsteil löst später einen Fertigungsauftrag aus, Einkaufsteil
#: eine Bestellanforderung
ITEM_TYPES = ("manufactured", "semi_finished", "purchased", "consumable", "service", "supplied")
WAREHOUSE_KINDS = ("normal", "receiving", "production", "quarantine", "scrap")
UNIT_DIMENSIONS = ("count", "mass", "volume", "length", "package")


class ErpUnit(TimestampMixin, Base):
    """Einheit, z. B. kg, g, Stk, Sack. Umrechnung nur innerhalb derselben Dimension."""

    __tablename__ = "erp_units"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    dimension: Mapped[str] = mapped_column(String(10))
    #: Faktor zur Basiseinheit der Dimension (kg = 1, g = 0,001); bei Verpackungen leer
    factor: Mapped[Decimal | None] = mapped_column(QTY)
    #: Einheitencode für die E-Rechnung (UN/ECE Rec. 20/21, z. B. H87 = Stück) – 0.37.1
    unece_code: Mapped[str | None] = mapped_column(String(3))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint(
            "dimension IN ('count', 'mass', 'volume', 'length', 'package')", name="dimension"
        ),
    )


class ErpItemGroup(TimestampMixin, Base):
    __tablename__ = "erp_item_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ErpPriceGroup(TimestampMixin, Base):
    """Preisgruppe, z. B. „Kundenpreis“, „Interner Preis“ (Verkauf) oder „Einkaufspreis“."""

    __tablename__ = "erp_price_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    kind: Mapped[str] = mapped_column(String(10))  # sale | purchase
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Standard für Kunden ohne eigene Preisgruppe (0.3.2, Nr. 84) – höchstens eine Verkaufsgruppe
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (CheckConstraint("kind IN ('sale', 'purchase')", name="kind"),)


#: Arten der Konditionen für Kunden und Lieferanten (Nr. 45)
TERM_KINDS = ("payment_terms", "shipping_terms", "payment_method")


class ErpPartnerTerm(TimestampMixin, Base):
    """Zentral gepflegte Kondition: Zahlungsbedingung, Versandbedingung oder Zahlungsart.
    Die Kennung (z. B. aus dem bisherigen System) dient der Zuordnung beim CSV-Import."""

    __tablename__ = "erp_partner_terms"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('payment_terms', 'shipping_terms', 'payment_method')", name="kind"
        ),
        UniqueConstraint("kind", "name", name="uq_erp_partner_terms_name"),
        UniqueConstraint("kind", "code", name="uq_erp_partner_terms_code"),
    )


class ErpPartner(TimestampMixin, Base):
    """Geschäftspartner (Kunde und/oder Lieferant) – getrennt von den Kontaktpersonen der
    Klientenakte (E-03): keine Betreuungsdaten im ERP."""

    __tablename__ = "erp_partners"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    partner_number: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    name2: Mapped[str | None] = mapped_column(String(200))
    name3: Mapped[str | None] = mapped_column(String(200))
    is_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    is_supplier: Mapped[bool] = mapped_column(Boolean, default=False)
    street: Mapped[str | None] = mapped_column(String(200))
    house_number: Mapped[str | None] = mapped_column(String(20))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    city: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(50))
    contact: Mapped[str | None] = mapped_column(String(200))
    #: Konditionen nur aus dem zentralen Katalog (Nr. 45)
    payment_terms_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_terms.id"))
    shipping_terms_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_terms.id"))
    payment_method_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_terms.id"))
    #: Preisausweis auf Belegen: netto zzgl. USt. (Geschäftskunden) oder brutto (Endkunden)
    price_display: Mapped[str] = mapped_column(String(5), default="net")
    #: Standardrabatt in %, wird auf neuen Belegen vorgeschlagen
    default_discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    #: Preisgruppe für Verkaufspreise (z. B. Kundenpreis, Wiederverkäufer)
    price_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_price_groups.id"))
    #: abweichende Rechnungsanschrift (Nr. 66 F6, v3) – gilt für Rechnungen, Gutschriften und
    #: Stornorechnungen; ohne Namen gilt die Hauptanschrift
    billing_name: Mapped[str | None] = mapped_column(String(200))
    billing_name2: Mapped[str | None] = mapped_column(String(200))
    billing_street: Mapped[str | None] = mapped_column(String(200))
    billing_house_number: Mapped[str | None] = mapped_column(String(20))
    billing_postal_code: Mapped[str | None] = mapped_column(String(10))
    billing_city: Mapped[str | None] = mapped_column(String(100))
    billing_district: Mapped[str | None] = mapped_column(String(100))
    #: Leitweg-ID öffentlicher Auftraggeber (Nr. 60 E2) – dann zusätzlich XRechnung
    leitweg_id: Mapped[str | None] = mapped_column(String(46))
    #: Debitorenkonto in der Fibu für den DATEV-Export (0.5.0, Nr. 86) – Text, führende Nullen
    debtor_account: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("price_display IN ('net', 'gross')", name="price_display"),
        CheckConstraint(
            "default_discount_percent IS NULL OR "
            "(default_discount_percent >= 0 AND default_discount_percent <= 100)",
            name="default_discount",
        ),
    )


class ErpPartnerContact(TimestampMixin, Base):
    """Ansprechpartner bei einem Kunden oder Lieferanten (0.28.0)."""

    __tablename__ = "erp_partner_contacts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    salutation: Mapped[str | None] = mapped_column(String(30))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    function: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(254))
    note: Mapped[str | None] = mapped_column(String(300))
    #: wird auf neuen Belegen vorgeschlagen
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (Index("ix_erp_partner_contacts_partner", "partner_id"),)

    @property
    def full_name(self) -> str:
        return " ".join(x for x in (self.salutation, self.first_name, self.last_name) if x)


class ErpPartnerAddress(TimestampMixin, Base):
    """Lieferanschrift eines Kunden (z. B. Filiale, Lager des Kunden) – 0.29.0."""

    __tablename__ = "erp_partner_addresses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    label: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    name2: Mapped[str | None] = mapped_column(String(200))
    street: Mapped[str | None] = mapped_column(String(200))
    house_number: Mapped[str | None] = mapped_column(String(20))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    city: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(300))
    #: wird in neuen Aufträgen vorgeschlagen
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (Index("ix_erp_partner_addresses_partner", "partner_id"),)


class ErpSite(TimestampMixin, Base):
    __tablename__ = "erp_sites"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ErpWarehouse(TimestampMixin, Base):
    __tablename__ = "erp_warehouses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_sites.id"))
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(12), default="normal")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Freilager (Kaffeesteuer, Nr. 52): Kaffee im Lager unversteuert, Steuer erst beim Verkauf
    is_free_warehouse: Mapped[bool] = mapped_column(Boolean, default=False)
    free_warehouse_reference: Mapped[str | None] = mapped_column(String(100))
    customs_office: Mapped[str | None] = mapped_column(String(200))
    free_warehouse_since: Mapped[date | None] = mapped_column(Date)
    #: Biolager (0.37.3, Nr. 68): nur Bio-Artikel; Bio-Artikel nur hierhin (app/erp/organic.py)
    is_organic: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('normal', 'receiving', 'production', 'quarantine', 'scrap')", name="kind"
        ),
    )


class ErpBin(TimestampMixin, Base):
    __tablename__ = "erp_bins"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str | None] = mapped_column(String(100))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (UniqueConstraint("warehouse_id", "code", name="uq_erp_bins_warehouse_code"),)


class ErpWarehouseGroup(TimestampMixin, Base):
    """Lagergruppe, z. B. ein Lagerbereich (Nr. 42) – nach dem Vorbild der Betreuungsgruppen."""

    __tablename__ = "erp_warehouse_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ErpGroupUser(Base):
    """Mitarbeiter/in ↔ Lagergruppe"""

    __tablename__ = "erp_group_users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouse_groups.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_erp_group_users"),)


class ErpGroupWarehouse(Base):
    """Lager ↔ Lagergruppe"""

    __tablename__ = "erp_group_warehouses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouse_groups.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("group_id", "warehouse_id", name="uq_erp_group_warehouses"),)


class ErpUserWarehouse(Base):
    """Direkte Zuordnung Mitarbeiter/in ↔ Lager (AUTH-ERP-003); zusätzlich zu den Lagergruppen."""

    __tablename__ = "erp_user_warehouses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("user_id", "warehouse_id", name="uq_erp_user_warehouses"),)


class ErpTaxRate(TimestampMixin, Base):
    """Umsatzsteuersatz (zentral gepflegt), z. B. Regelsatz 19 %, ermäßigt 7 %. Wird bei der
    Bestellung in die Position übernommen; spätere Änderungen wirken nicht zurück."""

    __tablename__ = "erp_tax_rates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    #: Prozent, z. B. 19.00
    rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    code: Mapped[str | None] = mapped_column(String(30), unique=True)
    #: BU-Schlüssel für den DATEV-Export (0.5.0, Nr. 86); leer = Erlöskonto ist Automatikkonto
    datev_bu_key: Mapped[str | None] = mapped_column(String(4))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (CheckConstraint("rate >= 0 AND rate < 100", name="rate"),)


QUALITY_STATUSES = ("released", "quarantine", "blocked", "recalled")


class ErpBatchType(TimestampMixin, Base):
    """Chargenart mit Präfix und Anfangsstatus (CH-NR-001/003, Nr. 55)."""

    __tablename__ = "erp_batch_types"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    prefix: Mapped[str] = mapped_column(String(10), unique=True)
    #: Qualitätsstatus neuer Chargen, z. B. Rohmaterial: in Quarantäne bis zur Prüfung
    initial_status: Mapped[str] = mapped_column(String(12), default="released")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("initial_status IN ('released', 'quarantine')", name="initial_status"),
    )


class ErpBatchCounter(Base):
    """Laufende Nummer je Präfix und Tag (CH-NR-002): RM-20261127-0001."""

    __tablename__ = "erp_batch_counters"

    prefix: Mapped[str] = mapped_column(String(10), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, default=1)


class ErpWorkGroup(TimestampMixin, Base):
    """Arbeitsgruppe mit Kostenstelle (0.36.0, Nr. 65): am Artikel hinterlegt und als Vorschlag im
    Fertigungsauftrag. Kostenstelle ist Text (führende Nullen bleiben). Verwendete Gruppen werden
    deaktiviert statt gelöscht."""

    __tablename__ = "erp_work_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    cost_center: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ErpGlAccount(TimestampMixin, Base):
    """Sachkonto (0.8.0, Nr. 89): Liste der Gegenkonten (Erlöskonten) für den Verkaufspreis und
    die Rechnungsposition. Kontonummer ist Text (führende Nullen bleiben); verwendete Konten werden
    deaktiviert, die Nummer ist dann gesperrt."""

    __tablename__ = "erp_gl_accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ErpItem(TimestampMixin, Base):
    """Artikel (ART-001 ff., Nr. 41). Artikelnummer und Barcode sind Text."""

    __tablename__ = "erp_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_number: Mapped[str] = mapped_column(String(50), unique=True)
    name1: Mapped[str] = mapped_column(String(200))
    name2: Mapped[str | None] = mapped_column(String(200))
    item_type: Mapped[str] = mapped_column(String(15))
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_units.id"))
    #: Verpackung: 1 Verpackungseinheit (z. B. Sack) = Verpackungsmenge × Einheit (z. B. 60 kg)
    pack_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    pack_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    barcode: Mapped[str | None] = mapped_column(String(64), unique=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_item_groups.id"))
    #: Arbeitsgruppe (0.36.0, Nr. 65): Vorschlag für den Fertigungsauftrag
    work_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_work_groups.id"))
    stock_managed: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Beistellung (0.6.0, Nr. 64): Eigentümer ist genau ein Kunde
    owner_partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partners.id"))
    #: Bio-Artikel (0.37.3, Nr. 68): Einlagern nur ins Biolager
    is_organic: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Chargenpflicht (CH-ART-001): nur bei Bestand 0 änderbar (Nr. 55)
    lot_managed: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Chargenart, Nummernvergabe, MHD, Entnahmestrategie (CH-ART-002 … 005, 0.30.0)
    batch_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batch_types.id"))
    batch_numbering: Mapped[str] = mapped_column(String(6), default="auto")
    best_before_required: Mapped[bool] = mapped_column(Boolean, default=False)
    shelf_life_days: Mapped[int | None] = mapped_column(Integer)
    pick_strategy: Mapped[str] = mapped_column(String(6), default="fifo")
    #: Losgröße (0.32.0, Nr. 54 d): Mindestlos und Rundung auf ein Vielfaches
    min_lot: Mapped[Decimal | None] = mapped_column(QTY)
    lot_rounding: Mapped[Decimal | None] = mapped_column(QTY)
    #: Fertigungsstufe des Kopfartikels (0.33.0): general | roasting | blending | packing
    production_kind: Mapped[str] = mapped_column(String(10), default="general")
    #: Richtwert Einbrand in % und Toleranz in Prozentpunkten (Röstkaffee, Nr. 58)
    roast_loss_target: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    roast_loss_tolerance: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    min_stock: Mapped[Decimal | None] = mapped_column(QTY)
    target_stock: Mapped[Decimal | None] = mapped_column(QTY)
    #: Umsatzsteuersatz für Belege (Bestellung)
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_tax_rates.id"))
    #: Passiv: keine neuen Vorgänge; wirksam ab Passivdatum (leer = sofort)
    is_passive: Mapped[bool] = mapped_column(Boolean, default=False)
    passive_since: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "item_type IN ('manufactured', 'semi_finished', 'purchased', 'consumable', "
            "'service', 'supplied')",
            name="item_type",
        ),
        CheckConstraint(
            "(item_type = 'supplied') = (owner_partner_id IS NOT NULL)", name="supplied_owner"
        ),
        CheckConstraint("pack_quantity IS NULL OR pack_quantity > 0", name="pack_quantity"),
        CheckConstraint("batch_numbering IN ('auto', 'manual')", name="batch_numbering"),
        CheckConstraint("pick_strategy IN ('fifo', 'fefo', 'manual')", name="pick_strategy"),
        CheckConstraint(
            "shelf_life_days IS NULL OR (shelf_life_days > 0 AND shelf_life_days <= 36500)",
            name="shelf_life_days",
        ),
        CheckConstraint("min_lot IS NULL OR min_lot > 0", name="min_lot"),
        CheckConstraint(
            "production_kind IN ('general', 'roasting', 'blending', 'packing')",
            name="production_kind",
        ),
        CheckConstraint(
            "roast_loss_target IS NULL OR (roast_loss_target >= 0 AND roast_loss_target < 100)",
            name="roast_loss_target",
        ),
        CheckConstraint(
            "roast_loss_tolerance IS NULL OR (roast_loss_tolerance >= 0 "
            "AND roast_loss_tolerance <= 50)",
            name="roast_loss_tolerance",
        ),
        CheckConstraint("lot_rounding IS NULL OR lot_rounding > 0", name="lot_rounding"),
        Index("ix_erp_items_name1", "name1"),
    )

    def passive_on(self, day: date) -> bool:
        return self.is_passive and (self.passive_since is None or self.passive_since <= day)


class ErpItemCustomerNumber(TimestampMixin, Base):
    """Kundenartikelnummer (0.7.0, Nr. 88): die Bestellnummer eines Kunden für einen Artikel.
    Je Artikel und Kunde höchstens eine; beim Kunden eindeutig. Text, führende Nullen bleiben."""

    __tablename__ = "erp_item_customer_numbers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id", ondelete="CASCADE"))
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    customer_item_number: Mapped[str] = mapped_column(String(60))

    __table_args__ = (
        UniqueConstraint("item_id", "partner_id", name="uq_erp_item_customer_numbers_item"),
        UniqueConstraint(
            "partner_id", "customer_item_number", name="uq_erp_item_customer_numbers_number"
        ),
    )


class ErpItemPhoto(Base):
    """Produktfoto eines Artikels (1.1.0, Nr. 90): bis zu fünf je Artikel, JPG oder PNG.

    Position 1 ist das Hauptfoto (Artikelansicht, Vorschaubilder, Kartonetikett). Gespeichert
    werden das geprüfte Bild ohne Metadaten, auf höchstens 2000 Pixel verkleinert, und ein
    Vorschaubild als JPG. Mit dem Artikel gelöscht.
    """

    __tablename__ = "erp_item_photos"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    thumb: Mapped[bytes] = mapped_column(LargeBinary)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    scan_status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("content_type IN ('image/png', 'image/jpeg')", name="content_type"),
        CheckConstraint("position >= 1", name="position"),
    )


class ErpItemPrice(TimestampMixin, Base):
    """Preistabelle (Nr. 41): Einkaufspreise (je Lieferant) und Verkaufspreise (je Preisgruppe,
    z. B. intern/Kunde, oder je Kunde), mit Gültigkeit und Staffel."""

    __tablename__ = "erp_item_prices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    kind: Mapped[str] = mapped_column(String(10))  # sale | purchase
    price_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_price_groups.id"))
    partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partners.id"))
    price: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    #: netto oder brutto – je nach Verwendung (Nr. 41)
    tax_mode: Mapped[str] = mapped_column(String(5), default="net")
    #: Preis gilt für diese Menge in der Artikeleinheit (z. B. je 100 Stk)
    per_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(1))
    min_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    supplier_item_number: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(String(300))
    #: Material- und Lohnanteil (0.36.0, Nr. 65; Ausweis nach § 223 SGB IX) – nur Verkaufspreise.
    #: Eingegeben wird eine Angabe (share_basis), die übrigen drei rechnet VAMIREO: Material % +
    #: Lohn % = 100, Material + Lohn absolut = Preis (gleiche Basis wie der Preis, je Preismenge).
    share_basis: Mapped[str | None] = mapped_column(String(16))
    material_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    labor_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    material_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    labor_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    #: Gegenkonto (Erlöskonto) und Kostenstelle für den Rechnungsexport an die Fibu (0.3.2,
    #: Nr. 84) – nur Verkaufspreise; Text, führende Nullen bleiben
    contra_account: Mapped[str | None] = mapped_column(String(20))
    cost_center: Mapped[str | None] = mapped_column(String(20))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('sale', 'purchase')", name="kind"),
        CheckConstraint(
            "share_basis IS NULL OR share_basis IN "
            "('material_percent', 'labor_percent', 'material_amount', 'labor_amount')",
            name="share_basis",
        ),
        CheckConstraint(
            "(share_basis IS NULL AND material_percent IS NULL AND labor_percent IS NULL "
            "AND material_amount IS NULL AND labor_amount IS NULL) OR "
            "(share_basis IS NOT NULL AND kind = 'sale' AND material_percent IS NOT NULL "
            "AND labor_percent IS NOT NULL AND material_amount IS NOT NULL "
            "AND labor_amount IS NOT NULL)",
            name="shares_complete",
        ),
        CheckConstraint(
            "share_basis IS NULL OR (material_percent >= 0 AND material_percent <= 100 "
            "AND labor_percent >= 0 AND labor_percent <= 100 "
            "AND material_amount >= 0 AND labor_amount >= 0)",
            name="shares_range",
        ),
        CheckConstraint("tax_mode IN ('net', 'gross')", name="tax_mode"),
        CheckConstraint("price >= 0", name="price"),
        CheckConstraint("per_quantity > 0", name="per_quantity"),
        CheckConstraint("valid_until IS NULL OR valid_until >= valid_from", name="valid_range"),
        Index("ix_erp_item_prices_item", "item_id", "kind"),
    )


# --------------------------------------------------------------- Buchungen (0.22.0)

MOVEMENT_TYPES = (
    "initial",
    "receipt",
    "issue",
    "transfer",
    "correction",
    "reversal",
    "production",
    "delivery",
    "return",
)


class ErpStockReason(TimestampMixin, Base):
    """Grund einer Handbuchung (F-16), z. B. Wareneingang, Verbrauch, Ausschuss."""

    __tablename__ = "erp_stock_reasons"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    #: in = nur Zugang, out = nur Abgang, both = beides, transfer = Umlagerung
    direction: Mapped[str] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("direction IN ('in', 'out', 'both', 'transfer')", name="direction"),
    )


class ErpNumberRange(Base):
    """Fortlaufende Belegnummern je Jahr, z. B. LB-2026-00001 (F-13)."""

    __tablename__ = "erp_number_ranges"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, default=1)


class ErpStockMovement(Base):
    """Buchungsbeleg (LAG-003/004). Gebuchte Belege werden nie geändert – nur storniert."""

    __tablename__ = "erp_stock_movements"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    doc_number: Mapped[str] = mapped_column(String(20), unique=True)
    movement_type: Mapped[str] = mapped_column(String(12))
    reason_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_stock_reasons.id"))
    reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(500))
    #: fachliches Datum (rückwirkend möglich, LAG-010) und tatsächlicher Buchungszeitpunkt
    booking_date: Mapped[date] = mapped_column(Date)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    posted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    #: Storno: verweist auf den stornierten Beleg (höchstens ein Storno je Beleg)
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_stock_movements.id"), unique=True
    )
    #: Schutz gegen Doppelklick/Wiederholung (LAG-009)
    idempotency_key: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('initial', 'receipt', 'issue', 'transfer', 'correction', "
            "'reversal', 'production', 'delivery', 'return', 'inventory')",
            name="movement_type",
        ),
        UniqueConstraint("posted_by", "idempotency_key", name="uq_erp_stock_movements_idempotency"),
        Index("ix_erp_stock_movements_booking_date", "booking_date"),
    )


class ErpStockMovementLine(Base):
    """Buchungszeile: Menge mit Vorzeichen in der Artikeleinheit (+ Zugang, − Abgang)."""

    __tablename__ = "erp_stock_movement_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_stock_movements.id"))
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    #: wie erfasst, z. B. 2 Sack (zur Anzeige); `quantity` ist die umgerechnete Menge
    entered_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    entered_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    #: Charge (0.30.0); bei chargenpflichtigen Artikeln immer gesetzt (CH-ART-007)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))

    __table_args__ = (
        CheckConstraint("quantity <> 0", name="quantity"),
        Index("ix_erp_stock_lines_item", "item_id", "warehouse_id"),
        Index("ix_erp_stock_lines_batch", "batch_id"),
        Index("ix_erp_stock_lines_movement", "movement_id"),
    )


class ErpStockBalance(Base):
    """Bestand je Artikel und Lagerplatz – aus dem Journal abgeleitet und transaktional
    fortgeschrieben (LAG-005, DB-ERP-005). Nie direkt überschreiben."""

    __tablename__ = "erp_stock_balances"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    #: Charge (0.30.0); leer bei Artikeln ohne Chargenpflicht
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        # je Artikel und Platz eine Zeile ohne Charge bzw. je Charge eine Zeile
        Index(
            "uq_erp_stock_balances_item_bin",
            "item_id",
            "bin_id",
            unique=True,
            postgresql_where=text("batch_id IS NULL"),
            sqlite_where=text("batch_id IS NULL"),
        ),
        Index(
            "uq_erp_stock_balances_batch_bin",
            "batch_id",
            "bin_id",
            unique=True,
            postgresql_where=text("batch_id IS NOT NULL"),
            sqlite_where=text("batch_id IS NOT NULL"),
        ),
        # Letzte Sicherung gegen Minusbestand (LAG-007)
        CheckConstraint("quantity >= 0", name="quantity"),
        Index("ix_erp_stock_balances_warehouse", "warehouse_id"),
    )


# --------------------------------------------------------------- Stücklisten (0.23.0)

BOM_STATUSES = ("draft", "released", "obsolete")


class ErpBom(TimestampMixin, Base):
    """Stücklistenversion eines Kopfartikels (BOM-001, BOM-005).

    Entwurf → Freigegeben → Veraltet. Je Artikel höchstens eine freigegebene Version;
    freigegebene und veraltete Versionen werden nie geändert, nur durch eine neue Version ersetzt.
    """

    __tablename__ = "erp_boms"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    #: Die Mengen der Zeilen gelten für diese Menge des Kopfartikels (in seiner Einheit)
    base_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(1))
    valid_from: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'released', 'obsolete')", name="status"),
        CheckConstraint("base_quantity > 0", name="base_quantity"),
        UniqueConstraint("item_id", "version", name="uq_erp_boms_item_version"),
        Index(
            "uq_erp_boms_released",
            "item_id",
            unique=True,
            postgresql_where=text("status = 'released'"),
            sqlite_where=text("status = 'released'"),
        ),
    )


class ErpBomLine(Base):
    """Komponente einer Stückliste: Menge je Bezugsmenge, Einheit der Komponente oder eine
    Einheit derselben Dimension (z. B. g statt kg), Ausschusszuschlag in Prozent (BOM-003)."""

    __tablename__ = "erp_bom_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bom_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_boms.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    component_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_units.id"))
    scrap_percent: Mapped[Decimal] = mapped_column(Numeric(7, 3), default=Decimal(0))
    note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("scrap_percent >= 0 AND scrap_percent < 100", name="scrap_percent"),
        UniqueConstraint("bom_id", "position", name="uq_erp_bom_lines_position"),
        Index("ix_erp_bom_lines_component", "component_id"),
    )


# --------------------------------------------------------------- Einkauf (0.27.0)

PROPOSAL_STATUSES = ("open", "done", "released")
#: Belegarten am Wareneingang
RECEIPT_DOCUMENT_KINDS = {
    "delivery_note": "Lieferschein",
    "customs": "Zollpapier",
    "certificate": "Zeugnis/Zertifikat",
    "invoice": "Rechnung",
    "other": "Sonstiges Begleitpapier",
}
ORDER_STATUSES = ("ordered", "partial", "received", "closed")
#: Bestellungen, deren offene Restmengen als „bestellt“ zählen
ACTIVE_ORDER_STATUSES = ("ordered", "partial")


class ErpItemSupplier(TimestampMixin, Base):
    """Lieferant eines Einkaufsteils (EK-001): Gültigkeit einschließlich beider Grenztage,
    Kennzeichen „bevorzugt“ und Wiederbeschaffungszeit in Arbeitstagen."""

    __tablename__ = "erp_item_suppliers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    valid_from: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=0)
    supplier_item_number: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("valid_until IS NULL OR valid_until >= valid_from", name="valid_range"),
        CheckConstraint("lead_time_days >= 0 AND lead_time_days <= 999", name="lead_time_days"),
        Index("ix_erp_item_suppliers_item", "item_id"),
    )

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_until is None or self.valid_until >= day)


class ErpPurchaseProposal(TimestampMixin, Base):
    """Bestellvorschlag (EK-004/EK-005). Je Artikel höchstens ein offener Vorschlag – auch bei
    gleichzeitigen Prüfungen (Teilindex). Werte = Stand der letzten Prüfung bzw. Freigabe."""

    __tablename__ = "erp_purchase_proposals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    status: Mapped[str] = mapped_column(String(10), default="open")
    stock_qty: Mapped[Decimal] = mapped_column(QTY)
    on_order_qty: Mapped[Decimal] = mapped_column(QTY)
    min_stock: Mapped[Decimal] = mapped_column(QTY)
    target_stock: Mapped[Decimal | None] = mapped_column(QTY)
    #: Sollbestand − ermittelter Bestand; leer, wenn kein Sollbestand gepflegt ist
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    #: von Hand eingetragene Bestellmenge (0.29.1); leer = berechnete Menge
    manual_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    #: Bedarf aus Kundenaufträgen, Fertigungsaufträgen und Stücklistenauflösung (0.32.0)
    demand_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    #: Herkunft des Bedarfs als JSON-Liste (Kundenauftrag, Fertigungsartikel, Mindestbestand)
    sources: Mapped[str | None] = mapped_column(Text)
    #: von Hand gewählter Lieferant, wenn die automatische Auswahl nicht eindeutig ist
    manual_partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partners.id"))
    #: bei der Freigabe verwendet
    partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partners.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("status IN ('open', 'done', 'released')", name="status"),
        CheckConstraint("manual_quantity IS NULL OR manual_quantity > 0", name="manual_quantity"),
        Index(
            "uq_erp_purchase_proposals_open",
            "item_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
        Index("ix_erp_purchase_proposals_status", "status"),
    )


class ErpPurchaseOrder(TimestampMixin, Base):
    """Bestellung (EK-008). Lieferanten- und Lieferadresse werden bei der Freigabe
    festgeschrieben; spätere Stammdatenänderungen verändern die Bestellung nicht."""

    __tablename__ = "erp_purchase_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_number: Mapped[str] = mapped_column(String(20), unique=True)
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    order_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="ordered")
    #: höchstens eine Bestellung je Vorschlag – Schutz gegen doppelte Freigabe
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_purchase_proposals.id"), unique=True
    )
    supplier_address: Mapped[str] = mapped_column(Text)
    supplier_email: Mapped[str | None] = mapped_column(String(254))
    delivery_address: Mapped[str | None] = mapped_column(Text)
    #: Konditionen des Lieferanten bei der Freigabe (Nr. 45) – Text, damit die Bestellung bleibt
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    shipping_terms: Mapped[str | None] = mapped_column(String(200))
    payment_method: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    #: Entwurf (0.29.1): Bestellung ohne Vorschlag, erst „Freigeben“ schreibt fest
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    #: eigenes Formular (0.37.5, Nr. 70 B2); leer = Briefkopf aus den Firmendaten
    form_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_forms.id"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'ordered', 'partial', 'received', 'closed')", name="status"
        ),
        Index("ix_erp_purchase_orders_status", "status"),
    )


class ErpPurchaseOrderLine(Base):
    """Bestellposition mit festgeschriebenem Preis, Preiseinheit und Währung."""

    __tablename__ = "erp_purchase_order_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_purchase_orders.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_units.id"))
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    per_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    currency: Mapped[str | None] = mapped_column(String(3))
    tax_mode: Mapped[str | None] = mapped_column(String(5))
    #: Umsatzsteuersatz in Prozent, bei der Freigabe aus dem Artikel übernommen
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    supplier_item_number: Mapped[str | None] = mapped_column(String(50))
    expected_date: Mapped[date | None] = mapped_column(Date)
    #: Herkunft des Preises (0.29.1): „Lieferantenpreis“ oder „manuell“
    price_source: Mapped[str | None] = mapped_column(String(20))
    received_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    #: stornierte Restmenge – zählt nicht mehr als bestellt
    cancelled_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("received_qty >= 0 AND cancelled_qty >= 0", name="done_qty"),
        CheckConstraint("received_qty + cancelled_qty <= quantity", name="open_qty"),
        UniqueConstraint("order_id", "position", name="uq_erp_purchase_order_lines_position"),
        Index("ix_erp_purchase_order_lines_item", "item_id"),
    )

    @property
    def open_qty(self) -> Decimal:
        return self.quantity - self.received_qty - self.cancelled_qty


class ErpPurchaseOrderEvent(Base):
    """Protokoll der Bestellausgabe: PDF-Ausgabe und E-Mail-Versand getrennt (EK-007/EK-010)."""

    __tablename__ = "erp_purchase_order_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_purchase_orders.id"))
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    error_code: Mapped[str | None] = mapped_column(String(30))
    recipient: Mapped[str | None] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('pdf', 'mail')", name="kind"),
        CheckConstraint("status IN ('ok', 'error')", name="status"),
        Index("ix_erp_purchase_order_events_order", "order_id"),
    )


class ErpGoodsReceipt(Base):
    """Wareneingang zu einer Bestellung (EK-008/EK-009) mit eigenem Lagerbeleg."""

    __tablename__ = "erp_goods_receipts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    receipt_number: Mapped[str] = mapped_column(String(20), unique=True)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_purchase_orders.id"))
    delivery_date: Mapped[date] = mapped_column(Date)
    delivery_note: Mapped[str] = mapped_column(String(50))
    movement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_stock_movements.id"), unique=True
    )
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    posted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reversed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("posted_by", "idempotency_key", name="uq_erp_goods_receipts_idempotency"),
        Index("ix_erp_goods_receipts_order", "order_id"),
    )


class ErpGoodsReceiptLine(Base):
    __tablename__ = "erp_goods_receipt_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    receipt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_goods_receipts.id", ondelete="CASCADE")
    )
    order_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_purchase_order_lines.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    #: Charge (0.30.0) – je Charge eine Zeile, auch innerhalb derselben Bestellposition
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        Index("ix_erp_goods_receipt_lines_receipt", "receipt_id"),
    )


class ErpReceiptDocument(Base):
    """Lieferschein oder anderes Begleitpapier am Wareneingang – geprüft und abgelegt wie
    Anhänge (Virenprüfung, Typprüfung, Ablage außerhalb der Datenbank)."""

    __tablename__ = "erp_receipt_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    receipt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_goods_receipts.id"))
    #: Belegart, z. B. Lieferschein, Zollpapier (RECEIPT_DOCUMENT_KINDS)
    kind: Mapped[str] = mapped_column(String(20), default="delivery_note")
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_name: Mapped[str] = mapped_column(String(64))
    scan_status: Mapped[str] = mapped_column(String(20))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('delivery_note', 'customs', 'certificate', 'invoice', 'other')",
            name="kind",
        ),
        Index("ix_erp_receipt_documents_receipt", "receipt_id"),
    )


# --------------------------------------------------------------- Auftragsbearbeitung (0.28.0)

TEXT_KINDS = {
    "header": "Kopftext",
    "footer": "Schlusstext",
    "line": "Freitextzeile",
    #: Hinweis zum Lohnanteil auf Rechnungen (0.37.0, Nr. 65), Platzhalter {lohnanteil}
    "labor": "Hinweis Lohnanteil",
}
QUOTE_STATUSES = ("draft", "issued", "accepted", "rejected")


class ErpTextTemplate(TimestampMixin, Base):
    """Textbaustein für Belege: Kopftext, Schlusstext, Freitextzeile oder Hinweis Lohnanteil."""

    __tablename__ = "erp_text_templates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Vorschlag für neue Rechnungen (nur „Hinweis Lohnanteil“, höchstens einer)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint("kind IN ('header', 'footer', 'line', 'labor')", name="kind"),
        CheckConstraint("kind = 'labor' OR NOT is_default", name="default_labor"),
        UniqueConstraint("kind", "name", name="uq_erp_text_templates_name"),
        Index(
            "uq_erp_text_templates_default",
            "kind",
            unique=True,
            postgresql_where=sql_text("is_default"),
            sqlite_where=sql_text("is_default"),
        ),
    )


class ErpQuote(TimestampMixin, Base):
    """Angebot an einen Kunden. Entwurf ist änderbar; nach der Ausgabe unveränderlich –
    Anschrift, Ansprechpartner, Konditionen, Preise und Summen sind dann festgeschrieben."""

    __tablename__ = "erp_quotes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    quote_number: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_contacts.id"))
    #: eigenes Formular (Briefpapier, Nr. 66 F7) – Version nach Belegdatum
    form_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_forms.id"))
    quote_date: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date] = mapped_column(Date)
    price_mode: Mapped[str] = mapped_column(String(5), default="net")
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    customer_reference: Mapped[str | None] = mapped_column(String(100))
    header_text: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    net_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    tax_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    gross_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    #: Hinweis Lohnanteil (1.1.0, Nr. 65/91): Textvorlage; Summe netto und Text werden beim
    #: Festschreiben gespeichert, im Entwurf live berechnet
    labor_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_text_templates.id"))
    labor_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    labor_text: Mapped[str | None] = mapped_column(Text)
    #: bei der Ausgabe festgeschrieben
    recipient_address: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(String(200))
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    shipping_terms: Mapped[str | None] = mapped_column(String(200))
    #: interne Notiz, wird nicht gedruckt
    note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decision_note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'issued', 'accepted', 'rejected')", name="status"),
        CheckConstraint("price_mode IN ('net', 'gross')", name="price_mode"),
        CheckConstraint("valid_until >= quote_date", name="valid_range"),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="discount_percent",
        ),
        CheckConstraint("discount_amount IS NULL OR discount_amount >= 0", name="discount_amount"),
        Index("ix_erp_quotes_partner", "partner_id"),
        Index("ix_erp_quotes_status", "status"),
    )


class ErpQuoteLine(Base):
    """Angebotsposition: Artikel (Menge, Einheit, Preis, Rabatte, Steuersatz) oder Freitext."""

    __tablename__ = "erp_quote_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    quote_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_quotes.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(5))  # item | text
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_items.id"))
    item_number: Mapped[str | None] = mapped_column(String(50))
    #: Kundenartikelnummer zum Zeitpunkt des Belegs (0.7.0, Nr. 88)
    customer_item_number: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    unit_code: Mapped[str | None] = mapped_column(String(20))
    #: Preis je Preiseinheit, im Preisausweis des Angebots (netto oder brutto)
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    per_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_tax_rates.id"))
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    #: Betrag nach Positionsrabatt, im Preisausweis des Angebots
    line_total: Mapped[Decimal | None] = mapped_column(MONEY)
    #: Herkunft des Preises: „manuell“ bleibt fest, sonst folgt der Entwurf der Preistabelle
    price_source: Mapped[str | None] = mapped_column(String(50))

    __table_args__ = (
        CheckConstraint("kind IN ('item', 'text')", name="kind"),
        CheckConstraint(
            "kind = 'text' OR ((quantity IS NULL OR quantity > 0) AND "
            "(unit_price IS NULL OR unit_price >= 0) AND "
            "(per_quantity IS NULL OR per_quantity > 0))",
            name="item_values",
        ),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="discount_percent",
        ),
        CheckConstraint("discount_amount IS NULL OR discount_amount >= 0", name="discount_amount"),
        UniqueConstraint("quote_id", "position", name="uq_erp_quote_lines_position"),
    )


ORDER_STATUSES = ("draft", "confirmed", "cancelled")


class ErpSalesOrder(TimestampMixin, Base):
    """Kundenauftrag (0.29.0) – aus einem Angebot übernommen oder ohne Bezug angelegt.

    Entwurf → bestätigt (Auftragsbestätigung, Fassung 1). Ein bestätigter Auftrag kann wieder
    geöffnet und geändert werden; jede erneute Bestätigung ist eine neue Fassung (2, 3 …).
    Jede Fassung bleibt in ``ErpSalesOrderRevision`` vollständig erhalten.
    """

    __tablename__ = "erp_sales_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_number: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    #: letzte bestätigte Fassung (0 = noch nie bestätigt)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_contacts.id"))
    #: eigenes Formular (Briefpapier, Nr. 66 F7) – Version nach Belegdatum
    form_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_forms.id"))
    #: höchstens ein nicht stornierter Auftrag je Angebot (Index unten)
    quote_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_quotes.id"))
    order_date: Mapped[date] = mapped_column(Date)
    requested_date: Mapped[date | None] = mapped_column(Date)
    customer_order_ref: Mapped[str | None] = mapped_column(String(100))
    delivery_address_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_partner_addresses.id")
    )
    price_mode: Mapped[str] = mapped_column(String(5), default="net")
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    header_text: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    net_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    tax_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    gross_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    #: Hinweis Lohnanteil (1.1.0, Nr. 65/91): Textvorlage; Summe netto und Text werden beim
    #: Festschreiben gespeichert, im Entwurf live berechnet
    labor_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_text_templates.id"))
    labor_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    labor_text: Mapped[str | None] = mapped_column(Text)
    #: bei der Bestätigung festgeschrieben
    recipient_address: Mapped[str | None] = mapped_column(Text)
    delivery_address: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(String(200))
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    shipping_terms: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    #: „Als geliefert kennzeichnen“ (0.32.0, Nr. 57): Ende des Bedarfs bis zum Lieferschein
    delivered_on: Mapped[date | None] = mapped_column(Date)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    #: Pflichtbegründung für „Als geliefert kennzeichnen“ (0.35.0, Nr. 60 L8)
    delivered_reason: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'confirmed', 'cancelled')", name="status"),
        CheckConstraint("price_mode IN ('net', 'gross')", name="price_mode"),
        CheckConstraint("revision >= 0", name="revision"),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="discount_percent",
        ),
        CheckConstraint("discount_amount IS NULL OR discount_amount >= 0", name="discount_amount"),
        Index("ix_erp_sales_orders_partner", "partner_id"),
        Index("ix_erp_sales_orders_status", "status"),
        # nach Storno darf dasselbe Angebot erneut übernommen werden
        Index(
            "uq_erp_sales_orders_active_quote",
            "quote_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
            sqlite_where=text("status <> 'cancelled'"),
        ),
    )


class ErpSalesOrderLine(Base):
    """Auftragsposition – wie eine Angebotsposition, zusätzlich mit Liefertermin."""

    __tablename__ = "erp_sales_order_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_sales_orders.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(5))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_items.id"))
    item_number: Mapped[str | None] = mapped_column(String(50))
    #: Kundenartikelnummer zum Zeitpunkt des Belegs (0.7.0, Nr. 88)
    customer_item_number: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    unit_code: Mapped[str | None] = mapped_column(String(20))
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    per_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_tax_rates.id"))
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    line_total: Mapped[Decimal | None] = mapped_column(MONEY)
    price_source: Mapped[str | None] = mapped_column(String(50))
    delivery_date: Mapped[date | None] = mapped_column(Date)
    #: bleibt über Änderungen und Fassungen gleich – Lieferscheine verweisen darauf (0.35.0)
    line_key: Mapped[uuid.UUID] = mapped_column(Uuid, default=uuid.uuid4)

    __table_args__ = (
        CheckConstraint("kind IN ('item', 'text')", name="kind"),
        CheckConstraint(
            "kind = 'text' OR ((quantity IS NULL OR quantity > 0) AND "
            "(unit_price IS NULL OR unit_price >= 0) AND "
            "(per_quantity IS NULL OR per_quantity > 0))",
            name="item_values",
        ),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="discount_percent",
        ),
        CheckConstraint("discount_amount IS NULL OR discount_amount >= 0", name="discount_amount"),
        UniqueConstraint("order_id", "position", name="uq_erp_sales_order_lines_position"),
        UniqueConstraint("order_id", "line_key", name="uq_erp_sales_order_lines_key"),
        Index("ix_erp_sales_order_lines_item", "item_id"),
    )


class ErpSalesOrderRevision(Base):
    """Bestätigte Fassung eines Auftrags – vollständiger, unveränderlicher Stand (JSON)."""

    __tablename__ = "erp_sales_order_revisions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_sales_orders.id"))
    revision: Mapped[int] = mapped_column(Integer)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    data: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("order_id", "revision", name="uq_erp_sales_order_revisions"),
    )


SALES_DOCUMENT_KINDS = ("quote", "order", "delivery", "invoice")


class ErpSalesDocumentMail(Base):
    """Versandprotokoll der Verkaufsbelege per E-Mail (Angebot, Auftragsbestätigung …)."""

    __tablename__ = "erp_sales_document_mails"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_kind: Mapped[str] = mapped_column(String(10))
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    #: Fassung (nur Auftragsbestätigung)
    revision: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10))
    error_code: Mapped[str | None] = mapped_column(String(30))
    recipient: Mapped[str | None] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "document_kind IN ('quote', 'order', 'delivery', 'invoice')", name="document_kind"
        ),
        CheckConstraint("status IN ('ok', 'error')", name="status"),
        Index("ix_erp_sales_document_mails_document", "document_kind", "document_id"),
    )


# --------------------------------------------------------------- Chargen (0.30.0)


class ErpBatch(TimestampMixin, Base):
    """Charge (CH-STAMM-001). Der Bestand steht nie hier, sondern ergibt sich aus den gebuchten
    Bewegungen (erp_stock_balances/erp_stock_movement_lines mit batch_id, CH-STAMM-003)."""

    __tablename__ = "erp_batches"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    batch_number: Mapped[str] = mapped_column(String(40), unique=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    batch_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_batch_types.id"))
    supplier_batch_number: Mapped[str | None] = mapped_column(String(60))
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partners.id"))
    origin_country: Mapped[str | None] = mapped_column(String(60))
    received_on: Mapped[date | None] = mapped_column(Date)
    produced_on: Mapped[date | None] = mapped_column(Date)
    best_before: Mapped[date | None] = mapped_column(Date)
    #: Menge bei der Anlage (erste Zugangsbuchung)
    initial_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    quality_status: Mapped[str] = mapped_column(String(12), default="released")
    #: Erstzuordnung eines Altbestands: Lieferantencharge unbekannt (CH-TECH-004)
    is_legacy: Mapped[bool] = mapped_column(Boolean, default=False)
    goods_receipt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_goods_receipts.id"))
    note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "quality_status IN ('released', 'quarantine', 'blocked', 'recalled')",
            name="quality_status",
        ),
        CheckConstraint("initial_quantity >= 0", name="initial_quantity"),
        Index("ix_erp_batches_item", "item_id"),
        Index("ix_erp_batches_status", "quality_status"),
        Index("ix_erp_batches_supplier_batch", "supplier_batch_number"),
    )


class ErpBatchEvent(Base):
    """Erstellungs- und Änderungshistorie einer Charge (CH-STAMM-001, CH-RECHT-002)."""

    __tablename__ = "erp_batch_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_batches.id"))
    #: created | status | edited
    kind: Mapped[str] = mapped_column(String(10))
    from_status: Mapped[str | None] = mapped_column(String(12))
    to_status: Mapped[str | None] = mapped_column(String(12))
    #: geänderte Felder als JSON {feld: [alt, neu]} – nur Chargenstammdaten
    changes: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('created', 'status', 'edited')", name="kind"),
        Index("ix_erp_batch_events_batch", "batch_id"),
    )


# --------------------------------------------------------------- Maschinen (0.33.0)


class ErpMachine(TimestampMixin, Base):
    """Anlage der Fertigung, zunächst Röster mit Kapazität je Röstvorgang (Nr. 58 (2))."""

    __tablename__ = "erp_machines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    kind: Mapped[str] = mapped_column(String(10), default="roaster")
    #: höchste Einsatzmenge je Vorgang in kg
    capacity_kg: Mapped[Decimal] = mapped_column(QTY)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("kind IN ('roaster')", name="kind"),
        CheckConstraint("capacity_kg > 0", name="capacity_kg"),
    )


# --------------------------------------------------------------- Fertigungsaufträge (0.31.0)

PRODUCTION_STATUSES = (
    "draft",
    "planned",
    "released",
    "in_progress",
    "partial",
    "completed",
    "cancelled",
)


class ErpProductionOrder(TimestampMixin, Base):
    """Fertigungsauftrag (PROD-001/002, CH-FA-001 … 003). Die Stückliste wird bei der Anlage
    als Materialliste festgeschrieben (Snapshot); spätere Stücklistenänderungen wirken nicht.
    Ohne Stückliste (0.7.0, Nr. 88): `bom_id` leer, keine Materialliste."""

    __tablename__ = "erp_production_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_number: Mapped[str] = mapped_column(String(20), unique=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    bom_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_boms.id"))
    bom_version: Mapped[int | None] = mapped_column(Integer)
    #: Sollmenge in der Artikeleinheit
    quantity: Mapped[Decimal] = mapped_column(QTY)
    #: gebuchte Gutmenge und Ausschuss (kumuliert über alle nicht stornierten Rückmeldungen)
    produced_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    scrap_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    status: Mapped[str] = mapped_column(String(12), default="draft")
    #: 1 = hoch, 2 = normal, 3 = niedrig
    priority: Mapped[int] = mapped_column(Integer, default=2)
    start_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    #: Arbeitsgruppe (0.36.0, Nr. 65): Vorschlag aus dem Artikel, bis zur Freigabe änderbar
    work_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_work_groups.id"))
    #: Lagerplatz für den Zugang der Fertigware (Vorschlag bei der Rückmeldung)
    target_bin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_bins.id"))
    #: Materiallager: Reservierungen nur aus diesem Lager (leer = alle sichtbaren Lager)
    material_warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_warehouses.id"))
    note: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    #: aus einem Fertigungsvorschlag (0.32.0): Herkunft des Bedarfs bei der Freigabe (JSON)
    origin: Mapped[str | None] = mapped_column(Text)
    #: Unterstufe (0.32.0): liefert ein Halbfertigteil für diesen übergeordneten Auftrag
    parent_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_production_orders.id")
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'planned', 'released', 'in_progress', 'partial', 'completed', "
            "'cancelled')",
            name="status",
        ),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("produced_quantity >= 0", name="produced_quantity"),
        CheckConstraint("scrap_quantity >= 0", name="scrap_quantity"),
        CheckConstraint("priority BETWEEN 1 AND 3", name="priority"),
        CheckConstraint("(bom_id IS NULL) = (bom_version IS NULL)", name="bom_pair"),
        Index("ix_erp_production_orders_item", "item_id"),
        Index("ix_erp_production_orders_status", "status"),
        Index("ix_erp_production_orders_parent", "parent_order_id"),
    )


class ErpProductionComponent(Base):
    """Materialposition eines Fertigungsauftrags (Snapshot der Stücklistenzeile)."""

    __tablename__ = "erp_production_components"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_production_orders.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    #: Bedarf je 1 Einheit Fertigware in der Einheit der Komponente, mit Ausschusszuschlag
    per_unit: Mapped[Decimal] = mapped_column(Numeric(18, 9))
    scrap_percent: Mapped[Decimal] = mapped_column(Numeric(7, 3), default=Decimal(0))
    #: Sollverbrauch für die Sollmenge (aufgerundet)
    planned_quantity: Mapped[Decimal] = mapped_column(QTY)
    #: gebuchter Verbrauch (kumuliert, nur nicht stornierte Rückmeldungen)
    consumed_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("per_unit > 0", name="per_unit"),
        CheckConstraint("planned_quantity >= 0", name="planned_quantity"),
        UniqueConstraint("order_id", "position", name="uq_erp_production_components_position"),
        Index("ix_erp_production_components_item", "item_id"),
    )


class ErpProductionReservation(Base):
    """Reservierung von Material für einen Fertigungsauftrag (PROD-004, CH-FA-002): verringert
    den freien, nicht den physischen Bestand – je Lagerplatz und (bei Chargen) je Charge."""

    __tablename__ = "erp_production_reservations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_production_orders.id", ondelete="CASCADE")
    )
    component_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_production_components.id", ondelete="CASCADE")
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        Index("ix_erp_production_reservations_place", "item_id", "bin_id", "batch_id"),
        Index("ix_erp_production_reservations_order", "order_id"),
    )


class ErpProductionReport(Base):
    """Rückmeldung: Verbrauch und Zugang in einem Lagerbeleg (PROD-005/006, Nr. 56)."""

    __tablename__ = "erp_production_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_production_orders.id"))
    movement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_stock_movements.id"), unique=True
    )
    quantity: Mapped[Decimal] = mapped_column(QTY)
    scrap_quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    #: neue Charge der Fertigware (bei chargenpflichtigen Artikeln)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    booking_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reported_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reversal_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_stock_movements.id"), unique=True
    )
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reversed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    #: Röstmeldung (0.33.0, CH-ROE-001/002, ROAST-001/003): Röster, Zeitpunkt, Gewichte in kg,
    #: Einbrand in kg und % – gespeichert für Produktions- und Zollauswertungen
    machine_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_machines.id"))
    #: Arbeitsgruppe dieser Rückmeldung (0.8.0, Nr. 89) – vorbelegt aus dem Auftrag, je
    #: Rückmeldung wählbar; Pflicht für neue Rückmeldungen
    work_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_work_groups.id"))
    roasted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    input_kg: Mapped[Decimal | None] = mapped_column(QTY)
    output_kg: Mapped[Decimal | None] = mapped_column(QTY)
    roast_loss_kg: Mapped[Decimal | None] = mapped_column(QTY)
    roast_loss_percent: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    #: Hinweis bei Abweichung vom Richtwert (nur Warnung, Nr. 58 (1))
    roast_warning: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("quantity >= 0", name="quantity"),
        CheckConstraint("scrap_quantity >= 0", name="scrap_quantity"),
        CheckConstraint("quantity > 0 OR scrap_quantity > 0", name="something"),
        Index("ix_erp_production_reports_order", "order_id"),
    )


class ErpBatchLink(Base):
    """Chargengenealogie (CH-GEN-001/002): Vorgängercharge → Folgecharge mit der tatsächlich
    verbrauchten Menge (Einheit der Vorgängercharge) und dem Fertigungsvorgang."""

    __tablename__ = "erp_batch_links"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parent_batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_batches.id"))
    child_batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_batches.id"))
    production_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_production_orders.id"))
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_production_reports.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_units.id"))
    #: Rückmeldung storniert – die Beziehung zählt nicht mehr für die Rückverfolgung
    reversed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("parent_batch_id <> child_batch_id", name="no_self"),
        Index("ix_erp_batch_links_parent", "parent_batch_id"),
        Index("ix_erp_batch_links_child", "child_batch_id"),
    )


class ErpProductionProposal(TimestampMixin, Base):
    """Fertigungsvorschlag aus der Bedarfsauflösung (0.32.0, VOR-003/007, Nr. 54 e): je Artikel
    höchstens ein offener Vorschlag; die Freigabe erzeugt einen Fertigungsauftrag."""

    __tablename__ = "erp_production_proposals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    status: Mapped[str] = mapped_column(String(10), default="open")
    stock_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    #: Restmengen offener Fertigungsaufträge (Zulauf)
    in_production_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    demand_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    min_stock: Mapped[Decimal | None] = mapped_column(QTY)
    target_stock: Mapped[Decimal | None] = mapped_column(QTY)
    #: berechnet (mit Mindestlos und Rundung); leer = Klärung (kein Sollbestand)
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    manual_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    sources: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    production_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_production_orders.id"), unique=True
    )

    __table_args__ = (
        CheckConstraint("status IN ('open', 'done', 'released')", name="status"),
        CheckConstraint("manual_quantity IS NULL OR manual_quantity > 0", name="manual_quantity"),
        Index(
            "uq_erp_production_proposals_open",
            "item_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
        Index("ix_erp_production_proposals_status", "status"),
    )


# --------------------------------------------------------------- Lieferschein (0.35.0)

DELIVERY_STATUSES = ("draft", "posted", "cancelled")


class ErpSalesOrderLineClosure(Base):
    """„Rest streichen“ (Nr. 60 L2): Die offene Menge einer Auftragsposition zählt nicht mehr
    als Bedarf und lässt sich nicht mehr liefern. Löschen = Rest wieder öffnen."""

    __tablename__ = "erp_sales_order_line_closures"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_sales_orders.id"))
    line_key: Mapped[uuid.UUID] = mapped_column(Uuid)
    #: gestrichene Menge in der Artikeleinheit
    quantity: Mapped[Decimal] = mapped_column(QTY)
    reason: Mapped[str] = mapped_column(String(300))
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        UniqueConstraint("order_id", "line_key", name="uq_erp_sales_order_line_closures"),
    )


class ErpDeliveryNote(TimestampMixin, Base):
    """Lieferschein (0.35.0, Nr. 60): aus einem bestätigten Kundenauftrag oder ohne Auftrag.

    Entwurf (als Packzettel druckbar) → gebucht (Warenausgang, unveränderlich) → ggf. storniert
    (Gegenbuchung auf dieselben Plätze und Chargen). Anschriften und Lieferbedingung werden beim
    Buchen festgeschrieben."""

    __tablename__ = "erp_delivery_notes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: Entwürfe tragen schon eine Nummer (Packzettel), Lücken durch gelöschte Entwürfe sind
    #: zulässig
    delivery_number: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    #: Auftrag des Lieferscheins; beim Sammellieferschein (0.7.0, Nr. 88) leer – dort trägt
    #: jede Position ihren Auftrag
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_sales_orders.id"))
    #: Sammellieferschein über offene Aufträge eines Kunden (0.7.0, Nr. 88)
    collective: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_contacts.id"))
    #: eigenes Formular (Briefpapier, Nr. 66 F7) – Version nach Belegdatum
    form_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_forms.id"))
    delivery_address_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_partner_addresses.id")
    )
    delivery_date: Mapped[date] = mapped_column(Date)
    customer_order_ref: Mapped[str | None] = mapped_column(String(100))
    packages: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    header_text: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    #: beim Buchen festgeschrieben
    recipient_address: Mapped[str | None] = mapped_column(Text)
    delivery_address: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(String(200))
    shipping_terms: Mapped[str | None] = mapped_column(String(200))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    movement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_stock_movements.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    reversal_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_stock_movements.id")
    )

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'posted', 'cancelled')", name="status"),
        CheckConstraint("packages IS NULL OR packages > 0", name="packages"),
        CheckConstraint("weight_kg IS NULL OR weight_kg > 0", name="weight_kg"),
        CheckConstraint("status = 'draft' OR movement_id IS NOT NULL", name="movement"),
        Index("ix_erp_delivery_notes_partner", "partner_id"),
        Index("ix_erp_delivery_notes_order", "sales_order_id"),
        Index("ix_erp_delivery_notes_status", "status"),
    )


class ErpDeliveryNoteLine(Base):
    """Lieferscheinposition: Artikel (Menge in der Artikeleinheit) oder Freitext."""

    __tablename__ = "erp_delivery_note_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_delivery_notes.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(5))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_items.id"))
    item_number: Mapped[str | None] = mapped_column(String(50))
    #: Kundenartikelnummer zum Zeitpunkt des Belegs (0.7.0, Nr. 88)
    customer_item_number: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    unit_code: Mapped[str | None] = mapped_column(String(20))
    #: Bezug zur Auftragsposition (ErpSalesOrderLine.line_key), leer ohne Auftrag
    order_line_key: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    order_position: Mapped[int | None] = mapped_column(Integer)
    #: Auftrag der Position (0.7.0, Nr. 88): gesetzt genau dann, wenn order_line_key gesetzt ist
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_sales_orders.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('item', 'text')", name="kind"),
        CheckConstraint("(order_line_key IS NULL) = (sales_order_id IS NULL)", name="order_pair"),
        CheckConstraint(
            "kind = 'text' OR (item_id IS NOT NULL AND quantity IS NOT NULL AND quantity >= 0)",
            name="item_values",
        ),
        UniqueConstraint("delivery_id", "position", name="uq_erp_delivery_note_lines_position"),
        Index("ix_erp_delivery_note_lines_order_line", "order_line_key"),
        Index("ix_erp_delivery_note_lines_order", "sales_order_id"),
        Index("ix_erp_delivery_note_lines_item", "item_id"),
    )


class ErpDeliveryNotePick(Base):
    """Entnahme je Lieferscheinposition: Lagerplatz und Charge (CH-VK-001, mehrere Chargen je
    Position). Die Summe der Entnahmen ist die gelieferte Menge."""

    __tablename__ = "erp_delivery_note_picks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    line_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_delivery_note_lines.id", ondelete="CASCADE")
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    quantity: Mapped[Decimal] = mapped_column(QTY)

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        Index("ix_erp_delivery_note_picks_line", "line_id"),
        Index("ix_erp_delivery_note_picks_batch", "batch_id"),
    )


class ErpReturn(TimestampMixin, Base):
    """Retoure gegen einen gebuchten Lieferschein (0.36.1, Nr. 60 L6, r1–r3).

    Die Ware wird beim Erfassen je Entnahme (Platz, Charge) in ein Sperrlager gebucht und dort
    geprüft: Freigabe auf einen nutzbaren Lagerplatz oder Ausschuss. Status: in Prüfung → geprüft;
    eine noch ungeprüfte Retoure lässt sich stornieren. Mit „Ersatz liefern“ ist die Menge im
    Auftrag wieder offen."""

    __tablename__ = "erp_returns"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    return_number: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="open")
    delivery_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_delivery_notes.id"))
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_sales_orders.id"))
    return_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(300))
    #: Ersatz liefern: Menge im Auftrag wieder offen (r1); sonst bleibt sie geliefert
    replacement: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text)
    #: Sperrlager und -platz, in den die Retoure gebucht wurde
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_stock_movements.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    reversal_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_stock_movements.id")
    )

    __table_args__ = (
        CheckConstraint("status IN ('open', 'checked', 'cancelled')", name="status"),
        CheckConstraint(
            "status <> 'cancelled' OR reversal_movement_id IS NOT NULL", name="reversal"
        ),
        Index("ix_erp_returns_delivery", "delivery_id"),
        Index("ix_erp_returns_order", "sales_order_id"),
        Index("ix_erp_returns_status", "status"),
    )


class ErpReturnLine(Base):
    """Retourenposition: Menge zu einer Entnahme des Lieferscheins (Platz, Charge)."""

    __tablename__ = "erp_return_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    return_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_returns.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    delivery_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_delivery_note_lines.id"))
    pick_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_delivery_note_picks.id"))
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    item_number: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)
    unit_code: Mapped[str | None] = mapped_column(String(20))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    #: Bezug zur Auftragsposition (ErpSalesOrderLine.line_key), leer ohne Auftrag
    order_line_key: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    quantity: Mapped[Decimal] = mapped_column(QTY)

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        UniqueConstraint("return_id", "position", name="uq_erp_return_lines_position"),
        Index("ix_erp_return_lines_pick", "pick_id"),
        Index("ix_erp_return_lines_order_line", "order_line_key"),
    )


class ErpReturnCheck(Base):
    """Prüfergebnis einer Retourenposition (r2): Freigabe auf einen nutzbaren Lagerplatz oder
    Ausschuss in ein Ausschusslager – je als Umlagerung aus dem Sperrlager; Teilmengen möglich."""

    __tablename__ = "erp_return_checks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    line_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("erp_return_lines.id", ondelete="CASCADE")
    )
    decision: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    movement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_stock_movements.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    checked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("decision IN ('release', 'scrap')", name="decision"),
        CheckConstraint("quantity > 0", name="quantity"),
        Index("ix_erp_return_checks_line", "line_id"),
    )


# --------------------------------------------------------------- Rechnungen (0.37.0)

#: Rechnung (RE-…), Gutschrift und Stornorechnung (eigener Kreis GS-…, Nr. 60 R1, R4)
INVOICE_KINDS = ("invoice", "credit", "cancellation")


class ErpInvoice(TimestampMixin, Base):
    """Rechnung, Gutschrift oder Stornorechnung (0.37.0, Nr. 60 R1–R4, Nr. 65).

    Entwurf (ohne Nummer, änderbar, löschbar) → ausgegeben (Nummer lückenlos beim Ausgeben,
    unveränderlich, PDF im Archiv) → ggf. storniert (durch eine Stornorechnung). Rechnungen
    entstehen aus gebuchten Lieferscheinen (auch als Sammelrechnung) oder ohne Lieferschein –
    dann ohne Lagerbuchung. Der Lohnanteil steht als Summe netto je Beleg."""

    __tablename__ = "erp_invoices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(15), default="invoice")
    #: erst beim Ausgeben vergeben (lückenlos, R1)
    invoice_number: Mapped[str | None] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_partners.id"))
    #: nur gesetzt, wenn alle berechneten Lieferscheine zu genau einem Auftrag gehören
    sales_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_sales_orders.id"))
    #: Gutschrift und Stornorechnung: die berichtigte Rechnung
    original_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_invoices.id"))
    #: Gutschrift aus einer Retoure
    return_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_returns.id"))
    invoice_date: Mapped[date] = mapped_column(Date)
    #: Leistungsdatum (bei Lieferscheinen das letzte Lieferdatum)
    service_date: Mapped[date | None] = mapped_column(Date)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_partner_contacts.id"))
    #: eigenes Formular (Briefpapier, Nr. 66 F7) – Version nach Belegdatum
    form_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_forms.id"))
    customer_order_ref: Mapped[str | None] = mapped_column(String(100))
    price_mode: Mapped[str] = mapped_column(String(5), default="net")
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    header_text: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    #: Textvorlage „Hinweis Lohnanteil“ (Nr. 65, 7)
    labor_template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_text_templates.id"))
    net_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    tax_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    gross_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    #: Summe Lohnanteil netto (Nr. 65, 6 und 8)
    labor_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    #: beim Ausgeben festgeschrieben
    recipient_address: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(String(200))
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    labor_text: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    #: Exportlauf an die Fibu (0.5.0, Nr. 86); gesetzt = exportiert, kommt nicht erneut
    fibu_export_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_fibu_exports.id"), index=True
    )

    __table_args__ = (
        CheckConstraint("kind IN ('invoice', 'credit', 'cancellation')", name="kind"),
        CheckConstraint("status IN ('draft', 'issued', 'cancelled')", name="status"),
        CheckConstraint("price_mode IN ('net', 'gross')", name="price_mode"),
        CheckConstraint("kind = 'invoice' OR original_id IS NOT NULL", name="original"),
        CheckConstraint("status = 'draft' OR invoice_number IS NOT NULL", name="number"),
        CheckConstraint(
            "discount_percent IS NULL OR (discount_percent >= 0 AND discount_percent <= 100)",
            name="discount_percent",
        ),
        CheckConstraint("discount_amount IS NULL OR discount_amount >= 0", name="discount_amount"),
        Index("ix_erp_invoices_partner", "partner_id"),
        Index("ix_erp_invoices_status", "status"),
        Index("ix_erp_invoices_original", "original_id"),
        Index("ix_erp_invoices_order", "sales_order_id"),
        # höchstens eine Stornorechnung je Beleg
        Index(
            "uq_erp_invoices_cancellation",
            "original_id",
            unique=True,
            postgresql_where=text("kind = 'cancellation'"),
            sqlite_where=text("kind = 'cancellation'"),
        ),
        # höchstens eine gültige Gutschrift je Retoure
        Index(
            "uq_erp_invoices_return",
            "return_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
            sqlite_where=text("status <> 'cancelled'"),
        ),
    )


class ErpInvoiceLine(Base):
    """Rechnungsposition: Artikel (auch Dienstleistung) oder Freitext, mit festem Preis nach dem
    Ausgeben. Bezüge auf Lieferschein-, Retouren- oder Rechnungsposition bleiben erhalten."""

    __tablename__ = "erp_invoice_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_invoices.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(5))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_items.id"))
    item_number: Mapped[str | None] = mapped_column(String(50))
    #: Kundenartikelnummer zum Zeitpunkt des Belegs (0.7.0, Nr. 88)
    customer_item_number: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_units.id"))
    unit_code: Mapped[str | None] = mapped_column(String(20))
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    per_quantity: Mapped[Decimal | None] = mapped_column(QTY)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    tax_rate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_tax_rates.id"))
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    line_total: Mapped[Decimal | None] = mapped_column(MONEY)
    price_source: Mapped[str | None] = mapped_column(String(50))
    #: Preis steht fest (aus dem Auftrag, am Lieferdatum ermittelt oder von Hand)
    price_fixed: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Lohnanteil in % des Positionsbetrags laut Preistabelle (Nr. 65)
    labor_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    #: Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84): aus dem Verkaufspreis übernommen,
    #: im Entwurf änderbar, mit dem Ausgeben festgeschrieben
    contra_account: Mapped[str | None] = mapped_column(String(20))
    cost_center: Mapped[str | None] = mapped_column(String(20))
    delivery_line_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("erp_delivery_note_lines.id")
    )
    return_line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_return_lines.id"))
    source_line_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_invoice_lines.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('item', 'text')", name="kind"),
        CheckConstraint(
            "kind = 'text' OR ((quantity IS NULL OR quantity > 0) AND "
            "(unit_price IS NULL OR unit_price >= 0) AND "
            "(per_quantity IS NULL OR per_quantity > 0))",
            name="item_values",
        ),
        CheckConstraint(
            "labor_percent IS NULL OR (labor_percent >= 0 AND labor_percent <= 100)",
            name="labor_percent",
        ),
        UniqueConstraint("invoice_id", "position", name="uq_erp_invoice_lines_position"),
        Index("ix_erp_invoice_lines_delivery_line", "delivery_line_id"),
        Index("ix_erp_invoice_lines_source", "source_line_id"),
    )


class ErpInvoiceDelivery(Base):
    """Berechneter Lieferschein. Solange die Rechnung Entwurf oder ausgegeben ist, gilt der
    Lieferschein als berechnet (``active``) – höchstens einmal; nach Storno wieder frei."""

    __tablename__ = "erp_invoice_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_invoices.id", ondelete="CASCADE"))
    delivery_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_delivery_notes.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        UniqueConstraint("invoice_id", "delivery_id", name="uq_erp_invoice_deliveries"),
        Index(
            "uq_erp_invoice_deliveries_active",
            "delivery_id",
            unique=True,
            postgresql_where=text("active"),
            sqlite_where=text("active"),
        ),
    )


class ErpInvoiceDocument(Base):
    """Archiv (Nr. 60 E5): beim Ausgeben erzeugtes PDF (ab 0.37.1 auch XML), unveränderlich mit
    Prüfsumme. Es gibt keine Funktion zum Ändern oder Löschen."""

    __tablename__ = "erp_invoice_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_invoices.id"))
    kind: Mapped[str] = mapped_column(String(10), default="pdf")
    filename: Mapped[str] = mapped_column(String(100))
    content_type: Mapped[str] = mapped_column(String(100))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("kind IN ('pdf', 'xml', 'xrechnung')", name="kind"),
        UniqueConstraint("invoice_id", "kind", name="uq_erp_invoice_documents_kind"),
    )


class ErpInvoiceAttachment(Base):
    """Begleitpapiere einer Rechnung (0.3.0, Nr. 82), z. B. unterschriebene Lieferscheine.

    Nur im Entwurf hinzufügen, entfernen und ordnen; mit dem Ausgeben festgeschrieben (der Beleg
    ist dann nicht mehr ``draft``). Versand als eigene Dateien nach der Rechnung, in der XML als
    zusätzliche Belege (BG-24) aufgeführt, in der XRechnung eingebettet.
    """

    __tablename__ = "erp_invoice_attachments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_invoices.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    scan_status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint(
            "content_type IN ('application/pdf', 'image/png', 'image/jpeg')", name="content_type"
        ),
        CheckConstraint("position >= 1", name="position"),
    )


class ErpFibuExport(Base):
    """Exportlauf an die Fibu als DATEV-Buchungsstapel (0.5.0, Nr. 86).

    Ein Lauf umfasst die bis dahin nicht exportierten, ausgegebenen Rechnungen, Gutschriften und
    Stornorechnungen eines Zeitraums. Die Datei wird beim Anlegen erzeugt und mit Prüfsumme
    gespeichert; sie lässt sich jederzeit unverändert wieder herunterladen.
    """

    __tablename__ = "erp_fibu_exports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    invoice_count: Mapped[int] = mapped_column(Integer)
    row_count: Mapped[int] = mapped_column(Integer)
    #: Summe Soll minus Haben auf den Debitoren (Rechnungen positiv, Gutschriften negativ)
    balance: Mapped[Decimal] = mapped_column(MONEY)
    filename: Mapped[str] = mapped_column(String(100))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (CheckConstraint("date_from <= date_to", name="period"),)


# ===================================================================== Formulare (0.37.1, Nr. 66)

#: Belegarten, für die ein Formular gilt (F1); Stornorechnung ohne eigenes → Gutschrift (v2)
FORM_KINDS = ("quote", "order", "delivery", "invoice", "credit", "cancellation", "purchase")


class ErpForm(TimestampMixin, Base):
    """Eigenes Formular (Briefpapier als PDF) für Verkaufsbelege – Nr. 66."""

    __tablename__ = "erp_forms"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    #: Belegarten als Liste, z. B. „invoice,credit“
    kinds: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    @property
    def kind_list(self) -> list[str]:
        return [k for k in self.kinds.split(",") if k]


class ErpFormVersion(Base):
    """Fassung eines Formulars mit „gültig ab“ (F8) – unveränderlich. Seite 1 des PDF für die
    erste Belegseite, Seite 2 (falls vorhanden) für die Folgeseiten (F2); Ränder in mm (F3)."""

    __tablename__ = "erp_form_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    form_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_forms.id"))
    valid_from: Mapped[date] = mapped_column(Date)
    filename: Mapped[str] = mapped_column(String(200))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer)
    margin_top_first: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    margin_top_later: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    margin_bottom: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    margin_left: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    margin_right: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("form_id", "valid_from", name="uq_erp_form_versions_valid_from"),
        CheckConstraint("page_count IN (1, 2)", name="page_count"),
    )


class ErpFormUser(Base):
    """Formular ↔ Mitarbeiter/in (direkte Zuordnung, F7)"""

    __tablename__ = "erp_form_users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    form_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_forms.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("form_id", "user_id", name="uq_erp_form_users"),)


class ErpFormGroup(Base):
    """Formular ↔ Gruppe (wie die Lagerzuordnung, F7)"""

    __tablename__ = "erp_form_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    form_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_forms.id"))
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouse_groups.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("form_id", "group_id", name="uq_erp_form_groups"),)


# ===================================================================== Inventur (0.4.0, Nr. 85)

#: Arten: Vollinventur, Teilinventur nach Artikelgruppen, Erstinventur (bucht Anfangsbestand)
INVENTORY_KINDS = ("full", "partial", "initial")
#: Ablauf: vorbereitet → Zählung → Prüfung → gebucht; abbrechen bis zur Buchung
INVENTORY_STATUSES = ("prepared", "counting", "review", "booked", "cancelled")
#: Status, in denen die Lager der Inventur für alle anderen Buchungen gesperrt sind (INV-004)
INVENTORY_LOCKING = ("counting", "review")


class ErpInventory(TimestampMixin, Base):
    """Stichtagsinventur (INV-001 … INV-010, HGB §§ 240/241).

    Mit dem Start der Zählung werden die Buchbestände festgehalten und die Lager der Inventur
    gesperrt. Gebucht wird in einem Schritt mit Freigabe (Vier-Augen-Prinzip); danach sind
    Inventur, Positionen und Bericht unveränderlich.
    """

    __tablename__ = "erp_inventories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="prepared")
    count_date: Mapped[date] = mapped_column(Date)
    responsible: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(String(500))
    #: Schwelle für Pflichtkommentar in % des festgehaltenen Bestands (beim Start festgehalten)
    threshold_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    booked_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    movement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_stock_movements.id"))
    #: Inventurbericht (PDF), mit der Buchung festgeschrieben
    report_pdf: Mapped[bytes | None] = mapped_column(LargeBinary)
    report_sha256: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=1)

    __table_args__ = (
        CheckConstraint("kind IN ('full', 'partial', 'initial')", name="kind"),
        CheckConstraint(
            "status IN ('prepared', 'counting', 'review', 'booked', 'cancelled')", name="status"
        ),
        CheckConstraint(
            "threshold_percent IS NULL OR (threshold_percent >= 0 AND threshold_percent <= 100)",
            name="threshold_percent",
        ),
        Index("ix_erp_inventories_status", "status"),
    )


class ErpInventoryWarehouse(Base):
    """Lager einer Inventur (Bereich)."""

    __tablename__ = "erp_inventory_warehouses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    inventory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_inventories.id"), index=True)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"), index=True)

    __table_args__ = (
        UniqueConstraint("inventory_id", "warehouse_id", name="uq_erp_inventory_warehouses"),
    )


class ErpInventoryItemGroup(Base):
    """Artikelgruppen einer Teilinventur."""

    __tablename__ = "erp_inventory_item_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    inventory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_inventories.id"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_item_groups.id"))

    __table_args__ = (
        UniqueConstraint("inventory_id", "group_id", name="uq_erp_inventory_item_groups"),
    )


class ErpInventoryLine(Base):
    """Zählposition: Artikel × Lagerplatz × Charge mit festgehaltenem Buchbestand.

    Die Erfassung zeigt den Buchbestand nicht (Blindzählung). ``version`` schützt gegen
    stilles Überschreiben, wenn zwei Personen dieselbe Position erfassen.
    """

    __tablename__ = "erp_inventory_lines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    inventory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_inventories.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_items.id"))
    warehouse_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_warehouses.id"))
    bin_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("erp_bins.id"))
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("erp_batches.id"))
    book_qty: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    counted_qty: Mapped[Decimal | None] = mapped_column(QTY)
    counted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    counted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str | None] = mapped_column(String(500))
    #: Nachzählung angefordert (Prüfung); die Zählung ist dann zurückgesetzt
    recount: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Fund: Position war nicht auf der Liste (Artikel oder Charge neu erfasst)
    is_found: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Hinweiswert je Einheit, mit der Buchung festgehalten (keine Bilanzbewertung)
    unit_value: Mapped[Decimal | None] = mapped_column(MONEY)
    version: Mapped[int] = mapped_column(Integer, default=1)

    __table_args__ = (
        CheckConstraint("counted_qty IS NULL OR counted_qty >= 0", name="counted_qty"),
        CheckConstraint("position >= 1", name="position"),
        UniqueConstraint("inventory_id", "position", name="uq_erp_inventory_lines_position"),
        Index("ix_erp_inventory_lines_place", "inventory_id", "item_id", "bin_id", "batch_id"),
    )
