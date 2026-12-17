"""E-Mail-Vorlagen mit Platzhaltern (TA-M05, HL-407).

Jede Vorlage hat Betreff und Text mit Platzhaltern in doppelten geschweiften Klammern, z. B.
``{{name}}``. Die Systemadministration kann sie in Sys bearbeiten; gespeichert wird je Vorlage die
Einstellung ``mail_template:<schlüssel>`` (JSON). Ohne gespeicherte Fassung gilt der Standardtext.

- Ersetzt wird in **einem** Durchgang: Ein Wert, der selbst ``{{…}}`` enthält, wird nicht noch
  einmal ausgewertet.
- Werte werden **maskiert**: Steuerzeichen entfallen, im Betreff auch Zeilenumbrüche (sonst ließen
  sich weitere Kopfzeilen einschleusen).
- Unbekannte Platzhalter werden beim Speichern abgelehnt, ebenso eine Vorlage ohne ihre
  Pflicht-Platzhalter (z. B. das Passwort in der Zugangsmail).
- Mehr als eine Leerzeile hintereinander wird zu einer – so bleiben leere Platzhalter ohne Lücke.
"""

import json
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.files import organization as ORG

PREFIX = "mail_template:"
MAX_SUBJECT = 200
MAX_BODY = 10_000
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass(frozen=True)
class Placeholder:
    name: str
    description: str
    sample: str
    required: bool = False


@dataclass(frozen=True)
class Template:
    key: str
    label: str
    description: str
    subject: str
    body: str
    placeholders: tuple[Placeholder, ...]


_NAME = Placeholder("name", "Anzeigename der Empfängerin oder des Empfängers", "Monika Beispiel")
_ORG = Placeholder(
    "einrichtung_zusatz",
    "„ (Name der Einrichtung)“ mit Leerzeichen davor, leer ohne Einrichtungsnamen",
    " (Musterhilfe gGmbH)",
)
_URL = Placeholder(
    "adresse",
    "Adresse von VAMIREO.erp oder „erhalten Sie von Ihrer Administration“",
    "https://doku.example.org",
)
_USER = Placeholder("benutzername", "Anmeldename", "monika.beispiel", required=True)
_ROLES = Placeholder("rollen", "vergebene Rollen", "Betreuungskraft")
_UNEXPECTED = (
    "Falls Sie diese E-Mail nicht erwartet haben, wenden Sie sich bitte an Ihre Administration."
)

_ACCESS_BLOCK = (
    """  Adresse:       {{adresse}}
  Benutzername:  {{benutzername}}
  Passwort:      {{passwort}}
  Rollen:        {{rollen}}

Bitte melden Sie sich an und ändern Sie das Passwort – VAMIREO.erp fordert Sie bei der ersten \
Anmeldung dazu auf. Erst danach können Sie mit VAMIREO.erp arbeiten.

Diese E-Mail enthält ein Passwort. Bitte löschen Sie sie, sobald Sie Ihr Passwort geändert haben, \
und geben Sie die Zugangsdaten nicht weiter.

"""
    + _UNEXPECTED
)

_INFO_BLOCK = (
    """  Adresse:       {{adresse}}
  Anmeldename:   {{benutzername}}
  Passwort:      {{passwort_hinweis}}
  Rollen:        {{rollen}}
{{lager_zeile}}

{{anmeldehinweis}}

{{rollen_hinweis}}

"""
    + _UNEXPECTED
)

_INFO_PLACEHOLDERS = (
    _NAME,
    _ORG,
    _URL,
    _USER,
    _ROLES,
    Placeholder(
        "passwort_hinweis",
        "welches Passwort gilt (Windows-Passwort bzw. bisheriges Passwort)",
        "Ihr Windows-Passwort (wie bei der Anmeldung am PC)",
    ),
    Placeholder(
        "lager_zeile",
        "Zeile mit den sichtbaren Lagern, leer ohne Lager",
        "  Lager:         L01 Hauptlager",
    ),
    Placeholder(
        "anmeldehinweis",
        "wie die Anmeldung funktioniert",
        "Melden Sie sich mit Ihrem Windows-Anmeldenamen und Ihrem Windows-Passwort an.",
    ),
    Placeholder("rollen_hinweis", "Hinweis, wenn noch keine Rollen vergeben sind, sonst leer", ""),
)

