import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { CustomerNumbers } from "./CustomerNumbers";
import { Deliveries } from "./Deliveries";
import type { ItemDetail } from "./types";

/** Lohnfertigung (0.7.0, Nr. 88): Kundenartikelnummern und Sammellieferschein – nur
 *  synthetische Daten. */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "sven.verkauf",
  display_name: "Sven Verkauf",
  roles: [],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

const CUSTOMER = {
  id: "k1",
  partner_number: "0815",
  name: "Weltladen Musterstadt",
  city: "Musterstadt",
  is_customer: true,
  is_supplier: false,
  is_active: true,
};

type Call = { url: string; method: string; body: unknown };
function mockFetch(route: (call: Call) => Response | undefined) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = {
      url: String(input),
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : null,
    };
    calls.push(call);
    return route(call) ?? json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

const ITEM = {
  id: "i1",
  item_number: "LF-4711",
  name1: "Montage Gehäuse",
  customer_numbers: [{ id: "c1", partner_id: "k1", partner: "0815 Weltladen Musterstadt", customer_item_number: "0077-A" }],
} as unknown as ItemDetail;

describe("Kundenartikelnummern", () => {
  it("ändert eine Nummer und speichert die ganze Liste", async () => {
    const calls = mockFetch((c) => {
      if (c.url.endsWith("/partners")) return json([CUSTOMER]);
      if (c.method === "PUT")
        return json([{ id: "c1", partner_id: "k1", partner: "0815 Weltladen Musterstadt", customer_item_number: "0077-B" }]);
      return undefined;
    });
    const onChange = vi.fn();
    render(<CustomerNumbers me={me(["erp.items.edit"])} item={ITEM} onChange={onChange} />);
    const input = await screen.findByLabelText("Kundenartikelnummer Zeile 1");
    expect(input).toHaveValue("0077-A");
    fireEvent.change(input, { target: { value: "0077-B" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(onChange).toHaveBeenCalled());
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.url).toContain("/items/i1/customer-numbers");
    expect(put?.body).toEqual({ entries: [{ partner_id: "k1", customer_item_number: "0077-B" }] });
  });

  it("zeigt ohne Bearbeitungsrecht nur die Liste", () => {
    mockFetch(() => undefined);
    render(<CustomerNumbers me={me(["erp.items.read"])} item={ITEM} onChange={() => {}} />);
    expect(screen.getByText("0077-A")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
  });
});

describe("Sammellieferschein", () => {
  it("legt ihn über die offenen Aufträge einer Lieferanschrift an", async () => {
    const calls = mockFetch((c) => {
      if (c.url.includes("/partners?kind=customer")) return json([CUSTOMER]);
      if (c.url.includes("/deliveries/collective?"))
        return json([
          {
            delivery_address_id: null,
            delivery_address: null,
            orders: [
              { id: "o1", order_number: "AU-2026-00001", order_date: "2026-12-01", customer_order_ref: "B-100", open_lines: 1 },
              { id: "o2", order_number: "AU-2026-00002", order_date: "2026-12-02", customer_order_ref: null, open_lines: 2 },
            ],
          },
          {
            delivery_address_id: "a1",
            delivery_address: "Weltladen Filiale\nMusterstadt",
            orders: [{ id: "o3", order_number: "AU-2026-00003", order_date: "2026-12-03", customer_order_ref: null, open_lines: 1 }],
          },
        ]);
      if (c.method === "POST") return json({ id: "d1" }, 201);
      // danach öffnet der Editor den neuen Lieferschein – hier nicht Teil des Tests
      if (c.url.endsWith("/deliveries/d1")) return json({ detail: "nicht im Test" }, 404);
      return undefined;
    });
    render(<Deliveries me={me(["erp.delivery.read", "erp.delivery.edit"])} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "+ Sammellieferschein" }));
    fireEvent.change(await screen.findByLabelText("Kunde"), { target: { value: "k1" } });
    expect(await screen.findByText("Anschrift des Kunden")).toBeInTheDocument();
    expect(screen.getByText(/AU-2026-00001 \(Ihre Bestellung B-100\), AU-2026-00002/)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Weltladen Filiale, Musterstadt/));
    // eine Gruppe mit einem Auftrag: Einzahl im Knopf
    fireEvent.click(screen.getByRole("button", { name: "Sammellieferschein anlegen (1 Auftrag)" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const post = calls.find((c) => c.method === "POST");
    expect(post?.url).toMatch(/\/deliveries\/collective$/);
    expect(post?.body).toEqual({ partner_id: "k1", order_ids: ["o3"] });
  });

  it("zeigt Sammellieferscheine in der Liste mit ihren Aufträgen", async () => {
    mockFetch((c) =>
      c.url.includes("/deliveries?")
        ? json([
            {
              id: "d1",
              delivery_number: "LS-2026-00007",
              status: "draft",
              status_label: "Entwurf",
              partner_id: "k1",
              partner: "0815 Weltladen Musterstadt",
              sales_order_id: null,
              order_number: null,
              collective: true,
              order_numbers: ["AU-2026-00001", "AU-2026-00002"],
              delivery_date: "2026-12-21",
              customer_order_ref: null,
              posted_at: null,
            },
          ])
        : undefined,
    );
    render(<Deliveries me={me(["erp.delivery.read"])} onOpen={() => {}} />);
    expect(await screen.findByText("Sammellieferschein: AU-2026-00001, AU-2026-00002")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "+ Sammellieferschein" })).toBeNull();
  });
});
