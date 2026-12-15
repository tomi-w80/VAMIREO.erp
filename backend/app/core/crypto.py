"""Verschlüsselung gespeicherter Geheimnisse (AES-256-GCM), ADR 0017.

Der Schlüssel wird per HKDF zweckgebunden aus ``LH_SECRET_KEY`` abgeleitet – wie in
VAMIREO.recruiting aus dessen Master-Key. Wird ``LH_SECRET_KEY`` geändert, lassen sich
gespeicherte Geheimnisse (z. B. TOTP-Geheimnisse) nicht mehr lesen; die Zwei-Faktor-Anmeldung
muss dann zurückgesetzt werden (``python -m app.cli reset-2fa``).
"""

import os
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings

_FORMAT = b"v1"


class SecretUnreadable(RuntimeError):
    """Gespeichertes Geheimnis passt nicht zum Schlüssel (anderer ``LH_SECRET_KEY``)."""


@lru_cache
def _key(secret_key: str, purpose: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose.encode()).derive(
        secret_key.encode()
    )


def _aes() -> AESGCM:
    return AESGCM(_key(get_settings().secret_key, "vamireo-erp/secret-encryption"))


def encrypt_secret(plaintext: str, context: str) -> bytes:
    nonce = os.urandom(12)
    return _FORMAT + nonce + _aes().encrypt(nonce, plaintext.encode(), context.encode())


def decrypt_secret(blob: bytes, context: str) -> str:
    if not blob.startswith(_FORMAT):
        raise SecretUnreadable("Unbekanntes Format eines verschlüsselten Werts.")
    nonce, ciphertext = blob[2:14], blob[14:]
    try:
        return _aes().decrypt(nonce, ciphertext, context.encode()).decode()
    except InvalidTag as exc:
        raise SecretUnreadable("Geheimnis lässt sich mit dem Schlüssel nicht lesen.") from exc
