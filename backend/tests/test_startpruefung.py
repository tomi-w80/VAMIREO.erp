"""Startprüfung (HL-507): verständliche Meldungen statt Traceback, ohne Geheimnisse."""

import pytest
from sqlalchemy.exc import OperationalError

from app import startpruefung as S


def test_gueltige_konfiguration_ist_in_ordnung(capsys):
    assert S.main(["konfiguration"]) == 0
    assert "Startprüfung in Ordnung" in capsys.readouterr().out


def test_unerlaubter_auswahlwert_nennt_variable_und_erlaubte_werte(monkeypatch, capsys):
    monkeypatch.setenv("LH_MAIL", "enable")
    monkeypatch.setenv("LH_LDAP", "enable")
    assert S.main(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_MAIL: „enable“ ist nicht erlaubt. Erlaubt: disabled, smtp oder memory." in err
    assert "LH_LDAP: „enable“ ist nicht erlaubt. Erlaubt: disabled oder ad." in err
    assert "Traceback" not in err and "pydantic" not in err


def test_pruefung_ueber_mehrere_werte_ohne_englischen_vorspann(monkeypatch, capsys):
    monkeypatch.setenv("LH_MAIL", "smtp")
    monkeypatch.setenv("LH_SMTP_HOST", "10.0.0.1")
    monkeypatch.setenv("LH_MAIL_FROM", "VAMIREO <vamireo.beispiel.de>")  # ohne @
    assert S.main(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_MAIL=smtp braucht LH_SMTP_HOST und LH_MAIL_FROM (Adresse)." in err
    assert "Value error" not in err


def test_zahl_und_schalter_werden_verstaendlich_gemeldet(monkeypatch, capsys):
    monkeypatch.setenv("LH_SMTP_PORT", "fuenfhundert")
    monkeypatch.setenv("LH_COOKIE_SECURE", "vielleicht")
    assert S.main(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_SMTP_PORT: ganze Zahl erwartet." in err
    assert "LH_COOKIE_SECURE: true oder false erwartet." in err
    assert "fuenfhundert" not in err and "vielleicht" not in err


def test_geheime_werte_erscheinen_nie_in_der_ausgabe(monkeypatch, capsys):
    monkeypatch.setenv("LH_SECRET_KEY", "Xq7geheim")  # zu kurz
    assert S.main(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_SECRET_KEY: mindestens 16 Zeichen." in err
    assert "Xq7geheim" not in err


def test_falscher_aufruf(capsys):
    assert S.main(["alles"]) == 64
    assert "Aufruf" in capsys.readouterr().err


def test_datenbank_erreichbar(capsys):
    assert S.main(["datenbank"]) == 0


def _engine_mit_fehler(monkeypatch, meldung: str) -> None:
    class Kaputt:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception(meldung))

        def dispose(self):
            pass

    monkeypatch.setattr("sqlalchemy.create_engine", lambda *_a, **_k: Kaputt())


def test_falsches_datenbankpasswort_wird_erklaert(monkeypatch, capsys):
    _engine_mit_fehler(
        monkeypatch,
        'connection to server at "172.30.73.4", port 5432 failed: FATAL:  password '
        'authentication failed for user "vamireo_erp"',
    )
    assert S.main(["datenbank"]) == 2
    err = capsys.readouterr().err
    assert "lehnt das Passwort aus .env ab (POSTGRES_PASSWORD)" in err
    assert "scripts/uninstall --alles" in err
    # keine Details aus der Fehlermeldung des Servers
    assert "172.30.73.4" not in err and "vamireo_erp" not in err


@pytest.mark.parametrize("meldung", ["connection refused", 'database "x" does not exist'])
def test_andere_datenbankfehler(monkeypatch, capsys, meldung):
    _engine_mit_fehler(monkeypatch, meldung)
    assert S.main(["datenbank"]) == 3
    assert "nicht erreichbar" in capsys.readouterr().err


def test_konfigurationsfehler_verhindert_datenbankpruefung(monkeypatch, capsys):
    monkeypatch.setenv("LH_MAIL", "enable")
    _engine_mit_fehler(monkeypatch, "password authentication failed")
    assert S.main(["konfiguration", "datenbank"]) == 1
    assert "POSTGRES_PASSWORD" not in capsys.readouterr().err
