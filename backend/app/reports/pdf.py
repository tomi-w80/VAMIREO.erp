"""Gemeinsame Bausteine für PDF-Berichte (ReportLab): Farben, Schriftstile, Tabellen und die
Seitenleiste mit Organisationslogo, Erstellungszeitpunkt, erzeugendem Benutzer und Seitenzahl.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Paragraph,
    Table,
    TableStyle,
)

from app.core.config import get_settings

ASSETS = Path(__file__).parent / "assets"
NAVY = colors.HexColor("#0b2a5b")
BLUE = colors.HexColor("#0069b4")
GREY = colors.HexColor("#4a4a4a")
LIGHT = colors.HexColor("#c8d3e0")


@dataclass
class ReportContext:
    org_name: str | None
    org_logo: Path | None
    generated_by: str
    generated_at: datetime
    signature_images: dict[str, Path]  # Signatur-ID → Bilddatei


def _local(value: datetime | None) -> str:
    if value is None:
        return "–"
    tz = ZoneInfo(get_settings().timezone_display)
    return value.astimezone(tz).strftime("%d.%m.%Y, %H:%M Uhr")


def _date(value) -> str:
    return value.strftime("%d.%m.%Y") if value else "–"


def _p(text: str | None, style) -> Paragraph:
    """Text sicher setzen (ReportLab-Paragraphs verstehen Markup – deshalb escapen)."""
    safe = escape(text or "–").replace("\n", "<br/>")
    return Paragraph(safe, style)


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "t",
            parent=base["Title"],
            fontSize=17,
            leading=21,
            textColor=NAVY,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontSize=12,
            leading=15,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontSize=9.5, leading=13),
        "small": ParagraphStyle(
            "s", parent=base["BodyText"], fontSize=8, leading=10, textColor=GREY
        ),
        "warn": ParagraphStyle(
            "w",
            parent=base["BodyText"],
            fontSize=10,
            leading=13,
            textColor=colors.HexColor("#b00020"),
            spaceAfter=6,
        ),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontSize=8.5, leading=11),
        "label": ParagraphStyle(
            "l", parent=base["BodyText"], fontSize=8.5, leading=11, fontName="Helvetica-Bold"
        ),
    }


def _table(rows, widths, header=False):
    table = Table(rows, colWidths=widths, hAlign="LEFT")
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, LIGHT),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f0f8"))]
    table.setStyle(TableStyle(style))
    return table


def _numbered_canvas(
    ctx: ReportContext, ident: str, draft: bool, module_logo: str = "vamireo-erp.png"
):
    """Canvas, das nach dem Layout „Seite x von y“, Kopf- und Fußzeilen schreibt."""

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._states = []

        def showPage(self):  # noqa: N802 – ReportLab-API
            self._states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._states)
            for state in self._states:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total: int):
            width, height = A4
            self.saveState()
            # Kopf: Organisationslogo links, Modul-Logo rechts
            top = height - 12 * mm
            if ctx.org_logo and ctx.org_logo.is_file():
                img = ImageReader(str(ctx.org_logo))
                iw, ih = img.getSize()
                h = 12 * mm
                self.drawImage(
                    img, 18 * mm, top - h + 2 * mm, width=h * iw / ih, height=h, mask="auto"
                )
            elif ctx.org_name:
                self.setFont("Helvetica-Bold", 10)
                self.setFillColor(NAVY)
                self.drawString(18 * mm, top - 4 * mm, ctx.org_name)
            logo = ImageReader(str(ASSETS / module_logo))
            mw, mh = logo.getSize()
            h = 7 * mm
            self.drawImage(
                logo,
                width - 18 * mm - h * mw / mh,
                top - h + 1 * mm,
                width=h * mw / mh,
                height=h,
            )
            self.setStrokeColor(BLUE)
            self.setLineWidth(1)
            self.line(18 * mm, top - 12 * mm, width - 18 * mm, top - 12 * mm)
            # Fuß: Erstellung, Kennung, Seite
            self.setFont("Helvetica", 7.5)
            self.setFillColor(GREY)
            footer = f"Erstellt am {_local(ctx.generated_at)} von {ctx.generated_by} · {ident}"
            self.drawString(18 * mm, 10 * mm, footer)
            self.drawRightString(width - 18 * mm, 10 * mm, f"Seite {self._pageNumber} von {total}")
            if draft:
                self.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.12))
                self.setFont("Helvetica-Bold", 72)
                self.translate(width / 2, height / 2)
                self.rotate(45)
                self.drawCentredString(0, 0, "ENTWURF")
            self.restoreState()

    return NumberedCanvas
