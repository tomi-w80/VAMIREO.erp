"""PDF-Ausgaben von VAMIREO.erp: Bestandsliste und Artikeletiketten (ART-007, UI-ERP-007).

Etiketten tragen die Artikelnummer als QR-Code und als Text sowie Bezeichnung 1 und 2. Die
Formate sind Bogen- und Rollenformate ohne Herstellerbindung; die Startposition erlaubt
angebrochene Bögen weiter zu verwenden.
"""

import io
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.reports.pdf import (
    BLUE,
    GREY,
    ReportContext,
    _local,
    _numbered_canvas,
    _p,
    _styles,
    _table,
)

ERP_LOGO = "vamireo-erp.png"


def de_num(value: Decimal | None) -> str:
    """Deutsche Schreibweise ohne überflüssige Nullen: 1.234,5"""
    if value is None:
        return "–"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    whole, _, frac = text.partition(".")
    sign = "-" if whole.startswith("-") else ""
    whole = whole.lstrip("-")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return sign + ".".join(groups) + (f",{frac}" if frac else "")


# ------------------------------------------------------------------ Bestandsliste


def render_stock(rows, ctx: ReportContext, filters: list[str]) -> bytes:
    """`rows` sind StockRow-Objekte aus der bereits lagergefilterten Bestandsübersicht."""
    styles = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=32 * mm,
        bottomMargin=18 * mm,
        title="Bestandsliste",
        author=ctx.generated_by,
        creator="VAMIREO.erp",
    )
    story = [
        Paragraph("Bestandsliste", styles["title"]),
        _p(f"Stand: {_local(ctx.generated_at)}", styles["small"]),
    ]
    for line in filters:
        story.append(_p(line, styles["small"]))
    story.append(Spacer(1, 4 * mm))
    if not rows:
        story.append(_p("Keine Bestände für diese Auswahl.", styles["body"]))
    else:
        cell, bold = styles["cell"], styles["label"]
        table = [
            [
                _p("Artikelnr.", bold),
                _p("Bezeichnung", bold),
                _p("Lager", bold),
                _p("Gesamt", bold),
                _p("Verfügbar", bold),
                _p("Einheit", bold),
                _p("Meldebestand", bold),
            ]
        ]
        for r in rows:
            name = r.name1 + (f"\n{r.name2}" if r.name2 else "")
            where = "\n".join(f"{w.code}: {de_num(w.quantity)}" for w in r.warehouses) or "–"
            minimum = de_num(r.min_stock) if r.min_stock is not None else "–"
            if r.below_min:
                minimum += "\nunterschritten"
            table.append(
                [
                    _p(r.item_number, cell),
                    _p(name, cell),
                    _p(where, cell),
                    _p(de_num(r.total), cell),
                    _p(de_num(r.available), bold if r.below_min else cell),
                    _p(r.unit, cell),
                    _p(minimum, bold if r.below_min else cell),
                ]
            )
        widths = [30 * mm, 38 * mm, 27 * mm, 17 * mm, 19 * mm, 14 * mm, 25 * mm]
        grid = _table(table, widths, header=True)
        grid.repeatRows = 1
        story.append(grid)
        story.append(Spacer(1, 3 * mm))
        story.append(
            _p(
                f"{len(rows)} Artikel. Verfügbar = ohne Sperr- und Ausschusslager.",
                styles["small"],
            )
        )
    doc.build(
        story,
        canvasmaker=_numbered_canvas(ctx, "Bestandsliste", draft=False, module_logo=ERP_LOGO),
    )
    return buf.getvalue()


# ------------------------------------------------------------------ Etiketten


@dataclass(frozen=True)
class LabelFormat:
    key: str
    label: str
    page_w: float
    page_h: float
    cols: int
    rows: int
    w: float
    h: float
    left: float
    top: float
    gap_x: float = 0
    gap_y: float = 0
    #: Kartonetikett mit Produktfoto (1.1.0, Nr. 90) – nur für Artikel, nicht für Chargen
    carton: bool = False

    @property
    def per_page(self) -> int:
        return self.cols * self.rows


