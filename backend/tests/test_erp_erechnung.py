"""E-Rechnung (0.37.1, Nr. 60 E1/E2/E5, Nr. 66 F6/v3, ADR 0013).

ZUGFeRD/Factur-X EN 16931 als PDF/A-3, XRechnung für Kunden mit Leitweg-ID, Archiv, abweichende
Rechnungsanschrift und UN/ECE-Einheiten. Nur synthetische Daten.

Entwickler können die erzeugten Dateien zusätzlich mit dem Mustang-Validator prüfen:
``VAMIREO_EINVOICE_DUMP=/pfad pytest tests/test_erp_erechnung.py`` schreibt sie in den Ordner
(siehe docs/naechste-schritte.md).
"""

import io
import os
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from lxml import etree
from pypdf import PdfReader
from sqlalchemy import select

from app.erp import einvoice as E
from app.erp import sales as S
from app.erp.models import ErpInvoiceDocument
from app.erp.values import clean_leitweg_id
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import COMPANY, INV, YEAR, issue, items, save

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
LEITWEG = "04011000-12345-03"  # Beispiel aus der KoSIT-Spezifikation
FULL_COMPANY = {
    **COMPANY,
    "phone": "03473 12345",
    "email": "rechnung@example.org",
    "iban": "DE02 1203 0000 0000 2020 51",
    "bic": "BYLADEM1001",
    "invoice_contact": "Monika Meyer",
    "register_court": "Amtsgericht Musterstadt",
    "register_number": "HRB 0815",
}


def dump(name: str, content: bytes) -> None:
    folder = os.environ.get("VAMIREO_EINVOICE_DUMP")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / name).write_bytes(content)


def tree(content: bytes):  # noqa: ANN201
    return etree.fromstring(content)


def text(root, path: str) -> str | None:  # noqa: ANN001
    found = root.xpath(path, namespaces=NS)
    return found[0].text if found else None


def money(root, path: str) -> list[Decimal]:  # noqa: ANN001
    return [Decimal(x.text) for x in root.xpath(path, namespaces=NS)]


def check_sums(root) -> None:  # noqa: ANN001
    """EN 16931 BR-CO-10, BR-CO-11, BR-CO-13, BR-CO-14, BR-CO-15, BR-S-08."""
    sums = "//ram:SpecifiedTradeSettlementHeaderMonetarySummation/"
    line_nets = money(
        root, "//ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount"
    )
    (line_total,) = money(root, sums + "ram:LineTotalAmount")
    assert line_total == sum(line_nets)
    allowances = money(
        root,
        "//ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeAllowanceCharge/ram:ActualAmount",
    )
    (allowance_total,) = money(root, sums + "ram:AllowanceTotalAmount")
    assert allowance_total == sum(allowances, Decimal(0))
    (basis,) = money(root, sums + "ram:TaxBasisTotalAmount")
    assert basis == line_total - allowance_total
    (tax,) = money(root, sums + "ram:TaxTotalAmount")
    taxes = money(
        root, "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:CalculatedAmount"
    )
    assert tax == sum(taxes)
    (grand,) = money(root, sums + "ram:GrandTotalAmount")
    assert grand == basis + tax
    # BR-S-08: je Steuersatz Basis = Positionen − Nachlässe
    for group in root.xpath(
        "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", namespaces=NS
    ):
        rate = Decimal(group.find("ram:RateApplicablePercent", NS).text)
        nets = sum(
            (
                Decimal(item.find(".//ram:LineTotalAmount", NS).text)
                for item in root.xpath("//ram:IncludedSupplyChainTradeLineItem", namespaces=NS)
                if Decimal(
                    item.find(".//ram:ApplicableTradeTax/ram:RateApplicablePercent", NS).text
                )
                == rate
            ),
            Decimal(0),
        )
        off = sum(
            (
                Decimal(a.find("ram:ActualAmount", NS).text)
                for a in root.xpath(
                    "//ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeAllowanceCharge",
                    namespaces=NS,
                )
                if Decimal(a.find(".//ram:RateApplicablePercent", NS).text) == rate
            ),
            Decimal(0),
        )
        assert Decimal(group.find("ram:BasisAmount", NS).text) == nets - off
        calculated = Decimal(group.find("ram:CalculatedAmount", NS).text)
        assert abs(calculated - (nets - off) * rate / 100) <= Decimal("0.01")


