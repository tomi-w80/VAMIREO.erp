"""CSV-Import und -Export für Artikel, Preise und Geschäftspartner (ART-006, Nr. 41).

Ablauf wie beim Klientenimport: Datei prüfen → Vorschau → erst nach Bestätigung speichern,
alles oder nichts. Leere Zellen ändern nichts. Nummern bleiben Text (führende Nullen).
"""

import csv
import hashlib
import io
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.erp import items as rules
from app.erp.models import (
    ErpItem,
    ErpItemGroup,
    ErpItemPrice,
    ErpPartner,
    ErpPartnerTerm,
    ErpPriceGroup,
    ErpTaxRate,
    ErpUnit,
)
from app.erp.values import FORMULA_PREFIXES, NUMBER_RE, clean_debtor_account, parse_decimal
from app.stammdaten.csv_parser import decode, detect_delimiter, normalize_header

MAX_ROWS = 20000
TRUE = {"ja", "j", "x", "1", "true", "wahr", "yes", "y"}
FALSE = {"nein", "n", "0", "false", "falsch", "no"}
TYPE_BY_LABEL = (
    {normalize_header(v): k for k, v in rules.TYPE_LABELS.items()}
    | {
        "halbfertig": "semi_finished",
        "fertigung": "manufactured",
        "einkauf": "purchased",
        "verbrauch": "consumable",
        "beistellteil": "supplied",
    }
    | {k: k for k in rules.TYPE_LABELS}
)
TAX_MODES = {"netto": "net", "net": "net", "brutto": "gross", "gross": "gross"}
KIND_BY_LABEL = {"einkauf": "purchase", "ek": "purchase", "verkauf": "sale", "vk": "sale"}


@dataclass(frozen=True)
class Column:
    field: str
    label: str
    #: text, number, decimal, bool, date, type, unit, group, pricegroup, partner, item, pricekind
    kind: str = "text"
    max_len: int = 200
    aliases: tuple[str, ...] = ()


@dataclass
class Row:
    line: int
    key: str | None
    values: dict[str, Any]
    errors: list[str] = field(default_factory=list)
    status: str = "error"  # new | changed | unchanged | error
    changes: dict[str, list[Any]] = field(default_factory=dict)
    target: Any = None


@dataclass(frozen=True)
class Spec:
    name: str
    columns: tuple[Column, ...]
    required_columns: tuple[str, ...]
    evaluate: Callable[[Session, Row, date], None]
    apply: Callable[[Session, Row, uuid.UUID], None]
    export: Callable[[Session], list[list[Any]]]


# ---------------------------------------------------------------- Zellen lesen


def _parse_date(raw: str) -> date:
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()  # noqa: DTZ007 – Kalenderdatum
        except ValueError:
            continue
    raise ValueError("ungültiges Datum (TT.MM.JJJJ)")


