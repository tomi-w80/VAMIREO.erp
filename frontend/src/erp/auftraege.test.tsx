import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Quotes } from "./Sales";
import { SalesOrders } from "./SalesOrders";
import type { QuoteDetail, SalesOrderDetail } from "./types";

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
const SALES_ME = me([
  "erp.sales.read",
  "erp.sales.quotes",
  "erp.sales.orders",
  "erp.items.read",
]);
const ID = "00000000-0000-0000-0000-0000000000b1";

const totals = {
  subtotal: "62",
  discount_total: "0",
  net_total: "62",
  tax_total: "4.34",
  gross_total: "66.34",
  taxes: [{ rate: "7", net: "62", tax: "4.34", gross: "66.34" }],
  problems: [] as string[],
};

const line = {
  id: "l1",
  position: 1,
  kind: "item" as const,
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
  price_source: "Kundenpreis",
  problems: [],
  delivery_date: null,
  stock: "5",
  shortage: true,
};

const order = (over: Partial<SalesOrderDetail> = {}): SalesOrderDetail => ({
  id: ID,
  order_number: "AU-2026-00001",
  status: "draft",
  status_label: "Entwurf",
  revision: 0,
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  order_date: "2026-11-26",
  requested_date: null,
  customer_order_ref: null,
  quote_id: null,
  quote_number: null,
  net_total: "62",
  gross_total: "66.34",
  currency: "EUR",
  price_mode: "net",
  contact_id: null,
  form_id: null,
  form_name: null,
  contact_name: null,
  delivery_address_id: null,
  delivery_address: null,
  header_text: null,
  footer_text: null,
  discount_percent: null,
  discount_amount: null,
  recipient_address: "Weltladen Musterstadt\nMarkt 3\n06484 Musterstadt",
  payment_terms: "14 Tage netto",
  shipping_terms: null,
  note: null,
  version: 2,
  created_by: "Sven Verkauf",
  confirmed_at: null,
  confirmed_by: null,
  cancelled_at: null,
  cancelled_by: null,
  cancel_reason: null,
  totals,
  lines: [line],
  revisions: [],
  can_edit: true,
  can_confirm: true,
  can_reopen: false,
  can_discard: false,
  can_cancel: false,
  can_delete: true,
  ...over,
});