FORMATS: dict[str, LabelFormat] = {
    f.key: f
    for f in (
        LabelFormat(
            "a4-3x8",
            "A4-Bogen, 3 × 8 Etiketten à 70 × 37 mm",
            *A4,
            cols=3,
            rows=8,
            w=70 * mm,
            h=37 * mm,
            left=0,
            top=0.5 * mm,
        ),
        LabelFormat(
            "a4-2x4",
            "A4-Bogen, 2 × 4 Etiketten à 105 × 74 mm",
            *A4,
            cols=2,
            rows=4,
            w=105 * mm,
            h=74 * mm,
            left=0,
            top=0.5 * mm,
        ),
        LabelFormat(
            "roll-100x50",
            "Etikettendrucker, Einzeletikett 100 × 50 mm",
            100 * mm,
            50 * mm,
            cols=1,
            rows=1,
            w=100 * mm,
            h=50 * mm,
            left=0,
            top=0,
        ),
        LabelFormat(
            "carton-a6",
            "Kartonetikett mit Foto, Etikettendrucker, A6 105 × 148 mm",
            105 * mm,
            148 * mm,
            cols=1,
            rows=1,
            w=105 * mm,
            h=148 * mm,
            left=0,
            top=0,
            carton=True,
        ),
        LabelFormat(
            "carton-100x150",
            "Kartonetikett mit Foto, Etikettendrucker, 100 × 150 mm",
            100 * mm,
            150 * mm,
            cols=1,
            rows=1,
            w=100 * mm,
            h=150 * mm,
            left=0,
            top=0,
            carton=True,
        ),
        LabelFormat(
            "carton-a4-2x2",
            "Kartonetikett mit Foto, A4-Bogen, 2 × 2 Etiketten à 105 × 148 mm",
            *A4,
            cols=2,
            rows=2,
            w=105 * mm,
            h=148 * mm,
            left=0,
            top=0.5 * mm,
            carton=True,
        ),
    )
}
DEFAULT_FORMAT = "a4-3x8"


@dataclass(frozen=True)
class LabelData:
    item_number: str
    name1: str
    name2: str | None
    #: Hauptfoto (JPG/PNG) – nur auf Kartonetiketten; ohne Foto bleibt das Bildfeld weg
    photo: bytes | None = None