def check_pdfa(content: bytes) -> bytes:
    """Aufbau PDF/A-3b: Schriften eingebettet, OutputIntent, XMP, eingebettete XML."""
    reader = PdfReader(io.BytesIO(content))
    root = reader.trailer["/Root"]
    intents = root["/OutputIntents"]
    assert intents[0].get_object()["/S"] == "/GTS_PDFA1"
    ids = reader.trailer["/ID"]  # ISO 19005-3, 6.1.3
    assert len(ids) == 2 and len(ids[0]) == 16
    xmp = root["/Metadata"].get_object().get_data()
    assert b"<pdfaid:part>3</pdfaid:part>" in xmp and b"EN 16931" in xmp
    for page in reader.pages:
        fonts = page["/Resources"]["/Font"]
        for ref in fonts.values():
            font = ref.get_object()
            assert "Helvetica" not in str(font["/BaseFont"])
            if font["/Subtype"] == "/Type3":
                continue
            descriptor = font.get("/FontDescriptor")
            assert descriptor is not None and "/FontFile2" in descriptor.get_object()
    files = root["/AF"]
    spec = files[0].get_object()
    assert spec["/F"] == "factur-x.xml" and spec["/AFRelationship"] == "/Alternative"
    xml = E.embedded_xml(content)
    assert xml is not None
    return xml


@pytest.fixture
def erechnung(lieferung):  # noqa: F811
    h = lieferung["http"]
    assert h["erik"].put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    # Testeinheiten entstehen ohne Code (in der Datenbank belegt Migration 0039 ihn vor)
    stk = next(u for u in h["erik"].get(f"{API}/units").json() if u["code"] == "Stk")
    coded = h["erik"].patch(f"{API}/units/{stk['id']}", json={"unece_code": "H87"})
    assert coded.status_code == 200, coded.text
    return lieferung


def free_invoice(http, d, lines, partner=None, **extra):
    inv = http.post(INV, json={"partner_id": (partner or d["k"])["id"]}).json()
    saved = save(http, inv, lines, **extra)
    assert saved.status_code == 200, saved.text
    return saved.json()


def archive(db, inv, kind):
    db.expire_all()
    return db.execute(
        select(ErpInvoiceDocument).where(
            ErpInvoiceDocument.invoice_id == uuid.UUID(inv["id"]),
            ErpInvoiceDocument.kind == kind,
        )
    ).scalar()


# ===================================================================== ZUGFeRD netto


