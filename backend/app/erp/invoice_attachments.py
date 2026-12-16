"""Begleitpapiere zur Rechnung (0.3.0, Nr. 82).

Zu jedem Beleg (auch ohne Auftrag oder Lieferschein) lassen sich im Entwurf Begleitpapiere ablegen,
z. B. unterschriebene Lieferscheine – PDF, JPG oder PNG, geprüft wie alle Uploads (Dateityp,
Virenprüfung, Bild-Metadaten entfernt). Mit dem Ausgeben werden sie festgeschrieben: danach gibt
es keine Funktion zum Ändern oder Entfernen mehr.

Versand: die Rechnung (PDF/A-3 mit eingebetteter XML) zuerst, danach jedes Begleitpapier als eigene
Datei in der festgelegten Reihenfolge. In der XML stehen sie als zusätzliche Belege (EN 16931,
BG-24); in der XRechnung sind sie zusätzlich eingebettet.

Das Audit-Protokoll enthält nur Anzahl, Typ und Größe – keine Dateinamen (SEC-003).
"""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from app import audit
from app.core.config import get_settings
from app.erp.models import ErpInvoice, ErpInvoiceAttachment
from app.files.attachments import CheckedFile
from app.models import User

#: Erlaubte Dateitypen (EN 16931 BT-125 erlaubt u. a. PDF, PNG, JPEG)
ALLOWED = {"application/pdf", "image/png", "image/jpeg"}
ALLOWED_TEXT = "PDF, JPG oder PNG"
#: Dokumentart „Rechnungsbegründende Unterlagen“ (UNTDID 1001, BT-122/BG-24)
TYPE_CODE = "916"


class AttachmentError(ValueError):
    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Limits:
    max_files: int
    max_file_bytes: int
    max_total_bytes: int


def limits() -> Limits:
    s = get_settings()
    return Limits(
        s.invoice_attachment_max_files, s.invoice_attachment_max_bytes, s.invoice_mail_max_bytes
    )


def mib(value: int) -> str:
    return f"{value / (1024 * 1024):.1f}".replace(".", ",").removesuffix(",0") + " MB"


def listing(db: Session, invoice_id: uuid.UUID) -> list[ErpInvoiceAttachment]:
    """Begleitpapiere ohne Inhalt, in Versandreihenfolge."""
    return list(
        db.execute(
            select(ErpInvoiceAttachment)
            .options(defer(ErpInvoiceAttachment.content))
            .where(ErpInvoiceAttachment.invoice_id == invoice_id)
            .order_by(ErpInvoiceAttachment.position)
        ).scalars()
    )


def with_content(db: Session, invoice_id: uuid.UUID) -> list[ErpInvoiceAttachment]:
    return list(
        db.execute(
            select(ErpInvoiceAttachment)
            .where(ErpInvoiceAttachment.invoice_id == invoice_id)
            .order_by(ErpInvoiceAttachment.position)
        ).scalars()
    )


def total_bytes(db: Session, invoice_id: uuid.UUID) -> int:
    return int(
        db.execute(
            select(func.coalesce(func.sum(ErpInvoiceAttachment.size_bytes), 0)).where(
                ErpInvoiceAttachment.invoice_id == invoice_id
            )
        ).scalar_one()
    )


def get(db: Session, inv: ErpInvoice, attachment_id: uuid.UUID) -> ErpInvoiceAttachment | None:
    """Objektbezug (AUTH-010): nur Begleitpapiere genau dieses Belegs."""
    row = db.get(ErpInvoiceAttachment, attachment_id)
    return row if row is not None and row.invoice_id == inv.id else None


def _draft(inv: ErpInvoice) -> None:
    if inv.status != "draft":
        raise AttachmentError(
            "Begleitpapiere lassen sich nur im Entwurf ändern – der Beleg ist bereits ausgegeben."
        )


def _audit(db: Session, user: User, inv: ErpInvoice, action: str, **details) -> None:
    audit.record(
        db,
        f"erp.invoice.{action}",
        actor_id=user.id,
        entity="erp_invoice",
        entity_id=inv.id,
        details=details,
    )


