"""Regeln für Sys-Rollen (TA-A04, TA-P01, TA-P01a).

- Sys-Rollen (Systemadministration, Verzeichnisadministration) nur an lokalen Konten – die
  Anmeldung der Administration funktioniert so immer ohne Active Directory.
- Sys-Rollen und fachliche ERP-Rollen nie auf demselben Konto: Wer fachlich arbeitet und
  administriert, hat ein AD-Konto und ein lokales Administrationskonto (z. B. ``admin.mmeyer``).
"""

from app.models import ERP_ROLES, SYS_ROLES, AuthSource, User

SYS_ONLY_LOCAL = (
    "Administrationsrollen (Systemadministration, Verzeichnisadministration) gibt es nur für "
    "lokale Konten. Bitte ein lokales Administrationskonto anlegen, z. B. admin.name."
)
NO_MIX = (
    "Administrationsrollen und fachliche Rollen gehören auf getrennte Konten. Wer beides macht, "
    "bekommt zusätzlich ein lokales Administrationskonto, z. B. admin.name."
)


def problem(auth_source: str, roles: set[str]) -> str | None:
    """Warum diese Rollen an diesem Konto nicht erlaubt sind (None = in Ordnung)."""
    sys_roles = roles & SYS_ROLES
    if sys_roles and auth_source != AuthSource.LOCAL:
        return SYS_ONLY_LOCAL
    if sys_roles and roles & ERP_ROLES:
        return NO_MIX
    return None


def warning(user: User) -> str | None:
    """Hinweis für die Benutzerliste bei Beständen aus der Zeit vor 0.3.0."""
    assigned = user.assigned_role_names
    if assigned & SYS_ROLES and user.auth_source != AuthSource.LOCAL:
        return "Administrationsrolle an einem AD-Konto – unwirksam, bitte entziehen."
    if assigned & SYS_ROLES and assigned & ERP_ROLES:
        return "Administrations- und fachliche Rollen auf einem Konto – bitte trennen."
    return None
