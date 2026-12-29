import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { CompanySettings, Quotes } from "./Sales";
import type { QuoteDetail } from "./types";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "sven.verkauf",
  display_name: "Sven Verkauf",
  roles: ["erp_sales"],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const SALES_ME = me(["erp.sales.read", "erp.sales.quotes", "erp.items.read"]);
const ID = "00000000-0000-0000-0000-0000000000a1";

const totals = {
  subtotal: "95.8",
  discount_total: "1.92",
  net_total: "93.88",
  tax_total: "11.28",
  gross_total: "105.16",
  taxes: [
    { rate: "19", net: "39.2", tax: "7.45", gross: "46.65" },
    { rate: "7", net: "54.68", tax: "3.83", gross: "58.51" },
  ],
  problems: [] as string[],
};

const quote = (over: Partial<QuoteDetail> = {}): QuoteDetail => ({
  id: ID,
  quote_number: "AN-2026-00001",
  status: "draft",
  status_label: "Entwurf",
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  quote_date: "2026-11-26",
  valid_until: "2026-12-26",
  price_mode: "net",
  net_total: "93.88",
  gross_total: "105.16",
  currency: "EUR",
  contact_id: null,
  form_id: null,
  form_name: null,
  contact_name: null,
  customer_reference: null,
  header_text: null,
  footer_text: null,
  discount_percent: "2",
  discount_amount: null,
  recipient_address: "Weltladen Musterstadt\nMarkt 3\n06484 Musterstadt",
  payment_terms: "14 Tage netto",
  shipping_terms: "frei Haus",
  note: null,
  version: 3,
  created_by: "Sven Verkauf",
  issued_at: null,
  issued_by: null,
  decided_at: null,
  decided_by: null,
  decision_note: null,
  totals,
  lines: [
    {
      id: "l1",
      position: 1,
      kind: "item",
      description: "Hausmischung 250 g",
      item_id: "a",
      item_number: "300010",
      quantity: "10",
      unit_code: "Stk",
      unit_price: "6.2",
      per_quantity: "1",
      discount_percent: "10",
      discount_amount: null,
      tax_rate_id: "r7",
      tax_rate: "7",
      line_total: "55.8",
      price_source: "Kundenpreis",
      problems: [],
    },
  ],
  can_edit: true,
  can_issue: true,
  can_decide: false,
  ...over,
});

