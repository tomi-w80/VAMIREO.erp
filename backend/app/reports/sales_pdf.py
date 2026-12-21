"""Geschäftsbriefe der Auftragsbearbeitung (0.28.0): Angebot, später Auftragsbestätigung,
Lieferschein, Rechnung – ein gemeinsames Layout.

Anschriftfeld und Infoblock nach DIN 5008 (Form B), Falz- und Lochmarken, Fußzeile mit den
Firmendaten aus „Firmendaten für Belege“. Entwürfe tragen das Wasserzeichen „ENTWURF“.

Mit eigenem Formular (0.37.1, Nr. 66): ohne Briefkopf, Absenderzeile, Falzmarken und Fußzeile –
die Ränder kommen aus der Formularfassung, jede Seite liegt auf dem Formular (F2–F5).
"""

import io
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Spacer, Table, TableStyle

from app.erp.forms import FormPages, Margins, overlay
from app.reports.erp_pdf import de_num, money
from app.reports.pdf import BLUE, GREY, NAVY, _p
from app.reports.pdf import _styles as _base_styles
from app.reports.pdfa import FONT, FONT_BOLD, register_fonts

LEFT, RIGHT = 20 * mm, 15 * mm
WIDTH, HEIGHT = A4
BODY = WIDTH - LEFT - RIGHT


@dataclass(frozen=True)
class DocLine:
    kind: str  # item | text
    description: str
    item_number: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    per_quantity: Decimal | None = None
    discount_percent: Decimal | None = None
    discount_amount: Decimal | None = None
    tax_rate: Decimal | None = None
    line_total: Decimal | None = None
    #: Zusatzzeile unter der Beschreibung (z. B. Liefertermin)
    note: str | None = None
    #: Artikelnummer des Kunden (0.7.0, Nr. 88)
    customer_item_number: str | None = None
    #: Währung der Position, wenn sie von der des Belegs abweicht (Bestellung, 0.37.5)
    currency: str | None = None


@dataclass
class SalesDoc:
    title: str  # z. B. „Angebot“
    number: str
    recipient_address: str
    meta: list[tuple[str, str]]
    lines: list[DocLine]
    price_mode: str  # net | gross
    currency: str
    subtotal: Decimal
    discount_percent: Decimal | None
    discount_amount: Decimal | None
    discount_total: Decimal
    taxes: list[tuple[Decimal, Decimal, Decimal]]  # Satz, netto, USt.
    net_total: Decimal
    tax_total: Decimal
    gross_total: Decimal
    header_text: str | None = None
    footer_text: str | None = None
    terms: list[tuple[str, str]] = field(default_factory=list)
    draft: bool = False
    #: Hinweis unter dem Titel (z. B. „2. Fassung – ersetzt …“)
    notice: str | None = None
    #: False = ohne Preise und Summen (Lieferschein, Packzettel; Nr. 60 L5)
    priced: bool = True
    #: Rechnung (0.37.0, Nr. 65): Summe Lohnanteil netto und Hinweistext aus der Vorlage
    labor_total: Decimal | None = None
    labor_text: str | None = None
    #: Bezeichnung der Endsumme (Gutschrift: „Gutschriftsbetrag“)
    total_label: str = "Gesamtbetrag"
    #: Bestellung (0.37.5): ohne Rabattspalte, Summenzeilen (Text, Betrag, fett) und Preishinweis
    #: fertig vorgegeben – Positionen können netto oder brutto und in mehreren Währungen sein
    discounts: bool = True
    total_rows: list[tuple[str, str, bool]] | None = None
    price_note: str | None = None


def _styles() -> dict:
    """Gemeinsame Stile mit eingebetteten Schriften (PDF/A, ADR 0013)."""
    register_fonts()
    styles = _base_styles()
    for style in styles.values():
        style.fontName = FONT_BOLD if "Bold" in style.fontName else FONT
    return styles


def percent(value: Decimal) -> str:
    return f"{de_num(value)} %"


def _footer_columns(company: dict) -> list[list[str]]:
    city = " ".join(x for x in (company.get("postal_code"), company.get("city")) if x)
    col1 = [company.get("name"), company.get("name2"), company.get("street"), city]
    col2 = [
        f"Telefon {company['phone']}" if company.get("phone") else None,
        company.get("email"),
        company.get("website"),
    ]
    col3 = [
        company.get("bank_name"),
        f"IBAN {company['iban']}" if company.get("iban") else None,
        f"BIC {company['bic']}" if company.get("bic") else None,
    ]
    register = " ".join(
        x for x in (company.get("register_court"), company.get("register_number")) if x
    )
    col4 = [
        f"USt-IdNr. {company['vat_id']}" if company.get("vat_id") else None,
        f"Steuernummer {company['tax_number']}" if company.get("tax_number") else None,
        register or None,
        f"Geschäftsführung: {company['managing_directors']}"
        if company.get("managing_directors")
        else None,
    ]
    return [[x for x in col if x] for col in (col1, col2, col3, col4)]


