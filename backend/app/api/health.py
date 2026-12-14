from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.auth.deps import CurrentUser
from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["Betrieb"])


@router.get("", summary="Liveness: Prozess läuft")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness: Datenbank erreichbar")
def ready(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        # Keine Fehlerdetails nach außen geben (z. B. Hostnamen, Zugangsdaten).
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(content={"status": "ok"})


info_router = APIRouter(tags=["Betrieb"])


@info_router.get("/info", summary="Produkt und Version (nur angemeldet)")
def info(_: CurrentUser) -> dict[str, str]:
    return {"name": "VAMIREO.erp", "version": __version__, "license": "GPL-3.0-or-later"}
