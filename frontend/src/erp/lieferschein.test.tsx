import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Deliveries } from "./Deliveries";
import { SalesOrders } from "./SalesOrders";
import type { DeliveryDetail, SalesOrderDetail } from "./types";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (roles: string[], permissions: string[]): Me => ({
  id: "u",
  username: "lisa.lager",
  display_name: "Lisa Lager",
  roles,
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const SALES_ME = me(
  ["erp_sales"],
  [
    "erp.sales.read",
    "erp.sales.orders",
    "erp.delivery.read",
    "erp.delivery.edit",
    "erp.delivery.post",
    "erp.items.read",
  ],
);
const STORE_ME = me(
  ["erp_storekeeper"],
  ["erp.delivery.read", "erp.delivery.post"],
);
const ID = "00000000-0000-0000-0000-0000000000d1";
const ORDER_ID = "00000000-0000-0000-0000-0000000000b1";

const note = (over: Partial<DeliveryDetail> = {}): DeliveryDetail => ({
  id: ID,
  delivery_number: "LS-2026-00001",
  status: "draft",
  status_label: "Entwurf",
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  sales_order_id: ORDER_ID,
  order_number: "AU-2026-00001",
  delivery_date: "2026-12-03",
  customer_order_ref: null,
  posted_at: null,
  contact_id: null,
  form_id: null,
  form_name: null,
  contact_name: null,
  delivery_address_id: null,
  delivery_address: null,
  recipient_address: "Weltladen Musterstadt\nMarkt 3\n06484 Musterstadt",
  shipping_terms: "frei Haus",
  packages: null,
  weight_kg: null,
  header_text: null,
  footer_text: null,
  note: null,
  version: 2,
  created_by: "Sven Verkauf",
  posted_by: null,
  movement_doc: null,
  cancelled_at: null,
  cancelled_by: null,
  cancel_reason: null,
  reversal_doc: null,
  lines: [
    {
      id: "dl1",
      position: 1,
      kind: "item",
      item_id: "a",
      item_number: "300010",
      description: "Hausmischung 250 g",
      quantity: "6",
      unit_code: "Stk",
      order_line_key: "key-a",
      order_position: 1,
      open_quantity: "10",
      lot_managed: true,
      stock_managed: true,
      picked: "6",
      picks: [
        {
          id: "p1",
          warehouse_id: "w",
          warehouse: "FW Fertigwarenlager",
          bin_id: "b1",
          bin: "STANDARD",
          batch_id: "c1",
          batch_number: "VP-20261203-0002",
          best_before: "2027-01-31",
          quantity: "6",
          free_warehouse: false,
          foreign: false,
        },
      ],
    },
  ],
  order_lines: [
    {
      line_key: "key-b",
      position: 3,
      item_id: "b",
      item_number: "500010",
      description: "Geschenkset Kaffee",
      unit_code: "Stk",
      open_quantity: "3",
    },
  ],
  problems: [],
  can_edit: true,
  can_pick: true,
  can_post: true,
  can_cancel: false,
  can_delete: true,
  can_send: false,
  mails: [],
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
    if (url.includes("/deliveries/places"))
      return json([
        {
          warehouse_id: "w",
          warehouse: "FW Fertigwarenlager",
          bin_id: "b1",
          bin: "STANDARD",
          batch_id: "c1",
          batch_number: "VP-20261203-0002",
          best_before: "2027-01-31",
          free: "4",
          free_warehouse: false,
        },
        {
          warehouse_id: "w",
          warehouse: "FW Fertigwarenlager",
          bin_id: "b1",
          bin: "STANDARD",
          batch_id: "c2",
          batch_number: "VP-20261203-0001",
          best_before: "2027-12-31",
          free: "18",
          free_warehouse: false,
        },
      ]);
    if (url.includes("/contacts") || url.includes("/addresses"))
      return json([]);
    return json(note());
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Lieferschein", () => {
  it("speichert Positionen mit Bezug zum Auftrag und fügt offene Auftragspositionen hinzu", async () => {
    const calls = mockApi(() => undefined);
    render(<Deliveries me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByRole("heading", {
        name: "Lieferschein LS-2026-00001",
      }),
    ).toBeInTheDocument();
    // keine Preise, Bezug zur Auftragsposition sichtbar
    expect(screen.queryByText(/Einzelpreis/)).not.toBeInTheDocument();
    expect(screen.getByText(/Auftragsposition 1/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Menge Position 1"), {
      target: { value: "4" },
    });
    fireEvent.change(screen.getByLabelText("Auftragsposition hinzufügen"), {
      target: { value: "key-b" },
    });
    expect(screen.getByLabelText("Menge Position 2")).toHaveValue("3");
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      version: number;
      lines: { id: string | null; quantity: string; order_line_key: string }[];
    };
    expect(put.version).toBe(2);
    expect(put.lines).toEqual([
      expect.objectContaining({
        id: "dl1",
        quantity: "4",
        order_line_key: "key-a",
      }),
      expect.objectContaining({
        id: null,
        quantity: "3",
        order_line_key: "key-b",
      }),
    ]);
  });

  it("behält Zeilenumbrüche in der Positionsbeschreibung", async () => {
    // Artikelbezeichnung 1 und 2 stehen in zwei Zeilen; ein einzeiliges Feld verlöre den Umbruch
    const calls = mockApi(() => undefined);
    render(<Deliveries me={SALES_ME} initial={ID} onOpen={() => {}} />);
    const field = await screen.findByLabelText("Beschreibung Position 1");
    expect(field.tagName).toBe("TEXTAREA");
    fireEvent.change(field, {
      target: { value: "Hausmischung 250 g\nganze Bohne" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      lines: { description: string }[];
    };
    expect(put.lines[0].description).toBe("Hausmischung 250 g\nganze Bohne");
  });

  it("Lager ordnet Chargen zu und bucht den Warenausgang", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const calls = mockApi((url, init) => {
      if (url.endsWith("/post") && init?.method === "POST")
        return json(
          note({
            status: "posted",
            status_label: "Gebucht",
            posted_at: "2026-12-03T10:00:00Z",
            posted_by: "Lisa Lager",
            movement_doc: "LB-2026-00042",
            can_edit: false,
            can_pick: false,
            can_post: false,
            can_delete: false,
          }),
        );
      if (url.includes("/places")) return undefined;
      // Lager: nur Entnahmen und Buchen (so liefert es der Server)
      return json(note({ can_edit: false, can_delete: false }));
    });
    render(<Deliveries me={STORE_ME} initial={ID} onOpen={() => {}} />);
    await screen.findByRole("heading", { name: "Lieferschein LS-2026-00001" });
    // Lager darf Positionen nicht ändern, aber Entnahmen zuordnen
    expect(screen.queryByLabelText("Menge Position 1")).not.toBeInTheDocument();
    await screen.findByRole("option", { name: /VP-20261203-0001 · MHD/ });
    fireEvent.click(screen.getByRole("button", { name: "+ Entnahme" }));
    const selects = screen.getAllByLabelText(/Lagerplatz und Charge \d für/);
    fireEvent.change(selects[1], { target: { value: "b1|c2" } });
    fireEvent.change(screen.getAllByLabelText(/Menge \d für/)[1], {
      target: { value: "2" },
    });
    fireEvent.change(screen.getAllByLabelText(/Menge \d für/)[0], {
      target: { value: "4" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Entnahmen speichern" }),
    );
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/picks"))).toBe(true),
    );
    const picks = calls.find((c) => c.url.endsWith("/picks"))?.body as {
      lines: { line_id: string; picks: unknown[] }[];
    };
    expect(picks.lines[0]).toEqual({
      line_id: "dl1",
      picks: [
        { bin_id: "b1", batch_id: "c1", quantity: "4" },
        { bin_id: "b1", batch_id: "c2", quantity: "2" },
      ],
    });
    fireEvent.click(
      await screen.findByRole("button", { name: "Buchen (Warenausgang)" }),
    );
    expect(
      await screen.findByText(/Warenausgang LB-2026-00042/),
    ).toBeInTheDocument();
  });

  it("zeigt offene Hinweise und sperrt das Buchen", async () => {
    mockApi(() =>
      json(
        note({
          can_post: false,
          problems: ["Position 1 (300010): Entnahmen 0 von 6 Stk zugeordnet."],
        }),
      ),
    );
    render(<Deliveries me={SALES_ME} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText(/Vor dem Buchen zu klären/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Buchen (Warenausgang)" }),
    ).toBeDisabled();
  });
});

describe("Auftrag: Lieferstand", () => {
  const confirmed = (over: Partial<SalesOrderDetail> = {}): SalesOrderDetail =>
    ({
      id: ORDER_ID,
      order_number: "AU-2026-00001",
      status: "partial",
      status_label: "Teilweise geliefert",
      revision: 1,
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
      recipient_address: "Weltladen Musterstadt",
      payment_terms: null,
      shipping_terms: null,
      note: null,
      version: 3,
      created_by: "Sven Verkauf",
      confirmed_at: "2026-11-26T10:00:00Z",
      confirmed_by: "Sven Verkauf",
      cancelled_at: null,
      cancelled_by: null,
      cancel_reason: null,
      totals: {
        subtotal: "62",
        discount_total: "0",
        net_total: "62",
        tax_total: "4.34",
        gross_total: "66.34",
        taxes: [],
        problems: [],
      },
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
          discount_percent: null,
          discount_amount: null,
          tax_rate_id: "r7",
          tax_rate: "7",
          line_total: "62",
          price_source: "Kundenpreis",
          problems: [],
          line_key: "key-a",
          delivered: "6",
          closed: "0",
          open_quantity: "4",
        },
      ],
      revisions: [],
      can_edit: false,
      can_confirm: false,
      can_reopen: true,
      can_discard: false,
      can_cancel: false,
      can_delete: false,
      can_deliver: true,
      delivery_status: "partial",
      deliveries: [
        {
          id: ID,
          delivery_number: "LS-2026-00001",
          status: "posted",
          status_label: "Gebucht",
          delivery_date: "2026-12-03",
        },
      ],
      can_create_delivery: true,
      can_close_rest: true,
      ...over,
    }) as SalesOrderDetail;

  it("streicht den Rest mit Begründung und erstellt einen Lieferschein", async () => {
    vi.spyOn(window, "prompt").mockReturnValue("Kunde verzichtet");
    const calls: { url: string; method: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push({
        url,
        method: init?.method ?? "GET",
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
      });
      if (url.endsWith("/delivery")) return json(note({ id: "neu" }), 201);
      if (url.includes("/tax-rates") || url.includes("/texts")) return json([]);
      if (url.includes("/partners")) return json([]);
      return json(confirmed());
    });
    const onOpen = vi.fn();
    render(<SalesOrders me={SALES_ME} initial={ORDER_ID} onOpen={onOpen} />);
    expect(
      await screen.findByRole("heading", { name: "Lieferstand" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Teilweise geliefert")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Rest streichen" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/lines/key-a/close"))).toBe(
        true,
      ),
    );
    expect(calls.find((c) => c.url.endsWith("/close"))?.body).toEqual({
      reason: "Kunde verzichtet",
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Lieferschein erstellen" }),
    );
    await waitFor(() =>
      expect(onOpen).toHaveBeenCalledWith("deliveries", "neu"),
    );
    // Sonderfall „geliefert“ nur mit Begründung
    fireEvent.click(
      screen.getByRole("button", {
        name: "Als geliefert kennzeichnen (Sonderfall)",
      }),
    );
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/delivered"))).toBe(true),
    );
    expect(calls.find((c) => c.url.endsWith("/delivered"))?.body).toEqual({
      reason: "Kunde verzichtet",
    });
  });
});
