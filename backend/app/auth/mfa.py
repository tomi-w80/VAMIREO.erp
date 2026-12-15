"""Zwei-Faktor-Anmeldung mit TOTP (RFC 6238) und Wiederherstellungscodes (HL-401, TA-P02).

Wie in VAMIREO.recruiting: Authenticator-App, ±1 Zeitschritt Toleranz, jeder Code gilt nur
einmal, 10 Wiederherstellungscodes zur einmaligen Verwendung (als Argon2-Hash gespeichert).
Kein SMS-Versand.
"""

import io
import secrets
import time

import pyotp
import segno

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.security import hash_password, verify_password
from app.models import User

ISSUER = "VAMIREO.erp"
RECOVERY_CODES = 10
_CONTEXT = "users.mfa_secret"


def new_secret() -> str:
    return pyotp.random_base32()


def encrypt(secret: str) -> bytes:
    return encrypt_secret(secret, _CONTEXT)


def decrypt(blob: bytes) -> str:
    return decrypt_secret(blob, _CONTEXT)


def provisioning(user: User, secret: str) -> tuple[str, str]:
    """otpauth-URI und QR-Code als SVG (wird nur im Browser angezeigt, nie gespeichert)."""
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=ISSUER)
    # Mit SVG-Namensraum, damit die Oberfläche es als Bild (data:-Adresse) anzeigen kann
    buffer = io.BytesIO()
    segno.make(uri, error="m").save(
        buffer,
        kind="svg",
        xmldecl=False,
        svgns=True,
        nl=False,
        scale=5,
        dark="#0d3d30",
        light="#ffffff",
    )
    svg = buffer.getvalue().decode()
    return uri, svg


def _normalize(code: str) -> str:
    return code.replace(" ", "").replace("-", "").strip().lower()


def verify_code(secret: str, code: str, user: User | None = None, now: float | None = None) -> bool:
    """Prüft einen sechsstelligen Code; mit ``user`` gilt jeder Zeitschritt nur einmal."""
    code = _normalize(code)
    if not (code.isdigit() and len(code) == 6):
        return False
    totp = pyotp.TOTP(secret)
    current = int(now if now is not None else time.time()) // totp.interval
    for step in (current, current - 1, current + 1):
        if secrets.compare_digest(totp.at(step * totp.interval), code):
            if user is not None:
                if user.mfa_last_step is not None and step <= user.mfa_last_step:
                    return False
                user.mfa_last_step = step
            return True
    return False


def new_recovery_codes() -> tuple[list[str], list[str]]:
    """Klartext (einmal anzeigen) und Hashes (speichern)."""
    codes = [f"{secrets.token_hex(4)}-{secrets.token_hex(4)}" for _ in range(RECOVERY_CODES)]
    return codes, [hash_password(_normalize(c)) for c in codes]


def consume_recovery_code(user: User, code: str) -> bool:
    code = _normalize(code)
    if len(code) != 16:
        return False
    remaining = list(user.mfa_recovery_hashes or [])
    for index, digest in enumerate(remaining):
        if verify_password(digest, code):
            del remaining[index]
            user.mfa_recovery_hashes = remaining
            return True
    return False


def disable(user: User) -> None:
    """Zurücksetzen: Bei der nächsten Anmeldung wird neu eingerichtet (TA-P05)."""
    user.mfa_secret_enc = None
    user.mfa_pending_secret_enc = None
    user.mfa_enabled_at = None
    user.mfa_last_step = None
    user.mfa_recovery_hashes = None