function mockApi(
  handlers: (url: string, init?: RequestInit) => Response | undefined,
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({
      url,
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    const handled = handlers(url, init);
    if (handled) return handled;
    if (url.endsWith("/quotes/calculate"))
      return json({ ...totals, lines: quote().lines });
    if (url.includes("/tax-rates"))
      return json([
        {
          id: "r7",
          name: "Ermäßigt 7 %",
          rate: "7",
          code: "7",
          is_active: true,
          usage: 1,
        },
      ]);
    if (url.includes("/sales/texts"))
      return json([
        {
          id: "t1",
          kind: "header",
          kind_label: "Kopftext",
          name: "Standard",
          text: "Gern bieten wir an:",
          is_active: true,
        },
      ]);
    if (url.includes("/partners?kind=customer"))
      return json([
        { id: "k", partner_number: "0815", name: "Weltladen Musterstadt" },
      ]);
    if (url.includes("/contacts")) return json([]);
    return json(quote());
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Angebotseditor", () => {
  it("zeigt Preisherkunft, Steuerausweis und speichert mit ermitteltem Preis", async () => {
    const calls = mockApi(() => undefined);
    render(<Quotes me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByRole("heading", { name: "Angebot AN-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Kundenpreis")).toBeInTheDocument();
    expect(screen.getByText("zzgl. USt. 19 % auf 39,20 €")).toBeInTheDocument();
    expect(screen.getByText("105,16 €")).toBeInTheDocument();
    // Preis ist ermittelt: Feld leer, Platzhalter zeigt den Preis
    expect(screen.getByLabelText("Einzelpreis 300010")).toHaveValue("");
    expect(screen.getByLabelText("Einzelpreis 300010")).toHaveAttribute(
      "placeholder",
      "6,20",
    );

    fireEvent.change(screen.getByLabelText("Menge 300010"), {
      target: { value: "12" },
    });
    // Live-Berechnung
    await waitFor(
      () =>
        expect(calls.some((c) => c.url.endsWith("/quotes/calculate"))).toBe(
          true,
        ),
      { timeout: 2000 },
    );
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      version: number;
      lines: { quantity: string; unit_price: string | null }[];
    };
    expect(put.version).toBe(3);
    expect(put.lines[0]).toMatchObject({ quantity: "12", unit_price: null });
  });

  it("zeigt den Lohnanteil, zweizeilige Positionen und speichert die Vorlage", async () => {
    const withLabor = quote({
      labor_template_id: "lt",
      totals: {
        ...totals,
        labor_total: "33.48",
        labor_text: "Darin Arbeitsleistung 33,48 EUR.",
      },
    });
    const calls = mockApi((url) => {
      if (url.includes("/sales/texts")) return json([
          {
            id: "lt",
            kind: "labor",
            kind_label: "Hinweis Lohnanteil",
            name: "WfbM-Hinweis",
            text: "Darin Arbeitsleistung {lohnanteil}.",
            is_active: true,
            is_default: true,
          },
        ]);
      if (url.endsWith(`/quotes/${ID}`)) return json(withLabor);
      return undefined;
    });
    render(<Quotes me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText("darin Arbeitsleistung (netto)")).toBeInTheDocument();
    expect(screen.getByText("33,48 €")).toBeInTheDocument();
    expect(screen.getByText("Darin Arbeitsleistung 33,48 EUR.")).toBeInTheDocument();
    // Beschreibung in eigener Zeile unter der Position
    const desc = screen.getByLabelText("Beschreibung 300010");
    expect(desc.closest("tr")).toHaveClass("line-desc");
    await screen.findByRole("option", { name: "WfbM-Hinweis (Vorschlag)" });
    const select = screen.getByLabelText(/Hinweis Lohnanteil/);
    expect(select).toHaveValue("lt");
    fireEvent.change(select, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      labor_template_id: string | null;
    };
    expect(put.labor_template_id).toBeNull();
  });

  it("übernimmt einen Textbaustein als Kopftext und fügt Freitextzeilen hinzu", async () => {
    const calls = mockApi(() => undefined);
    render(<Quotes me={SALES_ME} initial={ID} onOpen={() => {}} />);
    await screen.findByRole("heading", { name: "Angebot AN-2026-00001" });
    fireEvent.change(
      await screen.findByLabelText("Kopftext aus Textbaustein"),
      { target: { value: "t1" } },
    );
    expect(document.getElementById("qe-header")).toHaveValue(
      "Gern bieten wir an:",
    );
    fireEvent.click(screen.getByRole("button", { name: "+ Freitextzeile" }));
    fireEvent.change(screen.getByLabelText("Freitext Zeile 2"), {
      target: { value: "Lieferung in Mehrwegkisten." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      header_text: string;
      lines: { kind: string; description: string }[];
    };
    expect(put.header_text).toBe("Gern bieten wir an:");
    expect(put.lines.map((l) => l.kind)).toEqual(["item", "text"]);
  });

  it("sperrt das Ausgeben bei Klärungsbedarf", async () => {
    mockApi(() =>
      json(
        quote({
          can_issue: false,
          totals: {
            ...totals,
            problems: [
              "Pos. 1: Kein Steuersatz – bitte am Artikel oder in der Position wählen.",
            ],
          },
        }),
      ),
    );
    render(<Quotes me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText(/Kein Steuersatz/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ausgeben" })).toBeDisabled();
  });

  it("zeigt ein ausgegebenes Angebot schreibgeschützt mit Annahme/Ablehnung", async () => {
    mockApi(() =>
      json(
        quote({
          status: "issued",
          status_label: "Ausgegeben",
          can_edit: false,
          can_issue: false,
          can_decide: true,
          issued_at: "2026-11-26T10:00:00Z",
          issued_by: "Sven Verkauf",
        }),
      ),
    );
    render(<Quotes me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText("Ausgegeben")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
    expect(screen.queryByLabelText("Menge 300010")).toBeNull();
    expect(screen.getByRole("button", { name: "Angenommen" })).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Als neues Angebot kopieren" }),
    ).toBeEnabled();
    expect(
      screen.getByRole("link", { name: "PDF öffnen und drucken" }),
    ).toHaveAttribute("href", `/api/erp/v1/sales/quotes/${ID}/pdf`);
  });

  it("Lesende ohne Recht sehen keine Bearbeitungsknöpfe", async () => {
    mockApi((url) => (url.includes("/quotes?") ? json([]) : undefined));
    render(<Quotes me={me(["erp.sales.read"])} onOpen={() => {}} />);
    expect(
      await screen.findByText("Keine Angebote für diese Auswahl."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "+ Neues Angebot" }),
    ).toBeNull();
  });
});

describe("Firmendaten", () => {
  it("nur mit Recht änderbar", async () => {
    mockApi(() =>
      json({ name: "Lebenshilfe Musterkreis gGmbH", quote_validity_days: 30 }),
    );
    render(<CompanySettings me={me(["erp.sales.read"])} />);
    expect(
      await screen.findByLabelText("Name der Organisation"),
    ).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
  });
});
