"""Eigene Formulare für Verkaufsbelege (0.37.1, Nr. 66 F1–F10, ADR 0013).

- Ein Formular ist Briefpapier als PDF (A4 hoch, ohne Formularfelder, Schriften eingebettet; F9)
  mit Briefkopf, Absenderzeile und Fußzeile. VAMIREO setzt den Beleg ohne diese Teile und legt
  jede Seite auf Seite 1 bzw. die Folgeseite des Formulars (F2, F4).
- Fassungen mit „gültig ab“ sind unveränderlich (F8); ein Beleg nutzt die Fassung, die an seinem
  Belegdatum gilt.
- Zuordnung zu Mitarbeitenden direkt oder über Gruppen wie bei der Lagerzuordnung (F7); im
  Belegkopf stehen nur die zugeordneten, aktiven Formulare der passenden Belegart zur Wahl.
  Stornorechnung ohne eigenes Formular → Formular für Gutschriften (v2).
- Ohne Formular bleibt der Briefkopf aus den Firmendaten (v1).
"""

import io
import json
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.erp.models import (
    FORM_KINDS,
    ErpForm,
    ErpFormGroup,
    ErpFormUser,
    ErpFormVersion,
    ErpGroupUser,
    ErpWarehouseGroup,
)
from app.files import attachments
from app.models import User

KIND_LABELS = {
    "quote": "Angebot",
    "order": "Auftragsbestätigung",
    "delivery": "Lieferschein",
    "invoice": "Rechnung",
    "credit": "Gutschrift",
    "cancellation": "Stornorechnung",
    "purchase": "Bestellung",
}
assert set(KIND_LABELS) == set(FORM_KINDS)

#: A4 in Punkt (210 × 297 mm) mit Toleranz
A4 = (595.28, 841.89)
TOLERANCE = 3
MAX_BYTES = 5 * 1024 * 1024
MM = Decimal("2.834645669")  # 72 / 25,4


class FormError(ValueError):
    """Meldung für Benutzer (ohne Dateiinhalt)."""


@dataclass(frozen=True)
class Margins:
    """Ränder des Belegtexts in mm (F3); Vorgabe = das bisherige Layout."""

    top_first: Decimal = Decimal(52)
    top_later: Decimal = Decimal(40)
    bottom: Decimal = Decimal(36)
    left: Decimal = Decimal(20)
    right: Decimal = Decimal(15)

    def check(self) -> None:
        if not (Decimal(5) <= self.left <= Decimal(60) and Decimal(5) <= self.right <= Decimal(60)):
            raise FormError("Rand links und rechts: zwischen 5 und 60 mm.")
        if not Decimal(40) <= self.top_first <= Decimal(120):
            raise FormError(
                "Oberer Rand Seite 1: zwischen 40 und 120 mm (Anschriftfeld DIN 5008 Form B ab "
                "45 mm)."
            )
        if not Decimal(5) <= self.top_later <= Decimal(150):
            raise FormError("Oberer Rand der Folgeseiten: zwischen 5 und 150 mm.")
        if not Decimal(5) <= self.bottom <= Decimal(120):
            raise FormError("Unterer Rand: zwischen 5 und 120 mm.")


@dataclass(frozen=True)
class FormPages:
    """Was der PDF-Satz braucht: das Formular-PDF und die Ränder."""

    content: bytes
    margins: Margins


def margins_of(version: ErpFormVersion) -> Margins:
    return Margins(
        version.margin_top_first,
        version.margin_top_later,
        version.margin_bottom,
        version.margin_left,
        version.margin_right,
    )


# ===================================================================== Prüfung beim Hochladen


def _font_embedded(font) -> bool:  # noqa: ANN001
    font = font.get_object()
    subtype = font.get("/Subtype")
    if subtype == "/Type3":
        return True
    if subtype == "/Type0":
        descendants = font.get("/DescendantFonts")
        if not descendants:
            return False
        font = descendants[0].get_object()
    descriptor = font.get("/FontDescriptor")
    if descriptor is None:
        return False
    descriptor = descriptor.get_object()
    return any(key in descriptor for key in ("/FontFile", "/FontFile2", "/FontFile3"))


def _fonts(resources, seen: set) -> list:  # noqa: ANN001
    """Alle Schriften einer Seite, auch in Formular-XObjects (rekursiv)."""
    if resources is None:
        return []
    resources = resources.get_object()
    out = list((resources.get("/Font") or {}).values())
    for xobject in (resources.get("/XObject") or {}).values():
        ref = getattr(xobject, "idnum", None)
        if ref in seen:
            continue
        seen.add(ref)
        obj = xobject.get_object()
        if obj.get("/Subtype") == "/Form":
            out += _fonts(obj.get("/Resources"), seen)
    return out