def test_zugferd_netto_rabatte_rechnungsanschrift_und_archiv(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven, leo = h["sven"], h["leo"]
    k = leo.get(f"{API}/partners/{d['k']['id']}").json()
    billing = {
        "billing_name": "Weltladen Musterstadt – Buchhaltung",
        "billing_street": "Postfach",
        "billing_house_number": "12",
        "billing_postal_code": "06485",
        "billing_city": "Musterstadt",
    }
    changed = leo.put(f"{API}/partners/{k['id']}", json={**k, **billing})
    assert changed.status_code == 200, changed.text
    inv = free_invoice(
        sven,
        d,
        [
            {"kind": "text", "description": "Lieferung laut Absprache"},
            {
                "kind": "item",
                "item_id": d["a"]["id"],
                "quantity": "7",
                "discount_percent": "10",
            },
            {
                "kind": "item",
                "item_id": d["b"]["id"],
                "quantity": "3",
                "unit_price": "19.90",
                "discount_amount": "2.50",
            },
        ],
        discount_percent="3",
        customer_order_ref="Bestellung 0815",
    )
    assert inv["problems"] == [], inv["problems"]
    assert "Buchhaltung" in inv["recipient_address"]
    issued = issue(sven, inv)
    assert issued.status_code == 200, issued.text
    inv = issued.json()
    assert [x["kind"] for x in inv["documents"]] == ["pdf", "xml"]
    pdf = archive(db, inv, "pdf")
    xml_doc = archive(db, inv, "xml")
    assert check_pdfa(pdf.content) == xml_doc.content
    assert xml_doc.filename == f"Rechnung-RE-{YEAR}-00001.xml"
    dump("rechnung-netto.pdf", pdf.content)
    root = tree(xml_doc.content)
    assert text(root, "//rsm:ExchangedDocument/ram:TypeCode") == "380"
    assert text(root, "//rsm:ExchangedDocument/ram:ID") == f"RE-{YEAR}-00001"
    assert text(root, "//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID") == E.EN16931
    assert text(root, "//ram:BuyerTradeParty/ram:Name") == billing["billing_name"]
    assert text(root, "//ram:BuyerTradeParty//ram:PostcodeCode") == "06485"
    assert text(root, "//ram:BuyerTradeParty/ram:ID") == "0815"  # Kundennummer bleibt Text
    assert text(root, "//ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID") == (
        "Bestellung 0815"
    )
    assert text(root, "//ram:SellerTradeParty//ram:ID[@schemeID='FC']") == "111/222/33333"
    legal = "//ram:SellerTradeParty/ram:SpecifiedLegalOrganization/ram:ID"  # BT-30, BR-CO-26
    assert text(root, legal) == "Amtsgericht Musterstadt HRB 0815"
    assert text(root, "//ram:PayeePartyCreditorFinancialAccount/ram:IBANID") == (
        "DE02120300000000202051"
    )
    assert text(root, "//ram:SpecifiedTradePaymentTerms/ram:Description") == "14 Tage netto"
    units = root.xpath("//ram:BilledQuantity/@unitCode", namespaces=NS)
    assert units == ["H87", "H87"]
    check_sums(root)
    (grand,) = money(root, "//ram:GrandTotalAmount")
    assert grand == Decimal(inv["totals"]["gross_total"])
    # Positionsrabatte als Nachlass der Position
    line_allowances = money(
        root,
        "//ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeAllowanceCharge/ram:ActualAmount",
    )
    assert line_allowances == [Decimal("4.34"), Decimal("2.50")]
    # Download nur ausgegebener Belege; keine XRechnung ohne Leitweg-ID
    got = sven.get(f"{INV}/{inv['id']}/xml")
    assert got.status_code == 200 and got.content == xml_doc.content
    assert "attachment" in got.headers["content-disposition"]
    assert sven.get(f"{INV}/{inv['id']}/xml", params={"kind": "xrechnung"}).status_code == 404
    assert sven.get(f"{INV}/{inv['id']}/pdf").content == pdf.content


# ===================================================================== Brutto, zwei Steuersätze


def test_zugferd_brutto_zwei_steuersaetze_gesamtrabatt(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven, leo = h["sven"], h["leo"]
    p = leo.get(f"{API}/partners/{d['p']['id']}").json()
    term = h["erik"].get(f"{API}/partner-terms").json()
    terms = next(t["id"] for t in term if t["kind"] == "payment_terms")
    fixed = leo.put(
        f"{API}/partners/{p['id']}",
        json={
            **p,
            "street": "Am Weinberg",
            "house_number": "1",
            "postal_code": "06484",
            "city": "Musterstadt",
            "payment_terms_id": terms,
        },
    )
    assert fixed.status_code == 200, fixed.text
    inv = free_invoice(
        sven,
        d,
        [
            {"kind": "item", "item_id": d["a"]["id"], "quantity": "3", "unit_price": "6.99"},
            {"kind": "item", "item_id": d["a"]["id"], "quantity": "1", "unit_price": "3.33"},
            {"kind": "item", "item_id": d["b"]["id"], "quantity": "2", "unit_price": "19.99"},
        ],
        partner=d["p"],
        discount_amount="1.11",
    )
    assert inv["price_mode"] == "gross" and inv["problems"] == [], inv["problems"]
    inv = issue(sven, inv).json()
    root = tree(archive(db, inv, "xml").content)
    dump("rechnung-brutto.pdf", archive(db, inv, "pdf").content)
    check_sums(root)
    (grand,) = money(root, "//ram:GrandTotalAmount")
    (tax,) = money(root, "//ram:TaxBasisTotalAmount/../ram:TaxTotalAmount")
    assert grand == Decimal(inv["totals"]["gross_total"])
    assert tax == Decimal(inv["totals"]["tax_total"])
    # Bruttopreis → Nettopreis der Position
    prices = money(root, "//ram:NetPriceProductTradePrice/ram:ChargeAmount")
    assert prices[0] == (Decimal("6.99") / Decimal("1.07")).quantize(Decimal("0.0001"))


# ===================================================================== XRechnung


def test_xrechnung_mit_leitweg_id(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven, leo, erik = h["sven"], h["leo"], h["erik"]
    k = leo.get(f"{API}/partners/{d['k']['id']}").json()
    wrong = leo.put(f"{API}/partners/{k['id']}", json={**k, "leitweg_id": "04011000-12345-04"})
    assert wrong.status_code == 422 and "Prüfziffer" in wrong.text
    ok = leo.put(f"{API}/partners/{k['id']}", json={**k, "leitweg_id": LEITWEG.lower()})
    assert ok.status_code == 200 and ok.json()["leitweg_id"] == LEITWEG
    # ohne Ansprechpartner für Rechnungen kein Ausgeben
    without = {key: v for key, v in FULL_COMPANY.items() if key != "invoice_contact"}
    assert erik.put(f"{SALES}/company", json=without).status_code == 200
    lines = [{"kind": "item", "item_id": d["a"]["id"], "quantity": "4"}]
    inv = free_invoice(sven, d, lines, customer_order_ref="Az. 0815/2026")
    assert any("XRechnung" in p and "Ansprechpartner" in p for p in inv["problems"])
    assert issue(sven, inv).status_code == 422
    assert erik.put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    inv = sven.get(f"{INV}/{inv['id']}").json()
    assert inv["problems"] == []
    inv = issue(sven, inv).json()
    assert [x["kind"] for x in inv["documents"]] == ["pdf", "xml", "xrechnung"]
    got = sven.get(f"{INV}/{inv['id']}/xml", params={"kind": "xrechnung"})
    assert got.status_code == 200
    assert f"Rechnung-RE-{YEAR}-00001-xrechnung.xml" in got.headers["content-disposition"]
    dump("xrechnung.xml", got.content)
    dump("rechnung-leitweg.pdf", archive(db, inv, "pdf").content)
    root = tree(got.content)
    assert text(root, "//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID") == E.XRECHNUNG
    assert text(root, "//ram:BusinessProcessSpecifiedDocumentContextParameter/ram:ID") == (
        E.PROCESS
    )
    assert text(root, "//ram:BuyerReference") == LEITWEG
    assert text(root, "//ram:BuyerTradeParty/ram:URIUniversalCommunication/ram:URIID") == LEITWEG
    assert root.xpath(
        "//ram:BuyerTradeParty/ram:URIUniversalCommunication/ram:URIID/@schemeID", namespaces=NS
    ) == ["0204"]
    assert text(root, "//ram:SellerTradeParty/ram:DefinedTradeContact/ram:PersonName") == (
        "Monika Meyer"
    )
    check_sums(root)
    # das PDF zeigt die Leitweg-ID, die eingebettete XML bleibt im Profil EN 16931
    embedded = tree(E.embedded_xml(archive(db, inv, "pdf").content))
    assert text(embedded, "//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID") == E.EN16931


# ===================================================================== Gutschrift und Storno


def test_gutschrift_und_storno_als_381_mit_bezug(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    lines = [{"kind": "item", "item_id": d["a"]["id"], "quantity": "5"}]
    inv = issue(sven, free_invoice(sven, d, lines)).json()
    credit = sven.post(f"{INV}/{inv['id']}/credit").json()
    credit = save(sven, credit, [{**_line(x), "quantity": "2"} for x in items(credit)]).json()
    credit = issue(sven, credit).json()
    assert credit["invoice_number"] == f"GS-{YEAR}-00001"
    root = tree(archive(db, credit, "xml").content)
    dump("gutschrift.pdf", archive(db, credit, "pdf").content)
    assert text(root, "//rsm:ExchangedDocument/ram:TypeCode") == "381"
    assert (
        text(root, "//ram:InvoiceReferencedDocument/ram:IssuerAssignedID")
        == (inv["invoice_number"])
    )
    assert "gutgeschrieben" in text(root, "//ram:SpecifiedTradePaymentTerms/ram:Description")
    assert not root.xpath("//ram:SpecifiedTradeSettlementPaymentMeans", namespaces=NS)
    check_sums(root)
    # Storno einer zweiten Rechnung (eine Rechnung mit Gutschrift ist gesperrt)
    other = issue(sven, free_invoice(sven, d, lines)).json()
    cancelled = sven.post(f"{INV}/{other['id']}/cancel", json={"reason": "Doppelt erfasst"})
    assert cancelled.status_code == 200, cancelled.text
    storno = cancelled.json()
    root = tree(archive(db, storno, "xml").content)
    assert text(root, "//rsm:ExchangedDocument/ram:TypeCode") == "381"
    assert "vollständig auf" in text(root, "//ram:SpecifiedTradePaymentTerms/ram:Description")


def _line(x):
    return {
        "id": x["id"],
        "kind": x["kind"],
        "description": x["description"],
        "item_id": x["item_id"],
        "quantity": x["quantity"],
        "unit_price": x["unit_price"],
        "per_quantity": x["per_quantity"],
        "discount_percent": x["discount_percent"],
        "discount_amount": x["discount_amount"],
        "tax_rate_id": x["tax_rate_id"],
    }


# ===================================================================== Prüfungen vor dem Ausgeben


def test_pruefungen_zahlungsbedingung_anschrift_nullsteuer_einheit(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven, leo, erik = h["sven"], h["leo"], h["erik"]
    # Kunde P: weder Anschrift noch Zahlungsbedingung
    inv = free_invoice(
        sven, d, [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}], partner=d["p"]
    )
    joined = " ".join(inv["problems"])
    assert "Zahlungsbedingung" in joined and "Postleitzahl und Ort" in joined
    assert issue(sven, inv).status_code == 422
    # 0 % Umsatzsteuer: noch nicht als E-Rechnung (offene Frage)
    zero = erik.post(f"{API}/tax-rates", json={"name": "Steuerfrei", "rate": "0"}).json()
    inv = free_invoice(
        sven,
        d,
        [
            {
                "kind": "item",
                "item_id": d["a"]["id"],
                "quantity": "1",
                "tax_rate_id": zero["id"],
            }
        ],
    )
    assert any("0 %" in p for p in inv["problems"])
    assert issue(sven, inv).status_code == 422
    # Einheit ohne UN/ECE-Code: nur Hinweis, XML mit C62
    units = leo.get(f"{API}/units").json()
    stk = next(u for u in units if u["code"] == "Stk")
    assert stk["unece_code"] == "H87"
    cleared = erik.patch(f"{API}/units/{stk['id']}", json={"unece_code": ""})
    assert cleared.status_code == 200 and cleared.json()["unece_code"] is None
    inv = free_invoice(sven, d, [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}])
    assert inv["problems"] == [] and any("C62" in x for x in inv["hints"])
    inv = issue(sven, inv).json()
    root = tree(archive(db, inv, "xml").content)
    assert root.xpath("//ram:BilledQuantity/@unitCode", namespaces=NS) == ["C62"]
    bad = erik.patch(f"{API}/units/{stk['id']}", json={"unece_code": "Stück"})
    assert bad.status_code == 422
    again = erik.patch(f"{API}/units/{stk['id']}", json={"unece_code": "h87"})
    assert again.json()["unece_code"] == "H87"
    # Entwurf: keine XML
    draft = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    assert sven.get(f"{INV}/{draft['id']}/xml").status_code == 404
    # Nur Steuernummer: Verkäufer nicht kennzeichenbar (BR-CO-26) – sperrt; USt-IdNr. genügt
    lines = [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}]
    no_id = {**FULL_COMPANY, "register_number": None}
    assert erik.put(f"{SALES}/company", json=no_id).status_code == 200
    inv = free_invoice(sven, d, lines)
    assert any("Registernummer" in p for p in inv["problems"])
    assert issue(sven, inv).status_code == 422
    with_vat = {**no_id, "vat_id": "DE123456789"}
    assert erik.put(f"{SALES}/company", json=with_vat).status_code == 200
    inv = free_invoice(sven, d, lines)
    assert inv["problems"] == []
    root = tree(archive(db, issue(sven, inv).json(), "xml").content)
    assert text(root, "//ram:SellerTradeParty//ram:ID[@schemeID='VA']") == "DE123456789"
    assert not root.xpath("//ram:SpecifiedLegalOrganization", namespaces=NS)


# ===================================================================== Kunde, Rechte


def test_rechnungsanschrift_pruefungen(erechnung):
    leo = erechnung["http"]["leo"]
    k = leo.get(f"{API}/partners/{erechnung['k']['id']}").json()
    no_name = leo.put(f"{API}/partners/{k['id']}", json={**k, "billing_city": "Musterstadt"})
    assert no_name.status_code == 422 and "Namen" in no_name.text
    no_city = leo.put(f"{API}/partners/{k['id']}", json={**k, "billing_name": "Buchhaltung"})
    assert no_city.status_code == 422 and "Postleitzahl" in no_city.text
    formula = leo.put(
        f"{API}/partners/{k['id']}",
        json={**k, "billing_name": "=HYPERLINK()", "billing_postal_code": "1", "billing_city": "x"},
    )
    assert formula.status_code == 422
    for wrong in ("0401100012345", "04011000-12345-3", "04011000_12345-03", "x" * 47):
        response = leo.put(f"{API}/partners/{k['id']}", json={**k, "leitweg_id": wrong})
        assert response.status_code == 422, wrong


def test_xml_nur_mit_leserecht(erechnung, make_client):
    h, d = erechnung["http"], erechnung
    lines = [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}]
    inv = issue(h["sven"], free_invoice(h["sven"], d, lines)).json()
    for name in ("lisa", "lars"):  # Lager: keine Rechnungen
        assert h[name].get(f"{INV}/{inv['id']}/xml").status_code == 403
    for name in ("leo", "erik", "rita"):
        assert h[name].get(f"{INV}/{inv['id']}/xml").status_code == 200
    assert make_client().get(f"{INV}/{inv['id']}/xml").status_code == 401


def test_leitweg_pruefziffer():
    assert clean_leitweg_id(" 04011000-1234512345-06 ") == "04011000-1234512345-06"
    assert clean_leitweg_id("") is None
    with pytest.raises(ValueError, match="Prüfziffer"):
        clean_leitweg_id("991-01234-44")


def test_bruttoverteilung_ergibt_nettosumme():
    lines = [
        S.LineOut(
            1,
            "item",
            "A",
            quantity=Decimal(1),
            unit_price=Decimal("0.05"),
            per_quantity=Decimal(1),
            tax_rate=Decimal(19),
            line_total=Decimal("0.05"),
        ),
        S.LineOut(
            2,
            "item",
            "B",
            quantity=Decimal(1),
            unit_price=Decimal("0.05"),
            per_quantity=Decimal(1),
            tax_rate=Decimal(19),
            line_total=Decimal("0.05"),
        ),
        S.LineOut(
            3,
            "item",
            "C",
            quantity=Decimal(1),
            unit_price=Decimal("0.05"),
            per_quantity=Decimal(1),
            tax_rate=Decimal(19),
            line_total=Decimal("0.05"),
        ),
    ]
    result = S.summarize(lines, "gross", None, Decimal("0.01"))
    values = E.amounts(result, "gross", {})
    (group,) = result.taxes
    assert sum(x.net for x in values.lines) == values.line_sums[Decimal(19)]
    assert values.line_sums[Decimal(19)] - values.allowances[Decimal(19)] == group.net
    assert all(x.unit == "C62" for x in values.lines)
    assert TODAY  # Fixture-Import genutzt
