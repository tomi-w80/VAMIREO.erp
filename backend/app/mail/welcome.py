"""Zugangsdaten per E-Mail an neue Benutzer (Nr. 39, ADR 0008).

Die E-Mail enthält Adresse, Benutzername, Startpasswort und Rollen. Weil ein Passwort per
E-Mail verschickt wird, muss es bei der ersten Anmeldung geändert werden (`must_change_password`).
Das Passwort wird nirgends gespeichert oder protokolliert – nur in diese eine Nachricht geschrieben.
Texte kommen aus den Vorlagen (:mod:`app.mail.templates`, TA-M05).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.files import organization as ORG
from app.mail import config as mail_config
from app.mail import smtp, templates
from app.models import ERP_ROLES, ROLE_LABELS, AuthSource, User


def _common(db: Session, user: User) -> dict[str, str]:
    organization = ORG.get(db, ORG.ORG_NAME)
    return {
        "name": user.display_name,
        "einrichtung_zusatz": f" ({organization})" if organization else "",
        "adresse": get_settings().public_url or "erhalten Sie von Ihrer Administration",
        "benutzername": user.username,
        "rollen": ", ".join(ROLE_LABELS.get(r, r) for r in sorted(user.role_names)) or "noch keine",
    }


def compose(db: Session, user: User, password: str, *, reset: bool = False) -> tuple[str, str]:
    values = _common(db, user) | {"passwort": password}
    return templates.render(db, "welcome_reset" if reset else "welcome", values)


def send(db: Session, user: User, password: str, *, reset: bool = False) -> str:
    """Verschickt die Zugangsdaten. Ergebnis: "sent", "disabled", "no_address" oder Fehlercode."""
    config = mail_config.load(db)
    if not smtp.enabled(config):
        return "disabled"
    if not user.email:
        return "no_address"
    subject, body = compose(db, user, password, reset=reset)
    try:
        smtp.send(user.email, subject, body, config=config)
    except smtp.MailError as exc:
        return exc.code
    return "sent"


# ------------------------------------------------- Begrüßung ohne Passwort (AD, Nr. 48)

#: Anlass der Begrüßung ohne Passwort
INFO_KINDS = ("new", "linked", "repeat")


def _warehouses(db: Session, user: User) -> list[str]:
    """Lager, die die Person im ERP sieht (direkt und über Lagergruppen)."""
    from app.erp.access import visible_warehouses
    from app.erp.models import ErpWarehouse

    if not user.role_names & ERP_ROLES:
        return []
    allowed = visible_warehouses(db, user)
    if allowed is None:
        return ["alle Lager"]
    if not allowed:
        return []
    stmt = (
        select(ErpWarehouse)
        .where(ErpWarehouse.is_active.is_(True), ErpWarehouse.id.in_(allowed))
        .order_by(ErpWarehouse.code)
    )
    return [f"{w.code} {w.name}" for w in db.execute(stmt).scalars()]


def compose_info(db: Session, user: User, *, kind: str = "new") -> tuple[str, str]:
    """Begrüßung ohne Passwort: Adresse, Anmeldename, Rollen, Lager (Nr. 48)."""
    warehouses = _warehouses(db, user)
    if user.auth_source == AuthSource.LDAP:
        sign_in = "Ihr Windows-Passwort (wie bei der Anmeldung am PC)"
        how = (
            "Melden Sie sich mit Ihrem Windows-Anmeldenamen und Ihrem Windows-Passwort an. "
            "Ein eigenes Passwort für VAMIREO.erp gibt es nicht."
        )
    else:
        sign_in = "Ihr bisheriges Passwort für VAMIREO.erp"
        how = (
            "Falls Sie Ihr Passwort nicht mehr wissen, wenden Sie sich bitte an Ihre "
            "Administration – aus Sicherheitsgründen steht es nicht in dieser E-Mail."
        )
    values = _common(db, user) | {
        "passwort_hinweis": sign_in,
        "lager_zeile": f"  Lager:         {', '.join(warehouses)}" if warehouses else "",
        "anmeldehinweis": how,
        "rollen_hinweis": ""
        if user.role_names
        else "Für Ihr Konto sind noch keine Rollen vergeben. Sie können sich anmelden, sehen "
        "aber erst Inhalte, wenn die Administration Rollen vergeben hat.",
    }
    return templates.render(db, f"info_{kind}", values)


def send_info(db: Session, user: User, *, kind: str = "new") -> str:
    """Begrüßung ohne Passwort verschicken. Ergebnis wie `send`."""
    config = mail_config.load(db)
    if not smtp.enabled(config):
        return "disabled"
    if not user.email:
        return "no_address"
    subject, body = compose_info(db, user, kind=kind)
    try:
        smtp.send(user.email, subject, body, config=config)
    except smtp.MailError as exc:
        return exc.code
    return "sent"
