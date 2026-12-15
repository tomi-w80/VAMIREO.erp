"""Handbücher in der Anwendung (HL-406, TA-H01–H09, Nr. 49).

Quelle sind `docs/BENUTZERHANDBUCH.md` und `docs/ADMINISTRATION.md`; die Oberfläche übernimmt sie
beim Bauen. Diese Tests prüfen die Pflege: Stand passend zur Version, Änderungsvermerk, Bilder.
"""

import re
from pathlib import Path

import pytest

from app import __version__

DOCS = Path(__file__).resolve().parents[2] / "docs"
BOOKS = {
    "Benutzerhandbuch": DOCS / "BENUTZERHANDBUCH.md",
    "Administrationshandbuch": DOCS / "ADMINISTRATION.md",
}
IMAGES = DOCS / "bilder"
IMAGE = re.compile(r"!\[([^\]]*)\]\(bilder/([^)]+)\)")


def text(name: str) -> str:
    return BOOKS[name].read_text("utf-8")


@pytest.mark.parametrize("name", BOOKS)
def test_handbook_states_current_version(name):
    """Bei jeder neuen Version das Handbuch ergänzen und die Stand-Zeile anpassen (TA-H02)."""
    source = text(name)
    stand = re.search(r"^Stand: Version (\S+) · \d{2}\.\d{2}\.\d{4}$", source, re.M)
    assert stand and stand.group(1) == __version__, (
        f"{BOOKS[name].name}: Stand-Zeile auf die neue Version setzen und die Neuerungen "
        "beschreiben (auch unter „Änderungen an diesem Handbuch“)."
    )
    changes = source.split("## Änderungen an diesem Handbuch")[1]
    assert f"**Version {__version__}**" in changes


@pytest.mark.parametrize("name", BOOKS)
def test_chapters_have_unique_titles(name):
    """Jeder Abschnitt hat eine feste, eindeutige Adresse (TA-H05)."""
    titles, in_code = [], False
    for line in text(name).splitlines():
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and re.match(r"^#{2,3} ", line):
            titles.append(line.lstrip("#").strip())
    duplicates = {t for t in titles if titles.count(t) > 1}
    assert not duplicates, duplicates


def test_no_html_in_handbooks():
    """Die Oberfläche stellt kein HTML aus den Handbüchern dar – also auch keines schreiben."""
    for name in BOOKS:
        prose = re.sub(r"```.*?```|`[^`\n]*`", "", text(name), flags=re.S)  # Code ist Text
        assert not re.search(r"<(?!https?://)[a-zA-Z/][^>]*>", prose), name


def _referenced() -> set[str]:
    return {image for name in BOOKS for _, image in IMAGE.findall(text(name))}


def test_every_referenced_image_exists():
    missing = {name for name in _referenced() if not (IMAGES / name).is_file()}
    assert not missing, f"Bilder fehlen in docs/bilder/: {sorted(missing)}"


def test_no_unused_images():
    """Keine verwaisten Bilder, z. B. aus der Quelle übernommene Masken anderer Module."""
    files = {p.name for p in IMAGES.iterdir() if p.suffix in {".jpg", ".png"}}
    unused = files - _referenced()
    assert not unused, f"Nicht eingebundene Bilder in docs/bilder/: {sorted(unused)}"


def test_image_captions_mark_demo_data():
    """Bildschirmfotos aus der Anwendung tragen „(Demodaten)“ in der Unterschrift (CLAUDE.md)."""
    for name in BOOKS:
        for caption, image in IMAGE.findall(text(name)):
            if image in {"anmeldung.jpg", "vamireo-bedeutung.jpg"}:
                continue  # zeigen keine Personendaten
            assert "(Demodaten)" in caption, image


def test_pdf_handbook_is_gone(client):
    """Das PDF-Handbuch entfällt (HL-406, TA-OE-06)."""
    assert client.get("/api/handbook.pdf").status_code == 404
