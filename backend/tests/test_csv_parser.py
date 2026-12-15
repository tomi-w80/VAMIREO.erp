"""CSV-Einlesen ohne Datenbank (CSV-001, CSV-002, CSV-006; AT-05, AT-08)."""

from datetime import date

from app.stammdaten.csv_parser import parse_csv

HEADER = "Kundennummer;Vorname;Nachname;Geburtsdatum;Geburtsort;Eintrittsdatum\n"
TODAY = date(2026, 11, 9)


def parse(text: str, **kwargs):
    return parse_csv(text.encode("utf-8"), today=TODAY, **kwargs)


def test_at05_leading_zeros_stay_text():
    result = parse(HEADER + "00815;Monika;Meyer;14.03.1985;Quedlinburg;01.08.2010\n")
    assert not result.file_errors
    row = result.rows[0]
    assert row.customer_number == "00815"
    assert row.values["birth_date"] == date(1985, 3, 14)
    assert row.errors == []


def test_comma_delimiter_and_bom_are_detected():
    text = "﻿Kundennummer,Vorname,Nachname,Geburtsdatum,Geburtsort,Eintrittsdatum\n"
    text += '0815,Monika,"Meyer, geb. Schulz",14.03.1985,,\n'
    result = parse(text)
    assert result.delimiter == ","
    assert result.rows[0].values["last_name"] == "Meyer, geb. Schulz"
    assert result.rows[0].values["birth_place"] is None


def test_windows_1252_fallback_with_warning():
    content = (HEADER + "0815;Jürgen;Müller;;;\n").encode("cp1252")
    result = parse_csv(content, today=TODAY)
    assert result.encoding == "windows-1252"
    assert result.rows[0].values["first_name"] == "Jürgen"
    assert any("Windows-1252" in w for w in result.file_warnings)


def test_alternative_date_format():
    text = HEADER + "0815;Monika;Meyer;1985-03-14;;2010-08-01\n"
    assert parse(text, date_format="JJJJ-MM-TT").rows[0].values["entry_date"] == date(2010, 8, 1)
    assert parse(text).rows[0].errors  # falsches Format gewählt → Fehler


def test_invalid_and_implausible_dates():
    text = HEADER + (
        "1;A;B;31.02.1990;;\n"  # gibt es nicht
        "2;A;B;01.02.90;;\n"  # zweistelliges Jahr
        "3;A;B;01.01.2030;;\n"  # Zukunft
        "4;A;B;01.01.1990;;01.01.1980\n"  # Eintritt vor Geburt → nur Warnung
    )
    rows = parse(text).rows
    assert rows[0].errors and rows[1].errors and rows[2].errors
    assert rows[3].errors == [] and rows[3].warnings


def test_error_messages_contain_no_values():
    """SEC-003: Meldungen bleiben im Protokoll – deshalb ohne personenbezogene Werte."""
    rows = parse(HEADER + "0815;=SUMME(A1);Meyer;31.02.1985;;\n").rows
    text = " ".join(rows[0].errors)
    assert "SUMME" not in text and "31.02" not in text


def test_at08_duplicates_in_file_mark_all_occurrences():
    text = HEADER + "0815;A;B;;;\n0816;C;D;;;\n0815;E;F;;;\n"
    rows = parse(text).rows
    assert [bool(r.errors) for r in rows] == [True, False, True]
    assert "Dublette" in rows[0].errors[0]


def test_customer_number_validation():
    text = HEADER + ";A;B;;;\n-12;A;B;;;\n8,15E+02;A;B;;;\n"
    rows = parse(text).rows
    assert all(r.errors for r in rows)


def test_formula_and_control_characters_rejected():
    rows = parse(HEADER + "1;=HYPERLINK(1);B;;;\n2;A;B\x07;;;\n3;@A;B;;;\n").rows
    assert all(r.errors for r in rows)


def test_missing_duplicate_and_unknown_columns():
    missing = parse("Kundennummer;Vorname\n1;A\n")
    assert missing.file_errors and "Nachname" in missing.file_errors[0]
    doubled = parse("Kundennummer;Kundennr;Vorname;Nachname;Geburtsdatum;Geburtsort;Eintritt\n")
    assert any("doppelt" in e for e in doubled.file_errors)
    extra = parse(HEADER.strip() + ";Bemerkung\n1;A;B;;;;x\n")
    assert not extra.file_errors
    assert any("Bemerkung" in w for w in extra.file_warnings)
    assert extra.column_mapping["Bemerkung"] == ""


def test_wrong_column_count_and_blank_lines():
    rows = parse(HEADER + "\n1;A;B;;;\n2;A\n;;;;;\n").rows
    assert len(rows) == 2
    assert rows[0].line == 3 and not rows[0].errors
    assert "Spaltenanzahl" in rows[1].errors[0]


def test_limits_and_binary_content():
    text = HEADER + "".join(f"{i};A;B;;;\n" for i in range(5))
    assert parse(text, max_rows=3).file_errors
    assert parse_csv(b"\x89PNG\x00\x00", today=TODAY).file_errors
    assert parse("").file_errors
    assert parse(HEADER).file_errors  # keine Datenzeilen


def test_several_unknown_columns_are_not_duplicates():
    result = parse(HEADER.strip() + ";Fachbereich;Status\n1;A;B;;;;x;y\n")
    assert not result.file_errors
    assert len(result.file_warnings) == 2
