import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";

/** Lagerführung bei allen Artikelarten und Löschen unbenutzter Artikel (0.7.1, ART-005) – nur synthetische Daten. */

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
  item_number: "0815",
  name1: "Testartikel",
  name2: null,
  item_type: "manufactured",
  owner_partner_id: null,
  owner: null,
  unit: "Stk",
  unit_id: "stk",
  pack_quantity: null,
  pack_unit: null,
  pack_unit_id: null,
  barcode: null,
  group: null,
  group_id: null,
  stock_managed: false,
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
function mockFetch(deleteStatus = 204) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = { url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    if (call.method === "DELETE") {
      if (deleteStatus === 204) return new Response(null, { status: 204 });
      return json({ detail: "0815 wird schon verwendet (Buchungen) und lässt sich nicht löschen. Setzen Sie den Artikel stattdessen passiv." }, deleteStatus);
    }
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

describe("Lagerführung bei allen Artikelarten", () => {
  it("zeigt das Häkchen bei Fertigungsteilen, nicht bei Dienstleistungen", async () => {
    mockFetch();
    render(<Items me={LEAD} initial={ITEM_ID} />);
    const box = await screen.findByLabelText("Lagerführung");
    expect(box).not.toBeChecked();
    expect(screen.getByText(/Die Lagerführung lässt sich nur ohne Bestand ändern/)).toBeInTheDocument();
    fireEvent.click(box);
    expect(box).toBeChecked();
    fireEvent.change(screen.getByLabelText("Artikelart"), { target: { value: "service" } });
    expect(screen.queryByLabelText("Lagerführung")).toBeNull();
  });

  it("schaltet die Lagerführung beim Wechsel von Beistellung auf Fertigungsteil ein", async () => {
    mockFetch();
    render(<Items me={LEAD} initial="new" />);
    fireEvent.change(await screen.findByLabelText("Artikelart"), { target: { value: "supplied" } });
    fireEvent.click(await screen.findByLabelText("Lagerführung"));
    expect(screen.getByLabelText("Lagerführung")).not.toBeChecked();
    fireEvent.change(screen.getByLabelText("Artikelart"), { target: { value: "manufactured" } });
    expect(screen.getByLabelText("Lagerführung")).toBeChecked();
  });
});

describe("Artikel löschen", () => {
  it("löscht nach Rückfrage und kehrt zur Liste zurück", async () => {
    const calls = mockFetch();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("button", { name: "Artikel löschen" }));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("Artikel 0815 endgültig löschen?"));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.url.endsWith(`/items/${ITEM_ID}`))).toBe(true));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Artikel löschen" })).toBeNull());
  });

  it("ohne Bestätigung wird nichts gelöscht", async () => {
    const calls = mockFetch();
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("button", { name: "Artikel löschen" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
  });

  it("zeigt die Meldung, wenn der Artikel schon verwendet wird", async () => {
    mockFetch(409);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("button", { name: "Artikel löschen" }));
    expect(await screen.findByText(/wird schon verwendet \(Buchungen\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Artikel löschen" })).toBeInTheDocument();
  });

  it("ohne Bearbeitungsrecht kein Knopf", async () => {
    mockFetch();
    render(<Items me={{ ...LEAD, permissions: ["erp.items.read"] }} initial={ITEM_ID} />);
    await screen.findByLabelText("Artikelnummer");
    expect(screen.queryByRole("button", { name: "Artikel löschen" })).toBeNull();
  });
});
