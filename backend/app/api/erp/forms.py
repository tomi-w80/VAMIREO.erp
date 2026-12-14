"""Eigene Formulare für Verkaufsbelege (0.37.1, Nr. 66 F1–F10).

Pflege durch die ERP-Administration (Recht „Firmendaten für Belege pflegen“, F9/F10): Formular
mit Belegarten, Fassungen mit „gültig ab“ (unveränderlich), Zuordnung zu Mitarbeitenden und
Gruppen, Probedruck. Die Auswahl im Belegkopf liefert `/sales/forms/choices`.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import forms as F
from app.erp import sales as S
from app.erp import stock as core
from app.erp.access import ErpUser
from app.erp.models import (
    FORM_KINDS,
    ErpForm,
    ErpFormGroup,
    ErpFormUser,
    ErpFormVersion,
    ErpWarehouseGroup,
)
from app.files import attachments
from app.files import organization as ORG
from app.files.upload import read_upload
from app.models import ERP_ROLES, User, UserRole
from app.permissions import Perm
from app.reports import sales_pdf

router = APIRouter(tags=["ERP – Formulare"])
FormsManage = Perm("erp.company.manage")
Kind = Literal["quote", "order", "delivery", "invoice", "credit", "cancellation", "purchase"]


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    valid_from: date
    filename: str
    size_bytes: int
    sha256: str
    page_count: int
    margin_top_first: Num
    margin_top_later: Num
    margin_bottom: Num
    margin_left: Num
    margin_right: Num
    #: noch nicht gültig oder auf keinem Beleg ab „gültig ab“ – darf gelöscht werden
    deletable: bool = False


class FormOut(BaseModel):
    id: uuid.UUID
    name: str
    kinds: list[str]
    kind_labels: list[str]
    is_active: bool
    user_ids: list[uuid.UUID]
    group_ids: list[uuid.UUID]
    versions: list[VersionOut]
    #: Fassung, die heute gilt
    current_version_id: uuid.UUID | None
    in_use: bool


class FormIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kinds: list[Kind] = Field(min_length=1)
    is_active: bool = True
    user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    group_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)

    _clean = text_fields("name")


class ChoiceOut(BaseModel):
    id: uuid.UUID
    name: str


class GroupChoice(ChoiceOut):
    is_active: bool


class AssignableOut(BaseModel):
    """Wer ein Formular zugeordnet bekommen kann (F7): Mitarbeitende mit ERP-Rolle und Gruppen."""

    users: list[ChoiceOut]
    groups: list[GroupChoice]


def _form(db, form_id: uuid.UUID) -> ErpForm:  # noqa: ANN001
    form = db.get(ErpForm, form_id)
    if form is None:
        raise not_found("Formular")
    return form


def _deletable(db, form_id: uuid.UUID, valid_from: date, today: date) -> bool:  # noqa: ANN001
    """Künftige Fassungen immer; gültige nur, solange kein Beleg ab „gültig ab“ sie tragen kann."""
    return valid_from > today or not F.used_since(db, form_id, valid_from)


def _out(db, form: ErpForm) -> FormOut:  # noqa: ANN001
    today = core.today_berlin()
    users, groups = F.users_and_groups(db, form.id)
    versions = F.versions(db, form.id)
    current = F.version_at(db, form.id, today)
    return FormOut(
        id=form.id,
        name=form.name,
        kinds=form.kind_list,
        kind_labels=[F.KIND_LABELS[k] for k in form.kind_list],
        is_active=form.is_active,
        user_ids=users,
        group_ids=groups,
        versions=[
            VersionOut.model_validate(v).model_copy(
                update={"deletable": _deletable(db, form.id, v.valid_from, today)}
            )
            for v in versions
        ],
        current_version_id=current.id if current else None,
        in_use=F.in_use(db, form.id),
    )


def _check_links(db, body: FormIn) -> None:  # noqa: ANN001
    for user_id in set(body.user_ids):
        if db.get(User, user_id) is None:
            raise HTTPException(422, detail="Unbekannte Person in der Zuordnung.")
    for group_id in set(body.group_ids):
        if db.get(ErpWarehouseGroup, group_id) is None:
            raise HTTPException(422, detail="Unbekannte Gruppe in der Zuordnung.")


def _set_links(db, actor: User, form: ErpForm, body: FormIn) -> None:  # noqa: ANN001
    db.execute(delete(ErpFormUser).where(ErpFormUser.form_id == form.id))
    db.execute(delete(ErpFormGroup).where(ErpFormGroup.form_id == form.id))
    for user_id in sorted(set(body.user_ids)):
        db.add(ErpFormUser(form_id=form.id, user_id=user_id, created_by=actor.id))
    for group_id in sorted(set(body.group_ids)):
        db.add(ErpFormGroup(form_id=form.id, group_id=group_id, created_by=actor.id))


def _unique_name(db, name: str, form_id: uuid.UUID | None) -> None:  # noqa: ANN001
    stmt = select(ErpForm.id).where(func.lower(ErpForm.name) == name.lower())
    if form_id is not None:
        stmt = stmt.where(ErpForm.id != form_id)
    if db.execute(stmt).first():
        raise conflict("Ein Formular mit diesem Namen gibt es schon.")


def _audit(db, actor: User, form: ErpForm, action: str, **details) -> None:  # noqa: ANN001, ANN003
    audit.record(
        db,
        f"erp.form.{action}",
        actor_id=actor.id,
        entity="erp_form",
        entity_id=form.id,
        details=details or None,
    )


# ===================================================================== Pflege


@router.get("/sales/forms", response_model=list[FormOut], summary="Formulare")
def list_forms(actor: FormsManage, db: DbSession) -> list[FormOut]:
    forms = db.execute(select(ErpForm).order_by(ErpForm.name)).scalars()
    return [_out(db, f) for f in forms]


@router.get(
    "/sales/forms/assignable", response_model=AssignableOut, summary="Zuordenbare Personen/Gruppen"
)
def assignable(actor: FormsManage, db: DbSession) -> AssignableOut:
    erp_users = select(UserRole.user_id).where(UserRole.role.in_(ERP_ROLES))
    users = db.execute(
        select(User)
        .where(User.id.in_(erp_users), User.is_active.is_(True))
        .order_by(User.display_name)
    ).scalars()
    groups = db.execute(select(ErpWarehouseGroup).order_by(ErpWarehouseGroup.name)).scalars()
    return AssignableOut(
        users=[ChoiceOut(id=u.id, name=u.display_name) for u in users],
        groups=[GroupChoice(id=g.id, name=g.name, is_active=g.is_active) for g in groups],
    )


@router.post("/sales/forms", response_model=FormOut, status_code=201, summary="Formular anlegen")
def create_form(body: FormIn, actor: FormsManage, db: DbSession) -> FormOut:
    _unique_name(db, body.name, None)
    _check_links(db, body)
    form = ErpForm(
        name=body.name,
        kinds=",".join(k for k in FORM_KINDS if k in body.kinds),
        is_active=body.is_active,
        created_by=actor.id,
        updated_by=actor.id,
    )
    db.add(form)
    db.flush()
    _set_links(db, actor, form, body)
    _audit(db, actor, form, "created", kinds=form.kinds)
    db.commit()
    return _out(db, form)


@router.put("/sales/forms/{form_id}", response_model=FormOut, summary="Formular ändern")
def update_form(form_id: uuid.UUID, body: FormIn, actor: FormsManage, db: DbSession) -> FormOut:
    form = _form(db, form_id)
    _unique_name(db, body.name, form.id)
    _check_links(db, body)
    form.name = body.name
    form.kinds = ",".join(k for k in FORM_KINDS if k in body.kinds)
    form.is_active = body.is_active
    form.updated_by = actor.id
    _set_links(db, actor, form, body)
    _audit(
        db,
        actor,
        form,
        "updated",
        kinds=form.kinds,
        active=form.is_active,
        users=len(set(body.user_ids)),
        groups=len(set(body.group_ids)),
    )
    db.commit()
    return _out(db, form)


def _margins(  # noqa: PLR0913
    top_first: Decimal, top_later: Decimal, bottom: Decimal, left: Decimal, right: Decimal
) -> F.Margins:
    margins = F.Margins(top_first, top_later, bottom, left, right)
    try:
        margins.check()
    except F.FormError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    return margins


def _checked(file: UploadFile) -> tuple[attachments.CheckedFile, int]:
    raw = read_upload(file, F.MAX_BYTES, "Das Formular")
    try:
        return F.check_pdf(raw, file.filename)
    except F.FormError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    except attachments.ScannerUnavailable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Die Virenprüfung ist derzeit nicht erreichbar. Bitte später erneut versuchen.",
        ) from None


MarginField = Annotated[Decimal, Form(ge=0, le=200, max_digits=4, decimal_places=1)]


@router.post(
    "/sales/forms/{form_id}/versions",
    response_model=FormOut,
    status_code=201,
    summary="Fassung hochladen",
)
def upload_version(  # noqa: PLR0913
    form_id: uuid.UUID,
    actor: FormsManage,
    db: DbSession,
    file: Annotated[UploadFile, File(description="PDF, A4 hoch, 1–2 Seiten")],
    valid_from: Annotated[date, Form()],
    margin_top_first: MarginField = Decimal(52),
    margin_top_later: MarginField = Decimal(40),
    margin_bottom: MarginField = Decimal(36),
    margin_left: MarginField = Decimal(20),
    margin_right: MarginField = Decimal(15),
) -> FormOut:
    """Neue Fassung (F8). Eine Fassung, die schon gilt, bleibt unverändert; neue Fassungen
    gelten frühestens ab heute – nur die erste darf auch früher beginnen."""
    form = _form(db, form_id)
    margins = _margins(margin_top_first, margin_top_later, margin_bottom, margin_left, margin_right)
    has_versions = bool(F.versions(db, form.id))
    if has_versions and valid_from < core.today_berlin():
        raise HTTPException(422, detail="Eine neue Fassung gilt frühestens ab heute.")
    exists = db.execute(
        select(ErpFormVersion.id).where(
            ErpFormVersion.form_id == form.id, ErpFormVersion.valid_from == valid_from
        )
    ).first()
    if exists:
        raise conflict("Für dieses Datum gibt es schon eine Fassung.")
    checked, pages = _checked(file)
    version = ErpFormVersion(
        form_id=form.id,
        valid_from=valid_from,
        filename=checked.filename,
        content=checked.data,
        size_bytes=len(checked.data),
        sha256=checked.sha256,
        page_count=pages,
        margin_top_first=margins.top_first,
        margin_top_later=margins.top_later,
        margin_bottom=margins.bottom,
        margin_left=margins.left,
        margin_right=margins.right,
        created_by=actor.id,
    )
    db.add(version)
    db.flush()
    _audit(db, actor, form, "version_added", valid_from=str(valid_from), pages=pages)
    db.commit()
    return _out(db, form)


@router.delete(
    "/sales/forms/{form_id}/versions/{version_id}",
    response_model=FormOut,
    summary="Fassung löschen (nur noch nicht gültige)",
)
def delete_version(
    form_id: uuid.UUID, version_id: uuid.UUID, actor: FormsManage, db: DbSession
) -> FormOut:
    form = _form(db, form_id)
    version = db.get(ErpFormVersion, version_id)
    if version is None or version.form_id != form.id:
        raise not_found("Fassung")
    # Gültige Fassungen bleiben, sobald ein Beleg ab „gültig ab“ dieses Formular trägt (F8)
    if not _deletable(db, form.id, version.valid_from, core.today_berlin()):
        raise conflict(
            "Diese Fassung steht schon auf Belegen und bleibt erhalten – bitte eine neue Fassung"
            " hochladen."
        )
    db.delete(version)
    _audit(db, actor, form, "version_deleted", valid_from=str(version.valid_from))
    db.commit()
    return _out(db, form)


@router.delete(
    "/sales/forms/{form_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Formular löschen (nur ohne Belege)",
)
def delete_form(form_id: uuid.UUID, actor: FormsManage, db: DbSession) -> Response:
    form = _form(db, form_id)
    if F.in_use(db, form.id):
        raise conflict(
            "Das Formular steht schon auf Belegen und bleibt erhalten – Sie können es deaktivieren."
        )
    versions = db.execute(delete(ErpFormVersion).where(ErpFormVersion.form_id == form.id)).rowcount
    db.execute(delete(ErpFormUser).where(ErpFormUser.form_id == form.id))
    db.execute(delete(ErpFormGroup).where(ErpFormGroup.form_id == form.id))
    _audit(db, actor, form, "deleted", versions=versions)
    db.delete(form)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sales/forms/{form_id}/versions/{version_id}/pdf", summary="Formular-PDF")
def version_pdf(
    form_id: uuid.UUID, version_id: uuid.UUID, actor: FormsManage, db: DbSession
) -> Response:
    version = db.get(ErpFormVersion, version_id)
    if version is None or version.form_id != form_id:
        raise not_found("Fassung")
    return Response(
        content=version.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{version.filename}"',
            "Cache-Control": "private, no-store",
        },
    )


# ===================================================================== Probedruck


def sample(title: str = "Rechnung") -> sales_pdf.SalesDoc:
    """Musterbeleg nur mit synthetischen Daten – zeigt Anschriftfeld, Infoblock und Positionen."""
    lines = [
        sales_pdf.DocLine(
            kind="item",
            description=f"Musterartikel {n}\nZweite Zeile der Beschreibung",
            item_number=f"30001{n}",
            quantity=Decimal(n),
            unit="Stk",
            unit_price=Decimal("12.50"),
            per_quantity=Decimal(1),
            tax_rate=Decimal(19),
            line_total=Decimal("12.50") * n,
        )
        for n in range(1, 31)
    ]
    net = sum((x.line_total for x in lines), Decimal(0))
    tax = S.cents(net * Decimal("0.19"))
    return sales_pdf.SalesDoc(
        title=f"{title} (Probedruck)",
        number="MUSTER-0815",
        recipient_address="Monika Meyer\nMusterstraße 1\n06484 Musterstadt",
        meta=[
            ("Rechnungs-Nr.", "MUSTER-0815"),
            ("Datum", sales_pdf.de_date(core.today_berlin())),
            ("Kunden-Nr.", "0815"),
        ],
        lines=lines,
        price_mode="net",
        currency="EUR",
        subtotal=net,
        discount_percent=None,
        discount_amount=None,
        discount_total=Decimal(0),
        taxes=[(Decimal(19), net, tax)],
        net_total=net,
        tax_total=tax,
        gross_total=net + tax,
        header_text=(
            "Probedruck mit Musterdaten – bitte Anschriftfeld, Infoblock und Ränder prüfen."
        ),
        draft=True,
    )


@router.post("/sales/forms/test-print", summary="Probedruck mit Musterdaten")
def test_print(  # noqa: PLR0913
    actor: FormsManage,
    db: DbSession,
    file: Annotated[UploadFile | None, File()] = None,
    version_id: Annotated[uuid.UUID | None, Form()] = None,
    margin_top_first: MarginField = Decimal(52),
    margin_top_later: MarginField = Decimal(40),
    margin_bottom: MarginField = Decimal(36),
    margin_left: MarginField = Decimal(20),
    margin_right: MarginField = Decimal(15),
) -> Response:
    """Musterbeleg (zwei Seiten) auf dem hochgeladenen PDF oder einer gespeicherten Fassung –
    zum Einstellen der Ränder (F3). Nichts wird gespeichert."""
    margins = _margins(margin_top_first, margin_top_later, margin_bottom, margin_left, margin_right)
    if file is not None:
        content = _checked(file)[0].data
    elif version_id is not None:
        version = db.get(ErpFormVersion, version_id)
        if version is None:
            raise not_found("Fassung")
        content = version.content
    else:
        raise HTTPException(422, detail="Bitte ein PDF hochladen oder eine Fassung wählen.")
    company = S.company(db)
    pdf = sales_pdf.render(
        sample(),
        company,
        ORG.logo_path() if ORG.get(db, ORG.ORG_LOGO) else None,
        S.sender_line(company),
        F.FormPages(content, margins),
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="Probedruck.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


# ===================================================================== Auswahl im Belegkopf


@router.get("/sales/forms/choices", response_model=list[ChoiceOut], summary="Formulare zur Wahl")
def form_choices(user: ErpUser, db: DbSession, kind: Annotated[Kind, Query()]) -> list[ChoiceOut]:
    """Nur aktive Formulare der passenden Belegart, die der Person zugeordnet sind (F7)."""
    return [ChoiceOut(id=f.id, name=f.name) for f in F.choices(db, user, kind)]