def _fit(text: str, font: str, size: float, width: float, max_lines: int) -> list[str]:
    """Text auf höchstens `max_lines` Zeilen umbrechen; was nicht passt, endet mit „…“."""
    words, lines, current = text.split(), [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if stringWidth(trial, font, size) <= width:
            current = trial
            continue
        if current:
            lines.append(current)
        current = word
        while stringWidth(current, font, size) > width and len(current) > 1:
            # sehr lange Wörter hart trennen
            cut = len(current)
            while cut > 1 and stringWidth(current[:cut], font, size) > width:
                cut -= 1
            lines.append(current[:cut])
            current = current[cut:]
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and stringWidth(last + "…", font, size) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return lines


def _shrink(text: str, font: str, size: float, minimum: float, width: float) -> float:
    while size > minimum and stringWidth(text, font, size) > width:
        size -= 0.5
    return size


def _draw_label(c: rl_canvas.Canvas, data: LabelData, x: float, y: float, fmt: LabelFormat):
    """Ein Etikett mit linker unterer Ecke (x, y)."""
    pad = 3.5 * mm
    side = min(fmt.h - 2 * pad, fmt.w * 0.42)
    widget = QrCodeWidget(data.item_number, barLevel="M", barBorder=2)
    bx0, by0, bx1, by1 = widget.getBounds()
    drawing = Drawing(side, side, transform=[side / (bx1 - bx0), 0, 0, side / (by1 - by0), 0, 0])
    drawing.add(widget)
    # oben bündig mit der Artikelnummer
    renderPDF.draw(drawing, c, x + pad - 1 * mm, y + fmt.h - pad - side + 1 * mm)

    tx = x + pad + side + 1.5 * mm
    width = x + fmt.w - pad - tx
    scale = fmt.h / (37 * mm)
    number_size = _shrink(data.item_number, "Helvetica-Bold", 13 * scale, 7, width)
    name_size = max(7.0, min(9.5 * scale, 14))
    small_size = max(6.5, min(8 * scale, 12))
    top = y + fmt.h - pad - number_size
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", number_size)
    c.drawString(tx, top, data.item_number)
    cursor = top - number_size * 0.5
    c.setStrokeColor(BLUE)
    c.setLineWidth(0.6)
    c.line(tx, cursor, tx + width, cursor)
    cursor -= name_size * 1.15
    max_lines = 3 if fmt.h >= 50 * mm else 2
    c.setFont("Helvetica-Bold", name_size)
    for line in _fit(data.name1, "Helvetica-Bold", name_size, width, max_lines):
        if cursor < y + pad:
            return
        c.drawString(tx, cursor, line)
        cursor -= name_size * 1.2
    if data.name2:
        c.setFont("Helvetica", small_size)
        c.setFillColor(GREY)
        for line in _fit(data.name2, "Helvetica", small_size, width, max_lines):
            if cursor < y + pad:
                return
            c.drawString(tx, cursor, line)
            cursor -= small_size * 1.2


def _draw_qr(c: rl_canvas.Canvas, value: str, x: float, y: float, side: float) -> None:
    widget = QrCodeWidget(value, barLevel="M", barBorder=2)
    bx0, by0, bx1, by1 = widget.getBounds()
    drawing = Drawing(side, side, transform=[side / (bx1 - bx0), 0, 0, side / (by1 - by0), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, c, x, y)


def _draw_carton_label(
    c: rl_canvas.Canvas, data: LabelData, x: float, y: float, fmt: LabelFormat
) -> None:
    """Kartonetikett (1.1.0, Nr. 90): oben Artikelnummer und QR-Code, in der Mitte das
    Produktfoto, unten Bezeichnung 1 und 2. Ohne Foto rücken die Bezeichnungen nach oben."""
    pad = 5 * mm
    side = 30 * mm
    inner_w = fmt.w - 2 * pad
    top = y + fmt.h - pad
    _draw_qr(c, data.item_number, x + fmt.w - pad - side + 1.5 * mm, top - side + 1.5 * mm, side)
    text_w = inner_w - side - 3 * mm
    number_size = _shrink(data.item_number, "Helvetica-Bold", 24, 10, text_w)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", number_size)
    c.drawString(x + pad, top - number_size, data.item_number)
    c.setFont("Helvetica", 8)
    c.setFillColor(GREY)
    c.drawString(x + pad, top - number_size - 12, "Artikelnummer")
    rule = top - side - 2 * mm
    c.setStrokeColor(BLUE)
    c.setLineWidth(0.8)
    c.line(x + pad, rule, x + fmt.w - pad, rule)

    name_size, small_size = 15.0, 10.5
    names = _fit(data.name1, "Helvetica-Bold", name_size, inner_w, 3)
    extra = _fit(data.name2, "Helvetica", small_size, inner_w, 2) if data.name2 else []
    block = len(names) * name_size * 1.2 + len(extra) * small_size * 1.25
    if data.photo:
        # Bezeichnungen unten, Foto dazwischen (Seitenverhältnis bleibt)
        cursor = y + pad + block - name_size
        area_top = rule - 3 * mm
        area_bottom = y + pad + block + 3 * mm
        try:
            image = ImageReader(io.BytesIO(data.photo))
            iw, ih = image.getSize()
        except Exception:  # noqa: BLE001 – beschädigtes Foto: Etikett ohne Bild
            image = None
        if image is not None and area_top - area_bottom > 10 * mm:
            box_h = area_top - area_bottom
            scale = min(inner_w / iw, box_h / ih)
            w, h = iw * scale, ih * scale
            c.drawImage(
                image,
                x + pad + (inner_w - w) / 2,
                area_bottom + (box_h - h) / 2,
                w,
                h,
                mask="auto",
            )
    else:
        cursor = rule - 4 * mm - name_size
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", name_size)
    for line in names:
        c.drawString(x + pad, cursor, line)
        cursor -= name_size * 1.2
    cursor += name_size * 1.2 - small_size * 1.3
    c.setFont("Helvetica", small_size)
    c.setFillColor(GREY)
    for line in extra:
        c.drawString(x + pad, cursor, line)
        cursor -= small_size * 1.25


@dataclass(frozen=True)
class BatchLabelData:
    """Chargenetikett (CH-ETI-001): Artikel, Charge, Lieferantencharge, Daten, QR-Code."""

    item_number: str
    name1: str
    batch_number: str
    supplier_batch_number: str | None
    produced_on: date | None
    best_before: date | None
    net_weight: str | None
    origin_country: str | None
    barcode: str | None
    qr: str


def _draw_batch_label(
    c: rl_canvas.Canvas, data: BatchLabelData, x: float, y: float, fmt: LabelFormat
) -> None:
    pad = 3 * mm
    side = min(fmt.h - 2 * pad, fmt.w * 0.36)
    widget = QrCodeWidget(data.qr, barLevel="M", barBorder=2)
    bx0, by0, bx1, by1 = widget.getBounds()
    drawing = Drawing(side, side, transform=[side / (bx1 - bx0), 0, 0, side / (by1 - by0), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, c, x + pad - 1 * mm, y + fmt.h - pad - side + 1 * mm)
    tx = x + pad + side + 1 * mm
    width = x + fmt.w - pad - tx
    scale = fmt.h / (37 * mm)
    big = _shrink(data.batch_number, "Helvetica-Bold", 11 * scale, 6.5, width)
    small = max(5.5, min(6.8 * scale, 11))
    cursor = y + fmt.h - pad - big
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", big)
    c.drawString(tx, cursor, data.batch_number)
    cursor -= big * 0.45
    c.setStrokeColor(BLUE)
    c.setLineWidth(0.6)
    c.line(tx, cursor, tx + width, cursor)
    cursor -= small * 1.3
    rows: list[tuple[str, str]] = [("", f"{data.item_number} {data.name1}")]
    if data.supplier_batch_number:
        rows.append(("Lief.-Charge", data.supplier_batch_number))
    if data.produced_on:
        rows.append(("Herstellung", data.produced_on.strftime("%d.%m.%Y")))
    if data.best_before:
        rows.append(("MHD", data.best_before.strftime("%d.%m.%Y")))
    if data.net_weight:
        rows.append(("Netto", data.net_weight))
    if data.origin_country:
        rows.append(("Ursprung", data.origin_country))
    if data.barcode:
        rows.append(("EAN", data.barcode))
    for label, value in rows:
        if cursor < y + pad - 0.5 * mm:
            break
        text = f"{label}: {value}" if label else value
        bold = label in ("", "MHD")
        font = "Helvetica-Bold" if bold else "Helvetica"
        c.setFont(font, small)
        c.setFillColor(colors.black if bold else GREY)
        line = _fit(text, font, small, width, 1)[0]
        c.drawString(tx, cursor, line)
        cursor -= small * 1.25


def render_labels(
    labels: list[LabelData | BatchLabelData], fmt: LabelFormat, start: int = 1
) -> bytes:
    """Etiketten fortlaufend auf Bögen setzen; `start` = erste freie Position (1-basiert)."""
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(fmt.page_w, fmt.page_h))
    c.setTitle("Artikeletiketten")
    c.setCreator("VAMIREO.erp")
    slot = max(0, min(start - 1, fmt.per_page - 1))
    for data in labels:
        if slot == fmt.per_page:
            c.showPage()
            slot = 0
        row, col = divmod(slot, fmt.cols)
        x = fmt.left + col * (fmt.w + fmt.gap_x)
        y = fmt.page_h - fmt.top - (row + 1) * fmt.h - row * fmt.gap_y
        if isinstance(data, BatchLabelData):
            _draw_batch_label(c, data, x, y, fmt)
        elif fmt.carton:
            _draw_carton_label(c, data, x, y, fmt)
        else:
            _draw_label(c, data, x, y, fmt)
        slot += 1
    c.showPage()
    c.save()
    return buf.getvalue()


# ------------------------------------------------------------------ Bestellung


@dataclass(frozen=True)
class OrderLineData:
    position: int
    item_number: str
    name: str
    supplier_item_number: str | None
    quantity: Decimal
    unit: str
    unit_price: Decimal
    per_quantity: Decimal
    currency: str
    tax_mode: str
    #: Umsatzsteuersatz in Prozent
    tax_rate: Decimal
    expected_date: date


def money(value: Decimal, currency: str) -> str:
    """1.234,50 EUR – mindestens zwei Nachkommastellen, mehr nur wenn vorhanden."""
    text = de_num(value.quantize(Decimal("0.0001")))
    whole, _, frac = text.partition(",")
    frac = (frac + "00")[: max(2, len(frac))]
    return f"{whole},{frac} {currency}"


#: kaufmännisch gerundet (0,005 → 0,01), nicht „auf die gerade Ziffer“
CENT = Decimal("0.01")


def line_total(line: OrderLineData) -> Decimal:
    """Betrag der Position wie der Preis (netto oder brutto), auf Cent gerundet."""
    return (line.quantity / line.per_quantity * line.unit_price).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def percent(rate: Decimal) -> str:
    return f"{de_num(rate)} %"


@dataclass
class TaxGroup:
    net: Decimal = Decimal(0)  # Summe der Netto-Positionen
    gross: Decimal = Decimal(0)  # Summe der Brutto-Positionen


def tax_summary(lines: list[OrderLineData]) -> dict[str, list[tuple[Decimal, Decimal, Decimal]]]:
    """Je Währung: (Steuersatz, Nettobetrag, Steuerbetrag) – gerundet je Steuersatz.
    Brutto-Preise werden herausgerechnet: netto = brutto / (1 + Satz)."""
    groups: dict[tuple[str, Decimal], TaxGroup] = {}
    for line in lines:
        group = groups.setdefault((line.currency, line.tax_rate), TaxGroup())
        if line.tax_mode == "gross":
            group.gross += line_total(line)
        else:
            group.net += line_total(line)
    out: dict[str, list[tuple[Decimal, Decimal, Decimal]]] = {}
    for (currency, rate), g in sorted(groups.items(), key=lambda x: (x[0][0], -x[0][1])):
        factor = rate / 100
        gross_net = (g.gross / (1 + factor)).quantize(CENT, rounding=ROUND_HALF_UP)
        net = g.net + gross_net
        tax = (g.net * factor).quantize(CENT, rounding=ROUND_HALF_UP) + (g.gross - gross_net)
        out.setdefault(currency, []).append((rate, net, tax))
    return out


# ------------------------------------------------------------------ Fertigungsauftrag (0.32.0)


@dataclass
class ProductionReservationData:
    place: str
    batch_number: str | None
    best_before: date | None
    quantity: Decimal


@dataclass
class ProductionComponentData:
    position: int
    item_number: str
    name: str
    unit: str
    planned: Decimal
    open_need: Decimal
    lot_managed: bool
    reservations: list[ProductionReservationData]
    #: Unterstufe, die dieses Material fertigt (z. B. „FA-2026-00012“)
    supplied_by: list[str]


@dataclass
class ProductionOrderData:
    order_number: str
    status_label: str
    released: bool
    item_number: str
    item_name: str
    unit: str
    quantity: Decimal
    produced: Decimal
    priority: str
    start_date: date | None
    due_date: date | None
    target_bin: str | None
    material_warehouse: str | None
    bom_version: int | None
    lot_managed: bool
    note: str | None
    parent: str | None
    origin: list[str]
    components: list[ProductionComponentData]
    qr: str
    #: Arbeitsgruppe mit Kostenstelle (0.36.0, Nr. 65)
    work_group: str | None = None


def _qr(content: str, size: float) -> Drawing:
    widget = QrCodeWidget(content, barLevel="M", barBorder=1)
    x1, y1, x2, y2 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    drawing.add(widget)
    return drawing


def render_production_order(order: ProductionOrderData, ctx: ReportContext) -> bytes:
    """Fertigungsauftrag als Arbeitspapier (PROD-001): Kopf, Materialliste mit reservierten
    Plätzen und Chargen, Felder für Ist-Verbrauch, Gutmenge, Ausschuss und Unterschrift.
    Vor der Freigabe mit dem Vermerk „nicht freigegeben“."""
    styles = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=32 * mm,
        bottomMargin=18 * mm,
        title=f"Fertigungsauftrag {order.order_number}",
        author=ctx.org_name or "VAMIREO",
        creator="VAMIREO.erp",
    )
    cell, bold = styles["cell"], styles["label"]

    def d(value: date | None) -> str:
        return f"{value:%d.%m.%Y}" if value else "–"

    def q(value: Decimal) -> str:
        """Menge auf höchstens drei Nachkommastellen (42,500001 → 42,5)."""
        return de_num(value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))

    if order.start_date and order.due_date:
        dates = f"{d(order.start_date)} – {d(order.due_date)}"
    elif order.due_date:
        dates = f"bis {d(order.due_date)}"
    elif order.start_date:
        dates = f"ab {d(order.start_date)}"
    else:
        dates = "–"

    facts = [
        ("Artikel", f"{order.item_number} {order.item_name}"),
        ("Sollmenge", f"{q(order.quantity)} {order.unit}"),
        ("Bereits gefertigt", f"{q(order.produced)} {order.unit}"),
        ("Status", order.status_label),
        ("Priorität", order.priority),
        ("Termine", dates),
        ("Fertigware nach", order.target_bin or "–"),
        ("Materiallager", order.material_warehouse or "alle Lager"),
        ("Arbeitsgruppe", order.work_group or "–"),
        ("Stückliste", f"Version {order.bom_version}" if order.bom_version else "ohne Stückliste"),
    ]
    if order.parent:
        facts.append(("Für Auftrag", order.parent))
    if order.origin:
        facts.append(("Bedarf aus", "\n".join(order.origin)))
    left = _table([[_p(k, bold), _p(v, cell)] for k, v in facts], [32 * mm, 105 * mm])
    head = Table([[left, _qr(order.qr, 30 * mm)]], colWidths=[140 * mm, 34 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))

    story = [Paragraph(f"Fertigungsauftrag {order.order_number}", styles["title"])]
    if not order.released:
        story.append(
            _p(
                "Nicht freigegeben – Material ist noch nicht reserviert. Nur zur Vorbereitung.",
                styles["warn"],
            )
        )
    story += [Spacer(1, 3 * mm), head, Spacer(1, 5 * mm), Paragraph("Material", styles["h2"])]

    rows = [
        [
            _p("Pos.", bold),
            _p("Material", bold),
            _p("Soll", bold),
            _p("Reserviert: Platz · Charge · MHD · Menge", bold),
            _p("Ist-Verbrauch", bold),
        ]
    ]
    for comp in order.components:
        name = f"{comp.item_number} {comp.name}"
        if comp.supplied_by:
            name += "\naus " + ", ".join(comp.supplied_by)
        reserved = "\n".join(
            " · ".join(
                x
                for x in (
                    r.place,
                    r.batch_number,
                    f"MHD {d(r.best_before)}" if r.best_before else None,
                    f"{q(r.quantity)} {comp.unit}",
                )
                if x
            )
            for r in comp.reservations
        )
        if not reserved:
            reserved = "–" if order.released else "wird bei der Freigabe reserviert"
        actual = "\n".join("________ " + comp.unit for _ in (comp.reservations or [None]))
        rows.append(
            [
                _p(str(comp.position), cell),
                _p(name, cell),
                _p(f"{q(comp.planned)} {comp.unit}", cell),
                _p(reserved, cell),
                _p(actual, cell),
            ]
        )
    grid = _table(rows, [10 * mm, 50 * mm, 22 * mm, 62 * mm, 30 * mm], header=True)
    grid.repeatRows = 1
    story += [grid, Spacer(1, 6 * mm), Paragraph("Rückmeldung", styles["h2"])]
    blank = "_" * 22
    report = [
        [_p("Gutmenge", bold), _p(f"{blank} {order.unit}", cell)],
        [_p("Ausschuss", bold), _p(f"{blank} {order.unit}", cell)],
        [_p("Lagerplatz", bold), _p(order.target_bin or blank, cell)],
        [_p("Datum", bold), _p(blank, cell)],
        [_p("Name, Unterschrift", bold), _p("_" * 40, cell)],
    ]
    if order.lot_managed:
        report.insert(2, [_p("Neue Charge", bold), _p("vergibt VAMIREO bei der Rückmeldung", cell)])
    story.append(_table(report, [40 * mm, 134 * mm]))
    story += [
        Spacer(1, 4 * mm),
        _p("Notizen", bold),
        _p("\n".join(["_" * 95] * 4), cell),
    ]
    if order.note:
        story += [Spacer(1, 3 * mm), _p(f"Bemerkung: {order.note}", styles["small"])]
    story += [
        Spacer(1, 3 * mm),
        _p(
            "Die Rückmeldung wird in VAMIREO gebucht (QR-Code öffnet den Auftrag). Dieses Papier "
            "ersetzt die Buchung nicht.",
            styles["small"],
        ),
    ]
    doc.build(
        story,
        canvasmaker=_numbered_canvas(
            ctx,
            f"Fertigungsauftrag {order.order_number}",
            draft=not order.released,
            module_logo=ERP_LOGO,
        ),
    )
    return buf.getvalue()


