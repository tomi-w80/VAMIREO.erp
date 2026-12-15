"""Anmeldung über das Active Directory der Einrichtung (AUTH-004, AUTH-006, AUTH-007, ADR 0011).

- Suche mit einem Dienstkonto, das nur lesen darf; danach prüft das AD selbst das Passwort
  (Bind als die Person). VAMIREO speichert keine AD-Passwörter.
- Zugang nur für Mitglieder der VAMIREO-Gruppe (auch über Untergruppen) mit aktivem Konto.
- Zuordnung über die feste Kennung objectGUID, nicht über Namen (MA-001).
- Verbindung nur verschlüsselt mit geprüftem Zertifikat; VAMIREO ändert nichts im AD.
- Keine Passwörter oder Verzeichnisinhalte in Logs (SEC-003).
"""

import logging
import ssl
import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

#: AD: Mitgliedschaft auch über verschachtelte Gruppen (LDAP_MATCHING_RULE_IN_CHAIN)
IN_CHAIN = "1.2.840.113556.1.4.1941"
#: AD: Bit-Vergleich für userAccountControl (2 = Konto deaktiviert)
BIT_AND = "1.2.840.113556.1.4.803"
ATTRIBUTES = ["objectGUID", "sAMAccountName", "userPrincipalName", "displayName", "mail"]
MAX_MEMBERS = 5000


#: Verständliche Gründe für den Verbindungstest (keine technischen Details nach außen)
REASONS = {
    "tls_cert": "Das Zertifikat des Domänencontrollers wird nicht anerkannt. LH_LDAP_CA_FILE und "
    "den Namen im Zertifikat (LH_LDAP_HOST bzw. LH_LDAP_TLS_NAME) prüfen.",
    "tls": "Verschlüsselte Verbindung nicht möglich. Ist LDAPS (Port 636) am Domänencontroller "
    "eingeschaltet?",
    "unreachable": "Der Domänencontroller ist nicht erreichbar (Name, Port, Firewall prüfen).",
    "service_bind": "Das Dienstkonto wurde abgelehnt (LH_LDAP_BIND_USER/-PASSWORD prüfen).",
    "group": "Die VAMIREO-Gruppe wurde im Verzeichnis nicht eindeutig gefunden (LH_LDAP_GROUP, "
    "LH_LDAP_BASE_DN prüfen).",
    "ca_file": "Die Zertifikatsdatei (LH_LDAP_CA_FILE) wurde nicht gefunden oder ist nicht "
    "lesbar. Liegt sie im Ordner certs/ der Installation und ist in .env der Pfad im Container "
    "eingetragen (/etc/vamireo/certs/<Datei>)?",
    "search": "Die Suche im Verzeichnis ist fehlgeschlagen. LH_LDAP_BASE_DN und LH_LDAP_GROUP "
    "prüfen: erwartet wird die Form DC=example,DC=org bzw. CN=Gruppe,OU=Gruppen,DC=example,DC=org.",
    "ldap": "Das Verzeichnis hat die Anfrage abgelehnt.",
}


