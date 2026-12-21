"""Ungültiger Basis-DN oder Gruppen-DN: verständliche Meldung statt Serverfehler (0.2.1).

Anlass: In einer Probeinstallation stand in LH_LDAP_BASE_DN der Domänenname statt eines DN.
Die Maske Verzeichnisdienst brach daraufhin mit „Serverfehler“ ab.
"""

import pytest
from ldap3.core.exceptions import LDAPInvalidDnError, LDAPSocketOpenError

from app.auth import directory as D
from app.core.config import Settings
from app.startpruefung import main as startpruefung

BASIS = {
    "ldap": "ad",
    "ldap_host": "ad01.beispiel.local",
    "ldap_bind_user": "vamireo@beispiel.local",
    "ldap_bind_password": "nur-im-test",
}


def _settings(**werte) -> Settings:  # noqa: ANN003
    return Settings(**{**BASIS, **werte})


@pytest.mark.parametrize(
    ("base_dn", "group"),
    [
        ("DC=beispiel,DC=local", "vamireo-erp-zugang"),
        ("DC=beispiel,DC=local", "CN=vamireo-erp-zugang,OU=Gruppen,DC=beispiel,DC=local"),
        ("OU=Lebenshilfe,DC=beispiel,DC=local", "CN=VAMIREO ERP,OU=Gruppen,DC=beispiel,DC=local"),
        ("DC=beispiel,DC=local", "VAMIREO ERP"),
    ],
)
def test_gueltige_namen_werden_angenommen(base_dn, group):
    s = _settings(ldap_base_dn=base_dn, ldap_group=group)
    assert s.ldap_base_dn == base_dn


@pytest.mark.parametrize(
    "base_dn",
    ["beispiel.local", '"DC=beispiel,DC=local"', "DC=beispiel, DC=local", "beispiel"],
)
def test_ungueltiger_basis_dn_wird_beim_start_abgelehnt(base_dn):
    with pytest.raises(ValueError, match="LH_LDAP_BASE_DN ist kein gültiger LDAP-Name"):
        _settings(ldap_base_dn=base_dn, ldap_group="vamireo-erp-zugang")


def test_ungueltiger_gruppen_dn_wird_beim_start_abgelehnt():
    with pytest.raises(ValueError, match="LH_LDAP_GROUP ist kein gültiger LDAP-Name") as err:
        _settings(ldap_base_dn="DC=beispiel,DC=local", ldap_group='"CN=vamireo-erp-zugang"')
    assert "LH_LDAP_BASE_DN" not in str(err.value)


def test_ohne_ad_wird_nichts_geprueft():
    assert Settings(ldap="disabled", ldap_base_dn="beispiel.local").ldap == "disabled"


def test_startpruefung_nennt_die_variable_und_die_richtige_form(monkeypatch, capsys):
    for name, wert in {
        "LH_LDAP": "ad",
        "LH_LDAP_HOST": "ad01.beispiel.local",
        "LH_LDAP_BIND_USER": "vamireo@beispiel.local",
        "LH_LDAP_BIND_PASSWORD": "geheim-nur-im-test",
        "LH_LDAP_BASE_DN": "beispiel.local",
        "LH_LDAP_GROUP": "vamireo-erp-zugang",
    }.items():
        monkeypatch.setenv(name, wert)
    assert startpruefung(["konfiguration"]) == 1
    err = capsys.readouterr().err
    assert "LH_LDAP_BASE_DN ist kein gültiger LDAP-Name (DN)" in err
    assert "DC=example,DC=org" in err
    assert "geheim-nur-im-test" not in err


class _Verbindung:
    """Nachgebildete ldap3-Verbindung, deren Suche scheitert."""

    def __init__(self, fehler: Exception) -> None:
        self.fehler = fehler
        self.entries: list = []
        self.unbound = False

    def search(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN201
        raise self.fehler

    def unbind(self) -> None:
        self.unbound = True


@pytest.mark.parametrize(
    ("fehler", "code"),
    [
        (LDAPInvalidDnError("attribute type not present"), "search"),
        (LDAPSocketOpenError("socket closed"), "unreachable"),
    ],
)
@pytest.mark.parametrize("gruppe", ["vamireo-erp-zugang", "CN=grp,OU=Gruppen,DC=beispiel,DC=local"])
def test_fehler_bei_der_suche_wird_zur_meldung(monkeypatch, caplog, fehler, code, gruppe):
    s = _settings(ldap_base_dn="DC=beispiel,DC=local", ldap_group=gruppe)
    real = D.LdapDirectory(s)
    conn = _Verbindung(fehler)
    monkeypatch.setattr(real, "_service", lambda: conn)
    for aufruf in (real.members, real.check, lambda: real.find("mmeyer")):
        with pytest.raises(D.DirectoryError) as err:
            aufruf()
        assert err.value.code == code
    assert conn.unbound is True
    # Im Log steht nur die Art des Fehlers, kein Anmeldename (SEC-003)
    assert "mmeyer" not in caplog.text


def test_meldung_fuer_die_suche_nennt_die_einstellungen():
    meldung = D.DirectoryError("search").reason
    assert "LH_LDAP_BASE_DN" in meldung and "LH_LDAP_GROUP" in meldung
    assert "DC=example,DC=org" in meldung
