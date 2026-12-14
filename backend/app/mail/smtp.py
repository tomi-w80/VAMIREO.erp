"""Versand über den Mailserver der Einrichtung (SMTP) – ADR 0008.

- Standardmäßig aus: dann baut VAMIREO keine Verbindung auf (TECH-006).
- Einstellungen aus Sys oder der Umgebung (:mod:`app.mail.config`), nie aus dem Repository.
- Verschickt werden nur Betriebshinweise (z. B. neue Version) – keine Fach- oder Personendaten.
- Logs enthalten keine Adressen und keine Inhalte (SEC-003).
"""

import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from app.mail.config import MailConfig

#: Transport ``LH_MAIL=memory`` (nur Tests): zugestellte Nachrichten und vorgegebene Fehler
MEMORY_OUTBOX: list[EmailMessage] = []
MEMORY_FAILURES: list[str] = []

#: Fehler, nach denen ein erneuter Versuch sinnvoll ist (PRJ-MAIL-09)
TRANSIENT = frozenset({"timeout", "refused", "unreachable", "dns", "disconnected", "smtp_temp"})


class MailError(Exception):
    """Versand fehlgeschlagen; `code` ist für Protokolle bestimmt (ohne Adressen/Inhalte)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def enabled(config: MailConfig) -> bool:
    return config.enabled


def send(
    to: str,
    subject: str,
    body: str,
    *,
    config: MailConfig,
    attachments: list[tuple[str, str, bytes]] | None = None,
    automatic: bool = True,
    message_id: str | None = None,
) -> None:
    """`config`: wirksame Einstellungen (:func:`app.mail.config.load`).

    `attachments`: (Dateiname, MIME-Typ, Inhalt). `automatic=False` für Nachrichten, die eine
    Person ausgelöst hat – Antworten sind erwünscht."""
    if config.transport == "disabled":
        raise MailError("disabled")
    if config.password_unreadable:
        raise MailError("password_unreadable")
    message = EmailMessage()
    message["From"] = config.sender
    message["To"] = to
    # Zeilenumbrüche im Betreff würden weitere Kopfzeilen erzeugen (Header-Injection)
    message["Subject"] = " ".join(subject.split())
    if config.reply_to:
        message["Reply-To"] = config.reply_to
    message["Date"] = formatdate(localtime=True)
    domain = config.from_address.rsplit("@", 1)[-1].strip(">") or "vamireo.invalid"
    # Stabile Kennung, wenn der Aufruf eine vorgibt (Versandaufträge, ADR 0012 Nr. 9)
    message["Message-ID"] = f"<{message_id}@{domain}>" if message_id else make_msgid(domain=domain)
    if automatic:
        message["Auto-Submitted"] = "auto-generated"  # Abwesenheitsnotizen nicht beantworten
    message.set_content(body)
    for filename, content_type, data in attachments or ():
        maintype, _, subtype = content_type.partition("/")
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

    if config.transport == "memory":
        if MEMORY_FAILURES:
            raise MailError(MEMORY_FAILURES.pop(0))
        MEMORY_OUTBOX.append(message)
        return

    host, port, timeout = config.host, config.port, config.timeout_s
    context = _tls_context(config.tls_verify, config.ca_pem)
    tls_name = config.tls_name or host
    try:
        if config.security == "ssl":
            server: smtplib.SMTP = _SMTPSSL(host, port, timeout, context, tls_name)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        with server:
            if config.security == "starttls":
                # Das Zertifikat wird gegen diesen Namen geprüft (nicht gegen eine IP-Adresse)
                server._host = tls_name
                server.starttls(context=context)
            if config.user:
                server.login(config.user, config.password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise MailError("auth") from None
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [code for code, _ in exc.recipients.values()]
        temporary = bool(codes) and all(_temporary(code) for code in codes)
        raise MailError("smtp_temp" if temporary else "recipient_refused") from None
    except smtplib.SMTPSenderRefused as exc:
        raise MailError("smtp_temp" if _temporary(exc.smtp_code) else "sender_refused") from None
    except smtplib.SMTPNotSupportedError:
        raise MailError("not_supported") from None
    except smtplib.SMTPServerDisconnected:
        raise MailError("disconnected") from None
    except smtplib.SMTPResponseException as exc:
        raise MailError("smtp_temp" if _temporary(exc.smtp_code) else "smtp") from None
    except smtplib.SMTPException:
        raise MailError("smtp") from None
    except ssl.SSLCertVerificationError:
        raise MailError("tls_cert") from None
    except ssl.SSLError:
        raise MailError("tls") from None
    except TimeoutError:
        raise MailError("timeout") from None
    except ConnectionRefusedError:
        raise MailError("refused") from None
    except socket.gaierror:
        raise MailError("dns") from None
    except OSError:
        raise MailError("unreachable") from None


def _temporary(code: int) -> bool:
    """SMTP-Antworten 4xx sind vorübergehend (RFC 5321)."""
    return 400 <= code < 500


def _tls_context(verify: bool, ca_pem: str = "") -> ssl.SSLContext:
    context = ssl.create_default_context()
    if ca_pem:
        context.load_verify_locations(cadata=ca_pem)
    if not verify:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


class _SMTPSSL(smtplib.SMTP_SSL):
    """SMTP über SSL, bei dem der geprüfte Zertifikatsname vom Verbindungsziel abweichen darf."""

    def __init__(self, host, port, timeout, context, tls_name):
        self._tls_name = tls_name
        super().__init__(host, port, timeout=timeout, context=context)

    def _get_socket(self, host, port, timeout):
        sock = socket.create_connection((host, port), timeout)
        return self.context.wrap_socket(sock, server_hostname=self._tls_name)


#: Verständliche Meldungen zu den Fehlercodes (ohne Adressen, Namen oder Zugangsdaten)
REASONS = {
    "disabled": "Der E-Mail-Versand ist ausgeschaltet.",
    "password_unreadable": "Das gespeicherte Passwort für den Mailserver lässt sich nicht lesen "
    "(LH_SECRET_KEY wurde geändert). Bitte das Passwort neu eintragen.",
    "auth": "Der Mailserver hat die Anmeldung abgelehnt (Benutzername oder Passwort).",
    "recipient_refused": "Der Mailserver hat die Empfängeradresse abgelehnt.",
    "sender_refused": "Der Mailserver hat die Absenderadresse abgelehnt. "
    "Viele Mailserver erlauben nur die Adresse des angemeldeten Postfachs.",
    "not_supported": "Der Mailserver unterstützt die gewählte Verschlüsselung oder Anmeldung "
    "nicht (Verschlüsselung und Port prüfen).",
    "disconnected": "Der Mailserver hat die Verbindung beendet (Port und Verschlüsselung "
    "prüfen: 587 mit STARTTLS, 465 mit SMTPS).",
    "tls_cert": "Die Verbindung steht, aber das Zertifikat des Mailservers ist nicht "
    "vertrauenswürdig oder passt nicht zum Servernamen. Bitte den Namen aus dem Zertifikat "
    "als Servernamen oder Zertifikatsnamen eintragen bzw. die eigene Zertifizierungsstelle "
    "hinterlegen.",
    "tls": "Die verschlüsselte Verbindung zum Mailserver kam nicht zustande (Port und "
    "Verschlüsselung prüfen).",
    "timeout": "Der Mailserver antwortet nicht (Zeitüberschreitung) – Adresse, Port und "
    "Firewall prüfen.",
    "refused": "Der Mailserver nimmt auf diesem Port keine Verbindung an.",
    "dns": "Der Name des Mailservers lässt sich nicht auflösen.",
    "unreachable": "Der Mailserver ist nicht erreichbar.",
    "smtp_temp": "Der Mailserver hat die Nachricht vorübergehend abgelehnt (SMTP 4xx).",
}


def reason(code: str) -> str:
    return REASONS.get(code, "Der Mailserver hat die Nachricht nicht angenommen.")
