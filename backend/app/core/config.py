"""Zentrale Konfiguration – ausschließlich über Umgebungsvariablen (TECH-003)."""

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

UNSAFE_SECRET_MARKERS = ("change-me", "changeme", "platzhalter", "secret", "dev-only")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LH_", case_sensitive=False)

    environment: Literal["development", "test", "production"] = "development"
    secret_key: str = Field(default="dev-only-not-for-production", min_length=16)
    database_url: str = "postgresql+psycopg://vamireo:vamireo@localhost:5432/vamireo"
    log_level: str = "INFO"
    enable_api_docs: bool = True
    timezone_display: str = "Europe/Berlin"

    # Sitzungen (AUTH-008)
    session_idle_minutes: int = Field(default=30, ge=5, le=480)
    session_absolute_hours: int = Field(default=10, ge=1, le=24)
    # Secure-Flag für Cookies. Nur für lokale Tests über http://<IP> abschalten –
    # http://localhost funktioniert in aktuellen Browsern auch mit Secure.
    cookie_secure: bool = True

    # Anmelde-Begrenzung (AUTH-008): Fehlversuche je Benutzername+IP im Zeitfenster
    login_max_failures: int = Field(default=5, ge=1)
    login_window_minutes: int = Field(default=15, ge=1)
    # Windows-Anmeldung: Fehlversuche ohne bekannten Absender (z. B. unlesbares Ticket) zählen je
    # Adresse. Am Terminalserver teilen sich alle Benutzer eine Adresse – daher großzügiger als
    # login_max_failures, das je Person gilt (0.5.4).
    kerberos_address_max_failures: int = Field(default=100, ge=1)

    password_min_length: int = Field(default=12, ge=8)

    # E-Mail über den Mailserver der Einrichtung (ADR 0008). "disabled": kein Versand.
    # "memory": Nachrichten nur im Arbeitsspeicher sammeln – ausschließlich für Tests.
    mail: Literal["disabled", "smtp", "memory"] = "disabled"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    # Name, auf den das Zertifikat des Mailservers ausgestellt ist – nötig, wenn LH_SMTP_HOST
    # eine IP-Adresse oder ein interner Name ist. Leer: LH_SMTP_HOST wird geprüft.
    smtp_tls_name: str = ""
    # false: verschlüsselt, aber ohne Prüfung des Zertifikats (nur im eigenen Netz, z. B. bei
    # selbst ausgestelltem Zertifikat). Standard: prüfen.
    smtp_tls_verify: bool = True
    smtp_user: str = ""
    smtp_password: str = ""  # Geheimnis – nur in .env
    smtp_timeout_s: int = Field(default=15, ge=2, le=120)
    mail_from: str = ""  # Absender, z. B. "VAMIREO <vamireo@example.org>"
    # Adresse, unter der VAMIREO.erp aufgerufen wird (HL-505), z. B.
    # https://doku.vamireo.meine-lebenshilfe.cloud – Link in E-Mails und erlaubte Herkunft für
    # ändernde Anfragen (app/core/origin.py). Leer: keine Herkunftsprüfung, kein Link.
    public_url: str = ""
    # Takt des Worker-Dienstes (Versandaufträge, Fristerinnerungen; ADR 0012 Nr. 8)
    worker_interval_s: int = Field(default=60, ge=5, le=3600)

    # Anmeldung über das Active Directory der Einrichtung (ADR 0011). "disabled": nur lokale
    # Konten. Verbindung nur verschlüsselt (LDAPS oder StartTLS) mit geprüftem Zertifikat.
    ldap: Literal["disabled", "ad"] = "disabled"
    ldap_host: str = ""
    ldap_port: int = Field(default=636, ge=1, le=65535)
    ldap_security: Literal["ldaps", "starttls"] = "ldaps"
    # Name, auf den das Zertifikat des Domänencontrollers ausgestellt ist (leer = LH_LDAP_HOST)
    ldap_tls_name: str = ""
    # Zertifikat(e), denen vertraut wird – z. B. das selbst ausgestellte Zertifikat des
    # Domänencontrollers oder der eigenen Zertifizierungsstelle (PEM). Leer: Systemzertifikate.
    ldap_ca_file: str = ""
    # Dienstkonto nur mit Leserechten, z. B. vamireo@firma.local
    ldap_bind_user: str = ""
    ldap_bind_password: str = ""  # Geheimnis – nur in .env
    ldap_base_dn: str = ""
    # Gruppe, deren Mitglieder VAMIREO nutzen dürfen (Name oder vollständiger DN)
    ldap_group: str = ""
    ldap_timeout_s: int = Field(default=10, ge=2, le=60)
    # Wie oft laufende Sitzungen von AD-Konten gegen das Verzeichnis geprüft werden (AUTH-007)
    ldap_recheck_minutes: int = Field(default=15, ge=1, le=240)
    # AD-Konten, die so lange nicht mehr in der Gruppe sind, werden gesperrt (Nr. 46)
    ldap_inactive_days: int = Field(default=30, ge=1, le=365)
    # Abstand des automatischen Abgleichs mit der Gruppe
    ldap_sync_hours: int = Field(default=6, ge=1, le=48)

    # Windows-Anmeldung über Kerberos (HL-403, TA-SSO19). Ein/aus, Bereich und automatische
    # Anmeldung stehen in Sys; hier nur die Keytab (Docker-Secret) und der Dienstprinzipal.
    kerberos_keytab: str = "/run/secrets/kerberos.keytab"
    # z. B. HTTP/doku.vamireo.example.org@EXAMPLE.LOCAL; leer = jeder HTTP/-Eintrag der Keytab
    kerberos_service_principal: str = ""

    # Geschützte Dateiablage außerhalb des Webverzeichnisses (DAT-002, KL-002)
    files_dir: str = "/data/files"

    # CSV-Import (CSV-009): Grenzen konfigurierbar
    import_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    import_max_rows: int = Field(default=20000, ge=1)
    # Vorschaudaten (personenbezogen) werden spätestens nach dieser Frist gelöscht (CSV-008)
    import_staging_hours: int = Field(default=24, ge=1, le=168)

    # Datei-Anhänge (DAT-001/002)
    attachment_max_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    # Begleitpapiere zur Rechnung (0.3.0, Nr. 82): je Datei, Anzahl und Gesamtgröße der Mail
    # (Rechnung plus Begleitpapiere, vor der Kodierung – die Mail wird etwa ein Drittel größer)
    invoice_attachment_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    invoice_attachment_max_files: int = Field(default=10, ge=1, le=50)
    invoice_mail_max_bytes: int = Field(default=15 * 1024 * 1024, ge=1024 * 1024)
    # Virenprüfung: "clamav" (Pflicht in Produktion) oder "disabled" (nur Entwicklung/Test)
    malware_scan: Literal["clamav", "disabled"] = "clamav"
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_timeout_seconds: int = Field(default=60, ge=5)

    # Profilfotos (KL-002)
    photo_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    photo_max_pixels: int = Field(default=40_000_000, ge=10_000)
    photo_size_px: int = Field(default=512, ge=64, le=2048)

    @model_validator(mode="after")
    def _check_mail(self) -> "Settings":
        if self.public_url and not self.public_url.startswith(("http://", "https://")):
            raise ValueError("LH_PUBLIC_URL muss mit http:// oder https:// beginnen.")
        if self.mail == "memory" and self.environment != "test":
            raise ValueError("LH_MAIL=memory ist nur in der Testumgebung erlaubt.")
        if self.mail == "smtp":
            if not self.smtp_host or "@" not in self.mail_from:
                raise ValueError("LH_MAIL=smtp braucht LH_SMTP_HOST und LH_MAIL_FROM (Adresse).")
            if self.smtp_user and self.smtp_security == "none":
                raise ValueError(
                    "LH_SMTP_SECURITY=none ist mit Anmeldung nicht erlaubt – das Passwort ginge "
                    "unverschlüsselt über die Leitung."
                )
        return self

    @model_validator(mode="after")
    def _check_ldap(self) -> "Settings":
        if self.ldap == "ad":
            missing = [
                name
                for name, value in (
                    ("LH_LDAP_HOST", self.ldap_host),
                    ("LH_LDAP_BIND_USER", self.ldap_bind_user),
                    ("LH_LDAP_BIND_PASSWORD", self.ldap_bind_password),
                    ("LH_LDAP_BASE_DN", self.ldap_base_dn),
                    ("LH_LDAP_GROUP", self.ldap_group),
                )
                if not value.strip()
            ]
            if missing:
                raise ValueError("LH_LDAP=ad braucht " + ", ".join(missing) + ".")
            falsch = [
                name
                for name, value in (
                    ("LH_LDAP_BASE_DN", self.ldap_base_dn),
                    # Die Gruppe darf ein Name (cn) oder ein vollständiger DN sein.
                    ("LH_LDAP_GROUP", self.ldap_group if "=" in self.ldap_group else ""),
                )
                if value.strip() and not _gueltiger_dn(value.strip())
            ]
            if falsch:
                raise ValueError(
                    " und ".join(falsch) + " ist kein gültiger LDAP-Name (DN). Erwartet wird die "
                    "Form DC=example,DC=org bzw. CN=Gruppe,OU=Gruppen,DC=example,DC=org – ohne "
                    "Anführungszeichen und ohne Leerzeichen nach den Kommas, nicht der "
                    "Domänenname (example.org)."
                )
        return self

    @model_validator(mode="after")
    def _check_kerberos_principal(self) -> "Settings":
        # Ein falsch eingetragener Prinzipal fällt sonst erst bei der Windows-Anmeldung auf
        # (z. B. doppelt eingetragener Variablenname in .env, Probeinstallation 0.2.1).
        value = self.kerberos_service_principal.strip()
        if value and not _gueltiger_prinzipal(value):
            raise ValueError(
                "LH_KERBEROS_SERVICE_PRINCIPAL hat nicht die Form HTTP/<Hostname>@<BEREICH> "
                "(z. B. HTTP/erp.example.org@EXAMPLE.LOCAL) – nur der Wert, ohne Variablennamen, "
                "Anführungszeichen oder Leerzeichen."
            )
        return self

    @model_validator(mode="after")
    def _forbid_unsafe_production(self) -> "Settings":
        # Produktion darf nicht mit Platzhalter-Geheimnissen starten (TECH-003).
        if self.environment == "production":
            lowered = self.secret_key.lower()
            if len(self.secret_key) < 32 or any(m in lowered for m in UNSAFE_SECRET_MARKERS):
                raise ValueError(
                    "LH_SECRET_KEY ist in Produktion zu kurz oder ein Platzhalter. "
                    "Mindestens 32 zufällige Zeichen verwenden."
                )
            if self.malware_scan != "clamav":
                raise ValueError("LH_MALWARE_SCAN muss in Produktion 'clamav' sein (DAT-002).")
            if not self.cookie_secure:
                raise ValueError("LH_COOKIE_SECURE darf in Produktion nicht false sein.")
        return self


def _gueltiger_dn(value: str) -> bool:
    """Prüft einen LDAP-DN so, wie ihn ldap3 vor jeder Suche prüft."""
    from ldap3.core.exceptions import LDAPException
    from ldap3.utils.dn import safe_dn

    try:
        safe_dn(value)
    except (LDAPException, ValueError):
        return False
    return True


@lru_cache
def get_settings() -> Settings:
    return Settings()


_PRINZIPAL = re.compile(r"HTTP/[A-Za-z0-9.-]+@[A-Za-z0-9.-]+")


def _gueltiger_prinzipal(value: str) -> bool:
    """Dienstprinzipal der Windows-Anmeldung: HTTP/<Hostname>@<BEREICH> (TA-SSO19)."""
    return _PRINZIPAL.fullmatch(value) is not None