def _canvas(  # noqa: ANN202, C901
    doc: SalesDoc, company: dict, logo: Path | None, sender: str, form: FormPages | None = None
):
    class LetterCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            # PDF/A: auch die Grundschrift jeder Seite muss eingebettet sein (sonst Helvetica)
            kwargs["initialFontName"] = FONT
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
            self.saveState()
            page = self._pageNumber
            if form is not None:
                self._on_form(page, total)
                self.restoreState()
                return
            # Kopf: Logo rechts, Firmenname links
            top = HEIGHT - 12 * mm
            if logo is not None and logo.is_file():
                img = ImageReader(str(logo))
                iw, ih = img.getSize()
                h = 16 * mm
                w = min(h * iw / ih, 60 * mm)
                self.drawImage(
                    img, WIDTH - RIGHT - w, top - h, width=w, height=w * ih / iw, mask="auto"
                )
            self.setFillColor(NAVY)
            self.setFont(FONT_BOLD, 11)
            self.drawString(LEFT, top - 6 * mm, company.get("name") or "")
            if company.get("name2"):
                self.setFont(FONT, 9)
                self.drawString(LEFT, top - 10.5 * mm, company["name2"])
            # Falz- und Lochmarken (DIN 5008)
            self.setStrokeColor(GREY)
            self.setLineWidth(0.3)
            for y in (HEIGHT - 105 * mm, HEIGHT - 210 * mm):
                self.line(5 * mm, y, 9 * mm, y)
            self.line(5 * mm, HEIGHT / 2, 11 * mm, HEIGHT / 2)
            if page == 1:
                # Absenderzeile über dem Anschriftfeld
                self.setFont(FONT, 7)
                self.setFillColor(GREY)
                self.drawString(LEFT, HEIGHT - 50 * mm, sender[:110])
                self.setLineWidth(0.3)
                self.line(LEFT, HEIGHT - 51 * mm, LEFT + 85 * mm, HEIGHT - 51 * mm)
            else:
                self.setFont(FONT, 8)
                self.setFillColor(GREY)
                self.drawRightString(WIDTH - RIGHT, HEIGHT - 32 * mm, f"{doc.title} {doc.number}")
            # Fuß: Seitenzahl, Linie, Firmendaten in vier Spalten
            self.setFont(FONT, 8)
            self.setFillColor(GREY)
            self.drawRightString(WIDTH - RIGHT, 30 * mm, f"Seite {page} von {total}")
            self.setStrokeColor(BLUE)
            self.setLineWidth(0.6)
            self.line(LEFT, 27 * mm, WIDTH - RIGHT, 27 * mm)
            self.setFont(FONT, 6.5)
            self.setFillColor(colors.HexColor("#333333"))
            columns = _footer_columns(company)
            col_w = BODY / 4
            for i, lines in enumerate(columns):
                y = 23.5 * mm
                for text in lines[:4]:
                    self.drawString(LEFT + i * col_w, y, text[:52])
                    y -= 3 * mm
            self._watermark()
            self.restoreState()

        def _on_form(self, page: int, total: int):
            """Nur Seitenzahl, Kopf der Folgeseiten und Wasserzeichen – den Rest trägt das
            Formular (F4: auch die Absenderzeile)."""
            m = form.margins
            right = WIDTH - float(m.right) * mm
            self.setFont(FONT, 8)
            self.setFillColor(GREY)
            if page > 1:
                y = HEIGHT - float(m.top_later) * mm + 4 * mm
                self.drawRightString(right, y, f"{doc.title} {doc.number}")
            y = max(float(m.bottom) * mm - 5 * mm, 4 * mm)
            self.drawRightString(right, y, f"Seite {page} von {total}")
            self._watermark()

        def _watermark(self):
            if doc.draft:
                self.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.12))
                self.setFont(FONT_BOLD, 80)
                self.translate(WIDTH / 2, HEIGHT / 2)
                self.rotate(45)
                self.drawCentredString(0, 0, "ENTWURF")

    return LetterCanvas


def _first_page_header(doc: SalesDoc, st: dict) -> list:
    """Anschriftfeld links (45 mm von oben) und Infoblock rechts – als zweispaltige Tabelle."""
    cell = st["cell"]
    address = _p(doc.recipient_address, st["body"])
    info_rows = [[_p(label, st["small"]), _p(value, cell)] for label, value in doc.meta]
    k = st["scale"]
    info = Table(info_rows, colWidths=[28 * mm * k, 42 * mm * k], hAlign="LEFT")
    info.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 0.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    block = Table([[address, info]], colWidths=[105 * mm * k, 70 * mm * k], rowHeights=[40 * mm])
    block.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return [block, Spacer(1, 6 * mm)]