# ------------------------------------------------------------------ Röstprotokoll (0.33.0)


def render_roasting_log(log, ctx: ReportContext, filters: list[str]) -> bytes:  # noqa: ANN001
    """Röstprotokoll (ROAST-004, CH-AUS-001 Teil Einbrand): je Röstvorgang Einsatz, Ausbringung
    und Einbrand mit Richtwert; Summen und gewichteter Durchschnitt."""
    styles = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=32 * mm,
        bottomMargin=18 * mm,
        title="Röstprotokoll",
        author=ctx.org_name or "VAMIREO",
        creator="VAMIREO.erp",
    )
    cell, bold = styles["cell"], styles["label"]

    def q(value) -> str:  # noqa: ANN001
        return "–" if value is None else de_num(value.quantize(Decimal("0.001"), ROUND_HALF_UP))

    story = [Paragraph("Röstprotokoll", styles["title"])]
    story += [_p(line, styles["small"]) for line in filters]
    story.append(Spacer(1, 4 * mm))
    if not log.rows:
        story.append(_p("Keine Röstvorgänge für diese Auswahl.", styles["body"]))
    else:
        rows = [
            [
                _p("Röstzeit", bold),
                _p("Auftrag / Artikel", bold),
                _p("Röster", bold),
                _p("Rohkaffee-Chargen", bold),
                _p("Röstcharge", bold),
                _p("Einsatz kg", bold),
                _p("Röstkaffee kg", bold),
                _p("Einbrand kg", bold),
                _p("Einbrand %", bold),
            ]
        ]
        for r in log.rows:
            pct = q(r.roast_loss_percent)
            if r.target_percent is not None:
                pct += f"\n(Richtwert {de_num(r.target_percent)})"
            if r.warning:
                pct += "\nAbweichung"
            rows.append(
                [
                    _p(_local(r.roasted_at), cell),
                    _p(f"{r.order_number}\n{r.item_number} {r.item_name}", cell),
                    _p(r.machine or "–", cell),
                    _p("\n".join(r.raw_batches) or "–", cell),
                    _p(r.batch_number or "–", cell),
                    _p(q(r.input_kg), cell),
                    _p(q(r.output_kg), cell),
                    _p(q(r.roast_loss_kg), cell),
                    _p(pct, bold if r.warning else cell),
                ]
            )
        widths = [24, 36, 16, 26, 26, 14, 16, 14, 20]
        grid = _table(rows, [w * mm for w in widths], header=True)
        grid.repeatRows = 1
        story.append(grid)
        story.append(Spacer(1, 3 * mm))
        avg = q(log.loss_percent) if log.loss_percent is not None else "–"
        story.append(
            _p(
                f"{log.count} Röstvorgänge · Einsatz {q(log.input_kg)} kg · Röstkaffee "
                f"{q(log.output_kg)} kg · Einbrand {q(log.loss_kg)} kg ({avg} %, gewichtet) · "
                f"{log.warnings} {'Abweichung' if log.warnings == 1 else 'Abweichungen'} vom "
                "Richtwert. Einbrand = Einsatz − Röstkaffee − "
                "Ausschuss; stornierte Röstmeldungen zählen nicht.",
                styles["small"],
            )
        )
    doc.build(
        story,
        canvasmaker=_numbered_canvas(ctx, "Röstprotokoll", draft=False, module_logo=ERP_LOGO),
    )
    return buf.getvalue()


