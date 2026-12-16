"""Hilfen für die ERP-Endpunkte."""

import re
from decimal import Decimal
from typing import Annotated

from fastapi import HTTPException, status
from pydantic import PlainSerializer, field_validator

from app.erp.values import clean_text


def not_found(what: str = "Eintrag") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{what} nicht gefunden.")


def conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail=message)


def text_fields(*names: str):
    """Pydantic-Validator: Text säubern und Formeln abweisen."""
    return field_validator(*names)(clean_text)


def _plain(value: Decimal) -> str:
    """Zahlen ohne überflüssige Nullen und unabhängig von der Datenbank: 12, 6.9, 0.001"""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


#: Dezimalzahl in Antworten (als Zeichenkette, nie als Gleitkommazahl)
Num = Annotated[Decimal, PlainSerializer(_plain, return_type=str, when_used="json")]


#: Gegenkonto und Kostenstelle (0.3.2, Nr. 84): Text wie die Kostenstelle der Arbeitsgruppe,
#: führende Nullen bleiben (DB-001)
FIBU_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,19}$")


def fibu_fields(contra_account: str | None, cost_center: str | None) -> dict[str, str | None]:
    """Prüft Gegenkonto und Kostenstelle; leer wird None."""
    out: dict[str, str | None] = {}
    for key, label, value in (
        ("contra_account", "Gegenkonto", contra_account),
        ("cost_center", "Kostenstelle", cost_center),
    ):
        value = (value or "").strip() or None
        if value is not None and not FIBU_RE.match(value):
            raise HTTPException(
                422, detail=f"{label}: Buchstaben, Ziffern, . _ / - (höchstens 20 Zeichen)."
            )
        out[key] = value
    return out
