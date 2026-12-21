import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Deliveries } from "./Deliveries";
import { Invoices } from "./Invoices";
import { TextTemplates } from "./Sales";
import type {
  DeliveryDetail,
  InvoiceDetail,
  InvoiceLine,
  OpenDelivery,
} from "./types";

// Rechnungen (0.37.0, Nr. 60 R1–R4, Nr. 65) – nur synthetische Daten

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
const SALES = me([
  "erp.sales.read",
  "erp.sales.texts",
  "erp.delivery.read",
  "erp.delivery.edit",
  "erp.invoices.read",
  "erp.invoices.edit",
  "erp.invoices.cancel",
]);
const AUDIT = me(["erp.sales.read", "erp.invoices.read"]);

const INV = "00000000-0000-0000-0000-0000000000a1";
const CREDIT = "00000000-0000-0000-0000-0000000000a2";
const STORNO = "00000000-0000-0000-0000-0000000000a3";
const DN = "00000000-0000-0000-0000-0000000000d1";

const line = (over: Partial<InvoiceLine>): InvoiceLine => ({
  id: "x",
  position: 1,
  kind: "item",
  description: "Hausmischung 250 g",
  item_id: "a",
  item_number: "300010",
  quantity: "10",
  unit_code: "Stk",
  unit_price: "6.2",
  per_quantity: "1",
  discount_percent: null,
  discount_amount: null,
  tax_rate_id: "r7",
  tax_rate: "7",
  line_total: "62",
  price_source: "Auftrag AU-2026-00001",
  problems: [],
  price_fixed: true,
  labor_percent: "60",
  delivery_number: "LS-2026-00001",
  delivery_line_id: "dl1",
  return_line_id: null,
  source_line_id: null,
  ...over,
});

const draft = (over: Partial<InvoiceDetail> = {}): InvoiceDetail => ({
  id: INV,
  kind: "invoice",
  kind_label: "Rechnung",
  invoice_number: null,
  status: "draft",
  status_label: "Entwurf",
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  invoice_date: "2026-12-04",
  service_date: "2026-12-03",
  price_mode: "net",
  net_total: "107",
  gross_total: "119.89",
  labor_total: "37.2",
  currency: "EUR",
  original_number: null,
  deliveries: ["LS-2026-00001"],
  contact_id: null,
  form_id: null,
  form_name: null,
  documents: [],
  contact_name: null,
  customer_order_ref: null,
  header_text: null,
  footer_text: null,
  note: null,
  discount_percent: null,
  discount_amount: null,
  labor_template_id: "t1",
  labor_text:
    "Im Rechnungsbetrag ist ein Anteil für die Arbeitsleistung von 37,20 EUR (netto) enthalten.",
  recipient_address: "Weltladen Musterstadt\nMarkt 3\n06484 Musterstadt",
  payment_terms: "14 Tage netto",
  sales_order_id: "o1",
  order_number: "AU-2026-00001",
  version: 1,
  created_by: "Sven Verkauf",
  issued_at: null,
  issued_by: null,
  cancelled_at: null,
  cancelled_by: null,
  cancel_reason: null,
  totals: {
    subtotal: "107",
    discount_total: "0",
    net_total: "107",
    tax_total: "12.89",
    gross_total: "119.89",
    labor_total: "37.2",
    taxes: [
      { rate: "19", net: "45", tax: "8.55", gross: "53.55" },
      { rate: "7", net: "62", tax: "4.34", gross: "66.34" },
    ],
  },
  lines: [
    line({
      id: "t",
      kind: "text",
      description: "Lieferschein LS-2026-00001 vom 03.12.2026",
      item_id: null,
      item_number: null,
      quantity: null,
      unit_code: null,
      unit_price: null,
      per_quantity: null,
      tax_rate_id: null,
      tax_rate: null,
      line_total: null,
      price_source: null,
      price_fixed: false,
      labor_percent: null,
      delivery_line_id: null,
    }),
    line({ id: "la", position: 2 }),
  ],
  problems: [],
  hints: [],
  delivery_refs: [
    {
      id: DN,
      number: "LS-2026-00001",
      kind: "delivery",
      kind_label: "Lieferschein",
      status: "posted",
      status_label: "posted",
      date: "2026-12-03",
    },
  ],
  original: null,
  corrections: [],
  return_ref: null,
  archive_sha256: null,
  archive_size: null,
  can_edit: true,
  can_issue: true,
  can_delete: true,
  can_cancel: false,
  can_credit: false,
  can_send: false,
  mail_to: null,
  mails: [],
  attachments: [],
  attachment_limits: { max_files: 10, max_file_bytes: 10485760, max_total_bytes: 15728640 },
  can_attach: true,
  ...over,
});