def _cell(db: Session, column: Column, raw: str, cache: dict) -> Any:  # noqa: PLR0911, PLR0912
    if column.kind in ("text", "number"):
        if len(raw) > column.max_len:
            raise ValueError(f"länger als {column.max_len} Zeichen")
        if raw.startswith(FORMULA_PREFIXES):
            raise ValueError("darf nicht mit = + oder @ beginnen")
        if column.kind == "number" and not NUMBER_RE.match(raw):
            raise ValueError("unzulässige Zeichen (erlaubt: Buchstaben, Ziffern, . _ / -)")
        return raw
    if column.kind == "decimal":
        return parse_decimal(raw)
    if column.kind == "bool":
        low = raw.lower()
        if low in TRUE:
            return True
        if low in FALSE:
            return False
        raise ValueError("bitte ja oder nein")
    if column.kind == "date":
        return _parse_date(raw)
    if column.kind == "type":
        value = TYPE_BY_LABEL.get(normalize_header(raw))
        if value is None:
            raise ValueError("unbekannt (" + ", ".join(rules.TYPE_LABELS.values()) + ")")
        return value
    if column.kind == "taxmode":
        value = TAX_MODES.get(raw.lower())
        if value is None:
            raise ValueError("bitte netto oder brutto")
        return value
    if column.kind == "pricekind":
        value = KIND_BY_LABEL.get(raw.lower())
        if value is None:
            raise ValueError("bitte Einkauf oder Verkauf")
        return value
    if column.kind == "taxrate":
        # Steuersatz aus dem Katalog: Kennung, Bezeichnung oder Prozentwert („19“, „7 %“)
        key = (column.kind, raw.lower())
        if key not in cache:
            rates = list(db.execute(select(ErpTaxRate)).scalars())
            match = [r for r in rates if raw.lower() in ((r.code or "").lower(), r.name.lower())]
            if not match:
                try:
                    percent = parse_decimal(raw.replace("%", "").strip())
                except ValueError:
                    percent = None
                match = [r for r in rates if percent is not None and r.rate == percent]
            cache[key] = match[0] if len(match) == 1 else None
        rate = cache[key]
        if rate is None:
            raise ValueError("nicht eindeutig im Katalog Steuersätze")
        if not rate.is_active:
            raise ValueError("im Katalog nicht mehr aktiv")
        return rate.id
    if column.kind.startswith("term:"):
        # Kondition aus dem Katalog: Kennung oder Bezeichnung (Nr. 45)
        kind = column.kind[5:]
        key = (column.kind, raw.lower())
        if key not in cache:
            cache[key] = db.execute(
                select(ErpPartnerTerm).where(
                    ErpPartnerTerm.kind == kind,
                    or_(
                        func.lower(ErpPartnerTerm.code) == raw.lower(),
                        func.lower(ErpPartnerTerm.name) == raw.lower(),
                        # SQLite kennt lower() nur für ASCII (z. B. „Überweisung“)
                        ErpPartnerTerm.code == raw,
                        ErpPartnerTerm.name == raw,
                    ),
                )
            ).scalar()
        term = cache[key]
        if term is None:
            raise ValueError("nicht im Katalog – bitte unter Einheiten & Gruppen anlegen")
        if not term.is_active:
            raise ValueError("im Katalog nicht mehr aktiv")
        return term.id
    lookup = {
        "unit": (ErpUnit, ErpUnit.code),
        "group": (ErpItemGroup, ErpItemGroup.name),
        "pricegroup": (ErpPriceGroup, ErpPriceGroup.name),
        "partner": (ErpPartner, ErpPartner.partner_number),
        "item": (ErpItem, ErpItem.item_number),
    }[column.kind]
    key = (column.kind, raw.lower())
    if key not in cache:
        model, attr = lookup
        cache[key] = db.execute(select(model.id).where(func.lower(attr) == raw.lower())).scalar()
    if cache[key] is None:
        raise ValueError("nicht gefunden")
    return cache[key]


REFERENCES = (
    (ErpUnit, "code"),
    (ErpItemGroup, "name"),
    (ErpPriceGroup, "name"),
    (ErpPartner, "partner_number"),
    (ErpItem, "item_number"),
    (ErpPartnerTerm, "name"),
    (ErpTaxRate, "name"),
)
KIND_LABELS = {"sale": "Verkauf", "purchase": "Einkauf"}


def _diff(
    obj: Any, values: dict[str, Any], labels: dict[str, str], db: Session
) -> dict[str, list[Any]]:
    out = {}
    for key, (old, new) in rules.changed_fields(obj, values).items():
        out[labels.get(key, key)] = [_show(db, key, old), _show(db, key, new)]
    return out


