"""Export der Ausgangsrechnungen an die Fibu als DATEV-Buchungsstapel (0.5.0, Nr. 86).

Format: DATEV „Buchungsstapel“ (EXTF, Version 700, Formatkategorie 21, Formatversion 13),
Semikolon, Windows-1252, Zeilenende CRLF. Zeile 1 ist der Vorlauf mit Berater, Mandant,
Wirtschaftsjahr, Sachkontenlänge und Zeitraum, Zeile 2 die Spaltenüberschriften, danach je
Rechnung eine Buchungszeile je Kombination aus Gegenkonto, Kostenstelle und Steuersatz.

- Konto ist das Debitorenkonto des Kunden, Gegenkonto das Erlöskonto der Position; Umsatz ist der
  Bruttobetrag. Rechnungen buchen „S“ (Soll auf dem Debitor), Gutschriften und Stornorechnungen
  „H“.
- Der Bruttobetrag eines Steuersatzes wird nach dem Anteil der Positionen auf die Kombinationen
  verteilt; Rundungsreste gehen an die größte, so dass die Summe der Zeilen genau dem
  Rechnungsbetrag entspricht. Damit ist auch der Gesamtrabatt enthalten.
- Exportiert werden ausgegebene (auch später stornierte) Belege, die noch in keinem Lauf waren.
  Belege mit fehlendem Debitorenkonto oder Gegenkonto werden genannt und nicht exportiert.

Weder Dateiinhalt noch Namen gelangen in Protokolle; das Audit-Protokoll nennt nur Anzahlen und
Summen (SEC-003).
"""

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp import invoices as I
from app.erp import stock as core
from app.erp.models import ErpFibuExport, ErpInvoice, ErpPartner, ErpTaxRate
from app.erp.sales import ZERO, cents
from app.erp.values import DEBTOR_RE
from app.files import organization as ORG

SETTING_KEY = "erp_datev"
KIND_LABELS = {"invoice": "Rechnung", "credit": "Gutschrift", "cancellation": "Stornorechnung"}
TEXT_MAX = 60


class FibuError(ValueError):
    """Fachlicher Fehler mit verständlicher Meldung (422)."""


class FibuConflict(FibuError):
    """Lauf derzeit nicht möglich: nicht eingerichtet oder nichts zu exportieren (409)."""


# ------------------------------------------------------------------------- Einstellungen


@dataclass
class DatevSettings:
    consultant_number: int | None = None
    client_number: int | None = None
    account_length: int = 4
    fiscal_year_start: int = 1

    @property
    def complete(self) -> bool:
        return bool(self.consultant_number and self.client_number)


def load_settings(db: Session) -> DatevSettings:
    raw = ORG.get(db, SETTING_KEY)
    if not raw:
        return DatevSettings()
    try:
        data = json.loads(raw)
    except ValueError:
        return DatevSettings()
    return DatevSettings(
        consultant_number=data.get("consultant_number"),
        client_number=data.get("client_number"),
        account_length=int(data.get("account_length") or 4),
        fiscal_year_start=int(data.get("fiscal_year_start") or 1),
    )


def validate_settings(values: DatevSettings) -> None:
    if values.consultant_number is not None and not 1001 <= values.consultant_number <= 9999999:
        raise FibuError("Beraternummer: 1001 bis 9999999.")
    if values.client_number is not None and not 1 <= values.client_number <= 99999:
        raise FibuError("Mandantennummer: 1 bis 99999.")
    if not 4 <= values.account_length <= 8:
        raise FibuError("Sachkontenlänge: 4 bis 8 Stellen.")
    if not 1 <= values.fiscal_year_start <= 12:
        raise FibuError("Beginn des Wirtschaftsjahres: Monat 1 bis 12.")


def save_settings(db: Session, values: DatevSettings, actor: uuid.UUID) -> None:
    validate_settings(values)
    data = {
        "consultant_number": values.consultant_number,
        "client_number": values.client_number,
        "account_length": values.account_length,
        "fiscal_year_start": values.fiscal_year_start,
    }
    ORG.put(db, SETTING_KEY, json.dumps(data), actor)


def fiscal_year_begin(settings: DatevSettings, day: date) -> date:
    year = day.year if day.month >= settings.fiscal_year_start else day.year - 1
    return date(year, settings.fiscal_year_start, 1)


