import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";
import { computeShares } from "./PriceShares";
import type { Price, WorkGroup } from "./types";
import { WorkGroups } from "./WorkGroups";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (roles: string[], permissions: string[]): Me => ({
  id: "u",
  username: "erik.erp",
  display_name: "Erik ERP",
  roles,
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const ADMIN = me(["erp_admin"], ["erp.items.read", "erp.workgroups.manage"]);
const SALES = me(
  ["erp_sales"],
  ["erp.items.read", "erp.prices.read", "erp.prices.edit", "erp.partners.read"],
);

const ITEM_ID = "00000000-0000-0000-0000-0000000000a1";

const GROUPS: WorkGroup[] = [
  {
    id: "g1",
    name: "Rösterei",
    cost_center: "0815",
    is_active: true,
    items: 2,
    production_orders: 1,
  },
  {
    id: "g2",
    name: "Montage",
    cost_center: null,
    is_active: true,
    items: 0,
    production_orders: 0,
  },
];

afterEach(() => vi.restoreAllMocks());

describe("Arbeitsgruppen (Nr. 65)", () => {
  it("ERP-Administration legt Gruppen mit Kostenstelle als Text an", async () => {
    const calls: { url: string; method: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({
        url,
        method,
        body: init?.body ? JSON.parse(String(init.body)) : null,
      });
      if (method === "POST") return json({ ...GROUPS[1], id: "g3" }, 201);
      return json(GROUPS);
    });
    render(<WorkGroups me={ADMIN} />);
    expect(await screen.findByDisplayValue("Rösterei")).toBeInTheDocument();
    expect(screen.getByDisplayValue("0815")).toBeInTheDocument();
    // verwendete Gruppe: nur deaktivieren, nicht löschen
    const rows = screen.getAllByRole("row");
    expect(
      within(rows[1]).queryByRole("button", { name: "Löschen" }),
    ).toBeNull();
    expect(
      within(rows[2]).getByRole("button", { name: "Löschen" }),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "Verpackung" },
    });
    fireEvent.change(screen.getByLabelText("Kostenstelle"), {
      target: { value: "0042" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Arbeitsgruppe anlegen" }),
    );
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        name: "Verpackung",
        cost_center: "0042",
      }),
    );
  });

  it("ohne Pflegerecht nur lesen", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json(GROUPS));
    render(<WorkGroups me={me(["erp_lead"], ["erp.items.read"])} />);
    expect(await screen.findByText("Rösterei")).toBeInTheDocument();
    expect(screen.getByText("0815")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Arbeitsgruppe anlegen" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Deaktivieren" })).toBeNull();
  });
});

