"""Auswahllisten für Gegenkonto und Kostenstelle (0.8.0, Nr. 89).

Das Gegenkonto eines Verkaufspreises oder einer Rechnungsposition muss ein aktives Sachkonto
sein, die Kostenstelle die Kostenstelle einer aktiven Arbeitsgruppe. Gespeichert wird weiter der
Text (Rechnung und DATEV-Export bleiben unverändert); geprüft wird nur ein neu gesetzter Wert, damit
ein inzwischen deaktivierter Eintrag an bestehenden Preisen und Positionen stehen bleiben darf.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp.models import ErpGlAccount, ErpWorkGroup

LISTS_HINT = "erp → Einstellungen → Einheiten & Gruppen"


class FibuListError(ValueError):
    """Wert steht nicht in der Auswahlliste (422)."""


def check_contra(db: Session, value: str | None, *, current: str | None = None) -> None:
    if not value or value == current:
        return
    found = db.execute(
        select(ErpGlAccount.id).where(ErpGlAccount.number == value, ErpGlAccount.is_active)
    ).first()
    if found is None:
        raise FibuListError(
            f"Gegenkonto {value} ist kein aktives Sachkonto. Bitte aus der Liste wählen "
            f"(Sachkonten unter {LISTS_HINT}, Reiter Fibu)."
        )


def check_cost_center(db: Session, value: str | None, *, current: str | None = None) -> None:
    if not value or value == current:
        return
    found = db.execute(
        select(ErpWorkGroup.id).where(ErpWorkGroup.cost_center == value, ErpWorkGroup.is_active)
    ).first()
    if found is None:
        raise FibuListError(
            f"Kostenstelle {value} gehört zu keiner aktiven Arbeitsgruppe. Bitte aus der Liste "
            "wählen (Arbeitsgruppen unter erp → Einstellungen)."
        )
