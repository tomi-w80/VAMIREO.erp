"""Organisation: Name, Logo, Impressum und Datenschutz (DAT-004, UI-002).

Sys-Punkt der Systemadministration (TA §5.1, HL-404; Nr. 26 geändert am 12.12.2026)."""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import audit
from app.api.admin import SystemAdmin
from app.auth.deps import DbSession
from app.files import organization as ORG
from app.files.upload import read_upload

OrganizationManage = SystemAdmin

router = APIRouter(prefix="/admin/organization", tags=["Verwaltung"])


class OrganizationOut(BaseModel):
    name: str | None
    has_logo: bool
    imprint: str | None = None
    privacy: str | None = None


class OrganizationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


def _out(db: DbSession) -> OrganizationOut:
    return OrganizationOut(
        name=ORG.get(db, ORG.ORG_NAME),
        has_logo=bool(ORG.get(db, ORG.ORG_LOGO)) and ORG.logo_path().is_file(),
        imprint=ORG.get(db, ORG.IMPRINT),
        privacy=ORG.get(db, ORG.PRIVACY),
    )


class ImprintIn(BaseModel):
    #: leer = kein Impressum
    text: str = Field(default="", max_length=ORG.MAX_IMPRINT)


@router.put("/imprint", response_model=OrganizationOut, summary="Impressum hinterlegen")
def set_imprint(body: ImprintIn, actor: OrganizationManage, db: DbSession) -> OrganizationOut:
    """Klartext; die Oberfläche zeigt ihn mit Zeilenumbrüchen und verlinkt Web- und
    E-Mail-Adressen. Kein HTML."""
    text = body.text.replace("\r\n", "\n").strip()
    ORG.put(db, ORG.IMPRINT, text or None, actor.id)
    audit.record(db, "organization.imprint_set", actor_id=actor.id, entity="organization")
    db.commit()
    return _out(db)


@router.put("/privacy", response_model=OrganizationOut, summary="Datenschutzerklärung hinterlegen")
def set_privacy(body: ImprintIn, actor: OrganizationManage, db: DbSession) -> OrganizationOut:
    """Wie das Impressum: Klartext, öffentlich unter /datenschutz."""
    text = body.text.replace("\r\n", "\n").strip()
    ORG.put(db, ORG.PRIVACY, text or None, actor.id)
    audit.record(db, "organization.privacy_set", actor_id=actor.id, entity="organization")
    db.commit()
    return _out(db)


public_router = APIRouter(prefix="/public", tags=["Öffentlich"])


class ImprintOut(BaseModel):
    organization: str | None
    text: str | None


@public_router.get("/imprint", response_model=ImprintOut, summary="Impressum (ohne Anmeldung)")
def get_imprint(db: DbSession) -> ImprintOut:
    """Muss ohne Anmeldung erreichbar sein (§ 5 DDG). Gibt nur Organisationsname und
    Impressumstext heraus."""
    return ImprintOut(organization=ORG.get(db, ORG.ORG_NAME), text=ORG.get(db, ORG.IMPRINT))


@router.get("", response_model=OrganizationOut, summary="Organisationsdaten")
def get_organization(_: OrganizationManage, db: DbSession) -> OrganizationOut:
    return _out(db)


@router.put("", response_model=OrganizationOut, summary="Organisationsname setzen")
def set_name(body: OrganizationIn, actor: OrganizationManage, db: DbSession) -> OrganizationOut:
    ORG.put(db, ORG.ORG_NAME, body.name.strip(), actor.id)
    audit.record(db, "organization.name_set", actor_id=actor.id, entity="organization")
    db.commit()
    return _out(db)


@router.put("/logo", response_model=OrganizationOut, summary="Logo hochladen")
def upload_logo(
    file: Annotated[UploadFile, File()], actor: OrganizationManage, db: DbSession
) -> OrganizationOut:
    raw = read_upload(file, ORG.MAX_LOGO_BYTES, "Das Logo")
    try:
        png = ORG.process_logo(raw)
    except ORG.LogoError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    target = ORG.logo_path()
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(png)
    tmp.chmod(0o600)
    tmp.replace(target)
    ORG.put(db, ORG.ORG_LOGO, "logo.png", actor.id)
    audit.record(db, "organization.logo_set", actor_id=actor.id, entity="organization")
    db.commit()
    return _out(db)


@router.delete("/logo", response_model=OrganizationOut, summary="Logo entfernen")
def delete_logo(actor: OrganizationManage, db: DbSession) -> OrganizationOut:
    ORG.logo_path().unlink(missing_ok=True)
    ORG.put(db, ORG.ORG_LOGO, None, actor.id)
    audit.record(db, "organization.logo_removed", actor_id=actor.id, entity="organization")
    db.commit()
    return _out(db)


@router.get("/logo", summary="Logo anzeigen")
def get_logo(_: OrganizationManage, db: DbSession) -> FileResponse:
    path = ORG.logo_path()
    if not ORG.get(db, ORG.ORG_LOGO) or not path.is_file():
        raise HTTPException(404, detail="Kein Logo hinterlegt.")
    return FileResponse(
        path, media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


@public_router.get(
    "/privacy", response_model=ImprintOut, summary="Datenschutzerklärung (ohne Anmeldung)"
)
def get_privacy(db: DbSession) -> ImprintOut:
    return ImprintOut(organization=ORG.get(db, ORG.ORG_NAME), text=ORG.get(db, ORG.PRIVACY))
