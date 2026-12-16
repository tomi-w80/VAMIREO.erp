"""Belegbilder für die Handbücher: lädt Beleg-PDFs aus einer laufenden Demo-Instanz und rendert
jeweils Seite 1 als JPEG.

Voraussetzung: dieselbe Instanz wie für ``handbuch-bilder.cjs`` mit den Daten aus
``handbuch_demodaten.py`` (nur synthetische Daten). Benötigt ``pdftoppm`` (poppler-utils).

    python tools/handbuch_pdfbilder.py http://127.0.0.1:8091 docs/bilder

Erzeugt: angebot-pdf, auftragsbestaetigung-pdf, lieferschein-pdf, rechnung-pdf, bestellung-pdf,
inventurliste-pdf, inventurbericht-pdf, formular-probedruck (jeweils .jpg).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import httpx

PASSWORT = "Demo-Passwort-2026"


class Sitzung:
    def __init__(self, base: str, benutzer: str) -> None:
        self.c = httpx.Client(base_url=base, headers={"Origin": base}, timeout=60)
        r = self.c.post("/api/auth/login", json={"username": benutzer, "password": PASSWORT})
        r.raise_for_status()
        self.c.headers["X-CSRF-Token"] = r.json()["csrf_token"]

    def get(self, pfad: str, **params: object) -> object:
        r = self.c.get(f"/api/erp/v1{pfad}", params=params)
        r.raise_for_status()
        return r.json()

    def pdf(self, pfad: str, **params: object) -> bytes:
        r = self.c.get(f"/api/erp/v1{pfad}", params=params)
        r.raise_for_status()
        assert r.headers["content-type"].startswith("application/pdf"), pfad
        return r.content

    def post(self, pfad: str) -> None:
        self.c.post(f"/api/erp/v1{pfad}").raise_for_status()

    def post_pdf(self, pfad: str, data: dict[str, str]) -> bytes:
        r = self.c.post(f"/api/erp/v1{pfad}", data=data)
        r.raise_for_status()
        return r.content


def eins(liste: list[dict], **merkmale: object) -> dict:
    treffer = [e for e in liste if all(e.get(k) == v for k, v in merkmale.items())]
    if not treffer:
        raise SystemExit(f"Kein Beleg mit {merkmale} – Demodaten vollständig angelegt?")
    return sorted(treffer, key=lambda e: str(e.get("id")))[0]


def als_bild(inhalt: bytes, ziel: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "beleg.pdf"
        pdf.write_bytes(inhalt)
        stamm = Path(tmp) / "seite"
        subprocess.run(  # noqa: S603 – feste Argumente, nur Pfade aus tempfile
            [  # noqa: S607 – pdftoppm aus poppler-utils im Suchpfad
                "pdftoppm", "-r", "110", "-jpeg", "-jpegopt", "quality=80",
                "-singlefile", "-f", "1", "-l", "1", str(pdf), str(stamm),
            ],
            check=True,
        )  # fmt: skip
        ziel.write_bytes(stamm.with_suffix(".jpg").read_bytes())
    print("Bild", ziel.stem)


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8091"
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/bilder")
    out.mkdir(parents=True, exist_ok=True)

    sven = Sitzung(base, "sven.verkauf")
    # Das Angebot bleibt für das Bild „angebot-bearbeiten“ ein Entwurf; ausgeben erst hier.
    angebot = eins(sven.get("/sales/quotes"), quote_number="AN-2026-00001")
    if angebot["status"] == "draft":
        sven.post(f"/sales/quotes/{angebot['id']}/issue")
    als_bild(sven.pdf(f"/sales/quotes/{angebot['id']}/pdf"), out / "angebot-pdf.jpg")

    auftrag = eins(sven.get("/sales/orders"), order_number="AU-2026-00003")
    als_bild(
        sven.pdf(f"/sales/orders/{auftrag['id']}/pdf", revision=auftrag["revision"]),
        out / "auftragsbestaetigung-pdf.jpg",
    )

    lieferschein = eins(sven.get("/deliveries"), delivery_number="LS-2026-00001")
    als_bild(sven.pdf(f"/deliveries/{lieferschein['id']}/pdf"), out / "lieferschein-pdf.jpg")

    rechnung = eins(sven.get("/sales/invoices"), invoice_number="RE-2026-00001")
    als_bild(sven.pdf(f"/sales/invoices/{rechnung['id']}/pdf"), out / "rechnung-pdf.jpg")

    leo = Sitzung(base, "leo.leitung")
    bestellung = eins(leo.get("/purchase/orders"), order_number="BE-2026-00001")
    als_bild(leo.pdf(f"/purchase/orders/{bestellung['id']}/pdf"), out / "bestellung-pdf.jpg")

    # Inventur (0.4.0, Nr. 85): Liste der laufenden, Bericht der gebuchten Inventur
    inventuren = leo.get("/inventories", state="all")
    laufend = eins(inventuren, number="IV-2026-00002")
    als_bild(
        leo.pdf(
            f"/inventories/{laufend['id']}/sheet.pdf", warehouse_id=laufend["warehouses"][0]["id"]
        ),
        out / "inventurliste-pdf.jpg",
    )
    gebucht = eins(inventuren, number="IV-2026-00001")
    als_bild(leo.pdf(f"/inventories/{gebucht['id']}/report.pdf"), out / "inventurbericht-pdf.jpg")

    erik = Sitzung(base, "erik.erp")
    formular = eins(erik.get("/sales/forms"), name="Briefpapier Rösterei")
    fassung = formular["versions"][0]
    als_bild(
        erik.post_pdf("/sales/forms/test-print", {"version_id": fassung["id"]}),
        out / "formular-probedruck.jpg",
    )


if __name__ == "__main__":
    main()
