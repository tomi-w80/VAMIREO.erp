"""Verwaltungsbefehle für die Kommandozeile.

python -m app.cli create-admin <benutzername> [--name "Anzeigename"]
    Legt ein lokales Konto mit der Rolle Systemadministration an (TA-P04). Das Startpasswort wird
    erzeugt und nur einmal angezeigt; bei der ersten Anmeldung sind ein neues Passwort und die
    Zwei-Faktor-Anmeldung Pflicht.

python -m app.cli reset-2fa <benutzername>
    Notfallweg: Zwei-Faktor-Anmeldung eines Kontos zurücksetzen (TA-P05).

python -m app.cli seed-demo
    Legt SYNTHETISCHE Demodaten an (Testkonten je ERP-Rolle, Fachbereiche). In Produktion
    gesperrt.
"""

import argparse
import re
import secrets
import sys

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import audit
from app.auth import mfa, role_rules
from app.core import password_policy
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_sessionmaker
from app.models import (
    AuthSession,
    AuthSource,
    Department,
    Role,
    User,
    UserRole,
)

DEMO_PASSWORD = "Demo-Passwort-2026"  # noqa: S105 – nur für synthetische Entwicklungsdaten


def _user_exists(db: Session, username: str) -> bool:
    return (
        db.execute(select(User.id).where(func.lower(User.username) == username)).first() is not None
    )


def create_admin(username: str, display_name: str | None) -> int:
    """Erst-Administrationskonto (TA-P04): nur Systemadministration, kein fachliches Recht.

    Das Passwort wird erzeugt und nur einmal angezeigt; bei der ersten Anmeldung sind ein
    neues Passwort und die Einrichtung der Zwei-Faktor-Anmeldung Pflicht (HL-401).
    """
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,150}", username):
        print(
            "Fehler: Benutzername nur aus a–z, 0–9, Punkt, Unterstrich, Bindestrich (3–150).",
            file=sys.stderr,
        )
        return 1
    with get_sessionmaker()() as db:
        if _user_exists(db, username):
            print(f"Fehler: Benutzer '{username}' existiert bereits.", file=sys.stderr)
            return 1
        password = _start_password()
        user = User(
            username=username,
            display_name=display_name or username,
            auth_source=AuthSource.LOCAL,
            password_hash=hash_password(password),
            must_change_password=True,
            roles=[UserRole(role=Role.SYSTEM_ADMIN)],
        )
        db.add(user)
        db.flush()
        audit.record(
            db,
            "user.created",
            entity="user",
            entity_id=user.id,
            details={"via": "cli", "roles": ["system_admin"]},
        )
        db.commit()
    print(f"Administrationskonto '{username}' wurde angelegt.")
    print(f"Startpasswort (wird nur jetzt angezeigt): {password}")
    print("Bei der ersten Anmeldung: neues Passwort vergeben und Zwei-Faktor-Anmeldung einrichten.")
    return 0


def _start_password() -> str:
    """Gut abtippbares Startpasswort, das die Passwortregeln erfüllt."""
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        groups = ["".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4)]
        password = "-".join(groups)
        if not password_policy.violations(password):
            return password


def reset_2fa(username: str) -> int:
    """Notfallweg (TA-P05): Zwei-Faktor eines Kontos auf dem Server zurücksetzen."""
    username = username.strip().lower()
    with get_sessionmaker()() as db:
        user = db.execute(
            select(User).where(func.lower(User.username) == username)
        ).scalar_one_or_none()
        if user is None:
            print(f"Fehler: Benutzer '{username}' gibt es nicht.", file=sys.stderr)
            return 1
        mfa.disable(user)
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        audit.record(db, "user.mfa_reset", entity="user", entity_id=user.id, details={"via": "cli"})
        db.commit()
    print(f"Zwei-Faktor-Anmeldung von '{username}' wurde zurückgesetzt.")
    print("Bei der nächsten Anmeldung wird sie neu eingerichtet.")
    return 0


def grant_directory_admin(username: str) -> int:
    """Erste Verzeichnisadministration vergeben (AUTH-006): In der Oberfläche darf nur, wer die
    Rolle hat, sie weitergeben – der erste Inhaber braucht deshalb den Zugang zum Server."""
    username = username.strip().lower()
    with get_sessionmaker()() as db:
        user = db.execute(
            select(User).where(func.lower(User.username) == username)
        ).scalar_one_or_none()
        if user is None:
            print(f"Fehler: Benutzer '{username}' gibt es nicht.", file=sys.stderr)
            return 1
        if Role.DIRECTORY_ADMIN.value in user.role_names:
            print(f"'{username}' hat die Verzeichnisadministration bereits.")
            return 0
        reason = role_rules.problem(
            user.auth_source, user.assigned_role_names | {Role.DIRECTORY_ADMIN.value}
        )
        if reason:
            print(f"Fehler: {reason}", file=sys.stderr)
            return 1
        user.roles = [*user.roles, UserRole(role=Role.DIRECTORY_ADMIN.value)]
        audit.record(
            db,
            "user.roles_changed",
            entity="user",
            entity_id=user.id,
            details={"via": "cli", "added": ["directory_admin"], "removed": []},
        )
        db.commit()
    print(f"'{username}' hat jetzt die Rolle Verzeichnisadministration.")
    return 0