def check_pdf(raw: bytes, filename: str | None) -> tuple[attachments.CheckedFile, int]:
    """Prüfungen aus ADR 0003 (Typ am Inhalt, kein JavaScript, Virenprüfung) und für Formulare:
    A4 hoch, eine oder zwei Seiten, keine Formularfelder, keine Verschlüsselung, alle Schriften
    eingebettet (F9). Liefert die geprüfte Datei und die Seitenzahl."""
    if len(raw) > MAX_BYTES:
        raise FormError("Das Formular ist größer als 5 MB.")
    try:
        checked = attachments.check_upload(raw, filename)
    except attachments.UploadRejected as exc:
        raise FormError(str(exc)) from None
    if checked.content_type != "application/pdf":
        raise FormError("Bitte ein PDF hochladen.")
    try:
        reader = PdfReader(io.BytesIO(checked.data))
        if reader.is_encrypted:
            raise FormError("Das PDF ist verschlüsselt oder mit Kennwort geschützt.")
        pages = list(reader.pages)
        root = reader.trailer["/Root"].get_object()
    except PdfReadError:
        raise FormError("Das PDF ist beschädigt.") from None
    if len(pages) not in (1, 2):
        raise FormError("Das Formular braucht eine oder zwei Seiten (Seite 1 und Folgeseite).")
    acro = root.get("/AcroForm")
    if acro is not None and acro.get_object().get("/Fields"):
        raise FormError("Das PDF enthält Formularfelder – bitte ohne Felder speichern.")
    seen: set = set()
    for number, page in enumerate(pages, start=1):
        box = page.mediabox
        width, height = float(box.width), float(box.height)
        rotated = (page.get("/Rotate") or 0) % 180 != 0
        if rotated or abs(width - A4[0]) > TOLERANCE or abs(height - A4[1]) > TOLERANCE:
            raise FormError(f"Seite {number} ist nicht A4 hoch (210 × 297 mm).")
        if not all(_font_embedded(f) for f in _fonts(page.get("/Resources"), seen)):
            raise FormError(
                f"Seite {number}: Nicht alle Schriften sind eingebettet – bitte beim Speichern "
                "„Schriften einbetten“ bzw. PDF/A wählen."
            )
    return checked, len(pages)


# ===================================================================== Auswahl und Fassung


def visible_ids(db: Session, user: User) -> set[uuid.UUID]:
    """Formulare der Person: direkt zugeordnet oder über eine aktive Gruppe (F7)."""
    direct = select(ErpFormUser.form_id).where(ErpFormUser.user_id == user.id)
    via_groups = (
        select(ErpFormGroup.form_id)
        .join(ErpGroupUser, ErpGroupUser.group_id == ErpFormGroup.group_id)
        .join(ErpWarehouseGroup, ErpWarehouseGroup.id == ErpFormGroup.group_id)
        .where(ErpGroupUser.user_id == user.id, ErpWarehouseGroup.is_active.is_(True))
    )
    return set(db.execute(direct).scalars()) | set(db.execute(via_groups).scalars())


def choices(db: Session, user: User, kind: str) -> list[ErpForm]:
    """Aktive, zugeordnete Formulare für eine Belegart (Stornorechnung: auch Gutschrift, v2)."""
    ids = visible_ids(db, user)
    if not ids:
        return []
    forms = db.execute(
        select(ErpForm)
        .where(ErpForm.id.in_(ids), ErpForm.is_active.is_(True))
        .order_by(ErpForm.name)
    ).scalars()
    wanted = {kind} | ({"credit"} if kind == "cancellation" else set())
    return [f for f in forms if wanted & set(f.kind_list)]


def default_for(db: Session, user: User, kind: str) -> uuid.UUID | None:
    """Vorschlag für einen neuen Beleg: das Formular, wenn genau eines zur Wahl steht."""
    found = choices(db, user, kind)
    if kind == "cancellation":
        own = [f for f in found if "cancellation" in f.kind_list]
        found = own or found
    return found[0].id if len(found) == 1 else None


def fits(form: ErpForm, kind: str) -> bool:
    """Passt das Formular zur Belegart? Stornorechnung: auch das Gutschriftformular (v2)."""
    return kind in form.kind_list or (kind == "cancellation" and "credit" in form.kind_list)


def carry(db: Session, user: User, kind: str, source: uuid.UUID | None) -> uuid.UUID | None:
    """Formular für einen Folgebeleg: das des Vorgängers, wenn es zur Belegart passt und aktiv
    ist, sonst der Vorschlag für die Person."""
    form = db.get(ErpForm, source) if source else None
    if form is not None and form.is_active and fits(form, kind):
        if kind != "cancellation" or "cancellation" in form.kind_list:
            return form.id
        own = default_for(db, user, kind)
        return own if own is not None else form.id
    return default_for(db, user, kind)


