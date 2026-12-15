"""Gemeinsame CSV-Bausteine: Kodierung, Trennzeichen, Spaltenüberschriften (CSV-001, CSV-006).
Den eigentlichen ERP-Import (auch führende Nullen, CSV-002) prüfen die ERP-Tests."""

import pytest

from app.stammdaten.csv_parser import decode, detect_delimiter, normalize_header


def test_utf8_with_and_without_bom():
    assert decode("Artikelnummer;Bezeichnung\n0815;Röstkaffee\n".encode()) == (
        "Artikelnummer;Bezeichnung\n0815;Röstkaffee\n",
        "utf-8",
        [],
    )
    text, encoding, warnings = decode("﻿Nummer\n0815\n".encode())
    assert text == "Nummer\n0815\n"
    assert (encoding, warnings) == ("utf-8", [])


def test_windows_1252_fallback_with_warning():
    text, encoding, warnings = decode("Bezeichnung\nRöstkaffee\n".encode("cp1252"))
    assert text == "Bezeichnung\nRöstkaffee\n"
    assert encoding == "windows-1252"
    assert len(warnings) == 1
    assert "Röstkaffee" not in warnings[0]  # keine Inhalte in Meldungen (SEC-003)


def test_binary_content_is_rejected():
    with pytest.raises(ValueError, match="Binärdaten"):
        decode(b"Nummer\x00\x01\n")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Nummer;Name;Preis", ";"),
        ("Nummer,Name,Preis", ","),
        ("Nummer\tName\tPreis", "\t"),
        ('"Meyer, Monika";Nummer;Name', ";"),
        ("Nummer", ";"),  # ohne Trennzeichen: Excel-Standard
        ("", ";"),
    ],
)
def test_detect_delimiter(line, expected):
    assert detect_delimiter(line) == expected


def test_normalize_header():
    assert normalize_header("﻿ Artikel-Nr. ") == "artikelnr"
    assert normalize_header("Straße") == "strasse"
    assert normalize_header("Größe (kg)") == "groessekg"
    assert normalize_header("Lieferanten-Artikelnummer") == "lieferantenartikelnummer"
    assert normalize_header("Kundennummer") != normalize_header("Kunde")
