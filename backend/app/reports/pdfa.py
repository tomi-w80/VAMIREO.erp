"""Grundlagen für Belege als PDF/A-3 (ADR 0013, Nr. 60 E1/E5).

- **Schriften:** Liberation Sans 2.1.5 (SIL Open Font License, `fonts/OFL.txt`) wird eingebettet –
  PDF/A verbietet die nicht eingebetteten Standardschriften (Helvetica).
- **Farbprofil:** sRGB als OutputIntent; das Profil erzeugt Pillow (littleCMS), es liegt keine
  Profildatei im Repository.
"""

import hashlib
import io
from functools import cache
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    ByteStringObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    create_string_object,
)
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).parent / "fonts"
FONT = "LiberationSans"
FONT_BOLD = "LiberationSans-Bold"
OUTPUT_CONDITION = "sRGB IEC61966-2.1"


@cache
def register_fonts() -> tuple[str, str]:
    """Schriften einmal registrieren; liefert (normal, fett)."""
    pdfmetrics.registerFont(TTFont(FONT, str(FONT_DIR / "LiberationSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(FONT_DIR / "LiberationSans-Bold.ttf")))
    # <b> in Absätzen und fontName-Wechsel innerhalb der Familie
    addMapping(FONT, 0, 0, FONT)
    addMapping(FONT, 1, 0, FONT_BOLD)
    addMapping(FONT, 0, 1, FONT)
    addMapping(FONT, 1, 1, FONT_BOLD)
    return FONT, FONT_BOLD


@cache
def srgb_profile() -> bytes:
    from PIL import ImageCms

    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _file_id(writer: PdfWriter, pdf: bytes) -> None:
    """Datei-ID im Trailer (PDF/A, ISO 19005-3, 6.1.3) – aus dem Inhalt abgeleitet, damit gleiche
    Belege gleiche Dateien ergeben."""
    file_id = ByteStringObject(hashlib.md5(pdf, usedforsecurity=False).digest())
    writer._file_identifiers = ArrayObject([file_id, file_id])


def with_file_id(pdf: bytes) -> bytes:
    """Setzt die Datei-ID neu (drafthorse übernimmt sie beim Einbetten der XML nicht)."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    _file_id(writer, pdf)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def with_output_intent(pdf: bytes) -> bytes:
    """Fügt den sRGB-OutputIntent (GTS_PDFA1) hinzu – Voraussetzung für PDF/A."""
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter(clone_from=reader)
    profile = DecodedStreamObject()
    profile.set_data(srgb_profile())
    profile.update({NameObject("/N"): NumberObject(3)})
    intent = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/OutputIntent"),
            NameObject("/S"): NameObject("/GTS_PDFA1"),
            NameObject("/OutputConditionIdentifier"): create_string_object(OUTPUT_CONDITION),
            NameObject("/Info"): create_string_object(OUTPUT_CONDITION),
            NameObject("/RegistryName"): create_string_object("http://www.color.org"),
            NameObject("/DestOutputProfile"): writer._add_object(profile),
        }
    )
    writer._root_object[NameObject("/OutputIntents")] = ArrayObject([writer._add_object(intent)])
    _file_id(writer, pdf)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
