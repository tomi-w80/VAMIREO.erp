"""Startprüfung: Konfiguration und Datenbankzugang verständlich prüfen (HL-507).

    python -m app.startpruefung konfiguration   # Werte aus .env (Umgebungsvariablen LH_*)
    python -m app.startpruefung datenbank       # Anmeldung an der Datenbank

Läuft beim Start des Containers (``docker-entrypoint.sh``) und in ``scripts/install`` und
``scripts/update`` vor dem Start der Dienste. Statt eines Tracebacks gibt es eine deutsche Meldung
je Fehler. Eingegebene Werte erscheinen nur bei Auswahlfeldern (z. B. ``LH_MAIL``), nie bei
Passwörtern, Schlüsseln oder Adressen mit Zugangsdaten (SEC-003).

Rückgabewerte: 0 in Ordnung, 1 Konfiguration fehlerhaft, 2 Datenbank-Passwort passt nicht,
3 Datenbank nicht erreichbar, 64 falscher Aufruf.
"""

from __future__ import annotations

import sys

from pydantic import ValidationError

from app.core.config import Settings

PASSWORT_PASST_NICHT = (
    "Die Datenbank lehnt das Passwort aus .env ab (POSTGRES_PASSWORD). Die Datenbank behält das "
    "Passwort, mit dem sie beim ersten Start angelegt wurde – .env wurde seitdem neu erzeugt oder "
    "geändert. Lösung: das frühere POSTGRES_PASSWORD wieder in .env eintragen. Nur bei einer "
    "Probeinstallation ohne Daten: mit 'scripts/uninstall --alles' Datenbank und Dateien löschen "
    "und mit 'scripts/install' neu beginnen."
)
NICHT_ERREICHBAR = (
    "Die Datenbank ist nicht erreichbar oder hat die Anmeldung abgelehnt. Läuft der Dienst 'db' "
    "(docker compose ps) und stimmen POSTGRES_USER und POSTGRES_DB in .env?"
)


def _variable(loc: tuple) -> str:
    """Name der Umgebungsvariablen zu einem Feld, z. B. ``mail`` → ``LH_MAIL``."""
    return "LH_" + str(loc[0]).upper() if loc else ""


def _erlaubt(expected: str) -> str:
    """Pydantics „'a', 'b' or 'c'“ als „a, b oder c“."""
    return expected.replace("'", "").replace(" or ", " oder ")


def _meldung(fehler: dict) -> str:
    art = fehler.get("type", "")
    ctx = fehler.get("ctx") or {}
    name = _variable(tuple(fehler.get("loc") or ()))
    if not name:
        # Prüfungen über mehrere Werte formulieren ihre Meldung selbst auf Deutsch
        text = str(fehler.get("msg", ""))
        return text.removeprefix("Value error, ")
    if art == "literal_error":
        # Auswahlfelder sind nie geheim – der falsche Wert hilft bei der Fehlersuche
        wert = str(fehler.get("input", ""))[:40]
        erlaubt = _erlaubt(str(ctx.get("expected", "")))
        return f"{name}: „{wert}“ ist nicht erlaubt. Erlaubt: {erlaubt}."
    beschreibung = {
        "int_parsing": "ganze Zahl erwartet",
        "bool_parsing": "true oder false erwartet",
        "greater_than_equal": f"mindestens {ctx.get('ge')}",
        "less_than_equal": f"höchstens {ctx.get('le')}",
        "string_too_short": f"mindestens {ctx.get('min_length')} Zeichen",
    }.get(art, "ungültiger Wert")
    return f"{name}: {beschreibung}."


def konfiguration_fehler() -> list[str]:
    """Alle Fehler der Konfiguration als verständliche Sätze; leer = in Ordnung."""
    try:
        Settings()
    except ValidationError as exc:
        return [_meldung(f) for f in exc.errors(include_url=False)]
    return []


def datenbank_fehler() -> tuple[int, str] | None:
    """Anmeldung an der Datenbank prüfen; None = in Ordnung, sonst (Rückgabewert, Meldung)."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    engine = create_engine(Settings().database_url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:
        # Nur die Art des Fehlers auswerten – Details (Adresse, Benutzer) nicht ausgeben
        if "password authentication failed" in str(exc.orig or exc):
            return 2, PASSWORT_PASST_NICHT
        return 3, NICHT_ERREICHBAR
    finally:
        engine.dispose()
    return None


def main(argv: list[str] | None = None) -> int:
    schritte = (sys.argv[1:] if argv is None else argv) or ["konfiguration"]
    if any(s not in ("konfiguration", "datenbank") for s in schritte):
        print("Aufruf: python -m app.startpruefung [konfiguration] [datenbank]", file=sys.stderr)
        return 64
    if "konfiguration" in schritte:
        fehler = konfiguration_fehler()
        if fehler:
            kopf = "Die Konfiguration ist fehlerhaft – VAMIREO.erp startet so nicht:"
            print(kopf, file=sys.stderr)
            for f in fehler:
                print(f"  - {f}", file=sys.stderr)
            print("Werte in .env korrigieren; Erläuterungen in .env.example.", file=sys.stderr)
            return 1
    if "datenbank" in schritte:
        ergebnis = datenbank_fehler()
        if ergebnis:
            code, meldung = ergebnis
            print(meldung, file=sys.stderr)
            return code
    print("Startprüfung in Ordnung: " + ", ".join(schritte) + ".")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
