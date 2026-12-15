"""Gemeinsame Bausteine zum Einlesen von CSV-Dateien (CSV-001, CSV-006). Reine Funktionen ohne
Datenbank; den ERP-Import selbst enthält ``app.erp.csv_import``.

Wichtig: Alle Werte bleiben Text, bis sie bewusst umgewandelt werden. Kunden- und Artikelnummern
werden NIE in Zahlen umgewandelt – `0815` bleibt `0815` (CSV-002).
"""

import re
import unicodedata

DELIMITERS: dict[str, str] = {";": "Semikolon", ",": "Komma", "\t": "Tabulator"}


def normalize_header(header: str) -> str:
    """Überschrift vergleichbar machen: ohne BOM, klein, Umlaute ausgeschrieben, nur a–z und 0–9."""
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
    """Häufigstes Trennzeichen der ersten Zeile; ohne Treffer Semikolon (Excel-Standard)."""
    counts = {d: first_line.count(d) for d in DELIMITERS}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ";"
