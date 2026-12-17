"""Gemeinsame Prüfregeln für Eingaben in VAMIREO.erp (Formulare und CSV-Import)."""

import re
from decimal import Decimal, InvalidOperation

NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,49}$")
NUMBER_HINT = "erlaubt: Buchstaben, Ziffern, . _ / - (höchstens 50 Zeichen)"
FORMULA_PREFIXES = ("=", "+", "@")


def clean_text(value: str | None) -> str | None:
    """Leerzeichen entfernen, leer = None; keine Formeln (Tabellenkalkulation, CSV-009)."""
    if value is None:
        return None
    value = value.strip()
    if value.startswith(FORMULA_PREFIXES):
        raise ValueError("Darf nicht mit = + oder @ beginnen.")
    return value or None


def parse_decimal(raw: str) -> Decimal:
    """Deutsche und internationale Schreibweise: 1.234,5 · 1234,5 · 1234.5"""
    text = raw.strip().replace(" ", "").replace(" ", "")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError("keine gültige Zahl") from None
    if not value.is_finite():
        raise ValueError("keine gültige Zahl")
    return value


#: Leitweg-ID (KoSIT 2.0.2): Grobadressierung (2–12 Ziffern), optional Feinadressierung
#: (bis 30 Zeichen A–Z/0–9) und Prüfziffer (2 Ziffern) – höchstens 46 Zeichen
LEITWEG_RE = re.compile(r"^[0-9]{2,12}(-[0-9A-Z]{1,30})?-[0-9]{2}$")


def clean_leitweg_id(value: str | None) -> str | None:
    """Leitweg-ID prüfen (Aufbau und Prüfziffer nach ISO 7064 Mod 97-10); Kleinbuchstaben → groß."""
    value = clean_text(value)
    if value is None:
        return None
    value = value.upper()
    if len(value) > 46 or not LEITWEG_RE.match(value):
        raise ValueError("Leitweg-ID im Format 991-12345-67 angeben (Ziffern, Bindestriche).")
    digits = "".join(str(int(char, 36)) for char in value.replace("-", ""))
    if int(digits) % 97 != 1:
        raise ValueError("Die Prüfziffer der Leitweg-ID stimmt nicht.")
    return value


#: Debitorenkonto in der Fibu (Nr. 86): nur Ziffern, ohne führende Null, höchstens 9 Stellen
DEBTOR_RE = re.compile(r"^[1-9][0-9]{3,8}$")


def clean_debtor_account(value: str | None) -> str | None:
    """Debitorenkonto als Text (führende Leerzeichen weg); leer bedeutet „nicht gesetzt“."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if not DEBTOR_RE.match(value):
        raise ValueError("Debitorenkonto: nur Ziffern, 4 bis 9 Stellen, nicht mit 0 beginnend.")
    return value