def _right(style: ParagraphStyle) -> ParagraphStyle:
    return ParagraphStyle(f"{style.name}-r", parent=style, alignment=TA_RIGHT)


def _quantities(doc: SalesDoc, st: dict) -> Table:
    """Positionen ohne Preise: Pos., Artikel/Beschreibung (mit Chargen), Menge, Einheit."""
    cell, bold = st["cell"], st["label"]
    num_bold = _right(bold)
    rows = [
        [
            _p("Pos.", bold),
            _p("Artikel / Beschreibung", bold),
            _p("Menge", num_bold),
            _p("Einh.", bold),
        ]
    ]
    spans = []
    number = 0
    for line in doc.lines:
        if line.kind == "text":
            rows.append(["", _p(line.description, cell), "", ""])
            spans.append(("SPAN", (1, len(rows) - 1), (3, len(rows) - 1)))
            continue
        number += 1
        name = f"{line.item_number}  {line.description}" if line.item_number else line.description
        if line.customer_item_number:
            name += f"\nIhre Art.-Nr. {line.customer_item_number}"
        if line.note:
            name += f"\n{line.note}"
        rows.append(
            [
                _p(str(number), cell),
                _p(name, cell),
                _p(de_num(line.quantity), _right(cell)),
                _p(line.unit or "", cell),
            ]
        )
    widths = [9, 130, 22, 14]
    table = Table(
        rows, colWidths=[w * mm * st["scale"] for w in widths], repeatRows=1, hAlign="LEFT"
    )
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d3e0")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f0f8")),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
                *spans,
            ]
        )
    )
    return table


def _positions(doc: SalesDoc, st: dict) -> Table:
    cell, bold = st["cell"], st["label"]
    num, num_bold = _right(cell), _right(bold)
    head = [
        "Pos.",
        "Artikel / Beschreibung",
        "Menge",
        "Einh.",
        "Einzelpreis",
        "Rabatt",
        "USt.",
        "Betrag",
    ]
    rows = [[_p(h, num_bold if i in (2, 4, 5, 6, 7) else bold) for i, h in enumerate(head)]]
    spans = []
    number = 0
    for line in doc.lines:
        if line.kind == "text":
            rows.append(["", _p(line.description, cell), "", "", "", "", "", ""])
            spans.append(("SPAN", (1, len(rows) - 1), (7, len(rows) - 1)))
            continue
        number += 1
        currency = line.currency or doc.currency
        name = f"{line.item_number}  {line.description}" if line.item_number else line.description
        if line.customer_item_number:
            name += f"\nIhre Art.-Nr. {line.customer_item_number}"
        if line.note:
            name += f"\n{line.note}"
        price = money(line.unit_price, currency)
        if line.per_quantity and line.per_quantity != 1:
            price += f"\nje {de_num(line.per_quantity)} {line.unit or ''}"
        discount = []
        if line.discount_percent:
            discount.append(percent(line.discount_percent))
        if line.discount_amount:
            discount.append(f"−{money(line.discount_amount, currency)}")
        rows.append(
            [
                _p(str(number), cell),
                _p(name, cell),
                _p(de_num(line.quantity), num),
                _p(line.unit or "", cell),
                _p(price, num),
                _p("\n".join(discount) or "", num),
                _p(percent(line.tax_rate) if line.tax_rate is not None else "–", num),
                _p(money(line.line_total, currency), num),
            ]
        )
    widths = [9, 58, 15, 11, 24, 21, 12, 25]
    if not doc.discounts:
        # ohne Rabattspalte: deren Breite geht an die Beschreibung
        rows = [row[:5] + row[6:] for row in rows]
        spans = [("SPAN", (1, a[1]), (6, b[1])) for _, a, b in spans]
        widths = [9, 79, 15, 11, 24, 12, 25]
    table = Table(
        rows, colWidths=[w * mm * st["scale"] for w in widths], repeatRows=1, hAlign="LEFT"
    )
    style = [
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d3e0")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f0f8")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        *spans,
    ]
    table.setStyle(TableStyle(style))
    return table


