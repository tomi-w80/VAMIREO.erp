"""Versand der Verkaufsbelege per E-Mail (0.29.0, Nr. 53 g).

Empfänger ist die E-Mail-Adresse des gewählten Ansprechpartners, sonst die des Kunden; eine
abweichende Adresse kann angegeben werden. Jeder Versuch wird protokolliert (auch Fehler). Ins
Prüfprotokoll gelangen nur Ergebnis und Fehlercode, nie Adresse oder Inhalt (SEC-003).
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.erp import sales as S
from app.erp.models import ErpPartner, ErpPartnerContact, ErpSalesDocumentMail
from app.mail import config as mail_config
from app.mail import smtp
from app.models import User

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class MailFailed(Exception):
    """Versand nicht möglich; ``status`` und ``detail`` für die HTTP-Antwort."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


@dataclass
class MailEntry:
    sent_at: datetime
    status: str
    error: str | None
    recipient: str | None
    revision: int | None
    sent_by: str | None


def default_recipient(db: Session, partner: ErpPartner, contact_id: uuid.UUID | None) -> str | None:
    contact = db.get(ErpPartnerContact, contact_id) if contact_id else None
    if contact is not None and contact.email:
        return contact.email
    return partner.email or None


def body_text(
    db: Session, title: str, number: str, salutation: str | None, supporting: int = 0
) -> str:
    company = S.company(db)
    sender = company.get("name") or "VAMIREO"
    greeting = f"Guten Tag {salutation}," if salutation else "Guten Tag,"
    extra = ""
    if supporting == 1:
        extra = " Das Begleitpapier liegt als eigene Datei bei."
    elif supporting > 1:
        extra = f" Die {supporting} Begleitpapiere liegen als eigene Dateien bei."
    return (
        f"{greeting}\n\n"
        f"anbei erhalten Sie {title} {number} als PDF.{extra}\n\n"
        "Bei Fragen antworten Sie gern auf diese E-Mail.\n\n"
        f"Mit freundlichen Grüßen\n{sender}\n"
    )


def send(  # noqa: PLR0913
    db: Session,
    user: User,
    *,
    kind: str,
    document_id: uuid.UUID,
    revision: int | None,
    to: str | None,
    subject: str,
    body: str,
    filename: str,
    pdf: bytes,
    extra: list[tuple[str, str, bytes]] | None = None,
) -> None:
    """Sendet, protokolliert und schreibt das Prüfprotokoll. Der Aufrufer committet."""
    address = (to or "").strip()
    if address and not EMAIL_RE.match(address):
        raise MailFailed(422, "Bitte eine gültige E-Mail-Adresse angeben.")
    error: str | None = None
    if not address:
        error = "no_recipient"
    else:
        try:
            smtp.send(
                address,
                subject,
                body,
                # Beleg zuerst, danach Begleitpapiere in ihrer Reihenfolge (Nr. 82)
                attachments=[(filename, "application/pdf", pdf), *(extra or [])],
                config=mail_config.load(db),
                automatic=False,
            )
        except smtp.MailError as exc:
            error = exc.code
    db.add(
        ErpSalesDocumentMail(
            document_kind=kind,
            document_id=document_id,
            revision=revision,
            status="error" if error else "ok",
            error_code=error,
            recipient=address or None,
            created_by=user.id,
        )
    )
    audit.record(
        db,
        f"erp.{kind}.mail",
        actor_id=user.id,
        entity={
            "quote": "erp_quote",
            "delivery": "erp_delivery_note",
            "invoice": "erp_invoice",
        }.get(kind, "erp_sales_order"),
        entity_id=document_id,
        details={
            "status": "error" if error else "ok",
            "code": error,
            "revision": revision,
            **({"attachments": len(extra)} if extra else {}),
        },
    )
    db.commit()
    if error == "no_recipient":
        raise MailFailed(
            422,
            "Weder beim Ansprechpartner noch beim Kunden ist eine E-Mail-Adresse hinterlegt. "
            "Bitte ergänzen oder eine Adresse angeben.",
        )
    if error:
        raise MailFailed(502, f"E-Mail nicht versendet: {smtp.reason(error)}")


def history(db: Session, kind: str, document_id: uuid.UUID) -> list[MailEntry]:
    rows = list(
        db.execute(
            select(ErpSalesDocumentMail)
            .where(
                ErpSalesDocumentMail.document_kind == kind,
                ErpSalesDocumentMail.document_id == document_id,
            )
            .order_by(ErpSalesDocumentMail.created_at.desc())
        ).scalars()
    )
    users = {r.created_by for r in rows if r.created_by}
    names = (
        dict(db.execute(select(User.id, User.display_name).where(User.id.in_(users))).all())
        if users
        else {}
    )
    return [
        MailEntry(
            sent_at=r.created_at,
            status=r.status,
            error=smtp.reason(r.error_code)
            if r.error_code and r.error_code != "no_recipient"
            else ("keine Adresse" if r.error_code else None),
            recipient=r.recipient,
            revision=r.revision,
            sent_by=names.get(r.created_by),
        )
        for r in rows
    ]
