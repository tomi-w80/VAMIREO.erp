"""CSV-Import mit Vorschau für Artikel, Preise und Geschäftspartner (ART-006)."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app import audit
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.erp import csv_import
from app.files.upload import read_upload
from app.permissions import Perm, has_permission

router = APIRouter(prefix="/imports", tags=["ERP – CSV-Import"])
ImportCsv = Perm("erp.items.csv")
Kind = Literal["items", "prices", "partners"]
#: Nur Partner: column = laut Spalten „Kunde“/„Lieferant“; sonst gelten alle Zeilen ohne
#: eigene Angabe als Kunden bzw. Lieferanten
Role = Literal["column", "customer", "supplier"]


def _defaults(kind: str, role: str) -> dict[str, Any] | None:
    if kind != "partners" or role == "column":
        return None
    return csv_import.PARTNER_ROLES[role]


class RowOut(BaseModel):
    line: int
    key: str | None
    status: str
    errors: list[str]
    changes: dict[str, list[Any]]


class ImportOut(BaseModel):
    kind: str
    checksum: str
    delimiter: str
    columns: dict[str, str]
    counts: dict[str, int]
    file_errors: list[str]
    file_warnings: list[str]
    rows: list[RowOut]
    executed: bool = False


def _out(kind: str, result: csv_import.Result, executed: bool = False) -> ImportOut:
    return ImportOut(
        kind=kind,
        checksum=result.checksum,
        delimiter=result.delimiter,
        columns=result.columns,
        counts=result.counts(),
        file_errors=result.file_errors,
        file_warnings=result.file_warnings,
        rows=[
            RowOut(
                line=r.line,
                key=r.key if isinstance(r.key, str) else None,
                status=r.status,
                errors=r.errors,
                changes=r.changes,
            )
            for r in result.rows
        ],
        executed=executed,
    )


def _check_rights(db: DbSession, actor, kind: str) -> None:  # noqa: ANN001
    needed = {
        "items": "erp.items.edit",
        "prices": "erp.prices.edit",
        "partners": "erp.partners.edit",
    }
    if not has_permission(db, actor, needed[kind]):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung für diesen Import."
        )


@router.post(
    "/{kind}/preview", response_model=ImportOut, summary="Datei prüfen (nichts wird gespeichert)"
)
def preview(
    kind: Kind,
    file: Annotated[UploadFile, File()],
    actor: ImportCsv,
    db: DbSession,
    role: Annotated[Role, Form()] = "column",
) -> ImportOut:
    _check_rights(db, actor, kind)
    content = read_upload(file, get_settings().import_max_bytes, "Die Datei")
    result = csv_import.analyze(db, csv_import.SPECS[kind], content, defaults=_defaults(kind, role))
    return _out(kind, result)


@router.post(
    "/{kind}/execute", response_model=ImportOut, summary="Import ausführen (alles oder nichts)"
)
def execute(
    kind: Kind,
    file: Annotated[UploadFile, File()],
    checksum: Annotated[str, Form(min_length=64, max_length=64)],
    actor: ImportCsv,
    db: DbSession,
    role: Annotated[Role, Form()] = "column",
) -> ImportOut:
    _check_rights(db, actor, kind)
    content = read_upload(file, get_settings().import_max_bytes, "Die Datei")
    spec = csv_import.SPECS[kind]
    result = csv_import.execute(db, spec, content, actor.id, defaults=_defaults(kind, role))
    if result.checksum != checksum:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Die Datei weicht von der geprüften Vorschau ab. Bitte erneut prüfen.",
        )
    if result.file_errors or any(r.status == "error" for r in result.rows):
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Die Datei enthält Fehler – es wurde nichts gespeichert.",
        )
    counts = result.counts()
    audit.record(
        db,
        "erp.import.executed",
        actor_id=actor.id,
        details={"kind": kind, **counts, "checksum": result.checksum},
    )
    db.commit()
    return _out(kind, result, executed=True)