def check_period(settings: DatevSettings, date_from: date, date_to: date, today: date) -> None:
    if date_from > date_to:
        raise FibuError("Der Zeitraum beginnt nach seinem Ende.")
    if date_to > today:
        raise FibuError("Der Zeitraum darf nicht in der Zukunft enden.")
    if fiscal_year_begin(settings, date_from) != fiscal_year_begin(settings, date_to):
        raise FibuError(
            "Der Zeitraum muss in einem Wirtschaftsjahr liegen (Vorgabe des DATEV-Formats)."
        )


# ------------------------------------------------------------------------- Buchungszeilen


@dataclass
class Booking:
    amount: Decimal
    side: str
    debtor: str
    contra: str
    bu_key: str | None
    cost_center: str | None
    rate: Decimal


@dataclass
class InvoiceEntry:
    invoice: ErpInvoice
    customer: str
    bookings: list[Booking] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def balance(self) -> Decimal:
        return sum((b.amount if b.side == "S" else -b.amount for b in self.bookings), ZERO)


def _customer_name(inv: ErpInvoice, partner: ErpPartner | None) -> str:
    if inv.recipient_address:
        return inv.recipient_address.splitlines()[0]
    return partner.name if partner else ""


def _check_account(value: str | None, length: int) -> bool:
    return bool(value) and value.isdigit() and len(value) <= length and not value.startswith("0")


def entry(
    db: Session, inv: ErpInvoice, settings: DatevSettings, bu_keys: dict[uuid.UUID, str | None]
) -> InvoiceEntry:
    """Buchungszeilen eines ausgegebenen Belegs und die Gründe, warum er nicht exportiert wird."""
    partner = db.get(ErpPartner, inv.partner_id)
    out = InvoiceEntry(inv, _customer_name(inv, partner))
    debtor = partner.debtor_account if partner else None
    if not debtor:
        out.problems.append("Beim Kunden fehlt das Debitorenkonto.")
    elif not DEBTOR_RE.match(debtor) or len(debtor) != settings.account_length + 1:
        out.problems.append(
            f"Debitorenkonto {debtor}: Es muss {settings.account_length + 1} Stellen haben "
            f"(Sachkontenlänge {settings.account_length} + 1)."
        )
    rows = I.lines(db, inv.id)
    calc = I.calculate(db, inv, rows)
    # Positionen je Steuersatz nach (Steuersatz-ID, Gegenkonto, Kostenstelle) zusammenfassen
    parts: dict[Decimal, dict[tuple, Decimal]] = {}
    for row in rows:
        if row.kind != "item" or row.line_total is None or row.tax_rate is None:
            continue
        if not row.line_total:
            continue
        if not row.contra_account:
            out.problems.append(f"Pos. {row.position}: Gegenkonto fehlt.")
            continue
        if not _check_account(row.contra_account, settings.account_length):
            out.problems.append(
                f"Pos. {row.position}: Gegenkonto {row.contra_account} ist kein Sachkonto mit "
                f"höchstens {settings.account_length} Ziffern."
            )
            continue
        key = (row.tax_rate_id, row.contra_account, row.cost_center or None)
        group = parts.setdefault(row.tax_rate, {})
        group[key] = group.get(key, ZERO) + row.line_total
    if out.problems:
        return out
    side = "S" if inv.kind == "invoice" else "H"
    for tax in calc.result.taxes:
        group = parts.get(tax.rate, {})
        base = sum(group.values(), ZERO)
        if not tax.gross or not base:
            continue
        largest = max(group, key=lambda k: abs(group[k]))
        shares = {k: cents(tax.gross * v / base) for k, v in group.items() if k != largest}
        shares[largest] = tax.gross - sum(shares.values(), ZERO)
        for (rate_id, contra, cost), amount in shares.items():
            if not amount:
                continue
            row_side = side if amount > 0 else ("H" if side == "S" else "S")
            out.bookings.append(
                Booking(
                    abs(amount),
                    row_side,
                    debtor or "",
                    contra,
                    bu_keys.get(rate_id) if rate_id else None,
                    cost,
                    tax.rate,
                )
            )
    out.bookings.sort(key=lambda b: (b.contra, b.cost_center or "", -b.rate))
    if not out.bookings:
        out.problems.append("Der Beleg hat keinen Betrag.")
    return out


def candidates(
    db: Session, date_from: date, date_to: date, *, lock: bool = False
) -> list[ErpInvoice]:
    stmt = (
        select(ErpInvoice)
        .where(
            ErpInvoice.status.in_(("issued", "cancelled")),
            ErpInvoice.fibu_export_id.is_(None),
            ErpInvoice.invoice_date >= date_from,
            ErpInvoice.invoice_date <= date_to,
        )
        .order_by(ErpInvoice.invoice_date, ErpInvoice.invoice_number)
    )
    if lock and core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    return list(db.execute(stmt).scalars())


