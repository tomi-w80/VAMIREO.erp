"""Testhilfe (0.8.0, Nr. 89): Sachkonten und Kostenstellen für Tests anlegen, die Gegenkonto und
Kostenstelle an Preisen und Rechnungspositionen setzen. Nur synthetische Werte."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp.models import ErpGlAccount, ErpWorkGroup


def fibu_listen(db: Session, accounts=(), cost_centers=()) -> None:  # noqa: ANN001
    for number in accounts:
        if not db.execute(select(ErpGlAccount.id).where(ErpGlAccount.number == number)).first():
            db.add(ErpGlAccount(number=number, name=f"Testkonto {number}", is_active=True))
    for cost in cost_centers:
        if not db.execute(select(ErpWorkGroup.id).where(ErpWorkGroup.cost_center == cost)).first():
            db.add(ErpWorkGroup(name=f"Testgruppe {cost}", cost_center=cost, is_active=True))
    db.commit()
