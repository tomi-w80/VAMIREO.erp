"""Passwort-Hashing (AUTH-005) und Token-Hilfsfunktionen."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id mit den Standardparametern von argon2-cffi (RFC 9106, „low memory“-Profil).
_hasher = PasswordHasher()

# Wird verwendet, wenn der Benutzer nicht existiert, damit die Antwortzeit gleich bleibt
# und sich vorhandene Benutzernamen nicht über die Laufzeit erraten lassen.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Sitzungstoken werden nur als Hash gespeichert – ein DB-Leak ergibt keine gültigen Cookies."""
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