TEMPLATES: dict[str, Template] = {
    t.key: t
    for t in (
        Template(
            key="version_notice",
            label="Hinweis auf neue Version",
            description="Nach einem Update an Leitung und Administration (Nr. 36, TA-M07).",
            subject="VAMIREO.erp wurde auf Version {{version}} aktualisiert",
            body="""Guten Tag {{name}},

VAMIREO.erp{{einrichtung_zusatz}} wurde auf Version {{version}} aktualisiert{{bisher_zusatz}}.

{{aenderungen}}

Alle Änderungen finden Sie in VAMIREO.erp unter „Software-Info“.
{{adresse_link}}

Falls die Oberfläche noch die alte Version zeigt, laden Sie die Seite bitte einmal neu.

Diese Nachricht wurde automatisch verschickt, weil für Ihr Konto (Leitung oder Administration) \
eine E-Mail-Adresse hinterlegt ist. Sie können die Adresse in VAMIREO.erp unter „Mein Profil“ \
ändern oder entfernen.""",
            placeholders=(
                _NAME,
                _ORG,
                Placeholder("version", "neue Version", "0.4.0", required=True),
                Placeholder(
                    "bisher_zusatz",
                    "„ (bisher 0.3.0)“ oder leer beim ersten Start",
                    " (bisher 0.3.0)",
                ),
                Placeholder(
                    "aenderungen",
                    "Neuerungen aus dem Changelog",
                    "Neu in Version 0.4.0 – Beispiel:\n  - Eine Änderung",
                ),
                Placeholder(
                    "adresse_link",
                    "Adresse von VAMIREO.erp, leer ohne Adresse",
                    "https://doku.example.org",
                ),
            ),
        ),
        Template(
            key="welcome",
            label="Zugangsdaten für neue Konten",
            description="Beim Anlegen eines lokalen Kontos mit Startpasswort (Nr. 39).",
            subject="Ihr Zugang zu VAMIREO.erp",
            body="Guten Tag {{name}},\n\nfür Sie wurde ein Zugang zu "
            "VAMIREO.erp{{einrichtung_zusatz}} eingerichtet.\n\n" + _ACCESS_BLOCK,
            placeholders=(
                _NAME,
                _ORG,
                _URL,
                _USER,
                Placeholder("passwort", "Startpasswort", "Start-Passwort-1", required=True),
                _ROLES,
            ),
        ),
        Template(
            key="welcome_reset",
            label="Neues Passwort",
            description="Wenn die Administration ein neues Startpasswort vergibt.",
            subject="VAMIREO.erp: Ihr neues Passwort",
            body="Guten Tag {{name}},\n\nfür Ihren Zugang zu VAMIREO.erp{{einrichtung_zusatz}} "
            "wurde ein neues Passwort vergeben.\n\n" + _ACCESS_BLOCK,
            placeholders=(
                _NAME,
                _ORG,
                _URL,
                _USER,
                Placeholder("passwort", "neues Startpasswort", "Start-Passwort-1", required=True),
                _ROLES,
            ),
        ),
        Template(
            key="info_new",
            label="Begrüßung ohne Passwort",
            description="Neues Konto ohne Passwort in der Mail, z. B. aus dem AD (Nr. 48).",
            subject="Ihr Zugang zu VAMIREO.erp",
            body="Guten Tag {{name}},\n\nfür Sie wurde ein Zugang zu "
            "VAMIREO.erp{{einrichtung_zusatz}} eingerichtet.\n\n" + _INFO_BLOCK,
            placeholders=_INFO_PLACEHOLDERS,
        ),
        Template(
            key="info_linked",
            label="Umstellung auf das Windows-Konto",
            description="Ein lokales Konto wurde mit dem AD-Konto verbunden (Nr. 48).",
            subject="VAMIREO.erp: Anmeldung jetzt mit Ihrem Windows-Konto",
            body="Guten Tag {{name}},\n\nIhr Zugang zu VAMIREO.erp{{einrichtung_zusatz}} wurde "
            "auf Ihr Windows-Konto umgestellt.\n\n" + _INFO_BLOCK,
            placeholders=_INFO_PLACEHOLDERS,
        ),
        Template(
            key="info_repeat",
            label="Zugangsdaten erneut senden",
            description="Die Administration schickt die Angaben zum Zugang noch einmal (Nr. 48).",
            subject="Ihr Zugang zu VAMIREO.erp",
            body="Guten Tag {{name}},\n\nhier noch einmal die Angaben zu Ihrem Zugang zu "
            "VAMIREO.erp{{einrichtung_zusatz}}.\n\n" + _INFO_BLOCK,
            placeholders=_INFO_PLACEHOLDERS,
        ),
        Template(
            key="test",
            label="Testmail",
            description="„Testmail senden“ in Sys → E-Mail-Versand (TA-M02).",
            subject="VAMIREO.erp: Testnachricht",
            body="Guten Tag {{name}},\n\nder E-Mail-Versand von VAMIREO.erp ist eingerichtet und "
            "funktioniert.\n\nVersion {{version}}",
            placeholders=(_NAME, Placeholder("version", "laufende Version", "0.4.0")),
        ),
    )
}


