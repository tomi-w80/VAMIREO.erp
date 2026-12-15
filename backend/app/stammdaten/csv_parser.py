"""CSV-Einlesen und Zeilenprüfung (CSV-001, CSV-002, CSV-006). Reine Funktionen ohne Datenbank.

Wichtig: Alle Werte bleiben Text, bis sie bewusst umgewandelt werden. Kundennummern werden
NIE in Zahlen umgewandelt – `0815` bleibt `0815` (CSV-002).

Fehlermeldungen enthalten bewusst keine Feldinhalte, weil sie dauerhaft im Importprotokoll
stehen; die Inhalte selbst werden nach dem Import gelöscht (SEC-003, CSV-008).
"""

import csv
import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

DATE_FORMATS: dict[str, str] = {
    "TT.MM.JJJJ": "%d.%m.%Y",
    "JJJJ-MM-TT": "%Y-%m-%d",
    "TT/MM/JJJJ": "%d/%m/%Y",
}
DELIMITERS: dict[str, str] = {";": "Semikolon", ",": "Komma", "\t": "Tabulator"}

# Spaltenüberschrift (normalisiert) → internes Feld
COLUMN_ALIASES: dict[str, str] = {
    "kundennummer": "customer_number",
    "kundennr": "customer_number",
    "kdnr": "customer_number",
    "vorname": "first_name",
    "nachname": "last_name",
    "familienname": "last_name",
    "geburtsdatum": "birth_date",
    "geburtsort": "birth_place",
    "eintrittsdatum": "entry_date",
    "eintritt": "entry_date",
    # Erweiterter Klientenstamm (Nr. 38) – freiwillige Spalten
    "anrede": "salutation",
    "strasse": "street",
    "hausnummer": "house_number",
    "hausnr": "house_number",
    "plz": "postal_code",
    "postleitzahl": "postal_code",
    "ort": "city",
    "wohnort": "city",
    "ortsteil": "district",
    "vertragsbeginn": "contract_start",
    "personalnummer": "personnel_number",
    "personalnr": "personnel_number",
}
REQUIRED_COLUMNS: tuple[str, ...] = (
    "customer_number",
    "first_name",
    "last_name",
    "birth_date",
    "birth_place",
    "entry_date",
)
#: Freiwillige Spalten: fehlt eine, bleibt das Feld bei allen Klienten unberührt
OPTIONAL_COLUMNS: tuple[str, ...] = (
    "salutation",
    "street",
    "house_number",
    "postal_code",
    "city",
    "district",
    "contract_start",
    "personnel_number",
)
TEXT_FIELDS: tuple[str, ...] = (
    "first_name",
    "last_name",
    "birth_place",
    "salutation",
    "street",
    "house_number",
    "postal_code",
    "city",
    "district",
    "personnel_number",
)
DATE_FIELDS: tuple[str, ...] = ("birth_date", "entry_date", "contract_start")
#: Höchstlängen abweichend von MAX_TEXT (wie in der Datenbank)
MAX_LENGTHS: dict[str, int] = {
    "salutation": 30,
    "house_number": 20,
    "postal_code": 10,
    "personnel_number": 50,
}
LABELS = {
    "customer_number": "Kundennummer",
    "first_name": "Vorname",
    "last_name": "Nachname",
    "birth_date": "Geburtsdatum",
    "birth_place": "Geburtsort",
    "entry_date": "Eintrittsdatum",
    "salutation": "Anrede",
    "street": "Straße",
    "house_number": "Hausnummer",
    "postal_code": "PLZ",
    "city": "Ort",
    "district": "Ortsteil",
    "contract_start": "Vertragsbeginn",
    "personnel_number": "Personalnummer",
}

CUSTOMER_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,49}$")
MAX_TEXT = 100
# Zeichen, mit denen Tabellenkalkulationen Formeln beginnen (vgl. CSV-009)
FORMULA_PREFIXES = ("=", "+", "@")


@dataclass
class ParsedRow:
    line: int
    customer_number: str | None
    values: dict[str, Any]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    encoding: str = "utf-8"
    delimiter: str = ";"
    column_mapping: dict[str, str] = field(default_factory=dict)
    rows: list[ParsedRow] = field(default_factory=list)
    file_errors: list[str] = field(default_factory=list)
    file_warnings: list[str] = field(default_factory=list)


def normalize_header(header: str) -> str:
    text = header.strip().lstrip("﻿").lower()
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", text)


def decode(content: bytes) -> tuple[str, str, list[str]]:
    """UTF-8 (mit/ohne BOM) bevorzugt; Windows-1252 als Rückfall für ältere Excel-Exporte."""
    if b"\x00" in content:
        raise ValueError("Die Datei enthält Binärdaten und ist keine CSV-Textdatei.")
    try:
        return content.decode("utf-8-sig"), "utf-8", []
    except UnicodeDecodeError:
        return (
            content.decode("cp1252", errors="replace"),
            "windows-1252",
            [
                "Die Datei ist nicht UTF-8-kodiert und wurde als Windows-1252 gelesen. "
                "Bitte Umlaute in der Vorschau prüfen."
            ],
        )


def detect_delimiter(first_line: str) -> str:
    counts = {d: first_line.count(d) for d in DELIMITERS}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ";"


def _parse_date(raw: str, fmt: str, label: str, errors: list[str]) -> date | None:
    try:
        value = datetime.strptime(raw, fmt).date()  # noqa: DTZ007 – reines Kalenderdatum
    except ValueError:
        errors.append(f"{label}: ungültiges Datum oder falsches Format.")
        return None
    if value.year < 1900:
        errors.append(f"{label}: Jahr vor 1900 – bitte vierstellige Jahreszahl verwenden.")
        return None
    return value


