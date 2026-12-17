"""Fibu-Export (DATEV-Buchungsstapel) der Ausgangsrechnungen (0.5.0, Nr. 86).

Rechte: „Fibu-Exporte ansehen“ (Liste, Vorschau, Herunterladen) und „An die Fibu exportieren“
(Einstellungen, Lauf anlegen, Lauf zurücknehmen) – serverseitig geprüft (AUTH-001, AUTH-010).
Das Audit-Protokoll nennt nur Anzahlen, Summen und Laufnummern, keine Namen (SEC-003).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import audit
from app.api.erp.common import Num, not_found
from app.auth.deps import DbSession
from app.erp import fibu as FIBU
from app.erp.models import ErpFibuExport
from app.models import User
from app.permissions import Perm

router = APIRouter(prefix="/sales/fibu", tags=["ERP – Fibu-Export"])
FibuRead = Perm("erp.fibu.read")
FibuExport = Perm("erp.fibu.export")


class SettingsOut(BaseModel):
    consultant_number: int | None
    client_number: int | None
    account_length: int
    fiscal_year_start: int
    complete: bool


class SettingsIn(BaseModel):
    consultant_number: int | None = Field(default=None, ge=1001, le=9999999)
    client_number: int | None = Field(default=None, ge=1, le=99999)
    account_length: int = Field(default=4, ge=4, le=8)
    fiscal_year_start: int = Field(default=1, ge=1, le=12)


class BookingOut(BaseModel):
    amount: Num
    side: str
    debtor: str
    contra: str
    bu_key: str | None
    cost_center: str | None
    rate: Num


class EntryOut(BaseModel):
    invoice_id: uuid.UUID
    invoice_number: str | None
    kind: str
    invoice_date: date
    customer: str
    gross_total: Num
    bookings: list[BookingOut]
    problems: list[str]


class PreviewOut(BaseModel):
    date_from: date
    date_to: date
    fiscal_year_begin: date
    settings_complete: bool
    entries: list[EntryOut]
    ready: int
    blocked: int
    rows: int
    balance: Num
    already_exported: int


class ExportOut(BaseModel):
    id: uuid.UUID
    number: str
    date_from: date
    date_to: date
    invoice_count: int
    row_count: int
    balance: Num
    filename: str
    sha256: str
    created_at: datetime
    created_by_name: str | None = None


class ExportIn(BaseModel):
    date_from: date
    date_to: date


class CreatedOut(BaseModel):
    export: ExportOut
    skipped: int


def _settings_out(s: FIBU.DatevSettings) -> SettingsOut:
    return SettingsOut(
        consultant_number=s.consultant_number,
        client_number=s.client_number,
        account_length=s.account_length,
        fiscal_year_start=s.fiscal_year_start,
        complete=s.complete,
    )


def _export_out(db: DbSession, run: ErpFibuExport) -> ExportOut:
    out = ExportOut.model_validate(run, from_attributes=True)
    if run.created_by:
        user = db.get(User, run.created_by)
        out.created_by_name = user.display_name if user else None
    return out


def _entry_out(e: FIBU.InvoiceEntry) -> EntryOut:
    return EntryOut(
        invoice_id=e.invoice.id,
        invoice_number=e.invoice.invoice_number,
        kind=e.invoice.kind,
        invoice_date=e.invoice.invoice_date,
        customer=e.customer,
        gross_total=e.invoice.gross_total,
        bookings=[BookingOut(**b.__dict__) for b in e.bookings],
        problems=e.problems,
    )


def _bad(exc: FIBU.FibuError, code: int = 422) -> HTTPException:
    return HTTPException(code, detail=str(exc))


@router.get("/settings", response_model=SettingsOut, summary="DATEV-Einstellungen")
def get_settings_(_: FibuRead, db: DbSession) -> SettingsOut:
    return _settings_out(FIBU.load_settings(db))


@router.put("/settings", response_model=SettingsOut, summary="DATEV-Einstellungen speichern")
def put_settings(body: SettingsIn, actor: FibuExport, db: DbSession) -> SettingsOut:
    values = FIBU.DatevSettings(**body.model_dump())
    try:
        FIBU.save_settings(db, values, actor.id)
    except FIBU.FibuError as exc:
        raise _bad(exc) from exc
    audit.record(db, "erp.fibu.settings_changed", actor_id=actor.id, entity="erp_fibu_settings")
    db.commit()
    return _settings_out(FIBU.load_settings(db))


@router.get("/preview", response_model=PreviewOut, summary="Vorschau eines Exportlaufs")
def preview(
    _: FibuRead,
    db: DbSession,
    date_from: Annotated[date, Query()],
    date_to: Annotated[date, Query()],
) -> PreviewOut:
    settings = FIBU.load_settings(db)
    try:
        FIBU.check_period(settings, date_from, date_to, FIBU.core.today_berlin())
    except FIBU.FibuError as exc:
        raise _bad(exc) from exc
    entries = FIBU.prepare(db, settings, date_from, date_to)
    ready = [e for e in entries if not e.problems]
    return PreviewOut(
        date_from=date_from,
        date_to=date_to,
        fiscal_year_begin=FIBU.fiscal_year_begin(settings, date_from),
        settings_complete=settings.complete,
        entries=[_entry_out(e) for e in entries],
        ready=len(ready),
        blocked=len(entries) - len(ready),
        rows=sum(len(e.bookings) for e in ready),
        balance=sum((e.balance for e in ready), Decimal(0)),
        already_exported=FIBU.already_exported(db, date_from, date_to),
    )


@router.get("/exports", response_model=list[ExportOut], summary="Exportläufe")
def list_exports(_: FibuRead, db: DbSession) -> list[ExportOut]:
    rows = db.execute(select(ErpFibuExport).order_by(ErpFibuExport.created_at.desc())).scalars()
    return [_export_out(db, r) for r in rows]


@router.post("/exports", response_model=CreatedOut, status_code=201, summary="Exportlauf anlegen")
def create_export(body: ExportIn, actor: FibuExport, db: DbSession) -> CreatedOut:
    try:
        run, entries = FIBU.create_run(db, body.date_from, body.date_to, actor.id)
    except FIBU.FibuError as exc:
        db.rollback()
        conflict = isinstance(exc, FIBU.FibuConflict)
        raise _bad(exc, status.HTTP_409_CONFLICT if conflict else 422) from exc
    skipped = sum(1 for e in entries if e.problems)
    audit.record(
        db,
        "erp.fibu.exported",
        actor_id=actor.id,
        entity="erp_fibu_export",
        entity_id=run.id,
        details={
            "number": run.number,
            "invoices": run.invoice_count,
            "rows": run.row_count,
            "skipped": skipped,
            "balance": str(run.balance),
        },
    )
    db.commit()
    return CreatedOut(export=_export_out(db, run), skipped=skipped)


@router.get("/exports/{export_id}/file", summary="Datei eines Exportlaufs herunterladen")
def download_export(export_id: uuid.UUID, actor: FibuRead, db: DbSession) -> Response:
    run = db.get(ErpFibuExport, export_id)
    if run is None:
        raise not_found("Exportlauf")
    audit.record(
        db,
        "erp.fibu.downloaded",
        actor_id=actor.id,
        entity="erp_fibu_export",
        entity_id=run.id,
        details={"number": run.number},
    )
    db.commit()
    return Response(
        content=run.content,
        media_type="text/csv; charset=windows-1252",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(run.filename)}",
            "X-Content-SHA256": run.sha256,
        },
    )


@router.delete("/exports/{export_id}", status_code=204, summary="Exportlauf zurücknehmen")
def revert_export(export_id: uuid.UUID, actor: FibuExport, db: DbSession) -> Response:
    """Für den Fall, dass die Fibu die Datei nicht einlesen konnte: Die Belege werden wieder
    exportierbar. Nur zurücknehmen, wenn die Datei nicht schon gebucht wurde."""
    run = db.get(ErpFibuExport, export_id)
    if run is None:
        raise not_found("Exportlauf")
    number = run.number
    count = FIBU.revert_run(db, run)
    audit.record(
        db,
        "erp.fibu.reverted",
        actor_id=actor.id,
        entity="erp_fibu_export",
        entity_id=export_id,
        details={"number": number, "invoices": count},
    )
    db.commit()
    return Response(status_code=204)