describe("Material- und Lohnanteil", () => {
  it("rechnet wie der Server: Summe gleich Preis und 100 %", () => {
    expect(computeShares("5", { basis: "labor_percent", value: "60" })).toEqual(
      {
        labor_percent: "60",
        material_percent: "40",
        labor_amount: "3",
        material_amount: "2",
      },
    );
    expect(
      computeShares("4,99", { basis: "labor_amount", value: "1,25" }),
    ).toEqual({
      labor_percent: "25.05",
      material_percent: "74.95",
      labor_amount: "1.25",
      material_amount: "3.74",
    });
    expect(
      computeShares("10", { basis: "material_percent", value: "30" })
        ?.labor_amount,
    ).toBe("7");
    expect(
      computeShares("5", { basis: "labor_percent", value: "101" }),
    ).toBeNull();
    expect(
      computeShares("5", { basis: "labor_amount", value: "6" }),
    ).toBeNull();
    expect(
      computeShares("0", { basis: "labor_amount", value: "0" }),
    ).toBeNull();
    expect(computeShares("5", { basis: null, value: "" })).toBeNull();
  });

  it("Auftragsbearbeitung ordnet Anteile einem vorhandenen Verkaufspreis zu", async () => {
    const price: Price = {
      id: "p1",
      kind: "sale",
      price_group_id: null,
      price_group: null,
      partner_id: null,
      partner: null,
      price: "5",
      currency: "EUR",
      tax_mode: "net",
      per_quantity: "1",
      min_quantity: null,
      valid_from: "2026-12-01",
      valid_until: null,
      supplier_item_number: null,
      note: null,
      share_basis: "labor_percent",
      labor_percent: "60",
      material_percent: "40",
      labor_amount: "3",
      material_amount: "2",
      contra_account: "08400",
      cost_center: null,
      current: true,
    };
    const item = {
      id: ITEM_ID,
      item_number: "200010",
      name1: "Röstkaffee Hausmischung",
      name2: null,
      item_type: "manufactured",
      unit: "Stk",
      unit_id: "stk",
      pack_quantity: null,
      pack_unit: null,
      pack_unit_id: null,
      barcode: null,
      group: null,
      group_id: null,
      work_group_id: "g1",
      work_group: "Rösterei (Kostenstelle 0815)",
      stock_managed: true,
      lot_managed: false,
      is_passive: false,
      passive_since: null,
      passive_now: false,
      min_stock: null,
      target_stock: null,
      tax_rate_id: null,
      note: null,
      version: 1,
      prices: [price],
    };
    const puts: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "PUT" && url.includes("/prices/p1")) {
        puts.push(JSON.parse(String(init.body)));
        return json([
          {
            ...price,
            labor_percent: "50",
            material_percent: "50",
            cost_center: "4711-W",
          },
        ]);
      }
      if (url.includes("/work-groups"))
        return json([
          ...GROUPS,
          { ...GROUPS[1], id: "g3", name: "Wäscherei", cost_center: "4711-W" },
        ]);
      if (url.includes("/gl-accounts"))
        return json([
          { id: "a1", number: "08400", name: "Erlöse 19 %", is_active: true, usage: 1, number_locked: true },
        ]);
      if (url.endsWith(`/items/${ITEM_ID}`)) return json(item);
      if (url.includes("/stock/movements"))
        return json({ total: 0, movements: [] });
      return json([]);
    });
    render(<Items me={SALES} initial={ITEM_ID} />);
    // Arbeitsgruppe am Artikel als Auswahl (Reiter Stammdaten)
    await waitFor(() =>
      expect(screen.getByLabelText(/Arbeitsgruppe/)).toHaveValue("g1"),
    );
    // Preise stehen im Reiter „Preise“ (0.37.3)
    fireEvent.click(screen.getByRole("tab", { name: "Preise" }));
    expect(await screen.findByText(/Material 40 %/)).toBeInTheDocument();
    expect(screen.getByText(/Lohn 60 %/)).toHaveTextContent("3,00 €");
    // Fibu-Spalte (0.3.2, Nr. 84)
    expect(screen.getByRole("columnheader", { name: "Fibu" })).toBeInTheDocument();
    expect(screen.getByText("Konto 08400")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Anteile / Fibu" }));
    const form = within(
      screen
        .getByRole("button", { name: "Anteile und Fibu speichern" })
        .closest("form")!,
    );
    const lohn = form.getByLabelText(/^Lohnanteil\s*%/);
    expect(lohn).toHaveValue("60");
    fireEvent.change(lohn, { target: { value: "50" } });
    expect(form.getByLabelText(/^Lohnanteil absolut/)).toHaveValue("2,5");
    expect(form.getByLabelText(/^Materialanteil\s*%/)).toHaveValue("50");
    expect(form.getByLabelText(/^Gegenkonto/)).toHaveValue("08400");
    // Auswahl aus den Arbeitsgruppen (0.8.0, Nr. 89); ohne Kostenstelle nicht angeboten
    const cost = form.getByLabelText(/^Kostenstelle/);
    await waitFor(() =>
      expect(
        within(cost).getAllByRole("option").map((o) => o.textContent),
      ).toEqual(["– keines –", "0815 – Rösterei", "4711-W – Wäscherei"]),
    );
    fireEvent.change(cost, { target: { value: "4711-W" } });
    fireEvent.click(
      screen.getByRole("button", { name: "Anteile und Fibu speichern" }),
    );
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toMatchObject({
      kind: "sale",
      price: "5",
      share_basis: "labor_percent",
      share_value: "50",
      contra_account: "08400",
      cost_center: "4711-W",
    });
    expect(await screen.findByText("KSt 4711-W")).toBeInTheDocument();
  });
});