const issued = (over: Partial<InvoiceDetail> = {}) =>
  draft({
    invoice_number: "RE-2026-00001",
    status: "issued",
    status_label: "Ausgegeben",
    version: 3,
    issued_at: "2026-12-04T10:00:00Z",
    issued_by: "Sven Verkauf",
    archive_sha256: "ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12",
    archive_size: 4321,
    can_edit: false,
    can_issue: false,
    can_delete: false,
    can_cancel: true,
    can_credit: true,
    can_send: true,
    mail_to: "buchhaltung@example.org",
    can_attach: false,
    ...over,
  });

const OPEN: OpenDelivery[] = [
  {
    id: "d1",
    delivery_number: "LS-2026-00001",
    delivery_date: "2026-12-01",
    partner_id: "k",
    partner: "0815 Weltladen Musterstadt",
    order_number: "AU-2026-00001",
    customer_order_ref: null,
  },
  {
    id: "d2",
    delivery_number: "LS-2026-00002",
    delivery_date: "2026-12-03",
    partner_id: "k",
    partner: "0815 Weltladen Musterstadt",
    order_number: "AU-2026-00001",
    customer_order_ref: "B-77",
  },
  {
    id: "d3",
    delivery_number: "LS-2026-00003",
    delivery_date: "2026-12-03",
    partner_id: "p",
    partner: "0816 Monika Meyer",
    order_number: null,
    customer_order_ref: null,
  },
];