class DirectoryError(Exception):
    """Verzeichnis nicht erreichbar oder falsch eingerichtet (keine Details nach außen)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code if code in REASONS else "ldap"

    @property
    def reason(self) -> str:
        return REASONS[self.code]


def _classify(exc: Exception) -> str:
    text = str(exc).lower()
    if "certificate" in text or "hostname" in text:
        return "tls_cert"
    if "ssl" in text or "tls" in text:
        return "tls"
    name = type(exc).__name__
    if "Socket" in name or "Timeout" in name or "Session" in name:
        return "unreachable"
    return "ldap"


@dataclass(frozen=True)
class DirectoryUser:
    guid: str
    login: str  # sAMAccountName, kleingeschrieben
    display_name: str
    email: str | None
    dn: str


class Directory(Protocol):
    def authenticate(self, login: str, password: str) -> DirectoryUser | None: ...

    def lookup(self, guid: str) -> DirectoryUser | None: ...

    def find(self, login: str) -> DirectoryUser | None: ...

    def members(self) -> list[DirectoryUser]: ...

    def check(self) -> dict: ...


def normalize_login(raw: str) -> str:
    """`mmeyer`, `mmeyer@firma.local` oder `FIRMA\\mmeyer` → `mmeyer`."""
    login = raw.strip().lower()
    if "\\" in login:
        login = login.rsplit("\\", 1)[1]
    if "@" in login:
        login = login.split("@", 1)[0]
    return login


def guid_text(raw: bytes | str) -> str:
    """objectGUID als Text (Byte-Reihenfolge wie in Windows angezeigt)."""
    if isinstance(raw, bytes):
        return str(uuid.UUID(bytes_le=raw))
    return str(uuid.UUID(raw.strip("{}")))


def guid_filter(guid: str) -> str:
    """objectGUID als LDAP-Filterwert (\\xx je Byte)."""
    return "".join(f"\\{b:02x}" for b in uuid.UUID(guid).bytes_le)


class LdapDirectory:
    """Echte Anbindung mit ldap3."""

    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self._group_dn: str | None = None

    # ----------------------------------------------------------- Verbindung

    def _server(self):  # noqa: ANN202
        from ldap3 import Server, Tls

        tls = Tls(
            validate=ssl.CERT_REQUIRED,
            ca_certs_file=self.s.ldap_ca_file or None,
            valid_names=[self.s.ldap_tls_name or self.s.ldap_host],
            sni=self.s.ldap_tls_name or self.s.ldap_host,
        )
        return Server(
            self.s.ldap_host,
            port=self.s.ldap_port,
            use_ssl=self.s.ldap_security == "ldaps",
            tls=tls,
            connect_timeout=self.s.ldap_timeout_s,
            get_info=None,
        )

    def _connect(self, user: str, password: str):  # noqa: ANN202
        """Verbindung herstellen und anmelden; None = Anmeldung abgelehnt."""
        from ldap3 import Connection
        from ldap3.core.exceptions import LDAPBindError, LDAPException, LDAPSSLConfigurationError

        try:
            server = self._server()
        except LDAPSSLConfigurationError:
            log.warning("Zertifikatsdatei für das Verzeichnis nicht gefunden oder nicht lesbar.")
            raise DirectoryError("ca_file") from None
        conn = Connection(
            server,
            user=user,
            password=password,
            receive_timeout=self.s.ldap_timeout_s,
            raise_exceptions=True,
            read_only=True,
            auto_referrals=False,
        )
        try:
            conn.open()
            if self.s.ldap_security == "starttls":
                conn.start_tls()
            conn.bind()
        except LDAPBindError:
            return None
        except (LDAPException, OSError) as exc:
            # Nur die Art des Fehlers protokollieren, keine Namen oder Passwörter
            code = _classify(exc)
            log.warning("Verzeichnis nicht erreichbar: %s (%s)", code, type(exc).__name__)
            raise DirectoryError(code) from None
        return conn

    def _service(self):  # noqa: ANN202
        conn = self._connect(self.s.ldap_bind_user, self.s.ldap_bind_password)
        if conn is None:
            log.warning("Dienstkonto für das Verzeichnis wurde abgelehnt.")
            raise DirectoryError("service_bind")
        return conn

    def _group(self, conn) -> str:  # noqa: ANN001
        if self._group_dn:
            return self._group_dn
        from ldap3.utils.conv import escape_filter_chars

        group = self.s.ldap_group.strip()
        if "=" in group:
            self._group_dn = group
            return group
        self._query(
            conn,
            f"(&(objectClass=group)(cn={escape_filter_chars(group)}))",
            attributes=["distinguishedName"],
            size_limit=2,
        )
        if len(conn.entries) != 1:
            log.warning("Gruppe für VAMIREO im Verzeichnis nicht eindeutig gefunden.")
            raise DirectoryError("group")
        self._group_dn = conn.entries[0].entry_dn
        return self._group_dn

    def _filter(self, conn, extra: str) -> str:  # noqa: ANN001
        from ldap3.utils.conv import escape_filter_chars

        group = escape_filter_chars(self._group(conn))
        return (
            "(&(objectCategory=person)(objectClass=user)"
            f"(!(userAccountControl:{BIT_AND}:=2))"
            f"(memberOf:{IN_CHAIN}:={group}){extra})"
        )

    @staticmethod
    def _user(entry) -> DirectoryUser:  # noqa: ANN001
        def value(name: str) -> str | None:
            raw = entry[name].value if name in entry else None
            return str(raw).strip() if raw else None

        login = (value("sAMAccountName") or "").lower()
        return DirectoryUser(
            guid=guid_text(entry["objectGUID"].raw_values[0]),
            login=login,
            display_name=value("displayName") or login,
            email=value("mail"),
            dn=entry.entry_dn,
        )

    def _query(self, conn, search_filter: str, **kwargs) -> None:  # noqa: ANN001, ANN003
        """Suche unter LH_LDAP_BASE_DN; Fehler werden zu DirectoryError (kein Serverfehler)."""
        from ldap3.core.exceptions import LDAPException

        try:
            conn.search(self.s.ldap_base_dn, search_filter, **kwargs)
        except (LDAPException, OSError) as exc:
            # Nur die Art des Fehlers protokollieren, keine Namen oder Suchwerte (SEC-003)
            code = _classify(exc)
            if code == "ldap":
                code = "search"
            log.warning("Suche im Verzeichnis fehlgeschlagen: %s (%s)", code, type(exc).__name__)
            raise DirectoryError(code) from None

    def _search(self, conn, extra: str, limit: int = 2) -> list[DirectoryUser]:  # noqa: ANN001
        self._query(conn, self._filter(conn, extra), attributes=ATTRIBUTES, size_limit=limit)
        return [self._user(e) for e in conn.entries]

    # ------------------------------------------------------------ Abfragen

    def find(self, login: str) -> DirectoryUser | None:
        from ldap3.utils.conv import escape_filter_chars

        name = escape_filter_chars(normalize_login(login))
        conn = self._service()
        try:
            found = self._search(conn, f"(sAMAccountName={name})")
        finally:
            conn.unbind()
        return found[0] if len(found) == 1 else None

    def authenticate(self, login: str, password: str) -> DirectoryUser | None:
        if not password:
            return None
        person = self.find(login)
        if person is None:
            return None
        conn = self._connect(person.dn, password)
        if conn is None:
            return None
        conn.unbind()
        return person

    def lookup(self, guid: str) -> DirectoryUser | None:
        conn = self._service()
        try:
            found = self._search(conn, f"(objectGUID={guid_filter(guid)})")
        finally:
            conn.unbind()
        return found[0] if len(found) == 1 else None

    def members(self) -> list[DirectoryUser]:
        conn = self._service()
        try:
            found = self._search(conn, "", limit=MAX_MEMBERS)
        finally:
            conn.unbind()
        return sorted(found, key=lambda u: u.display_name.lower())

    def check(self) -> dict:
        conn = self._service()
        try:
            group = self._group(conn)
            count = len(self._search(conn, "", limit=MAX_MEMBERS))
        finally:
            conn.unbind()
        return {"group_dn": group, "members": count}


_override: Directory | None = None


def set_directory(directory: Directory | None) -> None:
    """Für Tests: nachgebildetes Verzeichnis einsetzen."""
    global _override
    _override = directory


@lru_cache
def _real() -> LdapDirectory:
    return LdapDirectory(get_settings())


def enabled() -> bool:
    return _override is not None or get_settings().ldap == "ad"


def get_directory() -> Directory | None:
    if _override is not None:
        return _override
    return _real() if get_settings().ldap == "ad" else None
