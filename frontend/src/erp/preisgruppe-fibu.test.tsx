import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Catalogs } from "./Catalogs";
import { Items } from "./Items";
import type { CatalogEntry } from "./types";

/** Standard-Preisgruppe, Gegenkonto und Kostenstelle am Verkaufspreis (0.3.2, Nr. 84) */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "erik.erp",
  display_name: "Erik ERP",
  roles: [],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

type Call = { url: string; method: string; body: unknown };

function mockApi(handler: (url: string, method: string, body: unknown) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return handler(url, method, body);
  });
  return calls;
}

const GROUPS: CatalogEntry[] = [
  { id: "g1", name: "Kundenpreis", kind: "sale", is_active: true, is_default: true, usage: 3 },
  { id: "g2", name: "Wäscherei", kind: "sale", is_active: true, is_default: false, usage: 1 },
  { id: "g3", name: "Lieferant A", kind: "purchase", is_active: true, is_default: false, usage: 0 },
];

afterEach(() => vi.restoreAllMocks());

describe("Preisgruppen und Fibu-Angaben (Nr. 84)", () => {
  it("markiert eine Verkaufsgruppe als Standard – nicht bei Einkaufsgruppen", async () => {
    let groups = GROUPS;
    const calls = mockApi((url, method, body) => {
      if (url.endsWith("/price-groups/g2/default") && method === "PUT") {
        const on = (body as { is_default: boolean }).is_default;
        groups = groups.map((g) => ({ ...g, is_default: on ? g.id === "g2" : false }));
        return json(groups);
      }
      if (url.endsWith("/price-groups")) return json(groups);
      return json([]);
    });
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    const row = (name: string) =>
      within(screen.getByRole("cell", { name: new RegExp(`^${name}`) }).closest("tr")!);
    await screen.findByRole("cell", { name: /^Wäscherei/ });
    expect(row("Kundenpreis").getByText("Standard")).toBeInTheDocument();
    expect(row("Kundenpreis").getByRole("button", { name: "Kein Standard" })).toBeInTheDocument();
    expect(row("Lieferant A").queryByRole("button", { name: "Als Standard" })).toBeNull();
    expect(screen.getByText(/gilt zusätzlich für alle Kunden ohne eigene Preisgruppe/)).toBeInTheDocument();

    fireEvent.click(row("Wäscherei").getByRole("button", { name: "Als Standard" }));
    await waitFor(() => expect(screen.getByText("„Wäscherei“ ist jetzt Standard.")).toBeInTheDocument());
    expect(calls.find((c) => c.method === "PUT")).toMatchObject({
      url: expect.stringContaining("/price-groups/g2/default"),
      body: { is_default: true },
    });
    await waitFor(() => expect(row("Wäscherei").getByText("Standard")).toBeInTheDocument());
    expect(row("Kundenpreis").queryByText("Standard")).toBeNull();
  });

  it("ohne Katalogrecht keine Schaltflächen", async () => {
    mockApi((url) => (url.endsWith("/price-groups") ? json(GROUPS) : json([])));
    render(<Catalogs me={me(["erp.items.read"])} />);
    await screen.findByRole("cell", { name: /^Wäscherei/ });
    expect(screen.queryByRole("button", { name: "Als Standard" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Kein Standard" })).toBeNull();
  });

  it("neuer Verkaufspreis sendet Gegenkonto und Kostenstelle, Einkaufspreis nicht", async () => {
    const ITEM = "00000000-0000-0000-0000-0000000000b1";
    const item = {
      id: ITEM,
      item_number: "0815",
      name1: "Hemd waschen",
      name2: null,
      item_type: "service",
      unit: "Stk",
      unit_id: "stk",
      pack_quantity: null,
      pack_unit: null,
      pack_unit_id: null,
      barcode: null,
      group: null,
      group_id: null,
      work_group_id: null,
      work_group: null,
      stock_managed: false,
      lot_managed: false,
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
    const calls = mockApi((url, method) => {
      if (url.endsWith(`/items/${ITEM}/prices`) && method === "POST") return json([], 201);
      if (url.endsWith(`/items/${ITEM}`)) return json(item);
      if (url.endsWith("/price-groups")) return json(GROUPS);
      if (url.includes("/stock/movements")) return json({ total: 0, movements: [] });
      if (url.endsWith("/gl-accounts"))
        return json([
          { id: "a1", number: "08400", name: "Erlöse 19 %", is_active: true, usage: 0, number_locked: false },
          { id: "a2", number: "8999", name: "Alt", is_active: false, usage: 0, number_locked: false },
        ]);
      if (url.endsWith("/work-groups"))
        return json([
          { id: "w1", name: "Wäscherei", cost_center: "4711-W", is_active: true, items: 0, production_orders: 0 },
        ]);
      return json([]);
    });
    render(
      <Items
        me={me(["erp.items.read", "erp.prices.read", "erp.prices.edit", "erp.partners.read"])}
        initial={ITEM}
      />,
    );
    fireEvent.click(await screen.findByRole("tab", { name: "Preise" }));
    const group = await screen.findByLabelText(/^Preisgruppe/);
    await waitFor(() =>
      expect(
        within(group).getByRole("option", {
          name: "Kundenpreis (Standard: auch für Kunden ohne Preisgruppe)",
        }),
      ).toBeInTheDocument(),
    );
    fireEvent.change(group, { target: { value: "g2" } });
    fireEvent.change(screen.getByLabelText("Preis"), { target: { value: "2,50" } });
    // nur aktive Sachkonten zur Auswahl (0.8.0, Nr. 89)
    const account = screen.getByLabelText(/^Gegenkonto/);
    await waitFor(() =>
      expect(within(account).getAllByRole("option").map((o) => o.textContent)).toEqual([
        "– keines –",
        "08400 – Erlöse 19 %",
      ]),
    );
    fireEvent.change(account, { target: { value: "08400" } });
    fireEvent.change(screen.getByLabelText(/^Kostenstelle/), { target: { value: "4711-W" } });
    fireEvent.click(screen.getByRole("button", { name: "Preis speichern" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(1));
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
      kind: "sale",
      price_group_id: "g2",
      contra_account: "08400",
      cost_center: "4711-W",
    });

    fireEvent.click(screen.getByLabelText("Einkauf"));
    expect(screen.queryByLabelText(/^Gegenkonto/)).toBeNull();
    fireEvent.change(screen.getByLabelText("Preis"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Preis speichern" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(2));
    const purchase = calls.filter((c) => c.method === "POST")[1].body as Record<string, unknown>;
    expect(purchase.kind).toBe("purchase");
    expect(purchase).not.toHaveProperty("contra_account");
    expect(purchase).not.toHaveProperty("cost_center");
  });
});
