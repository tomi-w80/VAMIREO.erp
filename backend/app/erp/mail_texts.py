"""E-Mail-Texte für Belege (0.5.0, Nr. 86).

Je Belegart gibt es eine Vorlage mit Betreff und Text und Platzhaltern in doppelten geschweiften
Klammern (``{{belegnummer}}``). Gepflegt wird sie unter erp → Einstellungen → E-Mail-Texte (Recht
„Kataloge pflegen“) und gespeichert als Einstellung ``erp_mail_template:<art>``. Ohne gespeicherte
Fassung gilt der Standardtext (der Text bis 0.4.0). Im Versanddialog sind Betreff und Text aus der
Vorlage vorbelegt und lassen sich für diesen einen Versand ändern.

Ersetzen, Maskieren und Prüfen übernimmt :mod:`app.mail.templates`: unbekannte Platzhalter werden
beim Speichern abgelehnt, Werte ohne Steuerzeichen und im Betreff ohne Zeilenumbruch eingesetzt.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.files import organization as ORG
from app.mail import templates as T
from app.mail.templates import Placeholder, Template

PREFIX = "erp_mail_template:"

_ANREDE = Placeholder(
    "anrede", "„Guten Tag <Ansprechpartner>,“ oder „Guten Tag,“", "Guten Tag Monika Meyer,"
)
_CONTACT = Placeholder("ansprechpartner", "Name des Ansprechpartners, sonst leer", "Monika Meyer")
_PARTNER = Placeholder("partner", "Name des Kunden bzw. Lieferanten", "Beispiel GmbH")
_NUMBER = Placeholder("belegnummer", "Nummer des Belegs", "RE-2027-00001", required=True)
_DATE = Placeholder("belegdatum", "Datum des Belegs (TT.MM.JJJJ)", "04.01.2027")
_FIRM = Placeholder("firma", "Name der eigenen Firma aus den Firmendaten", "Musterwerkstatt gGmbH")
_COMMON = (_ANREDE, _CONTACT, _PARTNER, _NUMBER, _DATE, _FIRM)
_FASSUNG = Placeholder("fassung", "„ (2. Fassung)“ ab der zweiten Fassung, sonst leer", "")
_ANLAGEN = Placeholder(
    "anlagen",
    "Satz zu den Begleitpapieren, leer ohne Begleitpapiere",
    " Die 2 Begleitpapiere liegen als eigene Dateien bei.",
)
_BETRAG = Placeholder("betrag", "Gesamtbetrag brutto", "1.234,56 €")
_TERMS = Placeholder("zahlungsbedingung", "Zahlungsbedingung, sonst leer", "14 Tage netto")
_INVOICE = (*_COMMON, _ANLAGEN, _BETRAG, _TERMS)

_QUESTIONS = "Bei Fragen antworten Sie gern auf diese E-Mail."
_CLOSING = "Mit freundlichen Grüßen\n{{firma}}"


def _body(what: str, extra: str = "") -> str:
    return (
        "{{anrede}}\n\n"
        f"anbei erhalten Sie {what} {{{{belegnummer}}}} als PDF.{extra}\n\n"
        f"{_QUESTIONS}\n\n{_CLOSING}"
    )


TEMPLATES: dict[str, Template] = {
    t.key: t
    for t in (
        Template(
            key="quote",
            label="Angebot",
            description="Versand eines ausgegebenen Angebots.",
            subject="Angebot {{belegnummer}}",
            body=_body("unser Angebot"),
            placeholders=_COMMON,
        ),
        Template(
            key="order",
            label="Auftragsbestätigung",
            description="Versand eines bestätigten Auftrags.",
            subject="Auftragsbestätigung {{belegnummer}}{{fassung}}",
            body=_body("unsere Auftragsbestätigung{{fassung}}"),
            placeholders=(*_COMMON, _FASSUNG),
        ),
        Template(
            key="delivery",
            label="Lieferschein",
            description="Versand eines gebuchten Lieferscheins.",
            subject="Lieferschein {{belegnummer}}",
            body=_body("unseren Lieferschein"),
            placeholders=_COMMON,
        ),
        Template(
            key="invoice",
            label="Rechnung",
            description="Versand einer ausgegebenen Rechnung mit E-Rechnung und Begleitpapieren.",
            subject="Rechnung {{belegnummer}}",
            body=_body("unsere Rechnung", "{{anlagen}}"),
            placeholders=_INVOICE,
        ),
        Template(
            key="credit",
            label="Gutschrift",
            description="Versand einer ausgegebenen Gutschrift.",
            subject="Gutschrift {{belegnummer}}",
            body=_body("unsere Gutschrift", "{{anlagen}}"),
            placeholders=_INVOICE,
        ),
        Template(
            key="cancellation",
            label="Stornorechnung",
            description="Versand einer Stornorechnung.",
            subject="Stornorechnung {{belegnummer}}",
            body=_body("unsere Stornorechnung", "{{anlagen}}"),
            placeholders=_INVOICE,
        ),
        Template(
            key="purchase",
            label="Bestellung",
            description="Versand einer Bestellung an den Lieferanten.",
            subject="Bestellung {{belegnummer}}",
            body="{{anrede}}\n\n"
            "anbei erhalten Sie unsere Bestellung {{belegnummer}} vom {{belegdatum}} als PDF.\n"
            "Bitte geben Sie die Bestellnummer auf Lieferschein und Rechnung an und bestätigen "
            "Sie den Liefertermin.\n\n" + _CLOSING,
            placeholders=_COMMON,
        ),
    )
}


def current(db: Session, key: str) -> tuple[str, str, bool]:
    """Betreff, Text und ob eine eigene Fassung gespeichert ist."""
    template = TEMPLATES[key]
    raw = ORG.get(db, PREFIX + key)
    if not raw:
        return template.subject, template.body, False
    data = json.loads(raw)
    return data["subject"], data["body"], True


def validate(key: str, subject: str, body: str) -> None:
    T.check(TEMPLATES[key], subject, body)


def save(db: Session, key: str, subject: str, body: str, actor) -> None:  # noqa: ANN001
    validate(key, subject, body)
    ORG.put(db, PREFIX + key, json.dumps({"subject": subject, "body": body}), actor)


def reset(db: Session, key: str, actor) -> None:  # noqa: ANN001
    ORG.put(db, PREFIX + key, None, actor)


def sample_values(key: str) -> dict[str, str]:
    return {p.name: p.sample for p in TEMPLATES[key].placeholders}


def _amount(value: Decimal, currency: str) -> str:
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} {'€' if currency == 'EUR' else currency}"


@dataclass
class Values:
    """Werte eines Belegs für die Platzhalter."""

    number: str
    day: date
    partner: str
    contact: str | None = None
    firm: str | None = None
    revision: int | None = None
    attachments: int = 0
    gross: Decimal | None = None
    currency: str = "EUR"
    terms: str | None = None

    def as_dict(self) -> dict[str, str]:
        contact = (self.contact or "").strip()
        anlagen = ""
        if self.attachments == 1:
            anlagen = " Das Begleitpapier liegt als eigene Datei bei."
        elif self.attachments > 1:
            anlagen = f" Die {self.attachments} Begleitpapiere liegen als eigene Dateien bei."
        return {
            "anrede": f"Guten Tag {contact}," if contact else "Guten Tag,",
            "ansprechpartner": contact,
            "partner": self.partner,
            "belegnummer": self.number,
            "belegdatum": f"{self.day:%d.%m.%Y}",
            "firma": self.firm or "VAMIREO",
            "fassung": f" ({self.revision}. Fassung)" if (self.revision or 0) > 1 else "",
            "anlagen": anlagen,
            "betrag": _amount(self.gross, self.currency) if self.gross is not None else "",
            "zahlungsbedingung": self.terms or "",
        }


def render(db: Session, key: str, values: Values) -> tuple[str, str]:
    """Betreff und Text aus der (ggf. eigenen) Vorlage mit den Werten des Belegs."""
    subject, body, _ = current(db, key)
    filled_subject, filled_body = T.fill(subject, body, values.as_dict())
    return filled_subject, filled_body + "\n"


def compose(
    db: Session, key: str, values: Values, subject: str | None, body: str | None
) -> tuple[str, str]:
    """Betreff und Text für den Versand: aus dem Dialog, sonst aus der Vorlage. Eigene Angaben
    werden wie Vorlagenwerte maskiert (Betreff ohne Zeilenumbruch, keine Steuerzeichen)."""
    default_subject, default_body = render(db, key, values)
    out_subject = " ".join(T.mask_line(subject).split()) if subject and subject.strip() else None
    out_body = T.mask_text(body).strip("\n") + "\n" if body and body.strip() else None
    return out_subject or default_subject, out_body or default_body