def _show(db: Session, key: str, value: Any) -> Any:
    """Lesbare Werte für die Vorschau: Verweise als Nummer/Name, Zahlen deutsch."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format_decimal(value)
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if key == "item_type":
        return rules.TYPE_LABELS.get(value, value)
    if key == "kind":
        return KIND_LABELS.get(value, value)
    if key == "tax_mode":
        return "brutto" if value == "gross" else "netto"
    if isinstance(value, uuid.UUID):
        for model, attr in REFERENCES:
            row = db.get(model, value)
            if row is not None:
                return getattr(row, attr)
        return "(Verweis)"
    return value


def format_decimal(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text.replace(".", ",")


# --------------------------------------------------------------------- Artikel

ITEM_COLUMNS = (
    Column("item_number", "Artikelnummer", "number", 50, ("artikelnr", "artnr", "artikel")),
    Column("name1", "Bezeichnung 1", "text", 200, ("bezeichnung", "bezeichnung1", "name")),
    Column("name2", "Bezeichnung 2", "text", 200, ("bezeichnung2", "zusatz")),
    Column("item_type", "Artikelart", "type", aliases=("art", "teileart", "artikeltyp")),
    Column("unit_id", "Einheit", "unit", aliases=("me", "mengeneinheit")),
    Column("pack_quantity", "Verpackungsmenge", "decimal", aliases=("vpmenge", "packmenge")),
    Column("pack_unit_id", "Verpackungseinheit", "unit", aliases=("vpeinheit", "ve")),
    Column("barcode", "Barcode", "text", 64, ("ean", "gtin")),
    Column("group_id", "Artikelgruppe", "group", aliases=("gruppe", "warengruppe")),
    Column("min_stock", "Mindestbestand", "decimal", aliases=("meldebestand",)),
    Column("target_stock", "Zielbestand", "decimal", aliases=("maximalbestand",)),
    Column("tax_rate_id", "Steuersatz", "taxrate", aliases=("mwst", "ust", "umsatzsteuer")),
    Column("is_passive", "Passiv", "bool"),
    Column("passive_since", "Passivdatum", "date", aliases=("passivab",)),
    Column("note", "Bemerkung", "text", 2000, ("notiz",)),
    # Beistellung (0.6.0, Nr. 64): Lagerführung und Eigentümer (Kundennummer)
    Column("stock_managed", "Lagerführung", "bool", aliases=("lagergefuehrt", "lager")),
    Column("owner_partner_id", "Eigentümer", "partner", aliases=("eigentuemer", "beistellkunde")),
)
ITEM_LABELS = {c.field: c.label for c in ITEM_COLUMNS}


def _evaluate_item(db: Session, row: Row, today: date) -> None:
    item = db.execute(select(ErpItem).where(ErpItem.item_number == row.key)).scalar()
    values = rules.normalize({k: v for k, v in row.values.items()}, today)
    if item is None:
        for needed in ("name1", "item_type", "unit_id"):
            if needed not in values:
                row.errors.append(f"Neuer Artikel: {ITEM_LABELS[needed]} fehlt.")
        if row.errors:
            return
    passive_known = "is_passive" in row.values or (item is not None and item.is_passive)
    if "passive_since" in row.values and not passive_known:
        row.errors.append("Ein Passivdatum gibt es nur bei passiven Artikeln.")
        return
    try:
        rules.check_item(db, values, item)
    except rules.ItemError as exc:
        row.errors.append(str(exc))
        return
    row.target, row.values = item, values
    row.changes = _diff(item, values, ITEM_LABELS, db)
    row.status = "new" if item is None else ("changed" if row.changes else "unchanged")


def _apply_item(db: Session, row: Row, actor: uuid.UUID) -> None:
    if row.target is None:
        values = {"stock_managed": True, "lot_managed": False, "is_passive": False} | row.values
        db.add(ErpItem(**values, version=1, created_by=actor, updated_by=actor))
        return
    for key, (_, new) in rules.changed_fields(row.target, row.values).items():
        setattr(row.target, key, new)
    row.target.version += 1
    row.target.updated_by = actor


def _export_items(db: Session) -> list[list[Any]]:
    codes = dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())
    groups = dict(db.execute(select(ErpItemGroup.id, ErpItemGroup.name)).all())
    rates = dict(db.execute(select(ErpTaxRate.id, ErpTaxRate.name)).all())
    partners = dict(db.execute(select(ErpPartner.id, ErpPartner.partner_number)).all())
    rows = []
    for i in db.execute(select(ErpItem).order_by(ErpItem.item_number)).scalars():
        rows.append(
            [
                i.item_number,
                i.name1,
                i.name2,
                rules.TYPE_LABELS[i.item_type],
                codes.get(i.unit_id),
                i.pack_quantity,
                codes.get(i.pack_unit_id),
                i.barcode,
                groups.get(i.group_id),
                i.min_stock,
                i.target_stock,
                rates.get(i.tax_rate_id),
                "ja" if i.is_passive else "nein",
                i.passive_since,
                i.note,
                "ja" if i.stock_managed else "nein",
                partners.get(i.owner_partner_id),
            ]
        )
    return rows


# ----------------------------------------------------------- Geschäftspartner

PARTNER_COLUMNS = (
    Column(
        "partner_number",
        "Partnernummer",
        "number",
        50,
        (
            "kundennummer",
            "lieferantennummer",
            "nummer",
            "kundennr",
            "kdnr",
            "lieferantennr",
            "liefnr",
            "partnernr",
        ),
    ),
    Column("name", "Name", "text", 200, ("firma", "name1")),
    Column("name2", "Name 2", "text", 200, ("zusatz",)),
    Column("name3", "Name 3", "text", 200),
    Column("is_customer", "Kunde", "bool"),
    Column("is_supplier", "Lieferant", "bool"),
    Column("street", "Straße", "text", 200, ("strasse", "anschrift")),
    Column("house_number", "Haus-Nr.", "text", 20, ("hausnummer", "hnr", "nr")),
    Column("postal_code", "PLZ", "text", 10, ("postleitzahl",)),
    Column("city", "Ort", "text", 100),
    Column("district", "Ortsteil", "text", 100),
    Column("email", "E-Mail", "text", 254, ("mail",)),
    Column("phone", "Telefon", "text", 50, ("tel",)),
    Column("contact", "Ansprechpartner", "text", 200),
    Column(
        "payment_terms_id",
        "Zahlungsbedingung",
        "term:payment_terms",
        aliases=("zahlungsbedingungen", "zahlungsziel"),
    ),
    Column(
        "shipping_terms_id",
        "Versandbedingung",
        "term:shipping_terms",
        aliases=("versandbedingungen", "lieferbedingung"),
    ),
    Column("payment_method_id", "Zahlungsart", "term:payment_method"),
    Column(
        "debtor_account",
        "Debitorenkonto",
        "text",
        20,
        ("debitor", "debitorennummer", "debitorennr", "personenkonto"),
    ),
    Column("note", "Bemerkung", "text", 2000),
)
#: Für Dateien ohne Spalte „Kunde“/„Lieferant“: Art der Partner beim Import wählen (Nr. 45)
PARTNER_ROLES = {"customer": {"is_customer": True}, "supplier": {"is_supplier": True}}
PARTNER_LABELS = {c.field: c.label for c in PARTNER_COLUMNS}


def _evaluate_partner(db: Session, row: Row, today: date) -> None:
    partner = db.execute(select(ErpPartner).where(ErpPartner.partner_number == row.key)).scalar()
    merged = {c.field: getattr(partner, c.field) for c in PARTNER_COLUMNS} if partner else {}
    merged.update(row.values)
    if not merged.get("name"):
        row.errors.append("Name fehlt.")
    if not (merged.get("is_customer") or merged.get("is_supplier")):
        row.errors.append("Bitte Kunde und/oder Lieferant mit „ja“ kennzeichnen.")
    email = row.values.get("email")
    if email and ("@" not in email or " " in email):
        row.errors.append("E-Mail-Adresse ungültig.")
    debtor = row.values.get("debtor_account")
    if debtor:
        try:
            row.values["debtor_account"] = clean_debtor_account(debtor)
        except ValueError as exc:
            row.errors.append(str(exc))
    if row.errors:
        return
    row.target = partner
    row.changes = _diff(partner, row.values, PARTNER_LABELS, db)
    row.status = "new" if partner is None else ("changed" if row.changes else "unchanged")


def _apply_partner(db: Session, row: Row, actor: uuid.UUID) -> None:
    if row.target is None:
        values = {"is_customer": False, "is_supplier": False} | row.values
        db.add(ErpPartner(**values, is_active=True))
        return
    for key, value in row.values.items():
        setattr(row.target, key, value)


def _export_partners(db: Session) -> list[list[Any]]:
    terms = dict(db.execute(select(ErpPartnerTerm.id, ErpPartnerTerm.name)).all())
    return [
        [
            p.partner_number,
            p.name,
            p.name2,
            p.name3,
            "ja" if p.is_customer else "nein",
            "ja" if p.is_supplier else "nein",
            p.street,
            p.house_number,
            p.postal_code,
            p.city,
            p.district,
            p.email,
            p.phone,
            p.contact,
            terms.get(p.payment_terms_id),
            terms.get(p.shipping_terms_id),
            terms.get(p.payment_method_id),
            p.debtor_account,
            p.note,
        ]
        for p in db.execute(select(ErpPartner).order_by(ErpPartner.partner_number)).scalars()
    ]


# ---------------------------------------------------------------------- Preise

PRICE_COLUMNS = (
    Column("item_id", "Artikelnummer", "item", aliases=("artikelnr", "artnr")),
    Column("kind", "Preisart", "pricekind", aliases=("art",)),
    Column("price_group_id", "Preisgruppe", "pricegroup"),
    Column("partner_id", "Partnernummer", "partner", aliases=("kundennummer", "lieferantennummer")),
    Column("price", "Preis", "decimal"),
    Column("currency", "Währung", "text", 3, ("waehrung",)),
    Column("tax_mode", "Brutto/Netto", "taxmode", aliases=("nettobrutto", "steuer", "mwst")),
    Column("per_quantity", "Preiseinheit", "decimal", aliases=("jemenge", "pro")),
    Column("min_quantity", "Ab Menge", "decimal", aliases=("abmenge", "staffel")),
    Column("valid_from", "Gültig ab", "date", aliases=("gueltigab",)),
    Column("valid_until", "Gültig bis", "date", aliases=("gueltigbis",)),
    Column(
        "supplier_item_number", "Lieferanten-Artikelnummer", "number", 50, ("lieferantenartikelnr",)
    ),
)
PRICE_LABELS = {c.field: c.label for c in PRICE_COLUMNS}


def _evaluate_price(db: Session, row: Row, today: date) -> None:
    values = dict(row.values)
    for needed in ("item_id", "kind", "price"):
        if values.get(needed) is None:
            row.errors.append(f"{PRICE_LABELS[needed]} fehlt.")
    if row.errors:
        return
    values.setdefault("valid_from", today)
    values.setdefault("currency", "EUR")
    values.setdefault("tax_mode", "net")
    if len(values["currency"]) != 3 or not values["currency"].isalpha():
        row.errors.append("Währung bitte als Kürzel, z. B. EUR.")
        return
    values["currency"] = values["currency"].upper()
    if values["price"] < 0 or values.get("per_quantity", Decimal(1)) <= 0:
        row.errors.append("Preis darf nicht negativ, Preiseinheit muss größer 0 sein.")
        return
    try:
        rules.check_price(
            db,
            kind=values["kind"],
            price_group_id=values.get("price_group_id"),
            partner_id=values.get("partner_id"),
            valid_from=values["valid_from"],
            valid_until=values.get("valid_until"),
            item_type=getattr(db.get(ErpItem, values["item_id"]), "item_type", None),
        )
    except rules.ItemError as exc:
        row.errors.append(str(exc))
        return
    existing = db.execute(
        select(ErpItemPrice).where(
            ErpItemPrice.item_id == values["item_id"],
            ErpItemPrice.kind == values["kind"],
            ErpItemPrice.price_group_id.is_(None)
            if values.get("price_group_id") is None
            else ErpItemPrice.price_group_id == values["price_group_id"],
            ErpItemPrice.partner_id.is_(None)
            if values.get("partner_id") is None
            else ErpItemPrice.partner_id == values["partner_id"],
            ErpItemPrice.valid_from == values["valid_from"],
        )
    ).scalar()
    row.target, row.values = existing, values
    row.changes = _diff(existing, values, PRICE_LABELS, db)
    row.status = "new" if existing is None else ("changed" if row.changes else "unchanged")


def _apply_price(db: Session, row: Row, actor: uuid.UUID) -> None:
    if row.target is None:
        db.add(ErpItemPrice(**({"per_quantity": Decimal(1)} | row.values), created_by=actor))
        return
    for key, value in row.values.items():
        setattr(row.target, key, value)


def _export_prices(db: Session) -> list[list[Any]]:
    numbers = dict(db.execute(select(ErpItem.id, ErpItem.item_number)).all())
    groups = dict(db.execute(select(ErpPriceGroup.id, ErpPriceGroup.name)).all())
    partners = dict(db.execute(select(ErpPartner.id, ErpPartner.partner_number)).all())
    return [
        [
            numbers.get(p.item_id),
            "Einkauf" if p.kind == "purchase" else "Verkauf",
            groups.get(p.price_group_id),
            partners.get(p.partner_id),
            p.price,
            p.currency,
            "brutto" if p.tax_mode == "gross" else "netto",
            p.per_quantity,
            p.min_quantity,
            p.valid_from,
            p.valid_until,
            p.supplier_item_number,
        ]
        for p in db.execute(select(ErpItemPrice).order_by(ErpItemPrice.valid_from)).scalars()
    ]


SPECS: dict[str, Spec] = {
    "items": Spec(
        "Artikel", ITEM_COLUMNS, ("item_number",), _evaluate_item, _apply_item, _export_items
    ),
    "partners": Spec(
        "Geschäftspartner",
        PARTNER_COLUMNS,
        ("partner_number",),
        _evaluate_partner,
        _apply_partner,
        _export_partners,
    ),
    "prices": Spec(
        "Preise",
        PRICE_COLUMNS,
        ("item_id", "kind", "price"),
        _evaluate_price,
        _apply_price,
        _export_prices,
    ),
}


# ------------------------------------------------------------------ Ablauf


@dataclass
class Result:
    checksum: str
    delimiter: str
    columns: dict[str, str]
    rows: list[Row]
    file_errors: list[str]
    file_warnings: list[str]

    def counts(self) -> dict[str, int]:
        c = Counter(r.status for r in self.rows)
        return {k: c.get(k, 0) for k in ("new", "changed", "unchanged", "error")}


def analyze(
    db: Session,
    spec: Spec,
    content: bytes,
    today: date | None = None,
    defaults: dict[str, Any] | None = None,
) -> Result:
    """`defaults` gelten für Zeilen ohne eigenen Wert (z. B. „alle sind Kunden“)."""
    today = today or date.today()
    result = Result(hashlib.sha256(content).hexdigest(), ";", {}, [], [], [])
    try:
        text, _, warnings = decode(content)
    except ValueError as exc:
        result.file_errors.append(str(exc))
        return result
    result.file_warnings.extend(warnings)
    first = text.splitlines()[0] if text.strip() else ""
    result.delimiter = detect_delimiter(first)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=result.delimiter)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        result.file_errors.append("Die Datei ist leer oder die Kopfzeile ist nicht lesbar.")
        return result
    by_alias = {}
    for column in spec.columns:
        for alias in (column.label, column.field, *column.aliases):
            by_alias[normalize_header(alias)] = column
    columns: list[Column | None] = []
    for raw in header:
        column = by_alias.get(normalize_header(raw))
        if column is not None and column in columns:
            result.file_errors.append(f"Spalte „{raw.strip()}“ ist doppelt vorhanden.")
        columns.append(column)
        result.columns[raw.strip() or "(leer)"] = column.label if column else ""
        if column is None and raw.strip():
            result.file_warnings.append(f"Spalte „{raw.strip()}“ ist unbekannt und wird ignoriert.")
    missing = [
        next(c.label for c in spec.columns if c.field == f)
        for f in spec.required_columns
        if not any(c and c.field == f for c in columns)
    ]
    if missing:
        result.file_errors.append("Pflichtspalten fehlen: " + ", ".join(missing) + ".")
    if result.file_errors:
        return result

    cache: dict = {}
    key_field = spec.required_columns[0] if spec.name != "Preise" else None
    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue
            if len(result.rows) >= MAX_ROWS:
                result.file_errors.append(f"Mehr als {MAX_ROWS} Datenzeilen.")
                return result
            row = Row(reader.line_num, None, {})
            if len(cells) != len(columns):
                row.errors.append(f"Spaltenanzahl ({len(cells)}) passt nicht zur Kopfzeile.")
                result.rows.append(row)
                continue
            for column, raw in zip(columns, cells, strict=True):
                raw = raw.strip()
                if column is None or not raw:
                    continue
                try:
                    row.values[column.field] = _cell(db, column, raw, cache)
                except ValueError as exc:
                    row.errors.append(f"{column.label}: {exc}.")
            for name, value in (defaults or {}).items():
                row.values.setdefault(name, value)
            if key_field:
                row.key = row.values.get(key_field)
            else:  # Preise: Artikelnummer als lesbarer Schlüssel der Zeile
                position = next(
                    (i for i, c in enumerate(columns) if c and c.field == "item_id"), None
                )
                row.key = cells[position].strip() or None if position is not None else None
            if (
                key_field
                and not row.key
                and not any("Artikelnummer" in e or "Partnernummer" in e for e in row.errors)
            ):
                row.errors.append(f"{spec.columns[0].label} fehlt.")
            if not row.errors:
                spec.evaluate(db, row, today)
            result.rows.append(row)
    except csv.Error:
        result.file_errors.append(f"Die Datei ist ab Zeile {reader.line_num} nicht lesbar.")
        return result
    if not result.rows:
        result.file_errors.append("Die Datei enthält keine Datenzeilen.")
    # Dubletten in der Datei (Schlüssel, Barcode) sind Fehler – alle Vorkommen
    for field_name, label in (
        (key_field, "kommt in der Datei mehrfach vor"),
        ("barcode", "Barcode doppelt in der Datei"),
    ):
        if not field_name:
            continue
        seen = Counter(r.values.get(field_name) for r in result.rows if r.values.get(field_name))
        for row in result.rows:
            if seen.get(row.values.get(field_name), 0) > 1:
                row.errors.append(label + ".")
                row.status = "error"
    for row in result.rows:
        if row.errors:
            row.status = "error"
    return result


def execute(
    db: Session,
    spec: Spec,
    content: bytes,
    actor: uuid.UUID,
    defaults: dict[str, Any] | None = None,
) -> Result:
    result = analyze(db, spec, content, defaults=defaults)
    if result.file_errors or any(r.status == "error" for r in result.rows):
        return result
    for row in result.rows:
        if row.status in ("new", "changed"):
            spec.apply(db, row, actor)
    return result


def export_rows(db: Session, spec: Spec) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow([c.label for c in spec.columns])
    for row in spec.export(db):
        writer.writerow([_export_cell(v) for v in row])
    return buffer.getvalue()


def _export_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return format_decimal(value)
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text
