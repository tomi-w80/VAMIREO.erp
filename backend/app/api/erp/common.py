"""Hilfen für die ERP-Endpunkte."""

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