const CONFIRMED = {
  status: "confirmed" as const,
  status_label: "Bestätigt",
  revision: 1,
  can_edit: false,
  can_confirm: false,
  can_reopen: true,
  can_cancel: true,
  can_delete: false,
  confirmed_at: "2026-11-26T10:00:00Z",
  confirmed_by: "Sven Verkauf",
  revisions: [
    {
      revision: 1,
      confirmed_at: "2026-11-26T10:00:00Z",
      confirmed_by: "Sven Verkauf",
    },
  ],
};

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
    if (url.endsWith("/calculate")) return json({ ...totals, lines: [line] });
    if (url.includes("/tax-rates"))
      return json([
        { id: "r7", name: "Ermäßigt 7 %", rate: "7", is_active: true },
      ]);
    if (url.includes("/sales/texts")) return json([]);
    if (url.includes("/partners?kind=customer"))
      return json([
        { id: "k", partner_number: "0815", name: "Weltladen Musterstadt" },
      ]);
    if (url.includes("/contacts")) return json([]);
    if (url.includes("/addresses"))
      return json([
        {
          id: "ad1",
          partner_id: "k",
          label: "Lager Nord",
          name: "Weltladen Lager Nord",
          city: "Musterstadt",
          is_default: false,
          is_active: true,
        },
      ]);
    return json(order());
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Auftragseditor", () => {
  it("zeigt Bestand mit Fehlmenge und speichert Liefertermin und Lieferanschrift", async () => {
    const calls = mockApi(() => undefined);
    render(<SalesOrders me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByRole("heading", { name: "Auftrag AU-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Bestand 5 – Fehlmenge/)).toBeInTheDocument();
    // Die Lieferanschriften laden asynchron – erst wählen, wenn die Option da ist
    await screen.findByRole("option", { name: /Lager Nord/ });
    fireEvent.change(screen.getByLabelText("Lieferanschrift"), {
      target: { value: "ad1" },
    });
    fireEvent.change(screen.getByLabelText("Liefertermin 300010"), {
      target: { value: "2026-12-10" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      version: number;
      delivery_address_id: string;
      lines: { delivery_date: string | null }[];
    };
    expect(put.version).toBe(2);
    expect(put.delivery_address_id).toBe("ad1");
    expect(put.lines[0].delivery_date).toBe("2026-12-10");
    expect(screen.getByRole("button", { name: "Bestätigen" })).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Entwurf löschen" }),
    ).toBeInTheDocument();
  });

  it("zeigt den Lohnanteil und sendet die gewählte Vorlage", async () => {
    const withLabor = order({
      labor_template_id: null,
      totals: { ...totals, labor_total: "37.2", labor_text: null },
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
      if (url.endsWith(`/orders/${ID}`)) return json(withLabor);
      return undefined;
    });
    render(<SalesOrders me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText("darin Arbeitsleistung (netto)")).toBeInTheDocument();
    expect(screen.getByText("37,20 €")).toBeInTheDocument();
    await screen.findByRole("option", { name: "WfbM-Hinweis (Vorschlag)" });
    const select = screen.getByLabelText(/Hinweis Lohnanteil/);
    expect(select).toHaveValue("");
    fireEvent.change(select, { target: { value: "lt" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      labor_template_id: string | null;
    };
    expect(put.labor_template_id).toBe("lt");
  });

  it("zeigt einen bestätigten Auftrag schreibgeschützt mit Fassungen", async () => {
    mockApi(() => json(order(CONFIRMED)));
    render(<SalesOrders me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText("Bestätigt")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
    expect(screen.queryByLabelText("Menge 300010")).toBeNull();
    expect(screen.getByRole("button", { name: "Ändern" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Stornieren" })).toBeEnabled();
    expect(
      screen.getByRole("link", { name: "1. Fassung (PDF)" }),
    ).toHaveAttribute("href", `/api/erp/v1/sales/orders/${ID}/pdf?revision=1`);
    expect(
      screen.getByRole("link", { name: "Auftragsbestätigung (PDF)" }),
    ).toBeInTheDocument();
  });

  it("öffnet zum Ändern und bestätigt als neue Fassung", async () => {
    const changing = order({
      ...CONFIRMED,
      status: "changing",
      status_label: "In Änderung",
      can_edit: true,
      can_confirm: true,
      can_reopen: false,
      can_discard: true,
    });
    const calls = mockApi((url, init) =>
      init?.method === "POST" && url.endsWith("/reopen")
        ? json(changing)
        : url.endsWith(`/orders/${ID}`)
          ? json(order(CONFIRMED))
          : undefined,
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<SalesOrders me={SALES_ME} initial={ID} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Ändern" }));
    expect(
      await screen.findByRole("button", { name: "Als 2. Fassung bestätigen" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Änderung verwerfen" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Gültig bleibt die/)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("/reopen"))).toBe(true);
  });

  it("sendet die Auftragsbestätigung per E-Mail an eine abweichende Adresse", async () => {
    const sentOrder = order({
      ...CONFIRMED,
      can_send: true,
      mail_to: "einkauf@example.org",
      mails: [
        {
          sent_at: "2026-11-26T11:00:00Z",
          status: "ok",
          error: null,
          recipient: "lager@example.org",
          revision: 1,
          sent_by: "Sven Verkauf",
        },
      ],
    });
    const calls = mockApi((url, init) =>
      init?.method === "POST" && url.endsWith("/send")
        ? json(sentOrder)
        : url.endsWith(`/orders/${ID}`)
          ? json(
              order({
                ...CONFIRMED,
                can_send: true,
                mail_to: "einkauf@example.org",
              }),
            )
          : undefined,
    );
    render(<SalesOrders me={SALES_ME} initial={ID} onOpen={() => {}} />);
    const to = await screen.findByLabelText(/Empfänger/);
    expect(to).toHaveValue("einkauf@example.org");
    fireEvent.change(to, { target: { value: "lager@example.org" } });
    fireEvent.click(screen.getByRole("button", { name: "Per E-Mail senden" }));
    expect(
      await screen.findByText("Auftragsbestätigung per E-Mail versendet."),
    ).toBeInTheDocument();
    const post = calls.find((c) => c.url.endsWith("/send"));
    expect(post?.body).toEqual({ to: "lager@example.org" });
    expect(screen.getByText("versendet")).toBeInTheDocument();
  });

  it("Lesende ohne Recht sehen keine Bearbeitungsknöpfe", async () => {
    mockApi((url) => (url.includes("/orders?") ? json([]) : undefined));
    render(<SalesOrders me={me(["erp.sales.read"])} onOpen={() => {}} />);
    expect(
      await screen.findByText("Keine Aufträge für diese Auswahl."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "+ Neuer Auftrag" }),
    ).toBeNull();
  });
});

describe("Angebot in Auftrag übernehmen", () => {
  const quote = {
    id: "q1",
    quote_number: "AN-2026-00001",
    status: "issued",
    status_label: "Ausgegeben",
    partner_id: "k",
    partner: "0815 Weltladen Musterstadt",
    quote_date: "2026-11-26",
    valid_until: "2026-12-26",
    price_mode: "net",
    net_total: "62",
    gross_total: "66.34",
    currency: "EUR",
    contact_id: null,
    form_id: null,
    form_name: null,
    contact_name: null,
    customer_reference: null,
    header_text: null,
    footer_text: null,
    discount_percent: null,
    discount_amount: null,
    recipient_address: "Weltladen Musterstadt",
    payment_terms: null,
    shipping_terms: null,
    note: null,
    version: 3,
    created_by: null,
    issued_at: "2026-11-26T10:00:00Z",
    issued_by: "Sven Verkauf",
    decided_at: null,
    decided_by: null,
    decision_note: null,
    totals,
    lines: [line],
    can_edit: false,
    can_issue: false,
    can_decide: true,
    order_id: null,
    order_number: null,
    can_order: true,
  } as QuoteDetail;

  it("öffnet den Auftrag nach der Übernahme", async () => {
    const qid = "00000000-0000-0000-0000-0000000000c1";
    const calls = mockApi((url, init) =>
      init?.method === "POST" && url.endsWith(`/quotes/${qid}/order`)
        ? json(order({ quote_id: qid }), 201)
        : url.endsWith(`/quotes/${qid}`)
          ? json({ ...quote, id: qid })
          : undefined,
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const onOpen = vi.fn();
    render(<Quotes me={SALES_ME} initial={qid} onOpen={onOpen} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "In Auftrag übernehmen" }),
    );
    await waitFor(() =>
      expect(onOpen).toHaveBeenCalledWith("sales-orders", ID),
    );
    expect(calls.some((c) => c.method === "POST")).toBe(true);
  });

  it("erlaubt die erneute Übernahme nach Storno", async () => {
    const qid = "00000000-0000-0000-0000-0000000000c3";
    mockApi((url) =>
      url.endsWith(`/quotes/${qid}`)
        ? json({
            ...quote,
            id: qid,
            status: "accepted",
            status_label: "Angenommen",
            can_order: true,
            order_id: ID,
            order_number: "AU-2026-00001",
            order_cancelled: true,
          })
        : undefined,
    );
    render(<Quotes me={SALES_ME} initial={qid} onOpen={() => {}} />);
    expect(
      await screen.findByRole("button", { name: "In Auftrag übernehmen" }),
    ).toBeEnabled();
    expect(screen.getByText(/\(storniert\)/)).toBeInTheDocument();
  });

  it("zeigt den Verweis statt des Knopfs, wenn schon übernommen", async () => {
    const qid = "00000000-0000-0000-0000-0000000000c2";
    mockApi((url) =>
      url.endsWith(`/quotes/${qid}`)
        ? json({
            ...quote,
            id: qid,
            status: "accepted",
            status_label: "Angenommen",
            can_order: false,
            order_id: ID,
            order_number: "AU-2026-00001",
          })
        : undefined,
    );
    const onOpen = vi.fn();
    render(<Quotes me={SALES_ME} initial={qid} onOpen={onOpen} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Auftrag AU-2026-00001" }),
    );
    expect(onOpen).toHaveBeenCalledWith("sales-orders", ID);
    expect(
      screen.queryByRole("button", { name: "In Auftrag übernehmen" }),
    ).toBeNull();
  });
});
