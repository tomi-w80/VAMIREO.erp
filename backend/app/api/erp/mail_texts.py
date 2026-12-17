"""E-Mail-Texte für Belege (0.5.0, Nr. 86): Vorlagen je Belegart pflegen.

Lesen und Ändern mit dem Recht „Kataloge pflegen“. Im Audit-Protokoll steht nur, welche
Vorlage geändert oder zurückgesetzt wurde, nie ihr Text (SEC-003).
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app import audit
from app.api.mail import PlaceholderOut, PreviewOut, TemplateOut
from app.auth.deps import DbSession
from app.erp import mail_texts as MT
from app.mail import templates as T
from app.permissions import Perm

router = APIRouter(prefix="/mail-texts", tags=["ERP – E-Mail-Texte"])
CatalogsManage = Perm("erp.catalogs.manage")


class MailTextIn(BaseModel):
    subject: str = Field(max_length=T.MAX_SUBJECT)
    body: str = Field(max_length=T.MAX_BODY)


def _template(key: str) -> T.Template:
    template = MT.TEMPLATES.get(key)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Vorlage nicht gefunden.")
    return template


def _out(db: DbSession, template: T.Template) -> TemplateOut:
    subject, text, customized = MT.current(db, template.key)
    return TemplateOut(
        key=template.key,
        label=template.label,
        description=template.description,
        subject=subject,
        body=text,
        default_subject=template.subject,
        default_body=template.body,
        customized=customized,
        placeholders=[
            PlaceholderOut(name=p.name, description=p.description, required=p.required)
            for p in template.placeholders
        ],
    )


@router.get("", response_model=list[TemplateOut], summary="E-Mail-Texte der Belege")
def list_mail_texts(_: CatalogsManage, db: DbSession) -> list[TemplateOut]:
    return [_out(db, t) for t in MT.TEMPLATES.values()]


@router.put("/{key}", response_model=TemplateOut, summary="E-Mail-Text ändern")
def put_mail_text(key: str, body: MailTextIn, actor: CatalogsManage, db: DbSession) -> TemplateOut:
    template = _template(key)
    try:
        MT.save(db, key, body.subject, body.body, actor.id)
    except T.TemplateError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    audit.record(
        db, "erp.mail_text.changed", actor_id=actor.id, entity="erp_mail_text", entity_id=key
    )
    db.commit()
    return _out(db, template)


@router.delete("/{key}", response_model=TemplateOut, summary="Standardtext verwenden")
def reset_mail_text(key: str, actor: CatalogsManage, db: DbSession) -> TemplateOut:
    template = _template(key)
    MT.reset(db, key, actor.id)
    audit.record(
        db, "erp.mail_text.reset", actor_id=actor.id, entity="erp_mail_text", entity_id=key
    )
    db.commit()
    return _out(db, template)


@router.post("/{key}/preview", response_model=PreviewOut, summary="Vorschau")
def preview_mail_text(key: str, body: MailTextIn, _: CatalogsManage) -> PreviewOut:
    """Vorschau mit Beispielwerten – ohne Speichern und ohne Versand."""
    _template(key)
    try:
        MT.validate(key, body.subject, body.body)
    except T.TemplateError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    subject, text = T.fill(body.subject, body.body, MT.sample_values(key))
    return PreviewOut(subject=subject, body=text)