def check_choice(
    db: Session, user: User, kind: str, form_id: uuid.UUID | None, current: uuid.UUID | None
) -> None:
    """Auswahl im Belegkopf prüfen; ein schon gesetztes Formular darf bleiben (auch inaktiv)."""
    if form_id is None or form_id == current:
        return
    if form_id not in {f.id for f in choices(db, user, kind)}:
        raise FormError("Dieses Formular steht für diesen Beleg nicht zur Wahl.")


def version_at(db: Session, form_id: uuid.UUID, day: date) -> ErpFormVersion | None:
    return db.execute(
        select(ErpFormVersion)
        .where(ErpFormVersion.form_id == form_id, ErpFormVersion.valid_from <= day)
        .order_by(ErpFormVersion.valid_from.desc())
        .limit(1)
    ).scalar()


def pages_for(db: Session, form_id: uuid.UUID | None, day: date) -> FormPages | None:
    """Formular für den PDF-Satz – ohne gültige Fassung am Belegdatum der Briefkopf (v1)."""
    if form_id is None:
        return None
    version = version_at(db, form_id, day)
    if version is None:
        return None
    return FormPages(version.content, margins_of(version))


def name_of(db: Session, form_id: uuid.UUID | None) -> str | None:
    form = db.get(ErpForm, form_id) if form_id else None
    return form.name if form else None


def versions(db: Session, form_id: uuid.UUID) -> list[ErpFormVersion]:
    return list(
        db.execute(
            select(ErpFormVersion)
            .options(defer(ErpFormVersion.content))
            .where(ErpFormVersion.form_id == form_id)
            .order_by(ErpFormVersion.valid_from.desc())
        ).scalars()
    )


def _used(db: Session, form_id: uuid.UUID, since: date | None) -> bool:
    """Gibt es einen Beleg mit diesem Formular (Belegdatum ab `since`)? Geprüft werden Angebote,
    Aufträge mit ihren bestätigten Fassungen (JSON), Lieferscheine, Rechnungen samt Gutschriften
    und Stornos sowie Bestellungen an Lieferanten (0.37.5)."""
    from app.erp.models import (
        ErpDeliveryNote,
        ErpInvoice,
        ErpPurchaseOrder,
        ErpQuote,
        ErpSalesOrder,
        ErpSalesOrderRevision,
    )

    for model, column in (
        (ErpQuote, ErpQuote.quote_date),
        (ErpSalesOrder, ErpSalesOrder.order_date),
        (ErpDeliveryNote, ErpDeliveryNote.delivery_date),
        (ErpInvoice, ErpInvoice.invoice_date),
        (ErpPurchaseOrder, ErpPurchaseOrder.order_date),
    ):
        stmt = select(column).where(model.form_id == form_id)
        if since is not None:
            stmt = stmt.where(column >= since)
        if db.execute(stmt.limit(1)).first():
            return True
    # Bestätigte Auftragsfassungen tragen das Formular im unveränderlichen Stand
    revisions = db.execute(
        select(ErpSalesOrderRevision.data).where(ErpSalesOrderRevision.data.contains(str(form_id)))
    ).scalars()
    for raw in revisions:
        head = json.loads(raw).get("head", {})
        if head.get("form_id") != str(form_id):
            continue
        day = head.get("order_date")
        if since is None or day is None or date.fromisoformat(day) >= since:
            return True
    return False


def in_use(db: Session, form_id: uuid.UUID) -> bool:
    """Steht das Formular auf irgendeinem Beleg? Dann bleibt es erhalten (nur deaktivieren)."""
    return _used(db, form_id, None)


def used_since(db: Session, form_id: uuid.UUID, day: date) -> bool:
    """Gibt es einen Beleg mit diesem Formular ab `day`? Dann kann eine ab `day` gültige Fassung
    in seinem PDF stehen und bleibt unverändert (F8, Nr. 67 j)."""
    return _used(db, form_id, day)


def users_and_groups(db: Session, form_id: uuid.UUID) -> tuple[list, list]:
    users = db.execute(select(ErpFormUser.user_id).where(ErpFormUser.form_id == form_id)).scalars()
    groups = db.execute(
        select(ErpFormGroup.group_id).where(ErpFormGroup.form_id == form_id)
    ).scalars()
    return list(users), list(groups)


# ===================================================================== Überlagern


def overlay(content: bytes, form: bytes) -> bytes:
    """Jede Belegseite auf Seite 1 bzw. die Folgeseite (Seite 2, sonst wieder Seite 1) legen."""
    background = PdfReader(io.BytesIO(form)).pages
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    if reader.metadata:
        writer.add_metadata({k: str(v) for k, v in reader.metadata.items()})
    for index, page in enumerate(reader.pages):
        base = background[0] if index == 0 else background[min(1, len(background) - 1)]
        sheet = PageObject.create_blank_page(
            width=float(page.mediabox.width), height=float(page.mediabox.height)
        )
        sheet.merge_page(base)
        sheet.merge_page(page)
        writer.add_page(sheet)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