type Call = { url: string; method: string; body: unknown };
function mockApi(handler: (url: string, method: string) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({
      url,
      method,
      body:
        init?.body instanceof FormData
          ? init.body
          : init?.body
            ? JSON.parse(String(init.body))
            : undefined,
    });
    return handler(url, method);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Rechnungen", () => {
  it("erstellt eine Sammelrechnung aus den Lieferscheinen eines Kunden", async () => {
    const calls = mockApi((url, method) => {
      if (url.includes("/invoices/open-deliveries")) return json(OPEN);
      if (url.endsWith("/invoices/from-deliveries") && method === "POST")
        return json(draft(), 201);
      if (url.endsWith(`/invoices/${INV}`)) return json(draft());
      if (url.includes("/invoices/labor-templates"))
        return json([{ id: "t1", name: "WfbM", text: "{lohnanteil}", is_default: true }]);
      if (url.includes("/invoices?")) return json([]);
      return json([]);
    });
    render(<Invoices me={SALES} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "+ Rechnung aus Lieferscheinen" }),
    );
    fireEvent.change(await screen.findByLabelText("Kunde"), {
      target: { value: "k" },
    });
    // beide Lieferscheine des Kunden vorgewählt, der des anderen Kunden fehlt
    expect(screen.getByLabelText(/LS-2026-00001/)).toBeChecked();
    expect(screen.getByLabelText(/LS-2026-00002 .*Bestellung B-77/)).toBeChecked();
    expect(screen.queryByLabelText(/LS-2026-00003/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sammelrechnung erstellen" }));
    expect(
      await screen.findByRole("heading", { name: "Rechnung (Entwurf)" }),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      delivery_ids: ["d1", "d2"],
    });
  });

  it("Gegenkonto und Kostenstelle je Position: im Entwurf änderbar, danach nur Anzeige (Nr. 84)", async () => {
    const withFibu = (cost: string | null) =>
      draft({
        lines: [
          line({ id: "la", position: 1, contra_account: "08400", cost_center: cost }),
        ],
      });
    let state = withFibu(null);
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/invoices/${INV}`) && method === "PUT") {
        state = withFibu("4711-W");
        return json(state);
      }
      if (url.endsWith(`/invoices/${INV}`)) return json(state);
      if (url.endsWith("/gl-accounts"))
        return json([
          { id: "a1", number: "08400", name: "Erlöse 19 %", is_active: false, usage: 1, number_locked: true },
          { id: "a2", number: "8410", name: "Lohnarbeiten", is_active: true, usage: 0, number_locked: false },
        ]);
      if (url.endsWith("/work-groups"))
        return json([
          { id: "w1", name: "Wäscherei", cost_center: "4711-W", is_active: true, items: 0, production_orders: 0 },
        ]);
      return json([]);
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    const account = await screen.findByLabelText("Gegenkonto 300010");
    expect(account).toHaveValue("08400");
    // gespeicherter, inzwischen deaktivierter Wert bleibt wählbar (0.8.0, Nr. 89)
    await waitFor(() =>
      expect(within(account).getAllByRole("option").map((o) => o.textContent)).toEqual([
        "– aus dem Preis (08400) –",
        "08400 – Erlöse 19 % (nicht mehr aktiv)",
        "8410 – Lohnarbeiten",
      ]),
    );
    expect(
      screen.getByText("„aus dem Preis“ = Wert des Verkaufspreises"),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Kostenstelle 300010"), {
      target: { value: "4711-W" },
    });
    fireEvent.change(account, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(screen.getByText("Entwurf gespeichert.")).toBeInTheDocument());
    const put = calls.find((c) => c.method === "PUT")?.body as {
      lines: { contra_account: string | null; cost_center: string | null }[];
    };
    // leer heißt: wieder aus dem Verkaufspreis übernehmen
    expect(put.lines[0]).toMatchObject({ contra_account: null, cost_center: "4711-W" });
    cleanup();
    vi.restoreAllMocks();
    mockApi((url) =>
      url.endsWith(`/invoices/${INV}`)
        ? json(issued({ lines: [line({ id: "la", contra_account: "08400", cost_center: "4711-W" })] }))
        : json([]),
    );
    render(<Invoices me={AUDIT} initial={INV} onOpen={() => {}} />);
    expect(
      await screen.findByText("Gegenkonto 08400 · Kostenstelle 4711-W"),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Gegenkonto 300010")).toBeNull();
  });

  it("rechnet den Entwurf während der Eingabe, ohne zu speichern (0.5.1)", async () => {
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/invoices/${INV}/calculate`) && method === "POST")
        return json(
          draft({
            labor_text:
              "Im Rechnungsbetrag ist ein Anteil für die Arbeitsleistung von 33,48 EUR (netto) enthalten.",
          }),
        );
      if (url.endsWith(`/invoices/${INV}`)) return json(draft());
      return json([]);
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByText(/Arbeitsleistung von 37,20 EUR/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("in %"), { target: { value: "10" } });
    expect(await screen.findByText(/Arbeitsleistung von 33,48 EUR/)).toBeInTheDocument();
    expect(
      screen.getByText("Vorschau – Preise und Summen sind berechnet, aber noch nicht gespeichert."),
    ).toBeInTheDocument();
    const calc = calls.find((c) => c.url.endsWith("/calculate"))?.body as {
      version: number;
      discount_percent: string;
    };
    expect([calc.version, calc.discount_percent]).toEqual([1, "10"]);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    expect(screen.getByRole("button", { name: "Speichern" })).toBeEnabled();
  });

  it("bearbeitet den Entwurf: Lohnanteil, Speichern mit Positions-IDs, Ausgeben", async () => {
    let state = draft();
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/invoices/${INV}`) && method === "PUT") {
        state = draft({ version: 2, discount_percent: "10" });
        return json(state);
      }
      if (url.endsWith(`/invoices/${INV}/issue`)) {
        state = issued();
        return json(state);
      }
      if (url.endsWith(`/invoices/${INV}`)) return json(state);
      if (url.includes("/invoices/labor-templates"))
        return json([{ id: "t1", name: "WfbM", text: "{lohnanteil}", is_default: true }]);
      return json([]);
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(
      await screen.findByText("darin Arbeitsleistung (netto)"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Arbeitsleistung von 37,20 EUR/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Speichern" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("in %"), { target: { value: "10" } });
    const issue = screen.getByRole("button", { name: "Ausgeben" });
    expect(issue).toBeDisabled(); // erst speichern
    expect(
      screen.getByText("Beträge und Lohnanteil werden berechnet …"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(screen.getByText("Entwurf gespeichert.")).toBeInTheDocument());
    const put = calls.find((c) => c.method === "PUT")?.body as {
      version: number;
      discount_percent: string;
      labor_template_id: string;
      lines: { id: string; kind: string; unit_price: string | null }[];
    };
    expect(put.version).toBe(1);
    expect(put.discount_percent).toBe("10");
    expect(put.labor_template_id).toBe("t1");
    expect(put.lines.map((l) => [l.id, l.kind, l.unit_price])).toEqual([
      ["t", "text", null],
      ["la", "item", "6.2"],
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Ausgeben" }));
    expect(
      await screen.findByRole("heading", { name: "Rechnung RE-2026-00001" }),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/issue"))?.body).toEqual({ version: 2 });
    expect(screen.getByText(/PDF unveränderlich gespeichert/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rechnung (PDF)" })).toHaveAttribute(
      "href",
      `/api/erp/v1/sales/invoices/${INV}/pdf`,
    );
  });

  it("sperrt das Ausgeben bei offenen Klärungen und zeigt Hinweise", async () => {
    mockApi((url) =>
      url.endsWith(`/invoices/${INV}`)
        ? json(
            draft({
              can_issue: false,
              problems: ["Steuernummer oder USt-IdNr. fehlt in den Firmendaten für Belege."],
              hints: ["Auftrag AU-2026-00001: Der Gesamtrabatt als Betrag wird nicht übernommen."],
            }),
          )
        : json([]),
    );
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByText(/Steuernummer oder USt-IdNr/)).toBeInTheDocument();
    expect(screen.getByText(/Gesamtrabatt als Betrag/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ausgeben" })).toBeDisabled();
  });

  it("erstellt aus der ausgegebenen Rechnung eine Gutschrift und storniert mit Grund", async () => {
    const credit = draft({
      id: CREDIT,
      kind: "credit",
      kind_label: "Gutschrift",
      original: {
        id: INV,
        number: "RE-2026-00001",
        kind: "invoice",
        kind_label: "Rechnung",
        status: "issued",
        status_label: "Ausgegeben",
        date: "2026-12-04",
      },
    });
    const storno = issued({
      id: STORNO,
      kind: "cancellation",
      kind_label: "Stornorechnung",
      invoice_number: "GS-2026-00001",
      can_cancel: false,
      can_credit: false,
    });
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/invoices/${INV}/credit`) && method === "POST")
        return json(credit, 201);
      if (url.endsWith(`/invoices/${INV}/cancel`) || url.endsWith(`/invoices/${STORNO}`))
        return json(storno);
      if (url.endsWith(`/invoices/${CREDIT}`)) return json(credit);
      if (url.endsWith(`/invoices/${INV}`)) return json(issued());
      return json([]);
    });
    const { unmount } = render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByLabelText("Empfänger", { exact: false })).toHaveValue(
      "buchhaltung@example.org",
    );
    fireEvent.click(screen.getByRole("button", { name: "Gutschrift erstellen" }));
    expect(
      await screen.findByRole("heading", { name: "Gutschrift (Entwurf)" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rechnung RE-2026-00001" })).toBeInTheDocument();
    unmount();

    vi.spyOn(window, "prompt").mockReturnValue("Doppelt berechnet");
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Stornieren" }));
    expect(
      await screen.findByRole("heading", { name: "Stornorechnung GS-2026-00001" }),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/cancel"))?.body).toEqual({
      reason: "Doppelt berechnet",
    });
  });

  it("wählt das Formular im Kopf und bietet die E-Rechnung als XML an (0.37.1)", async () => {
    let state = draft();
    const calls = mockApi((url, method) => {
      if (url.includes("/forms/choices?kind=invoice"))
        return json([{ id: "f1", name: "Briefpapier Rösterei" }]);
      if (url.endsWith(`/invoices/${INV}`) && method === "PUT") {
        state = draft({ version: 2, form_id: "f1", form_name: "Briefpapier Rösterei" });
        return json(state);
      }
      if (url.endsWith(`/invoices/${INV}`)) return json(state);
      return json([]);
    });
    const { unmount } = render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    const select = await screen.findByLabelText("Formular");
    expect(select).toHaveValue("");
    expect(screen.getByRole("option", { name: "Briefkopf aus den Firmendaten" })).toBeInTheDocument();
    fireEvent.change(select, { target: { value: "f1" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(screen.getByText("Entwurf gespeichert.")).toBeInTheDocument());
    expect((calls.find((c) => c.method === "PUT")?.body as { form_id: string }).form_id).toBe(
      "f1",
    );
    unmount();

    state = issued({
      form_id: "f1",
      form_name: "Briefpapier Rösterei",
      documents: [
        { kind: "pdf", filename: "RE-2026-00001.pdf", size: 4321, sha256: "ab" },
        { kind: "xml", filename: "RE-2026-00001-factur-x.xml", size: 900, sha256: "cd" },
        { kind: "xrechnung", filename: "RE-2026-00001-xrechnung.xml", size: 950, sha256: "ef" },
      ],
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByText("Briefpapier Rösterei")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "ZUGFeRD-Daten (XML)" })).toHaveAttribute(
      "href",
      `/api/erp/v1/sales/invoices/${INV}/xml?kind=xml`,
    );
    expect(screen.getByRole("link", { name: "XRechnung (XML)" })).toHaveAttribute(
      "href",
      `/api/erp/v1/sales/invoices/${INV}/xml?kind=xrechnung`,
    );
  });

  it("zeigt Lesenden keine Bearbeitung", async () => {
    mockApi((url) => {
      if (url.endsWith(`/invoices/${INV}`))
        return json(issued({ can_cancel: false, can_credit: false, can_send: false }));
      return json([]);
    });
    const { unmount } = render(<Invoices me={AUDIT} onOpen={() => {}} />);
    expect(await screen.findByText("Keine Belege für diese Auswahl.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /\+ Rechnung/ })).toBeNull();
    unmount();
    render(<Invoices me={AUDIT} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByRole("link", { name: "Rechnung (PDF)" })).toBeInTheDocument();
    for (const name of ["Stornieren", "Gutschrift erstellen", "Ausgeben", "Speichern"])
      expect(screen.queryByRole("button", { name })).toBeNull();
  });
});

describe("Rechnung im Lieferschein und Textvorlage", () => {
  it("erstellt aus dem gebuchten Lieferschein eine Rechnung", async () => {
    const note = {
      id: DN,
      delivery_number: "LS-2026-00001",
      status: "posted",
      status_label: "Gebucht",
      partner_id: "k",
      partner: "0815 Weltladen Musterstadt",
      sales_order_id: null,
      order_number: null,
      delivery_date: "2026-12-01",
      customer_order_ref: null,
      posted_at: "2026-12-01T09:00:00Z",
      contact_id: null,
      contact_name: null,
      delivery_address_id: null,
      delivery_address: null,
      recipient_address: "Weltladen Musterstadt",
      shipping_terms: null,
      packages: null,
      weight_kg: null,
      header_text: null,
      footer_text: null,
      note: null,
      version: 3,
      created_by: null,
      posted_by: null,
      movement_doc: null,
      cancelled_at: null,
      cancelled_by: null,
      cancel_reason: null,
      reversal_doc: null,
      lines: [],
      order_lines: [],
      problems: [],
      can_edit: false,
      can_pick: false,
      can_post: false,
      can_cancel: false,
      can_delete: false,
      can_send: false,
      mails: [],
      returns: [],
      can_return: false,
      invoice: {
        id: "old",
        number: "RE-2026-00009",
        kind: "invoice",
        kind_label: "Rechnung",
        status: "cancelled",
        status_label: "Storniert",
        date: "2026-12-02",
      },
      can_invoice: true,
    } as unknown as DeliveryDetail;
    const calls = mockApi((url, method) =>
      url.endsWith("/invoices/from-deliveries") && method === "POST"
        ? json(draft(), 201)
        : json(note),
    );
    const onOpen = vi.fn();
    render(<Deliveries me={SALES} initial={DN} onOpen={onOpen} />);
    fireEvent.click(await screen.findByRole("button", { name: "Rechnung erstellen" }));
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith("invoices", INV));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      delivery_ids: [DN],
    });
    fireEvent.click(screen.getByRole("button", { name: "Rechnung RE-2026-00009" }));
    expect(onOpen).toHaveBeenCalledWith("invoices", "old");
  });

  it("legt den Hinweis Lohnanteil als Vorschlag an", async () => {
    const calls = mockApi(() => json([]));
    render(<TextTemplates me={SALES} />);
    fireEvent.click(await screen.findByRole("button", { name: "+ Textbaustein" }));
    expect(screen.queryByLabelText("Vorschlag für neue Rechnungen")).toBeNull();
    fireEvent.change(screen.getByLabelText("Art"), { target: { value: "labor" } });
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "WfbM" } });
    fireEvent.change(screen.getByLabelText("Text"), {
      target: { value: "Anteil Arbeitsleistung {lohnanteil} (netto)" },
    });
    fireEvent.click(screen.getByLabelText("Vorschlag für neue Rechnungen"));
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        kind: "labor",
        name: "WfbM",
        text: "Anteil Arbeitsleistung {lohnanteil} (netto)",
        is_active: true,
        is_default: true,
      }),
    );
  });
});

