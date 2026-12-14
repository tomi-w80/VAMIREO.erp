"""Windows-Anmeldung über Kerberos (SPNEGO, „Negotiate“) – HL-403, TA-SSO19 bis TA-SSO26.

Ablauf: Der Browser auf dem Terminalserver oder Domänen-PC holt sich beim Domänencontroller ein
Ticket für ``HTTP/<Hostname der Anwendung>`` und sendet es im Kopf ``Authorization: Negotiate``.
VAMIREO.erp prüft das Ticket mit der Keytab des Dienstkontos, ganz ohne Passwort.

Regeln:
- Nur Kerberos mit AES. NTLM wird abgewiesen, RC4/DES in der Keytab als Problem gemeldet.
- Nur Personen aus dem eingestellten Bereich (Realm); Dienstprinzipale (mit „/“) nicht.
- Jedes Ticket gilt nur einmal (eigene Sperre in der Datenbank, zusätzlich zur Bibliothek).
- Danach gelten dieselben Regeln wie bei der Anmeldung mit AD-Passwort: Konto aktiv, in der
  Zugangsgruppe, Kontoanlage ohne Rollen, Nachprüfung laufender Sitzungen.
- Keytab-Schlüssel werden nie gelesen, ausgegeben oder protokolliert; das Ticket auch nicht.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import directory
from app.core.config import get_settings
from app.models import AppSetting, KerberosReplay, utcnow

SETTING_KEY = "kerberos"
_NTLMSSP = b"NTLMSSP\x00"
_KRB5_OID = "1.2.840.113554.1.2.2"
#: Zeittoleranz von Kerberos; ältere Tickets nimmt die Bibliothek ohnehin nicht an
REPLAY_WINDOW = timedelta(minutes=15)
REALM_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9.-]{0,253}$")

#: Verschlüsselungsarten (RFC 3961, RFC 8009); RC4 und DES gelten als unsicher
ENCTYPES = {
    1: "des-cbc-crc",
    3: "des-cbc-md5",
    17: "aes128-cts-hmac-sha1-96",
    18: "aes256-cts-hmac-sha1-96",
    19: "aes128-cts-hmac-sha256-128",
    20: "aes256-cts-hmac-sha384-192",
    23: "arcfour-hmac (RC4)",
}
STRONG_ENCTYPES = frozenset({17, 18, 19, 20})


class KerberosRejected(Exception):
    """Ticket abgewiesen; ``code`` steht im Audit-Protokoll (ohne Inhalte).

    ``cause`` grenzt ``invalid_ticket`` ein (z. B. ``wrong_kvno``), ohne den Fehlertext der
    Bibliothek zu speichern. ``principal`` ist gesetzt, wenn das Ticket schon entschlüsselt war
    und der Absender feststeht – dann gilt die Anmeldebremse je Person (0.5.4).
    """

    def __init__(
        self, code: str, *, cause: str | None = None, principal: str | None = None
    ) -> None:
        super().__init__(code)
        self.code = code
        self.cause = cause
        self.principal = principal


#: Ursachen für ``invalid_ticket`` – Erkennung am Fehlertext der Kerberos-Bibliothek (MIT),
#: Reihenfolge wichtig. Gespeichert wird nur der Schlüssel, nie der Text.
_CAUSES = (
    ("clock_skew", ("clock skew",)),
    ("kdc_unreachable", ("cannot contact any kdc", "cannot find kdc", "cannot resolve")),
    (
        "no_matching_key",
        ("not found in keytab (ticket", "no key table entry", "client not found"),
    ),
    ("wrong_enctype", ("not with enctype", "appropriate type to decrypt")),
    ("wrong_kvno", ("kvno", "key version")),
    ("keytab_unreadable", ("permission denied", "no such file", "key table file")),
    ("wrong_key", ("integrity check", "decrypt", "preauthentication failed", "password incorrect")),
)

#: Erklärungen für Sys, Audit-Protokoll und den Selbsttest
CAUSE_TEXT = {
    "clock_skew": "Die Uhrzeit des Servers weicht um mehr als 5 Minuten vom Domänencontroller ab.",
    "wrong_kvno": "Die Schlüsselversion der Keytab passt nicht zum Dienstkonto im AD – "
    "ktpass ist danach noch einmal gelaufen oder die API sieht noch die alte Keytab.",
    "wrong_enctype": "Das Ticket ist mit einer Verschlüsselung erstellt, die die Keytab nicht "
    "enthält (z. B. RC4 statt AES).",
    "no_matching_key": "Kein passender Schlüssel in der Keytab – Dienstprinzipal oder "
    "Schlüsselversion stimmen nicht. LH_KERBEROS_SERVICE_PRINCIPAL, SPN und Keytab vergleichen; "
    "ist ktpass danach noch einmal gelaufen?",
    "keytab_unreadable": "Die Keytab ist für VAMIREO.erp nicht lesbar.",
    "kdc_unreachable": "Der Domänencontroller ist vom Server aus nicht erreichbar (Port 88).",
    "wrong_key": "Der Schlüssel der Keytab passt nicht zum Dienstkonto im AD.",
    "other": "Unbekannte Ursache – Selbsttest auf dem Server ausführen "
    "(python -m app.cli kerberos-test).",
}


def cause_of(error: Exception) -> str:
    """Ordnet einen Fehler der Kerberos-Bibliothek einer Ursache zu (ohne Text zu behalten)."""
    text = str(error).lower()
    for cause, needles in _CAUSES:
        if any(n in text for n in needles):
            return cause
    return "other"


@dataclass(frozen=True)
class AcceptResult:
    username: str  # Teil vor dem @, z. B. mmeyer
    realm: str
    output_token: bytes | None


@dataclass(frozen=True)
class KeytabEntry:
    principal: str
    kvno: int
    enctype: int

    @property
    def enctype_name(self) -> str:
        return ENCTYPES.get(self.enctype, f"Typ {self.enctype}")

    @property
    def strong(self) -> bool:
        return self.enctype in STRONG_ENCTYPES


@dataclass
class KeytabInfo:
    present: bool
    entries: list[KeytabEntry] = field(default_factory=list)
    error: str | None = None


# ------------------------------------------------------------------ Einstellungen


@dataclass(frozen=True)
class KerberosSettings:
    enabled: bool = False
    realm: str = ""
    auto_login: bool = True
    version: int = 0


def get_config(db: Session) -> KerberosSettings:
    row = db.get(AppSetting, SETTING_KEY)
    if row is None or not row.value:
        return KerberosSettings()
    try:
        data = json.loads(row.value)
        return KerberosSettings(
            enabled=bool(data.get("enabled")),
            realm=str(data.get("realm") or ""),
            auto_login=bool(data.get("auto_login", True)),
            version=int(data.get("version") or 0),
        )
    except (ValueError, TypeError, AttributeError):
        return KerberosSettings()


def save_config(db: Session, cfg: KerberosSettings, actor_id) -> KerberosSettings:  # noqa: ANN001
    saved = KerberosSettings(cfg.enabled, cfg.realm, cfg.auto_login, cfg.version + 1)
    row = db.get(AppSetting, SETTING_KEY) or AppSetting(key=SETTING_KEY)
    row.value = json.dumps(
        {
            "enabled": saved.enabled,
            "realm": saved.realm,
            "auto_login": saved.auto_login,
            "version": saved.version,
        }
    )
    row.updated_at = utcnow()
    row.updated_by = actor_id
    db.add(row)
    return saved


def keytab_path() -> Path:
    return Path(get_settings().kerberos_keytab)


def service_principal() -> str:
    return get_settings().kerberos_service_principal.strip()


def problems(cfg: KerberosSettings, info: KeytabInfo) -> list[str]:
    """Verständliche Hinweise für Sys (TA-SSO24). Leer = einsatzbereit."""
    found: list[str] = []
    if not directory.enabled():
        found.append(
            "Die Anmeldung über das Active Directory ist nicht eingeschaltet (LH_LDAP=ad). "
            "Die Windows-Anmeldung braucht sie, um Konto und Zugangsgruppe zu prüfen."
        )
    if not cfg.realm:
        found.append("Es ist kein Kerberos-Bereich (Realm) eingetragen, z. B. FIRMA.LOCAL.")
    if not info.present:
        found.append(
            "Es ist keine Keytab hinterlegt. Die Datei kerberos.keytab gehört in den Ordner "
            "secrets/ der Installation (siehe Installationsanleitung)."
        )
        return found
    if info.error:
        found.append(info.error)
    http = [e for e in info.entries if e.principal.upper().startswith("HTTP/")]
    if info.entries and not http:
        found.append("Die Keytab enthält keinen Dienstprinzipal HTTP/<Hostname>.")
    wanted = service_principal()
    if wanted and not any(e.principal.lower() == wanted.lower() for e in info.entries):
        found.append(
            "Der eingestellte Dienstprinzipal (LH_KERBEROS_SERVICE_PRINCIPAL) steht nicht in der "
            "Keytab."
        )
    if info.entries and not any(e.strong for e in http or info.entries):
        found.append(
            "Die Keytab enthält nur RC4- oder DES-Schlüssel. Bitte mit AES neu erzeugen "
            "(ktpass … /crypto AES256-SHA1)."
        )
    elif any(not e.strong for e in info.entries):
        found.append(
            "Die Keytab enthält auch RC4- oder DES-Schlüssel. Sie werden nicht verwendet; "
            "besser eine Keytab nur mit AES erzeugen."
        )
    if cfg.realm and http and not any(e.principal.upper().endswith("@" + cfg.realm) for e in http):
        found.append("Der Bereich der Keytab passt nicht zum eingetragenen Kerberos-Bereich.")
    return found


def blocking(cfg: KerberosSettings, info: KeytabInfo) -> bool:
    """Ohne AD, Bereich oder brauchbare AES-Keytab ist die Windows-Anmeldung nicht nutzbar."""
    usable = info.present and not info.error and any(e.strong for e in info.entries)
    return not (directory.enabled() and cfg.realm and usable)


def is_active(db: Session) -> bool:
    cfg = get_config(db)
    return cfg.enabled and not blocking(cfg, read_keytab(keytab_path()))


# ------------------------------------------------------------------ Wiederholungssperre


def register_token(db: Session, token: bytes) -> bool:
    """Merkt sich den Hash des Tickets. False, wenn es schon einmal verwendet wurde."""
    digest = hashlib.sha256(token).hexdigest()
    now = utcnow()
    db.execute(delete(KerberosReplay).where(KerberosReplay.seen_at < now - REPLAY_WINDOW))
    try:
        with db.begin_nested():
            db.add(KerberosReplay(token_hash=digest, seen_at=now))
    except IntegrityError:
        return False
    return True


# ------------------------------------------------------------------ Ticket und Keytab


def is_ntlm(token: bytes) -> bool:
    """NTLM erkennen – direkt oder in SPNEGO eingebettet."""
    return token.startswith(_NTLMSSP) or _NTLMSSP in token[:200]


def read_keytab(path: Path) -> KeytabInfo:
    """Liest Prinzipal, Schlüsselversion und Verschlüsselungsart aus einer MIT-Keytab (0x0502).

    Die Schlüssel selbst werden übersprungen und nie ausgegeben.
    """
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return KeytabInfo(present=False)
    except OSError:
        return KeytabInfo(present=True, error="Die Keytab ist für VAMIREO.erp nicht lesbar.")
    if not data:
        return KeytabInfo(present=False)
    if data[:2] != b"\x05\x02":
        return KeytabInfo(
            present=True, error="Unbekanntes Keytab-Format (erwartet wird Version 0x0502)."
        )
    entries: list[KeytabEntry] = []
    pos = 2
    try:
        while pos + 4 <= len(data):
            (size,) = struct.unpack_from(">i", data, pos)
            pos += 4
            if size < 0:  # gelöschter Eintrag
                pos += -size
                continue
            end = pos + size
            if end > len(data):
                raise IndexError
            rec = data[pos:end]
            p = 0
            (n_comp, rlen) = struct.unpack_from(">HH", rec, p)
            p += 4
            realm = rec[p : p + rlen].decode()
            p += rlen
            comps = []
            for _ in range(n_comp):
                (clen,) = struct.unpack_from(">H", rec, p)
                p += 2
                comps.append(rec[p : p + clen].decode())
                p += clen
            p += 8  # name_type, timestamp
            kvno = rec[p]
            p += 1
            (enctype, klen) = struct.unpack_from(">HH", rec, p)
            p += 4 + klen
            if p + 4 <= len(rec):
                (kvno32,) = struct.unpack_from(">I", rec, p)
                kvno = kvno32 or kvno
            entries.append(KeytabEntry("/".join(comps) + "@" + realm, kvno, enctype))
            pos = end
    except (struct.error, UnicodeDecodeError, IndexError):
        return KeytabInfo(present=True, entries=entries, error="Die Keytab ist beschädigt.")
    return KeytabInfo(present=True, entries=entries)


def accept(token: bytes, keytab: Path, principal: str, realm: str) -> AcceptResult:
    """Prüft ein SPNEGO- oder Kerberos-Token. Wirft KerberosRejected mit einem Fehlercode."""
    if not token:
        raise KerberosRejected("empty_token")
    if is_ntlm(token):
        raise KerberosRejected("ntlm_not_allowed")
    import gssapi  # spät: nur nötig, wenn die Windows-Anmeldung eingeschaltet ist
    from gssapi.exceptions import GSSError

    try:
        name = gssapi.Name(principal, gssapi.NameType.kerberos_principal) if principal else None
        creds = gssapi.Credentials(name=name, usage="accept", store={"keytab": str(keytab)})
        ctx = gssapi.SecurityContext(creds=creds, usage="accept")
        out = ctx.step(token)
        # manche Fehler meldet gssapi erst beim Lesen der Eigenschaften
        complete = ctx.complete
        mech = ctx.mech.dotted_form if ctx.mech is not None else ""
        initiator = str(ctx.initiator_name) if complete else ""
    except GSSError as exc:
        if "replay" in str(exc).lower():
            raise KerberosRejected("replayed_ticket") from None
        raise KerberosRejected("invalid_ticket", cause=cause_of(exc)) from None
    if not complete:
        # mehrstufige Aushandlung (z. B. NTLM) wird nicht unterstützt
        raise KerberosRejected("negotiation_incomplete")
    if mech != _KRB5_OID:
        raise KerberosRejected("ntlm_not_allowed")
    user, sep, user_realm = initiator.rpartition("@")
    if not sep or not user or "/" in user:
        raise KerberosRejected("not_a_user_principal", principal=initiator.lower() or None)
    if user_realm.upper() != realm.upper():
        raise KerberosRejected("foreign_realm", principal=initiator.lower())
    return AcceptResult(username=user.lower(), realm=user_realm, output_token=out or None)


# ------------------------------------------------------------------ Selbsttest (0.5.4)


def _krb5_conf(realm: str, kdc: str | None) -> str:
    lines = [
        "[libdefaults]",
        f" default_realm = {realm}",
        " rdns = false",
        " dns_canonicalize_hostname = false",
        " udp_preference_limit = 1",
        f" dns_lookup_kdc = {'false' if kdc else 'true'}",
    ]
    if kdc:
        lines += ["[realms]", f" {realm} = {{", f"  kdc = {kdc}", " }"]
    return "\n".join(lines) + "\n"


def self_test(kdc: str | None = None) -> list[tuple[bool, str]]:
    """Prüft die Einrichtung auf dem Server: Mit der Keytab ein Ticket für den eigenen
    Dienstprinzipal vom Domänencontroller holen und es wie ein Ticket aus dem Browser prüfen.

    Ausgegeben werden nur Prinzipal, Schlüsselversion, Verschlüsselung und Fehlertexte der
    Bibliothek – nie Schlüssel oder Tickets. Konfiguration und Ticket-Zwischenspeicher liegen in
    einem temporären Verzeichnis und werden danach gelöscht.
    """
    import os
    import shutil
    import tempfile

    results: list[tuple[bool, str]] = []
    path = keytab_path()
    info = read_keytab(path)
    if not info.present or info.error or not info.entries:
        results.append((False, info.error or "Keine Keytab hinterlegt (secrets/kerberos.keytab)."))
        return results
    for e in info.entries:
        text = f"Keytab: {e.principal}, Schlüsselversion {e.kvno}, {e.enctype_name}"
        results.append((e.strong, text))
    principal = service_principal() or next(
        (e.principal for e in info.entries if e.principal.upper().startswith("HTTP/")), ""
    )
    if not principal or "@" not in principal:
        results.append((False, "Kein Dienstprinzipal HTTP/<Hostname>@<BEREICH> gefunden."))
        return results
    if not any(e.principal.lower() == principal.lower() for e in info.entries):
        results.append(
            (False, f"{principal} (LH_KERBEROS_SERVICE_PRINCIPAL) steht nicht in der Keytab.")
        )
        return results
    realm = principal.rsplit("@", 1)[1]
    kdc = kdc or (get_settings().ldap_host or None)
    results.append((True, f"Domänencontroller: {kdc or 'über DNS (SRV-Einträge)'}"))

    import gssapi
    from gssapi.exceptions import GSSError

    workdir = tempfile.mkdtemp(prefix="vamireo-krb5-")
    saved = {k: os.environ.get(k) for k in ("KRB5_CONFIG", "KRB5CCNAME")}
    try:
        conf = Path(workdir) / "krb5.conf"
        conf.write_text(_krb5_conf(realm, kdc), "utf-8")
        os.environ["KRB5_CONFIG"] = str(conf)
        os.environ["KRB5CCNAME"] = f"FILE:{workdir}/ccache"
        name = gssapi.Name(principal, gssapi.NameType.kerberos_principal)
        try:
            creds = gssapi.Credentials(
                name=name,
                usage="initiate",
                store={"client_keytab": str(path), "ccache": f"FILE:{workdir}/ccache"},
            )
            token = gssapi.SecurityContext(
                name=name, creds=creds, usage="initiate", mech=gssapi.MechType.kerberos
            ).step()
        except GSSError as exc:
            cause = cause_of(exc)
            results.append((False, "Kein Ticket vom Domänencontroller: " + CAUSE_TEXT[cause]))
            results.append((False, f"Meldung der Kerberos-Bibliothek: {exc}"))
            return results
        results.append((True, "Ticket vom Domänencontroller erhalten – die Keytab passt zum AD."))
        try:
            accept(token, path, principal, realm)
        except KerberosRejected as exc:
            if exc.code != "not_a_user_principal":  # erwartet: Absender ist der Dienst selbst
                text = CAUSE_TEXT.get(exc.cause or "", exc.code)
                results.append((False, f"VAMIREO.erp weist das Ticket ab: {text}"))
                return results
        results.append((True, "Ticket mit der Keytab geprüft – die Windows-Anmeldung passt."))
        return results
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(workdir, ignore_errors=True)
