"""Passwortregeln für lokale Konten (TA-P06, HL-401).

Mindestlänge (``LH_PASSWORD_MIN_LENGTH``, mindestens 12), keine häufigen Passwörter aus der
mitgelieferten Liste, nicht der Benutzername, genug unterschiedliche Zeichen. Gespeichert wird
nur der Argon2id-Hash (``app.core.security``).
"""

from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

_LIST = Path(__file__).with_name("haeufige_passwoerter.txt")
MAX_LENGTH = 1024


@lru_cache
def common_passwords() -> frozenset[str]:
    lines = _LIST.read_text("utf-8").splitlines()
    return frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))


def min_length() -> int:
    return max(12, get_settings().password_min_length)


def violations(password: str, username: str | None = None) -> list[str]:
    """Verständliche Gründe, warum ein Passwort nicht genommen wird (leer = in Ordnung)."""
    problems: list[str] = []
    minimum = min_length()
    if len(password) < minimum:
        problems.append(f"Das Passwort muss mindestens {minimum} Zeichen lang sein.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Das Passwort darf höchstens {MAX_LENGTH} Zeichen lang sein.")
    if password.strip() != password:
        problems.append("Das Passwort darf nicht mit einem Leerzeichen beginnen oder enden.")
    if password.lower() in common_passwords():
        problems.append("Dieses Passwort ist zu verbreitet. Bitte ein anderes wählen.")
    if username and len(username) >= 3 and username.lower() in password.lower():
        problems.append("Das Passwort darf den Benutzernamen nicht enthalten.")
    if len(set(password)) < 5:
        problems.append("Das Passwort enthält zu wenige unterschiedliche Zeichen.")
    return problems


def check(password: str, username: str | None = None) -> str:
    """Für Pydantic-Validatoren: ``ValueError`` mit der ersten Meldung."""
    problems = violations(password, username)
    if problems:
        raise ValueError(problems[0])
    return password