def add(db: Session, user: User, inv: ErpInvoice, checked: CheckedFile) -> ErpInvoiceAttachment:
    """Legt ein geprüftes Begleitpapier an. Der Aufrufer hat den Beleg gesperrt und committet."""
    _draft(inv)
    if checked.content_type not in ALLOWED:
        raise AttachmentError(
            f"Dieser Dateityp ist als Begleitpapier nicht erlaubt. Erlaubt sind {ALLOWED_TEXT}.",
            422,
        )
    lim = limits()
    rows = listing(db, inv.id)
    if len(rows) >= lim.max_files:
        raise AttachmentError(
            f"Es sind höchstens {lim.max_files} Begleitpapiere je Beleg möglich.", 422
        )
    size = len(checked.data)
    if size > lim.max_file_bytes:
        raise AttachmentError(
            f"Die Datei ist zu groß (höchstens {mib(lim.max_file_bytes)} je Begleitpapier).", 413
        )
    if sum(r.size_bytes for r in rows) + size > lim.max_total_bytes:
        raise AttachmentError(
            "Zusammen wären die Begleitpapiere zu groß für eine E-Mail "
            f"(höchstens {mib(lim.max_total_bytes)} mit der Rechnung).",
            413,
        )
    row = ErpInvoiceAttachment(
        invoice_id=inv.id,
        position=max((r.position for r in rows), default=0) + 1,
        filename=checked.filename[:200],
        content_type=checked.content_type,
        content=checked.data,
        size_bytes=size,
        sha256=checked.sha256,
        scan_status=checked.scan_status,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    _audit(
        db,
        user,
        inv,
        "attachment_added",
        type=checked.content_type,
        size=size,
        scan=checked.scan_status,
        count=len(rows) + 1,
    )
    return row


def remove(db: Session, user: User, inv: ErpInvoice, attachment_id: uuid.UUID) -> None:
    _draft(inv)
    row = get(db, inv, attachment_id)
    if row is None:
        raise AttachmentError("Begleitpapier nicht gefunden.", 404)
    db.delete(row)
    db.flush()
    rest = listing(db, inv.id)
    _renumber(db, rest)
    _audit(db, user, inv, "attachment_removed", count=len(rest))


def reorder(db: Session, user: User, inv: ErpInvoice, ids: list[uuid.UUID]) -> None:
    """Neue Versandreihenfolge; ``ids`` muss genau die Begleitpapiere des Belegs enthalten."""
    _draft(inv)
    rows = listing(db, inv.id)
    if len(ids) != len(set(ids)) or set(ids) != {r.id for r in rows}:
        raise AttachmentError(
            "Die Liste der Begleitpapiere hat sich geändert. Bitte neu laden.", 409
        )
    by_id = {r.id: r for r in rows}
    _renumber(db, [by_id[i] for i in ids])
    _audit(db, user, inv, "attachments_reordered", count=len(rows))


def _renumber(db: Session, rows: list[ErpInvoiceAttachment]) -> None:
    # zweistufig, damit nie zwei Zeilen dieselbe Position haben müssten
    for offset, row in enumerate(rows, start=1):
        row.position = 10_000 + offset
    db.flush()
    for offset, row in enumerate(rows, start=1):
        row.position = offset
    db.flush()


def delete_all(db: Session, invoice_id: uuid.UUID) -> None:
    """Nur beim Löschen eines Entwurfs."""
    for row in listing(db, invoice_id):
        db.delete(row)
    db.flush()


# ===================================================================== Versand und E-Rechnung

_UNSAFE = re.compile(r"[^\w.\- ]+", re.UNICODE)


def mail_filename(position: int, filename: str) -> str:
    """Eindeutiger Dateiname im Versand und in der XML: ``Anlage-01_<Name>``."""
    clean = _UNSAFE.sub("_", filename).strip(" ._") or "Begleitpapier"
    return f"Anlage-{position:02d}_{clean}"[:120]


def reference_id(invoice_number: str | None, position: int) -> str:
    """Kennung des zusätzlichen Belegs (BT-122)."""
    return f"{invoice_number or 'ENTWURF'}-A{position:02d}"


def check_mail_size(invoice_bytes: int, attachments_bytes: int) -> None:
    lim = limits()
    if invoice_bytes + attachments_bytes > lim.max_total_bytes:
        raise AttachmentError(
            "Rechnung und Begleitpapiere sind zusammen zu groß für eine E-Mail "
            f"({mib(invoice_bytes + attachments_bytes)}, höchstens {mib(lim.max_total_bytes)}). "
            "Bitte Begleitpapiere verkleinern oder weglassen.",
            422,
        )