def seed_demo() -> int:
    if get_settings().environment == "production":
        print("Fehler: Demodaten sind in Produktion nicht erlaubt (TECH-003).", file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        if _user_exists(db, "demo.admin"):
            print("Demodaten sind bereits vorhanden.")
            return 0

        def user(username: str, name: str, *roles: Role) -> User:
            u = User(
                username=username,
                display_name=name,
                auth_source=AuthSource.LOCAL,
                password_hash=hash_password(DEMO_PASSWORD),
                roles=[UserRole(role=r) for r in roles],
            )
            db.add(u)
            return u

        # Getrennte Konten für Administration und fachliche Arbeit (TA-A04)
        admin = user("demo.admin", "Demo Administration", Role.SYSTEM_ADMIN)
        user("erik.erp", "Erik Erpmann", Role.ERP_ADMIN)
        user("leo.leitung", "Leo Leitung", Role.ERP_LEAD)
        user("lisa.lager", "Lisa Lager", Role.ERP_STOREKEEPER)
        user("sven.verkauf", "Sven Verkauf", Role.ERP_SALES)
        user("rita.revision", "Rita Revision", Role.ERP_AUDITOR)
        db.add_all(Department(name=n) for n in ("Werkstatt", "Rösterei", "Verpackung"))
        audit.record(db, "demo.seeded", actor_id=admin.id)
        db.commit()

    print("Synthetische Demodaten angelegt. Passwort für alle Demokonten:", DEMO_PASSWORD)
    print("  demo.admin     – Systemadministration (Zwei-Faktor bei der ersten Anmeldung)")
    print("  erik.erp       – ERP-Administration")
    print("  leo.leitung    – Lagerleitung")
    print("  lisa.lager     – Lager (sieht nur zugeordnete Lager)")
    print("  sven.verkauf   – Auftragsbearbeitung")
    print("  rita.revision  – ERP-Revision (nur lesen)")
    return 0


def kerberos_test(kdc: str | None) -> int:
    """Windows-Anmeldung auf dem Server prüfen: Keytab lesen, Ticket vom AD holen, prüfen (0.5.4).

    Gibt nur Prinzipal, Schlüsselversion, Verschlüsselung und Fehlermeldungen aus – nie Schlüssel.
    """
    from app.auth import kerberos

    ok = True
    for passed, text_ in kerberos.self_test(kdc):
        print(("  OK      " if passed else "  FEHLER  ") + text_)
        ok = ok and passed
    print("Ergebnis: in Ordnung" if ok else "Ergebnis: nicht in Ordnung")
    return 0 if ok else 1


def fachdaten_entfernen(confirmed: bool) -> int:
    """ERP-Daten und Demokonten entfernen, Einstellungen behalten (0.3.1, Nr. 83)."""
    from sqlalchemy.exc import OperationalError

    from app import fachdaten

    with get_sessionmaker()() as db:
        if not confirmed:
            result = fachdaten.count(db)
            print("Würde entfernen (nichts geändert):")
            print("\n".join(result.lines()))
            print("  Demokonten:", ", ".join(result.demo_deleted) or "keine")
            print("Zum Ausführen: scripts/fachdaten-entfernen (legt vorher eine Sicherung an).")
            return 0
        try:
            result = fachdaten.remove(db)
        except OperationalError:
            db.rollback()
            print(
                "Abgebrochen, nichts geändert: Die Datenbank war länger als "
                f"{fachdaten.LOCK_TIMEOUT_S} Sekunden durch laufende Anfragen belegt. "
                "Bitte in einer ruhigen Zeit erneut versuchen.",
                file=sys.stderr,
            )
            return 1
    print("Entfernt:")
    print("\n".join(result.lines()))
    print("  Demokonten gelöscht:", ", ".join(result.demo_deleted) or "keine")
    if result.demo_deactivated:
        print("  Demokonten gesperrt (Verweise vorhanden):", ", ".join(result.demo_deactivated))
    print("Nummernkreise zurückgesetzt. Erhalten: Einstellungen in sys, Benutzerkonten, Rollen,")
    print("Rechte, Fachbereiche, ERP-Kataloge und Audit-Protokoll.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p_admin = sub.add_parser("create-admin", help="Lokales Administratorkonto anlegen")
    p_admin.add_argument("username")
    p_admin.add_argument("--name", help="Anzeigename")
    p_dir = sub.add_parser(
        "grant-directory-admin", help="Rolle Verzeichnisadministration vergeben (erste Person)"
    )
    p_dir.add_argument("username")
    p_mfa = sub.add_parser("reset-2fa", help="Zwei-Faktor eines Kontos zurücksetzen (Notfall)")
    p_mfa.add_argument("username")
    sub.add_parser("seed-demo", help="Synthetische Demodaten anlegen (nicht in Produktion)")
    p_krb = sub.add_parser(
        "kerberos-test", help="Windows-Anmeldung prüfen: Keytab, Ticket vom AD, Prüfung (0.5.4)"
    )
    p_krb.add_argument(
        "--kdc", help="Domänencontroller (Name[:Port]); Vorgabe: LH_LDAP_HOST, sonst DNS"
    )
    p_fach = sub.add_parser(
        "fachdaten-entfernen",
        help="ERP-Daten und Demokonten entfernen, Einstellungen und Kataloge behalten (0.3.1)",
    )
    p_fach.add_argument("--ja", action="store_true", help="wirklich löschen (sonst nur zählen)")
    args = parser.parse_args(argv)

    if args.command == "fachdaten-entfernen":
        return fachdaten_entfernen(args.ja)
    if args.command == "kerberos-test":
        return kerberos_test(args.kdc)

    if args.command == "create-admin":
        return create_admin(args.username, args.name)
    if args.command == "grant-directory-admin":
        return grant_directory_admin(args.username)
    if args.command == "reset-2fa":
        return reset_2fa(args.username)
    return seed_demo()


if __name__ == "__main__":
    raise SystemExit(main())