// Begleitpapiere zur Rechnung (0.3.0, Nr. 82) – nur synthetische Daten
describe("Begleitpapiere zur Rechnung", () => {
  const att = (id: string, position: number, filename: string, over = {}) => ({
    id,
    position,
    filename,
    content_type: "application/pdf",
    size: 2048 * position,
    sha256: "ab",
    created_at: "2026-12-04T10:00:00Z",
    created_by: "Sven Verkauf",
    reference: null,
    ...over,
  });
  const A1 = att("b1", 1, "Lieferschein-unterschrieben.pdf");
  const A2 = att("b2", 2, "Foto-Abnahme.jpg", { content_type: "image/jpeg" });
  const pdf = (name: string) => new File(["%PDF-1.4"], name, { type: "application/pdf" });

  it("lädt mehrere Dateien hoch und meldet Fehler je Datei", async () => {
    let state = draft();
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/invoices/${INV}/attachments`) && method === "POST") {
        if (calls.filter((c) => c.method === "POST").length === 2)
          return json({ detail: "Dateityp nicht erlaubt – erlaubt sind PDF, JPG oder PNG." }, 422);
        state = draft({ attachments: [...state.attachments, A1] });
        return json(state, 201);
      }
      if (url.endsWith(`/invoices/${INV}`)) return json(state);
      return json([]);
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByText("Keine Begleitpapiere.")).toBeInTheDocument();
    const input = screen.getByLabelText(/Begleitpapiere hinzufügen/);
    fireEvent.change(input, { target: { files: [pdf("a.pdf"), pdf("b.docx")] } });
    expect(await screen.findByText("Begleitpapier hinzugefügt.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "„b.docx“: Dateityp nicht erlaubt – erlaubt sind PDF, JPG oder PNG.",
    );
    expect(screen.getByRole("link", { name: A1.filename })).toHaveAttribute(
      "href",
      `/api/erp/v1/sales/invoices/${INV}/attachments/b1`,
    );
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts).toHaveLength(2);
    expect(posts[0].body).toBeInstanceOf(FormData);
    expect(screen.getByText(/Zusammen 2 KB/)).toBeInTheDocument();
  });

  it("ordnet um und entfernt, ohne ungespeicherte Eingaben zu verlieren", async () => {
    let state = draft({ attachments: [A1, A2] });
    const calls = mockApi((url, method) => {
      if (url.endsWith("/attachments/order") && method === "PUT") {
        state = draft({ attachments: [{ ...A2, position: 1 }, { ...A1, position: 2 }] });
        return json(state);
      }
      if (url.endsWith("/attachments/b1") && method === "DELETE") {
        state = draft({ attachments: [{ ...A2, position: 1 }] });
        return json(state);
      }
      if (url.endsWith(`/invoices/${INV}`)) return json(state);
      return json([]);
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    const ref = await screen.findByLabelText("Ihre Bestellung");
    fireEvent.change(ref, { target: { value: "B-99" } });
    fireEvent.click(screen.getByRole("button", { name: `${A2.filename} nach oben` }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ ids: ["b2", "b1"] }),
    );
    await waitFor(() =>
      expect(screen.getByRole("button", { name: `${A2.filename} nach oben` })).toBeDisabled(),
    );
    fireEvent.click(screen.getByRole("button", { name: `${A1.filename} entfernen` }));
    expect(await screen.findByText(`„${A1.filename}“ entfernt.`)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: A1.filename })).toBeNull();
    expect(screen.getByLabelText("Ihre Bestellung")).toHaveValue("B-99");
  });

  it("zeigt nach dem Ausgeben nur die festgeschriebenen Begleitpapiere", async () => {
    mockApi((url) => {
      if (url.endsWith(`/invoices/${INV}`))
        return json(
          issued({
            attachments: [
              { ...A1, reference: "RE-2026-00001-A01" },
              { ...A2, reference: "RE-2026-00001-A02" },
            ],
          }),
        );
      return json([]);
    });
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByText(/Beleg RE-2026-00001-A02/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Begleitpapiere hinzufügen/)).toBeNull();
    expect(screen.queryByRole("button", { name: /entfernen/ })).toBeNull();
    expect(
      screen.getByText("Anhänge: das archivierte PDF, danach 2 Begleitpapiere (6 KB)."),
    ).toBeInTheDocument();
  });

  it("blendet den Abschnitt bei ausgegebenen Rechnungen ohne Begleitpapiere aus", async () => {
    mockApi((url) => (url.endsWith(`/invoices/${INV}`) ? json(issued()) : json([])));
    render(<Invoices me={SALES} initial={INV} onOpen={() => {}} />);
    expect(await screen.findByRole("link", { name: "Rechnung (PDF)" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Begleitpapiere" })).toBeNull();
    expect(screen.getByText("Anhang ist das archivierte PDF.")).toBeInTheDocument();
  });
});
