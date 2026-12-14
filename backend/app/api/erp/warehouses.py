"""Lagerstamm: Standort → Lager → Lagerplatz (LAG-001, LAG-002) und Lagerbezug der
Mitarbeitenden (AUTH-ERP-003)."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select

from app import audit
from app.api.erp.common import conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import organic
from app.erp.access import ErpUser, may_see_warehouse, visible_warehouses
from app.erp.models import (
    ErpBin,
    ErpGroupUser,
    ErpGroupWarehouse,
    ErpSite,
    ErpStockBalance,
    ErpStockMovementLine,
    ErpUserWarehouse,
    ErpWarehouse,
    ErpWarehouseGroup,
)
from app.models import ERP_ROLES, Department, User, UserRole
from app.permissions import Perm

router = APIRouter(tags=["ERP – Lager"])
WarehousesManage = Perm("erp.warehouses.manage")
WarehousesTax = Perm("erp.warehouses.tax")
AssignmentsManage = Perm("erp.assignments.manage")
Kind = Literal["normal", "receiving", "production", "quarantine", "scrap"]
CODE = r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"


# ------------------------------------------------------------------- Standorte


class SiteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    department_id: uuid.UUID | None
    department: str | None = None
    is_active: bool


class SiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    department_id: uuid.UUID | None = None

    _clean = text_fields("name")


class SitePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    department_id: uuid.UUID | None = None
    is_active: bool | None = None

    _clean = text_fields("name")


def _site_out(db: DbSession, site: ErpSite) -> SiteOut:
    out = SiteOut.model_validate(site)
    if site.department_id:
        department = db.get(Department, site.department_id)
        out.department = department.name if department else None
    return out


@router.get("/sites", response_model=list[SiteOut], summary="Standorte")
def list_sites(user: ErpUser, db: DbSession) -> list[SiteOut]:
    return [_site_out(db, s) for s in db.execute(select(ErpSite).order_by(ErpSite.name)).scalars()]


@router.post("/sites", response_model=SiteOut, status_code=201, summary="Standort anlegen")
def create_site(body: SiteIn, actor: WarehousesManage, db: DbSession) -> SiteOut:
    if db.execute(select(ErpSite.id).where(func.lower(ErpSite.name) == body.name.lower())).first():
        raise conflict("Diesen Standort gibt es schon.")
    if body.department_id and db.get(Department, body.department_id) is None:
        raise not_found("Fachbereich")
    site = ErpSite(name=body.name, department_id=body.department_id, is_active=True)
    db.add(site)
    db.flush()
    audit.record(db, "erp.site.created", actor_id=actor.id, entity="erp_site", entity_id=site.id)
    db.commit()
    return _site_out(db, site)


@router.patch("/sites/{site_id}", response_model=SiteOut, summary="Standort ändern")
def patch_site(
    site_id: uuid.UUID, body: SitePatch, actor: WarehousesManage, db: DbSession
) -> SiteOut:
    site = db.get(ErpSite, site_id)
    if site is None:
        raise not_found("Standort")
    sent = body.model_dump(exclude_unset=True)
    if sent.get("name") is None:
        sent.pop("name", None)
    if sent.get("is_active") is None:
        sent.pop("is_active", None)
    if sent.get("department_id") and db.get(Department, sent["department_id"]) is None:
        raise not_found("Fachbereich")
    for key, value in sent.items():
        setattr(site, key, value)
    if sent:
        audit.record(
            db,
            "erp.site.updated",
            actor_id=actor.id,
            entity="erp_site",
            entity_id=site.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return _site_out(db, site)


# ----------------------------------------------------------- Lager und Plätze


class BinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str | None
    is_default: bool
    is_active: bool


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    site_id: uuid.UUID
    site: str = ""
    code: str
    name: str
    kind: str
    is_active: bool
    #: Freilager (Kaffeesteuer, Nr. 52)
    is_free_warehouse: bool = False
    free_warehouse_reference: str | None = None
    customs_office: str | None = None
    free_warehouse_since: date | None = None
    #: Biolager (0.37.3, Nr. 68)
    is_organic: bool = False
    #: nur nach dem Ändern des Kennzeichens: Bestand passt nicht mehr (B4)
    organic_hint: str | None = None
    bins: list[BinOut] = []


class WarehouseIn(BaseModel):
    site_id: uuid.UUID
    code: str = Field(min_length=1, max_length=20, pattern=CODE)
    name: str = Field(min_length=1, max_length=100)
    kind: Kind = "normal"
    is_organic: bool = False

    _clean = text_fields("name")


class WarehousePatch(BaseModel):
    #: Kürzel nur änderbar, solange nichts gebucht ist (es steht auf Belegen)
    code: str | None = Field(default=None, min_length=1, max_length=20, pattern=CODE)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    kind: Kind | None = None
    is_active: bool | None = None
    is_organic: bool | None = None

    _clean = text_fields("name")


class BinIn(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=CODE)
    name: str | None = Field(default=None, max_length=100)
    is_default: bool = False

    _clean = text_fields("name")


class BinPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=30, pattern=CODE)
    name: str | None = Field(default=None, max_length=100)
    is_default: bool | None = None
    is_active: bool | None = None

    _clean = text_fields("name")


def _warehouse_out(db: DbSession, warehouse: ErpWarehouse) -> WarehouseOut:
    out = WarehouseOut.model_validate(warehouse)
    site = db.get(ErpSite, warehouse.site_id)
    out.site = site.name if site else ""
    out.bins = [
        BinOut.model_validate(b)
        for b in db.execute(
            select(ErpBin).where(ErpBin.warehouse_id == warehouse.id).order_by(ErpBin.code)
        ).scalars()
    ]
    return out


def _has_movements(db: DbSession, condition) -> bool:  # noqa: ANN001
    return db.execute(select(ErpStockMovementLine.id).where(condition).limit(1)).first() is not None


def _has_stock(db: DbSession, condition) -> bool:  # noqa: ANN001
    stmt = select(ErpStockBalance.id).where(condition, ErpStockBalance.quantity != 0).limit(1)
    return db.execute(stmt).first() is not None


def _visible_warehouse(db: DbSession, user: User, warehouse_id: uuid.UUID) -> ErpWarehouse:
    warehouse = db.get(ErpWarehouse, warehouse_id)
    # Fremde Lager sind „nicht vorhanden“ (404 statt 403, keine Bestätigung der Existenz)
    if warehouse is None or not may_see_warehouse(db, user, warehouse.id):
        raise not_found("Lager")
    return warehouse


@router.get("/warehouses", response_model=list[WarehouseOut], summary="Lager (nur sichtbare)")
def list_warehouses(user: ErpUser, db: DbSession) -> list[WarehouseOut]:
    allowed = visible_warehouses(db, user)
    stmt = select(ErpWarehouse).order_by(ErpWarehouse.code)
    if allowed is not None:
        stmt = stmt.where(ErpWarehouse.id.in_(allowed or [uuid.UUID(int=0)]))
    return [_warehouse_out(db, w) for w in db.execute(stmt).scalars()]


@router.get("/warehouses/{warehouse_id}", response_model=WarehouseOut, summary="Lager")
def get_warehouse(warehouse_id: uuid.UUID, user: ErpUser, db: DbSession) -> WarehouseOut:
    return _warehouse_out(db, _visible_warehouse(db, user, warehouse_id))


@router.post("/warehouses", response_model=WarehouseOut, status_code=201, summary="Lager anlegen")
def create_warehouse(body: WarehouseIn, actor: WarehousesManage, db: DbSession) -> WarehouseOut:
    if db.get(ErpSite, body.site_id) is None:
        raise not_found("Standort")
    code = body.code.upper()
    if db.execute(select(ErpWarehouse.id).where(ErpWarehouse.code == code)).first():
        raise conflict("Dieses Lagerkürzel gibt es schon.")
    warehouse = ErpWarehouse(
        site_id=body.site_id,
        code=code,
        name=body.name,
        kind=body.kind,
        is_organic=body.is_organic,
    )
    db.add(warehouse)
    db.flush()
    # Jedes Lager hat einen Standardplatz (LAG-001); weitere Plätze nach Bedarf
    db.add(
        ErpBin(warehouse_id=warehouse.id, code="STANDARD", name="Standardplatz", is_default=True)
    )
    audit.record(
        db,
        "erp.warehouse.created",
        actor_id=actor.id,
        entity="erp_warehouse",
        entity_id=warehouse.id,
    )
    db.commit()
    return _warehouse_out(db, warehouse)


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseOut, summary="Lager ändern")
def patch_warehouse(
    warehouse_id: uuid.UUID, body: WarehousePatch, actor: WarehousesManage, db: DbSession
) -> WarehouseOut:
    warehouse = db.get(ErpWarehouse, warehouse_id)
    if warehouse is None:
        raise not_found("Lager")
    sent = body.model_dump(exclude_unset=True, exclude_none=True)
    if "code" in sent:
        sent["code"] = sent["code"].upper()
        if sent["code"] == warehouse.code:
            sent.pop("code")
    if "code" in sent:
        if _has_movements(db, ErpStockMovementLine.warehouse_id == warehouse.id):
            raise conflict("Das Kürzel ist schon auf Belegen – es kann nicht mehr geändert werden.")
        if db.execute(select(ErpWarehouse.id).where(ErpWarehouse.code == sent["code"])).first():
            raise conflict("Dieses Lagerkürzel gibt es schon.")
    if sent.get("is_active") is False and _has_stock(
        db, ErpStockBalance.warehouse_id == warehouse.id
    ):
        raise conflict("Im Lager liegt noch Bestand – bitte erst umlagern oder ausbuchen.")
    organic_changed = "is_organic" in sent and sent["is_organic"] != warehouse.is_organic
    kind_changed = "kind" in sent and sent["kind"] != warehouse.kind
    for key, value in sent.items():
        setattr(warehouse, key, value)
    if sent:
        audit.record(
            db,
            "erp.warehouse.updated",
            actor_id=actor.id,
            entity="erp_warehouse",
            entity_id=warehouse.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    out = _warehouse_out(db, warehouse)
    if organic_changed or kind_changed:
        out.organic_hint = organic.warehouse_hint(db, warehouse)
    return out


def _set_default_bin(db: DbSession, warehouse_id: uuid.UUID, bin_id: uuid.UUID) -> None:
    for other in db.execute(select(ErpBin).where(ErpBin.warehouse_id == warehouse_id)).scalars():
        other.is_default = other.id == bin_id


@router.post(
    "/warehouses/{warehouse_id}/bins",
    response_model=WarehouseOut,
    status_code=201,
    summary="Lagerplatz anlegen",
)
def create_bin(
    warehouse_id: uuid.UUID, body: BinIn, actor: WarehousesManage, db: DbSession
) -> WarehouseOut:
    warehouse = db.get(ErpWarehouse, warehouse_id)
    if warehouse is None:
        raise not_found("Lager")
    code = body.code.upper()
    exists = select(ErpBin.id).where(ErpBin.warehouse_id == warehouse.id, ErpBin.code == code)
    if db.execute(exists).first():
        raise conflict("Diesen Lagerplatz gibt es in diesem Lager schon.")
    place = ErpBin(warehouse_id=warehouse.id, code=code, name=body.name, is_default=False)
    db.add(place)
    db.flush()
    if body.is_default:
        _set_default_bin(db, warehouse.id, place.id)
    audit.record(db, "erp.bin.created", actor_id=actor.id, entity="erp_bin", entity_id=place.id)
    db.commit()
    return _warehouse_out(db, warehouse)


@router.patch("/bins/{bin_id}", response_model=WarehouseOut, summary="Lagerplatz ändern")
def patch_bin(
    bin_id: uuid.UUID, body: BinPatch, actor: WarehousesManage, db: DbSession
) -> WarehouseOut:
    place = db.get(ErpBin, bin_id)
    if place is None:
        raise not_found("Lagerplatz")
    sent = body.model_dump(exclude_unset=True)
    if sent.get("is_active") is False and place.is_default:
        raise conflict(
            "Der Standardplatz kann nicht deaktiviert werden – erst einen anderen wählen."
        )
    if sent.get("is_active") is False and _has_stock(db, ErpStockBalance.bin_id == place.id):
        raise conflict("Auf dem Lagerplatz liegt noch Bestand – bitte erst umlagern.")
    if sent.get("code"):
        code = sent["code"].upper()
        if code != place.code:
            if _has_movements(db, ErpStockMovementLine.bin_id == place.id):
                raise conflict("Der Platz ist schon auf Belegen – das Kürzel bleibt.")
            if db.execute(
                select(ErpBin.id).where(
                    ErpBin.warehouse_id == place.warehouse_id, ErpBin.code == code
                )
            ).first():
                raise conflict("Diesen Lagerplatz gibt es in diesem Lager schon.")
            place.code = code
    if "name" in sent:
        place.name = sent["name"]
    if sent.get("is_active") is not None:
        place.is_active = sent["is_active"]
    if sent.get("is_default"):
        if not place.is_active:
            raise conflict("Ein deaktivierter Platz kann nicht Standardplatz sein.")
        _set_default_bin(db, place.warehouse_id, place.id)
    audit.record(
        db,
        "erp.bin.updated",
        actor_id=actor.id,
        entity="erp_bin",
        entity_id=place.id,
        details={"fields": sorted(sent)},
    )
    db.commit()
    return _warehouse_out(db, db.get(ErpWarehouse, place.warehouse_id))


# --------------------------------------------------------- Lagerzuordnung
# Vorbild „Gruppen & Zuordnungen“ der Doku (Nr. 42): Gruppen, Mitarbeiter/Gruppe, Lager/Gruppe,
# Mitarbeiter/Lager direkt. Sichtbar ist die Vereinigung aus direkten und Gruppen-Lagern.


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    is_active: bool
    user_ids: list[uuid.UUID]
    warehouse_ids: list[uuid.UUID]


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    _clean = text_fields("name")


class GroupPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None

    _clean = text_fields("name")


class UserIds(BaseModel):
    user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=2000)


class WarehouseIds(BaseModel):
    warehouse_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


class AssignmentOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    username: str
    roles: list[str]
    #: direkt zugeordnete Lager
    warehouse_ids: list[uuid.UUID]
    group_ids: list[uuid.UUID]
    #: tatsächlich sichtbare Lager (direkt und über aktive Gruppen)
    effective_warehouse_ids: list[uuid.UUID]
    #: sieht ohnehin alle Lager (Recht „Alle Lager sehen“)
    all_warehouses: bool


def _ids(db: DbSession, column, where) -> list[uuid.UUID]:  # noqa: ANN001
    return sorted(db.execute(select(column).where(where)).scalars(), key=str)


def _group_out(db: DbSession, group: ErpWarehouseGroup) -> GroupOut:
    return GroupOut(
        id=group.id,
        name=group.name,
        is_active=group.is_active,
        user_ids=_ids(db, ErpGroupUser.user_id, ErpGroupUser.group_id == group.id),
        warehouse_ids=_ids(
            db, ErpGroupWarehouse.warehouse_id, ErpGroupWarehouse.group_id == group.id
        ),
    )


def _get_group(db: DbSession, group_id: uuid.UUID) -> ErpWarehouseGroup:
    group = db.get(ErpWarehouseGroup, group_id)
    if group is None:
        raise not_found("Lagergruppe")
    return group


def _erp_user_ids(db: DbSession) -> set[uuid.UUID]:
    return set(db.execute(select(UserRole.user_id).where(UserRole.role.in_(ERP_ROLES))).scalars())


def _check_warehouses(db: DbSession, wanted: set[uuid.UUID]) -> None:
    if not wanted:
        return
    known = set(db.execute(select(ErpWarehouse.id).where(ErpWarehouse.id.in_(wanted))).scalars())
    if known != wanted:
        raise not_found("Lager")


def _sync(
    db: DbSession, model, owner_col, owner_id, member_col, wanted, actor_id
) -> tuple[int, int]:  # noqa: ANN001, PLR0913
    """Verknüpfungen auf genau `wanted` setzen; liefert (hinzugefügt, entfernt)."""
    current = set(db.execute(select(member_col).where(owner_col == owner_id)).scalars())
    removed, added = current - wanted, wanted - current
    if removed:
        db.execute(delete(model).where(owner_col == owner_id, member_col.in_(removed)))
    for member in sorted(added, key=str):
        db.add(model(**{owner_col.key: owner_id, member_col.key: member, "created_by": actor_id}))
    return len(added), len(removed)


@router.get("/warehouse-groups", response_model=list[GroupOut], summary="Lagergruppen")
def list_groups(actor: AssignmentsManage, db: DbSession) -> list[GroupOut]:
    rows = db.execute(select(ErpWarehouseGroup).order_by(ErpWarehouseGroup.name)).scalars()
    return [_group_out(db, g) for g in rows]


@router.post(
    "/warehouse-groups", response_model=GroupOut, status_code=201, summary="Lagergruppe anlegen"
)
def create_group(body: GroupIn, actor: AssignmentsManage, db: DbSession) -> GroupOut:
    exists = select(ErpWarehouseGroup.id).where(
        func.lower(ErpWarehouseGroup.name) == body.name.lower()
    )
    if db.execute(exists).first():
        raise conflict("Diese Lagergruppe gibt es schon.")
    group = ErpWarehouseGroup(name=body.name, is_active=True)
    db.add(group)
    db.flush()
    audit.record(
        db,
        "erp.warehouse_group.created",
        actor_id=actor.id,
        entity="erp_warehouse_group",
        entity_id=group.id,
    )
    db.commit()
    return _group_out(db, group)


@router.patch("/warehouse-groups/{group_id}", response_model=GroupOut, summary="Lagergruppe ändern")
def patch_group(
    group_id: uuid.UUID, body: GroupPatch, actor: AssignmentsManage, db: DbSession
) -> GroupOut:
    group = _get_group(db, group_id)
    sent = body.model_dump(exclude_unset=True, exclude_none=True)
    if (
        "name" in sent
        and db.execute(
            select(ErpWarehouseGroup.id).where(
                func.lower(ErpWarehouseGroup.name) == sent["name"].lower(),
                ErpWarehouseGroup.id != group.id,
            )
        ).first()
    ):
        raise conflict("Diese Lagergruppe gibt es schon.")
    for key, value in sent.items():
        setattr(group, key, value)
    if sent:
        audit.record(
            db,
            "erp.warehouse_group.updated",
            actor_id=actor.id,
            entity="erp_warehouse_group",
            entity_id=group.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return _group_out(db, group)


@router.put(
    "/warehouse-groups/{group_id}/users", response_model=GroupOut, summary="Mitarbeiter/Gruppe"
)
def set_group_users(
    group_id: uuid.UUID, body: UserIds, actor: AssignmentsManage, db: DbSession
) -> GroupOut:
    group = _get_group(db, group_id)
    wanted = set(body.user_ids)
    if not wanted <= _erp_user_ids(db):
        raise not_found("Mitarbeiter/in mit ERP-Rolle")
    added, removed = _sync(
        db, ErpGroupUser, ErpGroupUser.group_id, group.id, ErpGroupUser.user_id, wanted, actor.id
    )
    if added or removed:
        audit.record(
            db,
            "erp.assignments.changed",
            actor_id=actor.id,
            entity="erp_warehouse_group",
            entity_id=group.id,
            details={"kind": "user-group", "added": added, "removed": removed},
        )
        db.commit()
    return _group_out(db, group)


@router.put(
    "/warehouse-groups/{group_id}/warehouses", response_model=GroupOut, summary="Lager/Gruppe"
)
def set_group_warehouses(
    group_id: uuid.UUID, body: WarehouseIds, actor: AssignmentsManage, db: DbSession
) -> GroupOut:
    group = _get_group(db, group_id)
    wanted = set(body.warehouse_ids)
    _check_warehouses(db, wanted)
    added, removed = _sync(
        db,
        ErpGroupWarehouse,
        ErpGroupWarehouse.group_id,
        group.id,
        ErpGroupWarehouse.warehouse_id,
        wanted,
        actor.id,
    )
    if added or removed:
        audit.record(
            db,
            "erp.assignments.changed",
            actor_id=actor.id,
            entity="erp_warehouse_group",
            entity_id=group.id,
            details={"kind": "warehouse-group", "added": added, "removed": removed},
        )
        db.commit()
    return _group_out(db, group)


def _assignment_out(db: DbSession, user: User) -> AssignmentOut:
    effective = visible_warehouses(db, user)
    return AssignmentOut(
        user_id=user.id,
        display_name=user.display_name,
        username=user.username,
        roles=sorted(user.role_names & ERP_ROLES),
        warehouse_ids=_ids(db, ErpUserWarehouse.warehouse_id, ErpUserWarehouse.user_id == user.id),
        group_ids=_ids(db, ErpGroupUser.group_id, ErpGroupUser.user_id == user.id),
        effective_warehouse_ids=sorted(effective or [], key=str),
        all_warehouses=effective is None,
    )


@router.get(
    "/assignments", response_model=list[AssignmentOut], summary="Mitarbeitende mit ERP-Rolle"
)
def list_assignments(actor: AssignmentsManage, db: DbSession) -> list[AssignmentOut]:
    stmt = (
        select(User)
        .where(User.id.in_(_erp_user_ids(db) or [uuid.UUID(int=0)]), User.is_active.is_(True))
        .order_by(User.display_name)
    )
    return [_assignment_out(db, u) for u in db.execute(stmt).scalars()]


@router.put(
    "/assignments/{user_id}", response_model=AssignmentOut, summary="Mitarbeiter/Lager direkt"
)
def set_assignments(
    user_id: uuid.UUID, body: WarehouseIds, actor: AssignmentsManage, db: DbSession
) -> AssignmentOut:
    user = db.get(User, user_id)
    if user is None or not user.role_names & ERP_ROLES:
        raise not_found("Mitarbeiter/in mit ERP-Rolle")
    wanted = set(body.warehouse_ids)
    _check_warehouses(db, wanted)
    added, removed = _sync(
        db,
        ErpUserWarehouse,
        ErpUserWarehouse.user_id,
        user.id,
        ErpUserWarehouse.warehouse_id,
        wanted,
        actor.id,
    )
    if added or removed:
        audit.record(
            db,
            "erp.assignments.changed",
            actor_id=actor.id,
            entity="user",
            entity_id=user.id,
            details={"kind": "user-warehouse", "added": added, "removed": removed},
        )
        db.commit()
    return _assignment_out(db, user)


# ------------------------------------------------------------- Freilager (Nr. 52, 0.28.0)


class FreeWarehouseIn(BaseModel):
    is_free_warehouse: bool
    free_warehouse_reference: str | None = Field(default=None, max_length=100)
    customs_office: str | None = Field(default=None, max_length=200)
    free_warehouse_since: date | None = None

    _clean = text_fields("free_warehouse_reference", "customs_office")


@router.put(
    "/warehouses/{warehouse_id}/free-warehouse",
    response_model=WarehouseOut,
    summary="Freilager kennzeichnen (Kaffeesteuer)",
)
def set_free_warehouse(
    warehouse_id: uuid.UUID, body: FreeWarehouseIn, actor: WarehousesTax, db: DbSession
) -> WarehouseOut:
    """Kennzeichnung mit Aktenzeichen, Hauptzollamt und „gültig ab“. Nie rückwirkend: ein neues
    oder geändertes Gültig-ab-Datum darf nicht in der Vergangenheit liegen."""
    from app.erp.stock import today_berlin

    warehouse = db.get(ErpWarehouse, warehouse_id)
    if warehouse is None:
        raise not_found("Lager")
    values = body.model_dump()
    if body.is_free_warehouse:
        if not body.free_warehouse_reference or not body.customs_office:
            raise HTTPException(
                422, detail="Bitte Aktenzeichen der Bestätigung und Hauptzollamt angeben."
            )
        since = body.free_warehouse_since or today_berlin()
        if since != warehouse.free_warehouse_since and since < today_berlin():
            raise HTTPException(
                422, detail="Das Gültig-ab-Datum darf nicht in der Vergangenheit liegen."
            )
        values["free_warehouse_since"] = since
    else:
        values.update(free_warehouse_reference=None, customs_office=None, free_warehouse_since=None)
    changed = sorted(k for k, v in values.items() if getattr(warehouse, k) != v)
    for key in changed:
        setattr(warehouse, key, values[key])
    if changed:
        audit.record(
            db,
            "erp.warehouse.free_warehouse",
            actor_id=actor.id,
            entity="erp_warehouse",
            entity_id=warehouse.id,
            details={"fields": changed, "is_free_warehouse": warehouse.is_free_warehouse},
        )
        db.commit()
    return _warehouse_out(db, warehouse)