class TemplateError(ValueError):
    pass


def current(db: Session, key: str) -> tuple[str, str, bool]:
    """Betreff, Text und ob eine eigene Fassung gespeichert ist."""
    template = TEMPLATES[key]
    raw = ORG.get(db, PREFIX + key)
    if not raw:
        return template.subject, template.body, False
    data = json.loads(raw)
    return data["subject"], data["body"], True


def validate(key: str, subject: str, body: str) -> None:
    check(TEMPLATES[key], subject, body)


def check(template: Template, subject: str, body: str) -> None:
    """Betreff und Text einer Vorlage prüfen (auch für die Belegvorlagen in VAMIREO.erp)."""
    if not subject.strip() or len(subject) > MAX_SUBJECT:
        raise TemplateError(f"Der Betreff muss 1 bis {MAX_SUBJECT} Zeichen lang sein.")
    if "\n" in subject or "\r" in subject:
        raise TemplateError("Der Betreff darf keinen Zeilenumbruch enthalten.")
    if not body.strip() or len(body) > MAX_BODY:
        raise TemplateError(f"Der Text muss 1 bis {MAX_BODY} Zeichen lang sein.")
    known = {p.name for p in template.placeholders}
    used = set(_PLACEHOLDER.findall(subject)) | set(_PLACEHOLDER.findall(body))
    unknown = sorted(used - known)
    if unknown:
        raise TemplateError(
            "Unbekannte Platzhalter: " + ", ".join("{{" + u + "}}" for u in unknown)
        )
    missing = sorted(p.name for p in template.placeholders if p.required and p.name not in used)
    if missing:
        raise TemplateError(
            "Diese Platzhalter sind Pflicht: " + ", ".join("{{" + m + "}}" for m in missing)
        )


def save(db: Session, key: str, subject: str, body: str, actor) -> None:  # noqa: ANN001
    validate(key, subject, body)
    ORG.put(db, PREFIX + key, json.dumps({"subject": subject, "body": body}), actor)


def reset(db: Session, key: str, actor) -> None:  # noqa: ANN001
    ORG.put(db, PREFIX + key, None, actor)


def _mask(value: str, *, single_line: bool) -> str:
    value = _CONTROL.sub("", value.replace("\r", ""))
    return " ".join(value.split()) if single_line else value


def mask_line(value: str) -> str:
    """Freitext für eine Kopfzeile (Betreff): ohne Steuerzeichen und Zeilenumbrüche."""
    return _mask(value, single_line=True)


def mask_text(value: str) -> str:
    """Freitext für den Text einer E-Mail: ohne Steuerzeichen, Zeilenumbrüche bleiben."""
    return _mask(value, single_line=False)


def fill(subject: str, body: str, values: dict[str, str]) -> tuple[str, str]:
    def substitute(text: str, single_line: bool) -> str:
        return _PLACEHOLDER.sub(
            lambda m: _mask(values.get(m.group(1), ""), single_line=single_line), text
        )

    filled = substitute(body, single_line=False)
    lines = [line.rstrip() for line in filled.split("\n")]
    filled = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")
    return substitute(subject, single_line=True).strip(), filled


def render(db: Session, key: str, values: dict[str, str]) -> tuple[str, str]:
    subject, body, _ = current(db, key)
    return fill(subject, body, values)


def sample_values(key: str) -> dict[str, str]:
    return {p.name: p.sample for p in TEMPLATES[key].placeholders}