def already_exported(db: Session, date_from: date, date_to: date) -> int:
    from sqlalchemy import func

    return db.execute(
        select(func.count())
        .select_from(ErpInvoice)
        .where(
            ErpInvoice.fibu_export_id.is_not(None),
            ErpInvoice.invoice_date >= date_from,
            ErpInvoice.invoice_date <= date_to,
        )
    ).scalar_one()


def _bu_keys(db: Session) -> dict[uuid.UUID, str | None]:
    return dict(db.execute(select(ErpTaxRate.id, ErpTaxRate.datev_bu_key)).all())


def prepare(
    db: Session, settings: DatevSettings, date_from: date, date_to: date, *, lock: bool = False
) -> list[InvoiceEntry]:
    keys = _bu_keys(db)
    return [entry(db, inv, settings, keys) for inv in candidates(db, date_from, date_to, lock=lock)]


# ------------------------------------------------------------------------- Datei (EXTF 700)

COLUMNS = [
    "Umsatz (ohne Soll/Haben-Kz)",
    "Soll/Haben-Kennzeichen",
    "WKZ Umsatz",
    "Kurs",
    "Basis-Umsatz",
    "WKZ Basis-Umsatz",
    "Konto",
    "Gegenkonto (ohne BU-Schlüssel)",
    "BU-Schlüssel",
    "Belegdatum",
    "Belegfeld 1",
    "Belegfeld 2",
    "Skonto",
    "Buchungstext",
    "Postensperre",
    "Diverse Adressnummer",
    "Geschäftspartnerbank",
    "Sachverhalt",
    "Zinssperre",
    "Beleglink",
    *[f"Beleginfo - {kind} {n}" for n in range(1, 9) for kind in ("Art", "Inhalt")],
    "KOST1 - Kostenstelle",
    "KOST2 - Kostenstelle",
    "Kost-Menge",
    "EU-Land u. UStID (Bestimmung)",
    "EU-Steuersatz (Bestimmung)",
    "Abw. Versteuerungsart",
    "Sachverhalt L+L",
    "Funktionsergänzung L+L",
    "BU 49 Hauptfunktionstyp",
    "BU 49 Hauptfunktionsnummer",
    "BU 49 Funktionsergänzung",
    *[f"Zusatzinformation - {kind} {n}" for n in range(1, 21) for kind in ("Art", "Inhalt")],
    "Stück",
    "Gewicht",
    "Zahlweise",
    "Forderungsart",
    "Veranlagungsjahr",
    "Zugeordnete Fälligkeit",
    "Skontotyp",
    "Auftragsnummer",
    "Buchungstyp",
    "USt-Schlüssel (Anzahlungen)",
    "EU-Land (Anzahlungen)",
    "Sachverhalt L+L (Anzahlungen)",
    "EU-Steuersatz (Anzahlungen)",
    "Erlöskonto (Anzahlungen)",
    "Herkunft-Kz",
    "Buchungs GUID",
    "KOST-Datum",
    "SEPA-Mandatsreferenz",
    "Skontosperre",
    "Gesellschaftername",
    "Beteiligtennummer",
    "Identifikationsnummer",
    "Zeichnernummer",
    "Postensperre bis",
    "Bezeichnung SoBil-Sachverhalt",
    "Kennzeichen SoBil-Buchung",
    "Festschreibung",
    "Leistungsdatum",
    "Datum Zuord. Steuerperiode",
    "Fälligkeit",
    "Generalumkehr (GU)",
    "Steuersatz",
    "Land",
    "Abrechnungsreferenz",
    "BVV-Position",
    "EU-Land u. UStID (Ursprung)",
    "EU-Steuersatz (Ursprung)",
    "Abw. Skontokonto",
]
assert len(COLUMNS) == 125  # noqa: S101 – Formatversion 13
COL = {name: i for i, name in enumerate(COLUMNS)}


def _text(value: str | None, limit: int | None = None) -> str:
    """Textfeld: in Anführungszeichen, ohne Zeilenumbrüche, Anführungszeichen verdoppelt."""
    if value is None:
        return ""
    value = " ".join(str(value).split())
    if limit:
        value = value[:limit]
    return '"' + value.replace('"', '""') + '"'