# ------------------------------------------------------------------ Inventur (0.4.0, Nr. 85)


@dataclass(frozen=True)
class SheetLine:
    position: int
    bin: str
    item_number: str
    name: str
    batch: str | None
    best_before: date | None
    unit: str


def _doc(buf: io.BytesIO, title: str, ctx: ReportContext):  # noqa: ANN202
    return SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=32 * mm,
        bottomMargin=18 * mm,
        title=title,
        author=ctx.generated_by,
        creator="VAMIREO.erp",
    )


def render_inventory_sheet(  # noqa: PLR0913
    number: str,
    kind: str,
    count_date: date,
    warehouse: str,
    lines: list[SheetLine],
    ctx: ReportContext,
) -> bytes:
    """Zählliste je Lager, nach Lagerplatz sortiert – ohne Buchbestand (Blindzählung, INV-005)."""
    styles = _styles()
    cell, bold = styles["cell"], styles["label"]
    buf = io.BytesIO()
    title = f"Inventurliste {number}"
    doc = _doc(buf, title, ctx)
    story = [
        Paragraph(title, styles["title"]),
        _p(
            f"{kind} · Stichtag {count_date.strftime('%d.%m.%Y')} · Lager {warehouse}",
            styles["body"],
        ),
        _p(
            "Bitte die tatsächlich vorhandene Menge in der Spalte „Gezählt“ eintragen, leere "
            "Plätze mit 0. Nicht aufgeführte Bestände unten als Fund ergänzen.",
            styles["small"],
        ),
        Spacer(1, 4 * mm),
    ]
    table = [
        [
            _p("Pos.", bold),
            _p("Platz", bold),
            _p("Artikelnr.", bold),
            _p("Bezeichnung", bold),
            _p("Charge / MHD", bold),
            _p("Einh.", bold),
            _p("Gezählt", bold),
            _p("Bemerkung", bold),
        ]
    ]
    for ln in lines:
        batch = ln.batch or ""
        if ln.best_before:
            batch += f"\nMHD {ln.best_before.strftime('%d.%m.%Y')}"
        table.append(
            [
                _p(str(ln.position), cell),
                _p(ln.bin, cell),
                _p(ln.item_number, cell),
                _p(ln.name, cell),
                _p(batch.strip() or "–", cell),
                _p(ln.unit, cell),
                "",
                "",
            ]
        )
    for _ in range(5):
        table.append(["", "", "", _p("Fund:", styles["small"]), "", "", "", ""])
    # 174 mm: bündig mit der Linie im Seitenkopf
    widths = [10 * mm, 20 * mm, 28 * mm, 38 * mm, 24 * mm, 12 * mm, 21 * mm, 21 * mm]
    grid = _table(table, widths, header=True)
    grid.repeatRows = 1
    grid.setStyle(
        TableStyle(
            [
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white]),
                ("BOX", (6, 1), (6, -1), 0.5, GREY),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, GREY),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
            ]
        )
    )
    story.append(grid)
    story.append(Spacer(1, 10 * mm))
    signatures = Table(
        [
            ["", "", ""],
            [
                _p("Gezählt (Name, Datum, Unterschrift)", styles["small"]),
                "",
                _p("Aufgeschrieben / geprüft (Name, Datum, Unterschrift)", styles["small"]),
            ],
        ],
        colWidths=[80 * mm, 14 * mm, 80 * mm],
        rowHeights=[12 * mm, None],
        hAlign="LEFT",
    )
    signatures.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (0, 0), 0.5, colors.black),
                ("LINEBELOW", (2, 0), (2, 0), 0.5, colors.black),
            ]
        )
    )
    story.append(signatures)
    doc.build(
        story,
        canvasmaker=_numbered_canvas(
            ctx, f"{number} · {warehouse}", draft=False, module_logo=ERP_LOGO
        ),
    )
    return buf.getvalue()