def _check_row(line: int, cells: dict[str, str], date_format: str, today: date) -> ParsedRow:
    errors: list[str] = []
    warnings: list[str] = []
    values: dict[str, Any] = {}

    raw_number = cells.get("customer_number", "").strip()
    customer_number: str | None = None
    if not raw_number:
        errors.append("Kundennummer fehlt.")
    elif not CUSTOMER_NUMBER_RE.match(raw_number):
        errors.append(
            "Kundennummer enthält unzulässige Zeichen (erlaubt: Buchstaben, Ziffern, . _ / -)."
        )
    else:
        customer_number = raw_number

    for name in TEXT_FIELDS:
        if name not in cells:
            continue  # Spalte fehlt in der Datei: Feld bleibt unberührt (auch im Leeren-Modus)
        raw = cells[name].strip()
        if not raw:
            values[name] = None
            continue
        limit = MAX_LENGTHS.get(name, MAX_TEXT)
        if len(raw) > limit:
            errors.append(f"{LABELS[name]}: länger als {limit} Zeichen.")
        elif any(unicodedata.category(ch).startswith("C") for ch in raw):
            errors.append(f"{LABELS[name]}: enthält Steuerzeichen.")
        elif raw.startswith(FORMULA_PREFIXES):
            errors.append(f"{LABELS[name]}: darf nicht mit = + oder @ beginnen.")
        else:
            values[name] = raw

    fmt = DATE_FORMATS[date_format]
    for name in DATE_FIELDS:
        if name not in cells:
            continue
        raw = cells[name].strip()
        values[name] = _parse_date(raw, fmt, LABELS[name], errors) if raw else None

    birth, entry = values.get("birth_date"), values.get("entry_date")
    if birth and birth > today:
        errors.append("Geburtsdatum liegt in der Zukunft.")
    if birth and entry and entry < birth:
        warnings.append("Eintrittsdatum liegt vor dem Geburtsdatum.")

    return ParsedRow(line, customer_number, values, errors, warnings)


def parse_csv(
    content: bytes,
    *,
    delimiter: str | None = None,
    date_format: str = "TT.MM.JJJJ",
    max_rows: int = 20000,
    today: date | None = None,
) -> ParseResult:
    result = ParseResult()
    today = today or date.today()  # noqa: DTZ011 – Kalenderdatum genügt
    if date_format not in DATE_FORMATS:
        result.file_errors.append("Unbekanntes Datumsformat.")
        return result

    try:
        text, result.encoding, warnings = decode(content)
    except ValueError as exc:
        result.file_errors.append(str(exc))
        return result
    result.file_warnings.extend(warnings)

    first_line = text.split("\n", 1)[0]
    if delimiter is not None and delimiter not in DELIMITERS:
        result.file_errors.append("Unbekanntes Trennzeichen.")
        return result
    result.delimiter = delimiter or detect_delimiter(first_line)

    reader = csv.reader(io.StringIO(text, newline=""), delimiter=result.delimiter)
    try:
        header = next(reader)
    except StopIteration:
        result.file_errors.append("Die Datei ist leer.")
        return result
    except csv.Error:
        result.file_errors.append("Die Kopfzeile konnte nicht gelesen werden.")
        return result

    # Spaltenzuordnung (CSV-005: transparent in der Vorschau)
    fields: list[str | None] = []
    for raw in header:
        target = COLUMN_ALIASES.get(normalize_header(raw))
        if target is not None and target in fields:
            result.file_errors.append(f"Spalte „{raw.strip()}“ ist doppelt vorhanden.")
        fields.append(target)
        result.column_mapping[raw.strip() or "(leer)"] = target or ""
        if target is None and raw.strip():
            result.file_warnings.append(f"Spalte „{raw.strip()}“ ist unbekannt und wird ignoriert.")
    missing = [LABELS[c] for c in REQUIRED_COLUMNS if c not in fields]
    if missing:
        result.file_errors.append("Pflichtspalten fehlen: " + ", ".join(missing) + ".")
    if result.file_errors:
        return result

    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue  # Leerzeilen überspringen
            line = reader.line_num
            if len(result.rows) >= max_rows:
                result.file_errors.append(
                    f"Die Datei enthält mehr als {max_rows} Datenzeilen (konfigurierte Grenze)."
                )
                return result
            if len(cells) != len(fields):
                result.rows.append(
                    ParsedRow(
                        line,
                        None,
                        {},
                        [
                            f"Spaltenanzahl ({len(cells)}) passt nicht zur Kopfzeile "
                            f"({len(fields)})."
                        ],
                    )
                )
                continue
            mapped = {f: c for f, c in zip(fields, cells, strict=True) if f}
            result.rows.append(_check_row(line, mapped, date_format, today))
    except csv.Error:
        result.file_errors.append(
            f"Die Datei ist ab Zeile {reader.line_num} nicht lesbar "
            "(z. B. offenes Anführungszeichen)."
        )
        return result

    if not result.rows:
        result.file_errors.append("Die Datei enthält keine Datenzeilen.")

    # Dubletten innerhalb der Datei: alle Vorkommen sind fehlerhaft (CSV-006)
    counts = Counter(r.customer_number for r in result.rows if r.customer_number)
    for row in result.rows:
        if row.customer_number and counts[row.customer_number] > 1:
            row.errors.append("Kundennummer kommt in der Datei mehrfach vor (Dublette).")
    return result
