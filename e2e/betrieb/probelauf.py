"""Hilfen für den Probelauf von Installation, Sicherung und Wiederherstellung – nur Demodaten.

Läuft im api-Container einer laufenden Instanz und spricht die normale API an:

    docker compose … exec -T api python - anlegen < e2e/betrieb/probelauf.py
    docker compose … exec -T api python - pruefen < e2e/betrieb/probelauf.py

anlegen  legt eine synthetische Datei in der Dateiablage an und merkt sich die Zahl der Artikel
         und Geschäftspartner in einer zweiten Datei (beides muss die Sicherung enthalten).
pruefen  prüft nach der Wiederherstellung: Anmeldung der Demokonten, gleiche Zahl an Artikeln und
         Geschäftspartnern, Datei mit gleichem Inhalt, Rechte (Lager darf keine Fachbereiche
         anlegen), falsches Passwort abgelehnt.

Nur Standardbibliothek. Gibt keine Namen oder Inhalte aus, nur Zahlen und Ergebnis.
"""

import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000/api"
PASSWORD = "Demo-Passwort-2026"  # noqa: S105 – Passwort der synthetischen Demodaten
FOLDER = Path("/data/files/probelauf")
PROBE = FOLDER / "probe.bin"
COUNTS = FOLDER / "zahlen.json"
CONTENT = hashlib.sha256(b"VAMIREO.erp Probelauf").digest() * 1024


class Session:
    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def call(self, method: str, path: str, data: object = None) -> tuple[int, object]:
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(BASE + path, data=body, method=method)  # noqa: S310
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if self.cookies:
            req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in self.cookies.items()))
            req.add_header("X-CSRF-Token", self.cookies.get("lh_csrf", ""))
        try:
            with urllib.request.urlopen(req) as resp:  # noqa: S310
                for header in resp.headers.get_all("Set-Cookie") or []:
                    name, _, rest = header.partition("=")
                    self.cookies[name] = rest.split(";", 1)[0]
                raw = resp.read()
                return resp.status, json.loads(raw or b"null")
        except urllib.error.HTTPError as exc:
            return exc.code, None


def login(username: str, password: str = PASSWORD) -> tuple[int, Session]:
    session = Session()
    status, _ = session.call("POST", "/auth/login", {"username": username, "password": password})
    return status, session


def counts() -> dict[str, int]:
    status, erik = login("erik.erp")
    assert status == 200, f"Anmeldung erik.erp: {status}"
    result = {}
    for key, path in (("artikel", "/erp/v1/items"), ("partner", "/erp/v1/partners")):
        status, data = erik.call("GET", path)
        assert status == 200, f"{path}: {status}"
        result[key] = data["total"] if isinstance(data, dict) else len(data)
    return result


def testdaten(erik: Session) -> None:
    """Ein synthetischer Artikel und ein Lieferant; seed-demo legt nur Konten und Fachbereiche an."""
    status, units = erik.call("GET", "/erp/v1/units")
    assert status == 200, f"Einheiten: {status}"
    stk = next(u for u in units if u["code"] == "Stk")
    status, _ = erik.call(
        "POST",
        "/erp/v1/items",
        {"item_number": "0815", "name1": "Probelauf-Artikel", "item_type": "purchased", "unit_id": stk["id"]},
    )
    assert status == 201, f"Artikel anlegen: {status}"
    status, _ = erik.call(
        "POST", "/erp/v1/partners", {"partner_number": "0815", "name": "Probelauf-Lieferant", "is_supplier": True}
    )
    assert status == 201, f"Partner anlegen: {status}"


def anlegen() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    PROBE.write_bytes(CONTENT)
    status, erik = login("erik.erp")
    assert status == 200, f"Anmeldung erik.erp: {status}"
    testdaten(erik)
    zahlen = counts()
    assert zahlen["artikel"] > 0 and zahlen["partner"] > 0, zahlen
    COUNTS.write_text(json.dumps(zahlen))
    print("angelegt:", zahlen)


def pruefen() -> None:
    assert PROBE.read_bytes() == CONTENT, "Datei in der Dateiablage fehlt oder ist verändert"
    erwartet = json.loads(COUNTS.read_text())
    zahlen = counts()
    assert zahlen == erwartet, f"{zahlen} statt {erwartet}"
    status, lisa = login("lisa.lager")
    assert status == 200, f"Anmeldung lisa.lager: {status}"
    status, _ = lisa.call("GET", "/erp/v1/items")
    assert status == 200, f"Lager liest Artikel: {status}"
    status, _ = lisa.call("POST", "/admin/departments", {"name": "Probelauf"})
    assert status == 403, f"Lager legt Fachbereich an: {status}"
    status, _ = login("lisa.lager", "falsches-Passwort-123")
    assert status == 401, f"falsches Passwort: {status}"
    print("geprüft:", zahlen)


if __name__ == "__main__":
    {"anlegen": anlegen, "pruefen": pruefen}[sys.argv[1]]()