def _totals(doc: SalesDoc, st: dict) -> Table:
    cell, bold = st["cell"], st["label"]
    c = doc.currency
    rows: list[list] = []
    #: Zeilen mit Linie darüber (Endsumme; bei der Bestellung je Währung)
    ruled: list[int] = []

    def add(label: str, text: str, strong: bool = False) -> None:
        style = bold if strong else cell
        rows.append([_p(label, style), _p(text, _right(style))])

    def row(label: str, value: Decimal, strong: bool = False, minus: bool = False) -> None:
        add(label, ("−" if minus else "") + money(value, c), strong)

    if doc.total_rows is not None:
        for label, text, strong in doc.total_rows:
            add(label, text, strong)
            if label == doc.total_label:
                ruled.append(len(rows) - 1)
    else:
        if doc.discount_total:
            row("Summe Positionen", doc.subtotal)
            label = "abzgl. Rabatt"
            if doc.discount_percent:
                label += f" {percent(doc.discount_percent)}"
            if doc.discount_amount and doc.discount_percent:
                label += f" und {money(doc.discount_amount, c)}"
            row(label, doc.discount_total, minus=True)
        if doc.price_mode == "gross":
            row(f"{doc.total_label} (inkl. USt.)", doc.gross_total, strong=True)
            for rate, net, tax in doc.taxes:
                row(f"darin USt. {percent(rate)} auf {money(net, c)}", tax)
            row("Nettobetrag", doc.net_total)
        else:
            row("Summe netto", doc.net_total, strong=True)
            for rate, net, tax in doc.taxes:
                row(f"zzgl. USt. {percent(rate)} auf {money(net, c)}", tax)
            row(doc.total_label, doc.gross_total, strong=True)
        ruled.append(len(rows) - 1)
    if doc.labor_total:
        row("darin Arbeitsleistung (netto)", doc.labor_total)
    table = Table(rows, colWidths=[75 * mm * st["scale"], 30 * mm * st["scale"]], hAlign="RIGHT")
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                *[("LINEABOVE", (0, r), (-1, r), 0.6, NAVY) for r in ruled],
            ]
        )
    )
    return table


def render(
    doc: SalesDoc,
    company: dict,
    logo: Path | None,
    sender: str,
    form: FormPages | None = None,
) -> bytes:
    """Beleg als PDF; mit `form` auf dem eigenen Formular (Nr. 66)."""
    st = _styles()
    buf = io.BytesIO()
    m = form.margins if form is not None else Margins()
    left, right = float(m.left) * mm, float(m.right) * mm
    top_first, top_later = float(m.top_first) * mm, float(m.top_later) * mm
    bottom = float(m.bottom) * mm
    body = WIDTH - left - right
    #: Tabellenbreiten passen sich an die Breite des Textbereichs an (Formularränder, F3)
    st["scale"] = body / BODY
    template = BaseDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=left,
        rightMargin=right,
        topMargin=top_later,
        bottomMargin=bottom,
        title=f"{doc.title} {doc.number}",
        author=company.get("name") or "VAMIREO",
        creator="VAMIREO.erp",
    )
    first = Frame(
        left,
        bottom,
        body,
        HEIGHT - top_first - bottom,
        id="first",
        showBoundary=0,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    later = Frame(
        left,
        bottom,
        body,
        HEIGHT - top_later - bottom,
        id="later",
        showBoundary=0,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    template.addPageTemplates(
        [
            PageTemplate(id="First", frames=[first], autoNextPageTemplate="Later"),
            PageTemplate(id="Later", frames=[later]),
        ]
    )
    title = f"{doc.title} {doc.number}"
    story = _first_page_header(doc, st)
    story.append(_p(title, st["title"]))
    if doc.notice:
        story += [Spacer(1, 1 * mm), _p(doc.notice, st["small"])]
    if doc.header_text:
        story += [Spacer(1, 2 * mm), _p(doc.header_text, st["body"])]
    if doc.priced:
        story += [Spacer(1, 4 * mm), _positions(doc, st), Spacer(1, 3 * mm), _totals(doc, st)]
        note = doc.price_note or (
            "Alle Preise netto zzgl. Umsatzsteuer."
            if doc.price_mode == "net"
            else ("Alle Preise inklusive Umsatzsteuer.")
        )
        story += [Spacer(1, 2 * mm), _p(note, st["small"])]
        if doc.labor_text:
            story += [Spacer(1, 2 * mm), _p(doc.labor_text, st["body"])]
    else:
        story += [Spacer(1, 4 * mm), _quantities(doc, st)]
    if doc.terms:
        rows = [[_p(label, st["label"]), _p(value, st["cell"])] for label, value in doc.terms]
        terms = Table(rows, colWidths=[40 * mm, body - 40 * mm], hAlign="LEFT")
        terms.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), FONT),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                ]
            )
        )
        story += [Spacer(1, 4 * mm), terms]
    if doc.footer_text:
        story += [Spacer(1, 4 * mm), _p(doc.footer_text, st["body"])]
    if company.get("footer_note"):
        story += [Spacer(1, 3 * mm), _p(company["footer_note"], st["small"])]
    template.build(story, canvasmaker=_canvas(doc, company, logo, sender, form))
    if form is not None:
        return overlay(buf.getvalue(), form.content)
    return buf.getvalue()


def de_date(value: date | None) -> str:
    return value.strftime("%d.%m.%Y") if value else "–"
