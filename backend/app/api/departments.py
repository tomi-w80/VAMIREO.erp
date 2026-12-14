"""Fachbereiche (z. B. Werkstatt, Rösterei) – Katalog der ERP-Administration.

Standorte (erp_sites) verweisen optional auf einen Fachbereich; deaktivierte Fachbereiche
bleiben an bestehenden Standorten erhalten, sind aber für neue Zuordnungen nicht mehr wählbar.
Standorte selbst pflegt, wer „Standorte, Lager und Lagerplätze pflegen“ darf.
"""

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import audit
from app.auth.deps import DbSession
from app.erp.models import ErpSite
from app.models import Department
from app.permissions import Perm

DepartmentsManage = Perm("departments.manage")
DepartmentsRead = Perm("departments.manage", "erp.warehouses.manage")

router = APIRouter(prefix="/admin/departments", tags=["Verwaltung"])


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_active: bool
    site_count: int = 0


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _out(db: DbSession, department: Department) -> DepartmentOut:
    out = DepartmentOut.model_validate(department)
    out.site_count = db.execute(
        select(func.count()).select_from(ErpSite).where(ErpSite.department_id == department.id)
    ).scalar_one()
    return out


def _get(db: DbSession, department_id: uuid.UUID) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden.")
    return department


@router.get("", response_model=list[DepartmentOut], summary="Fachbereiche auflisten")
def list_departments(_: DepartmentsRead, db: DbSession) -> list[DepartmentOut]:
    rows = db.execute(select(Department).order_by(Department.name)).scalars()
    return [_out(db, d) for d in rows]


@router.post("", response_model=DepartmentOut, status_code=201, summary="Fachbereich anlegen")
def create_department(body: DepartmentIn, actor: DepartmentsManage, db: DbSession) -> DepartmentOut:
    department = Department(name=body.name.strip())
    db.add(department)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, detail="Diesen Fachbereich gibt es bereits.") from None
    audit.record(
        db, "department.created", actor_id=actor.id, entity="department", entity_id=department.id
    )
    db.commit()
    return _out(db, department)


@router.patch("/{department_id}", response_model=DepartmentOut, summary="Fachbereich umbenennen")
def rename_department(
    department_id: uuid.UUID, body: DepartmentIn, actor: DepartmentsManage, db: DbSession
) -> DepartmentOut:
    department = _get(db, department_id)
    department.name = body.name.strip()
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, detail="Diesen Fachbereich gibt es bereits.") from None
    audit.record(
        db, "department.renamed", actor_id=actor.id, entity="department", entity_id=department.id
    )
    db.commit()
    return _out(db, department)


@router.post(
    "/{department_id}/{action}",
    response_model=DepartmentOut,
    summary="Fachbereich aktivieren/deaktivieren",
)
def toggle_department(
    department_id: uuid.UUID, action: str, actor: DepartmentsManage, db: DbSession
) -> DepartmentOut:
    if action not in ("activate", "deactivate"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nicht gefunden.")
    department = _get(db, department_id)
    department.is_active = action == "activate"
    audit.record(
        db, f"department.{action}d", actor_id=actor.id, entity="department", entity_id=department.id
    )
    db.commit()
    return _out(db, department)
