"""Einstellungen des E-Mail-Versands (TA-M01, HL-407, ADR 0018).

Die Systemadministration pflegt den Mailserver in Sys → Anbindungen → E-Mail-Versand. Gespeichert
wird als Einstellung ``mail_server`` (JSON); das Passwort nur verschlüsselt (AES-GCM, Schlüssel aus
``LH_SECRET_KEY``, wie der Zwei-Faktor-Schlüssel). Solange dort nichts gespeichert ist, gelten die
Angaben aus der Umgebung (``LH_MAIL``, ``LH_SMTP_*``, ``LH_MAIL_FROM``) wie bisher.

``LH_MAIL=memory`` (nur Tests) ersetzt immer den Transport durch den Arbeitsspeicher.
"""

import base64
import json
import ssl
from dataclasses import dataclass, replace
from email.utils import formataddr, parseaddr

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import SecretUnreadable, decrypt_secret, encrypt_secret
from app.files import organization as ORG

SETTING = "mail_server"
_PASSWORD_CONTEXT = "mail-smtp-password"  # noqa: S105 – Zweckangabe, kein Passwort
SECURITY = ("starttls", "ssl", "none")


@dataclass(frozen=True)
class MailConfig:
    #: "disabled", "smtp" oder "memory" (nur Tests)
    transport: str
    #: "sys" (in VAMIREO.erp gespeichert) oder "env" (aus der Umgebung)
    source: str = "env"
    host: str = ""
    port: int = 587
    security: str = "starttls"
    tls_name: str = ""
    tls_verify: bool = True
    #: eigene Zertifizierungsstelle (PEM), leer = System-Zertifikate
    ca_pem: str = ""
    user: str = ""
    password: str = ""
    #: gespeichertes Passwort ließ sich nicht entschlüsseln (anderer LH_SECRET_KEY)
    password_unreadable: bool = False
    timeout_s: int = 15
    from_address: str = ""
    from_name: str = ""
    reply_to: str = ""

    @property
    def enabled(self) -> bool:
        return self.transport != "disabled"

    @property
    def sender(self) -> str:
        return (
            formataddr((self.from_name, self.from_address))
            if self.from_name
            else (self.from_address)
        )


def from_env() -> MailConfig:
    s = get_settings()
    name, address = parseaddr(s.mail_from)
    return MailConfig(
        transport=s.mail,
        source="env",
        host=s.smtp_host,
        port=s.smtp_port,
        security=s.smtp_security,
        tls_name=s.smtp_tls_name,
        tls_verify=s.smtp_tls_verify,
        user=s.smtp_user,
        password=s.smtp_password,
        timeout_s=s.smtp_timeout_s,
        from_address=address,
        from_name=name,
    )


def stored(db: Session) -> dict | None:
    raw = ORG.get(db, SETTING)
    return json.loads(raw) if raw else None


def load(db: Session) -> MailConfig:
    """Wirksame Einstellungen: gespeichert in Sys, sonst aus der Umgebung."""
    data = stored(db)
    if data is None:
        config = from_env()
    else:
        password, unreadable = "", False
        if data.get("password_enc"):
            try:
                password = decrypt_secret(base64.b64decode(data["password_enc"]), _PASSWORD_CONTEXT)
            except SecretUnreadable:
                unreadable = True
        config = MailConfig(
            transport="smtp" if data.get("active") else "disabled",
            source="sys",
            host=data.get("host", ""),
            port=int(data.get("port", 587)),
            security=data.get("security", "starttls"),
            tls_name=data.get("tls_name", ""),
            tls_verify=bool(data.get("tls_verify", True)),
            ca_pem=data.get("ca_pem", ""),
            user=data.get("user", ""),
            password=password,
            password_unreadable=unreadable,
            timeout_s=int(data.get("timeout_s", 15)),
            from_address=data.get("from_address", ""),
            from_name=data.get("from_name", ""),
            reply_to=data.get("reply_to", ""),
        )
    if get_settings().mail == "memory":
        config = replace(config, transport="memory")
    return config


def check(config: MailConfig) -> str | None:
    """Fehlermeldung für unvollständige oder unsichere Einstellungen, sonst ``None``."""
    if config.transport == "disabled":
        return None
    if not config.host:
        return "Bitte den Mailserver angeben."
    if "@" not in config.from_address:
        return "Bitte eine Absenderadresse angeben."
    if config.security not in SECURITY:
        return "Unbekannte Verschlüsselung."
    if config.user and config.security == "none":
        return (
            "Ohne Verschlüsselung ist keine Anmeldung erlaubt – das Passwort ginge "
            "unverschlüsselt über die Leitung."
        )
    if config.ca_pem:
        try:
            ssl.create_default_context(cadata=config.ca_pem)
        except (ssl.SSLError, ValueError):
            return "Das Zertifikat der eigenen Zertifizierungsstelle ist kein gültiges PEM."
    return None


def save(db: Session, config: MailConfig, actor) -> None:  # noqa: ANN001
    """Speichert die Einstellungen; das Passwort nur verschlüsselt."""
    data = {
        "active": config.transport != "disabled",
        "host": config.host,
        "port": config.port,
        "security": config.security,
        "tls_name": config.tls_name,
        "tls_verify": config.tls_verify,
        "ca_pem": config.ca_pem,
        "user": config.user,
        "timeout_s": config.timeout_s,
        "from_address": config.from_address,
        "from_name": config.from_name,
        "reply_to": config.reply_to,
    }
    if config.password:
        data["password_enc"] = base64.b64encode(
            encrypt_secret(config.password, _PASSWORD_CONTEXT)
        ).decode()
    ORG.put(db, SETTING, json.dumps(data), actor)
