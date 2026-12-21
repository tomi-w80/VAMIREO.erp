import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";

/** Beistellung für Lohnfertigung (0.6.0, Nr. 64) – nur synthetische Daten. */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const LEAD: Me = {
  id: "u",
  username: "leo.leitung",
  display_name: "Leo Leitung",
  roles: ["erp_lead"],
  permissions: ["erp.items.read", "erp.items.edit", "erp.prices.read"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};

const CUSTOMER = { id: "k1", partner_number: "0815", name: "Weltladen Musterstadt", is_customer: true, is_supplier: false, is_active: true };
const SUPPLIER = { id: "l1", partner_number: "L-1", name: "Lieferant", is_customer: false, is_supplier: true, is_active: true };
const ITEM_ID = "00000000-0000-0000-0000-0000000000b1";
const PART = {
  id: ITEM_ID,
  item_number: "B-0815",
  name1: "Gehäuse",
  name2: null,
  item_type: "supplied",
  owner_partner_id: "k1",
  owner: "0815 Weltladen Musterstadt",
  unit: "Stk",
  unit_id: "stk",
  pack_quantity: null,
  pack_unit: null,
  pack_unit_id: null,
  barcode: null,
  group: null,
  group_id: null,
  stock_managed: true,
  lot_managed: false,
  is_organic: false,
  is_passive: false,
  passive_since: null,
  passive_now: false,
  min_stock: null,
  target_stock: null,
  tax_rate_id: null,
  note: null,
  version: 1,
  prices: [],
};
const UNITS = [{ id: "stk", code: "Stk", name: "Stück", dimension: "count", factor: "1", is_active: true, usage: 0 }];

type Call = { url: string; method: string; body: unknown };
function mockFetch() {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = { url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    if (call.method === "POST") return json({ ...PART, id: "neu" }, 201);
    if (call.url.endsWith("/units")) return json(UNITS);
    if (call.url.endsWith("/partners")) return json([CUSTOMER, SUPPLIER]);
    if (call.url.endsWith(`/items/${ITEM_ID}`)) return json(PART);
    if (call.url.includes("/items?") || call.url.endsWith("/items")) return json({ total: 1, items: [PART] });
    return json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Beistellung", () => {
  it("verlangt bei der Artikelart Beistellung einen Kunden und bietet nur Kunden an", async () => {
    const calls = mockFetch();
    render(<Items me={LEAD} initial="new" />);
    fireEvent.change(await screen.findByLabelText("Artikelnummer"), { target: { value: "B-0900" } });
    fireEvent.change(screen.getByLabelText("Bezeichnung 1"), { target: { value: "Rahmen" } });
    expect(screen.queryByLabelText("Eigentümer (Kunde)")).toBeNull();
    fireEvent.change(screen.getByLabelText("Artikelart"), { target: { value: "supplied" } });
    const owner = await screen.findByLabelText("Eigentümer (Kunde)");
    await waitFor(() => expect(screen.getByRole("option", { name: "0815 Weltladen Musterstadt" })).toBeInTheDocument());
    expect(screen.queryByRole("option", { name: "L-1 Lieferant" })).toBeNull();
    expect(screen.getByLabelText("Lagerführung")).toBeChecked();

    // ohne Kunden wird nicht gespeichert
    expect(owner).toBeRequired();
    fireEvent.click(screen.getByRole("button", { name: "Artikel anlegen" }));
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    fireEvent.change(owner, { target: { value: "k1" } });
    fireEvent.click(screen.getByLabelText("Lagerführung"));
    fireEvent.click(screen.getByRole("tab", { name: "Einheit und Verpackung" }));
    fireEvent.change(screen.getByLabelText("Einheit"), { target: { value: "stk" } });
    fireEvent.click(screen.getByRole("button", { name: "Artikel anlegen" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const body = calls.find((c) => c.method === "POST")?.body as Record<string, unknown>;
    expect(body).toMatchObject({ item_type: "supplied", owner_partner_id: "k1", stock_managed: false });
  });

  it("zeigt bei einer Beistellung den Kunden und statt der Preise einen Hinweis", async () => {
    mockFetch();
    render(<Items me={LEAD} initial={ITEM_ID} />);
    expect(await screen.findByLabelText("Eigentümer (Kunde)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Preise" }));
    expect(screen.getByText(/Eine Beistellung gehört dem Kunden und hat keine Preise/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Preis anlegen/ })).toBeNull();
  });
});
