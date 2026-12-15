"""Dienstprinzipal der Windows-Anmeldung wird beim Start geprüft (0.2.2, TA-SSO19).

Anlass: In einer Probeinstallation stand in .env der Variablenname doppelt
(LH_KERBEROS_SERVICE_PRINCIPAL=LH_KERBEROS_SERVICE_PRINCIPAL=HTTP/…). Das fiel erst beim
Selbsttest auf („steht nicht in der Keytab“).
"""

import pytest

from app.core.config import Settings
from app.startpruefung import main as startpruefung


@pytest.mark.parametrize(
    "wert",
    [
        "",
        "HTTP/erp.beispiel.org@BEISPIEL.LOCAL",
        "HTTP/erp-test.beispiel.org@BEISPIEL.LOCAL",
        "HTTP/doku.test@VAMIREO.TEST",
        "  HTTP/erp.beispiel.org@BEISPIEL.LOCAL  ",
    ],
)
def test_gueltiger_oder_leerer_prinzipal_wird_angenommen(wert):
    assert Settings(kerberos_service_principal=wert).kerberos_service_principal == wert


@pytest.mark.parametrize(
    "wert",
    [
        "LH_KERBEROS_SERVICE_PRINCIPAL=HTTP/erp.beispiel.org@BEISPIEL.LOCAL",
        '"HTTP/erp.beispiel.org@BEISPIEL.LOCAL"',
        "HTTP/erp.beispiel.org@REALM X",
        "HTTP/erp.beispiel.org",
        "erp.beispiel.org@BEISPIEL.LOCAL",
        "HOST/erp.beispiel.org@BEISPIEL.LOCAL",
        "HTTP/<Hostname>@<BEREICH>",
    ],
)
def test_ungueltiger_prinzipal_wird_beim_start_abgelehnt(wert):
    with pytest.raises(ValueError, match="LH_KERBEROS_SERVICE_PRINCIPAL hat nicht die Form"):
        Settings(kerberos_service_principal=wert)


def test_startpruefung_nennt_variable_und_form(monkeypatch, capsys):
    monkeypatch.setenv(
        "LH_KERBEROS_SERVICE_PRINCIPAL",
        "LH_KERBEROS_SERVICE_PRINCIPAL=HTTP/erp.beispiel.org@BEISPIEL.LOCAL",
    )
    assert startpruefung(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_KERBEROS_SERVICE_PRINCIPAL hat nicht die Form HTTP/<Hostname>@<BEREICH>" in err


def test_startpruefung_mit_gueltigem_prinzipal_ist_in_ordnung(monkeypatch):
    monkeypatch.setenv("LH_KERBEROS_SERVICE_PRINCIPAL", "HTTP/erp.beispiel.org@BEISPIEL.LOCAL")
    assert startpruefung(["konfiguration"]) == 0