def _amount(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01')):.2f}".replace(".", ",")


def _header(
    settings: DatevSettings, date_from: date, date_to: date, title: str, now: datetime
) -> list[str]:
    begin = fiscal_year_begin(settings, date_from)
    fields = [
        _text("EXTF"),
        "700",
        "21",
        _text("Buchungsstapel"),
        "13",
        now.strftime("%Y%m%d%H%M%S") + f"{now.microsecond // 1000:03d}",
        "",
        _text("RE"),
        _text("VAMIREO.erp"),
        "",
        str(settings.consultant_number or ""),
        str(settings.client_number or ""),
        begin.strftime("%Y%m%d"),
        str(settings.account_length),
        date_from.strftime("%Y%m%d"),
        date_to.strftime("%Y%m%d"),
        _text(title, 30),
        "",
        "1",
        "0",
        "0",
        _text("EUR"),
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
    ]
    assert len(fields) == 31  # noqa: S101
    return fields


def _row(inv: ErpInvoice, customer: str, booking: Booking) -> list[str]:
    row = [""] * len(COLUMNS)
    row[COL["Umsatz (ohne Soll/Haben-Kz)"]] = _amount(booking.amount)
    row[COL["Soll/Haben-Kennzeichen"]] = _text(booking.side)
    row[COL["WKZ Umsatz"]] = _text(inv.currency or "EUR")
    row[COL["Konto"]] = booking.debtor
    row[COL["Gegenkonto (ohne BU-Schlüssel)"]] = booking.contra
    row[COL["BU-Schlüssel"]] = _text(booking.bu_key) if booking.bu_key else ""
    row[COL["Belegdatum"]] = inv.invoice_date.strftime("%d%m")
    row[COL["Belegfeld 1"]] = _text(inv.invoice_number, 36)
    label = KIND_LABELS.get(inv.kind, "Rechnung")
    row[COL["Buchungstext"]] = _text(f"{label} {inv.invoice_number} {customer}", TEXT_MAX)
    row[COL["KOST1 - Kostenstelle"]] = _text(booking.cost_center) if booking.cost_center else ""
    if inv.service_date:
        row[COL["Leistungsdatum"]] = inv.service_date.strftime("%d%m%Y")
    return row


def build_file(
    settings: DatevSettings,
    date_from: date,
    date_to: date,
    title: str,
    entries: list[InvoiceEntry],
    now: datetime,
) -> tuple[bytes, int]:
    lines = [";".join(_header(settings, date_from, date_to, title, now))]
    lines.append(";".join(COLUMNS))
    count = 0
    for e in entries:
        for booking in e.bookings:
            lines.append(";".join(_row(e.invoice, e.customer, booking)))
            count += 1
    text = "\r\n".join(lines) + "\r\n"
    return text.encode("cp1252", errors="replace"), count


# ------------------------------------------------------------------------- Exportlauf


def create_run(
    db: Session, date_from: date, date_to: date, actor: uuid.UUID
) -> tuple[ErpFibuExport, list[InvoiceEntry]]:
    """Legt den Exportlauf an. Ruft der Aufrufer erst danach commit(), sind die Belege bis
    dahin gesperrt (PostgreSQL), so dass zwei gleichzeitige Läufe keinen Beleg doppelt nehmen."""
    settings = load_settings(db)
    if not settings.complete:
        raise FibuConflict("Bitte zuerst Berater- und Mandantennummer eintragen.")
    check_period(settings, date_from, date_to, core.today_berlin())
    entries = prepare(db, settings, date_from, date_to, lock=True)
    ready = [e for e in entries if not e.problems]
    if not ready:
        raise FibuConflict(
            "Im Zeitraum gibt es keine exportierbaren, noch nicht exportierten Belege."
        )
    number = core.next_number(db, "FE")
    now = datetime.now(UTC).astimezone(core.BERLIN)
    content, count = build_file(
        settings, date_from, date_to, f"Ausgangsrechnungen {number}", ready, now
    )
    run = ErpFibuExport(
        number=number,
        date_from=date_from,
        date_to=date_to,
        invoice_count=len(ready),
        row_count=count,
        balance=sum((e.balance for e in ready), ZERO),
        filename=f"EXTF_Buchungsstapel_{number}.csv",
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
        created_by=actor,
    )
    db.add(run)
    db.flush()
    for e in ready:
        e.invoice.fibu_export_id = run.id
    return run, entries


def revert_run(db: Session, run: ErpFibuExport) -> int:
    """Nimmt einen Lauf zurück: Die Belege werden wieder exportierbar, die Datei entfällt."""
    rows = list(db.execute(select(ErpInvoice).where(ErpInvoice.fibu_export_id == run.id)).scalars())
    for inv in rows:
        inv.fibu_export_id = None
    db.flush()
    db.delete(run)
    return len(rows)