def _money(value: Decimal | None) -> str:
    if value is None:
        return "–"
    text = f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def render_inventory_report(  # noqa: PLR0913
    head: dict[str, str],
    rows,  # noqa: ANN001 – app.erp.inventory.ReportLine
    ctx: ReportContext,
) -> bytes:
    """Inventurbericht: Buchbestand, gezählt, Differenz, Kommentar, Hinweiswert; Summen je Lager
    und gesamt (INV-009/010)."""
    styles = _styles()
    cell, bold, small = styles["cell"], styles["label"], styles["small"]
    buf = io.BytesIO()
    title = f"Inventurbericht {head['number']}"
    doc = _doc(buf, title, ctx)
    story = [Paragraph(title, styles["title"])]
    for key in ("Art", "Stichtag", "Lager", "Status", "Gezählt", "Freigegeben und gebucht"):
        if head.get(key):
            story.append(_p(f"{key}: {head[key]}", small))
    story.append(Spacer(1, 4 * mm))
    by_warehouse: dict[str, list] = {}
    for r in rows:
        by_warehouse.setdefault(r.warehouse, []).append(r)
    total_value = Decimal(0)
    total_diff = Decimal(0)
    total_lines = 0
    for warehouse, items in by_warehouse.items():
        story.append(Paragraph(f"Lager {warehouse}", styles["h2"]))
        table = [
            [
                _p("Pos.", bold),
                _p("Platz", bold),
                _p("Artikel", bold),
                _p("Charge", bold),
                _p("Buch", bold),
                _p("Gezählt", bold),
                _p("Differenz", bold),
                _p("Wert", bold),
                _p("Kommentar", bold),
            ]
        ]
        wh_value = Decimal(0)
        wh_diff = Decimal(0)
        for r in items:
            mark = " (Fund)" if r.found else ""
            diff_text = de_num(r.diff) if r.diff is not None else "–"
            if r.diff_value is not None and r.diff:
                diff_text += f"\n{_money(r.diff_value)}"
            table.append(
                [
                    _p(str(r.position), cell),
                    _p(r.bin, cell),
                    _p(f"{r.item_number}{mark}\n{r.name}", cell),
                    _p(r.batch or "–", cell),
                    _p(f"{de_num(r.book_qty)} {r.unit}", cell),
                    _p(f"{de_num(r.counted_qty)} {r.unit}", cell),
                    _p(diff_text, bold if r.diff else cell),
                    _p(_money(r.value), cell),
                    _p(r.comment or "", cell),
                ]
            )
            wh_value += r.value or 0
            wh_diff += r.diff_value or 0
        table.append(
            [
                "",
                "",
                _p(f"Summe Lager {warehouse}", bold),
                "",
                "",
                "",
                _p(_money(wh_diff), bold),
                _p(_money(wh_value), bold),
                "",
            ]
        )
        # 174 mm wie die Inventurliste; Kommentar breit genug für ganze Wörter
        widths = [10 * mm, 14 * mm, 34 * mm, 16 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm, 28 * mm]
        grid = _table(table, widths, header=True)
        grid.repeatRows = 1
        story.append(grid)
        story.append(Spacer(1, 3 * mm))
        total_value += wh_value
        total_diff += wh_diff
        total_lines += len(items)
    without = sum(1 for r in rows if r.counted_qty and r.unit_value is None)
    story.append(
        _p(
            f"Gesamt: {total_lines} Positionen · Wert {_money(total_value)} · "
            f"Wert der Differenzen {_money(total_diff)}",
            bold,
        )
    )
    story.append(Spacer(1, 2 * mm))
    note = (
        "Wert = gezählte Menge × letzter Einstandspreis (Preis der letzten eingegangenen "
        "Bestellung bis zum Stichtag, sonst gültiger Einkaufspreis). Hinweiswert, keine "
        "Bilanzbewertung."
    )
    if without:
        note += f" {without} Position(en) ohne Preis sind nicht bewertet."
    story.append(_p(note, small))
    doc.build(
        story,
        canvasmaker=_numbered_canvas(ctx, head["number"], draft=False, module_logo=ERP_LOGO),
    )
    return buf.getvalue()
