import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";
import type { Warehouse } from "./types";
import { Warehouses } from "./Warehouses";

/** Biolager und Bio-Artikel (0.37.3, Nr. 68) – nur synthetische Daten. */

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

const ADMIN = me(["erp_admin"], ["erp.warehouses.manage", "erp.items.read"]);
const LEAD = me(["erp_lead"], ["erp.items.read", "erp.items.edit"]);
const STOCK = me(["erp_stock"], ["erp.items.read"]);

const SITE = { id: "s1", name: "Rösterei", department_id: null, department: null, is_active: true };
const bin = (id: string) => ({ id, code: "STANDARD", name: null, is_default: true, is_active: true });
const WAREHOUSES: Warehouse[] = [
  { id: "w1", site_id: "s1", site: "Rösterei", code: "ROH", name: "Rohkaffeelager", kind: "normal", is_active: true, is_organic: false, bins: [bin("b1")] },
  { id: "w2", site_id: "s1", site: "Rösterei", code: "BIO", name: "Biolager", kind: "normal", is_active: true, is_organic: true, bins: [bin("b2")] },
] as Warehouse[];

type Call = { url: string; method: string; body: unknown };

function mockFetch(handler: (c: Call) => Response | undefined) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = {
      url: String(input),
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : null,
    };
    calls.push(call);
    return handler(call) ?? json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Biolager am Lager", () => {
  it("legt ein Biolager an und kennzeichnet es in der Liste", async () => {
    const calls = mockFetch((c) => {
      if (c.method === "POST") return json({ ...WAREHOUSES[1], id: "w3" }, 201);
      if (c.url.endsWith("/sites")) return json([SITE]);
      if (c.url.endsWith("/warehouses")) return json(WAREHOUSES);
      return undefined;
    });
    render(<Warehouses me={ADMIN} />);
    const bioRow = (await screen.findByText("BIO")).closest("tr")!;
    expect(within(bioRow).getByText("Biolager", { selector: ".badge" })).toBeInTheDocument();
    const rohRow = screen.getByText("ROH").closest("tr")!;
    expect(within(rohRow).queryByText("Biolager", { selector: ".badge" })).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Lager anlegen" }));
    const form = screen.getByRole("button", { name: "Lager anlegen" }).closest("form")!;
    fireEvent.change(within(form).getByLabelText("Standort"), { target: { value: "s1" } });
    fireEvent.change(within(form).getByLabelText(/^Kürzel/), { target: { value: "BIO2" } });
    fireEvent.change(within(form).getByLabelText(/^Bezeichnung/), { target: { value: "Biolager 2" } });
    fireEvent.click(within(form).getByLabelText("Biolager"));
    fireEvent.click(screen.getByRole("button", { name: "Lager anlegen" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ code: "BIO2", is_organic: true }),
    );
  });

  it("sendet das Kennzeichen nur bei Änderung und zeigt den Bestandshinweis", async () => {
    const hint = "Im Lager liegt noch Bestand von Bio-Artikeln: 100010. Der Bestand bleibt; Bio-Artikel werden künftig nur in ein Biolager eingelagert.";
    const calls = mockFetch((c) => {
      if (c.method === "PATCH") return json({ ...WAREHOUSES[1], is_organic: false, organic_hint: hint });
      if (c.url.endsWith("/sites")) return json([SITE]);
      if (c.url.endsWith("/warehouses")) return json(WAREHOUSES);
      return undefined;
    });
    render(<Warehouses me={ADMIN} />);
    const bioRow = (await screen.findByText("BIO")).closest("tr")!;
    fireEvent.click(within(bioRow).getByRole("button", { name: "Bearbeiten" }));
    const editor = screen.getByText("Lager BIO").closest("fieldset")!;
    const box = within(editor).getByLabelText("Biolager");
    expect(box).toBeChecked();

    // nur Bezeichnung geändert: Kennzeichen bleibt aus dem PATCH heraus
    fireEvent.change(within(editor).getByLabelText("Bezeichnung"), { target: { value: "Lager Bio" } });
    fireEvent.click(within(editor).getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(1));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ name: "Lager Bio" });

    fireEvent.click(box);
    fireEvent.click(within(editor).getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(2));
    expect(calls.filter((c) => c.method === "PATCH")[1].body).toEqual({ name: "Lager Bio", is_organic: false });
    expect(await within(editor).findByText(hint)).toHaveAttribute("role", "status");
  });

  it("ohne Lagerverwaltungsrecht weder Anlage noch Bearbeiten", async () => {
    mockFetch((c) => {
      if (c.url.endsWith("/sites")) return json([SITE]);
      if (c.url.endsWith("/warehouses")) return json(WAREHOUSES);
      return undefined;
    });
    render(<Warehouses me={STOCK} />);
    expect(await screen.findByText("Biolager", { selector: ".badge" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Lager anlegen" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Bearbeiten" })).toBeNull();
    expect(screen.queryByLabelText("Biolager")).toBeNull();
  });
});

const ITEM_ID = "00000000-0000-0000-0000-0000000000b1";
const ITEM = {
  id: ITEM_ID,
  item_number: "100010",
  name1: "Rohkaffee Peru",
  name2: null,
  item_type: "purchased",
  unit: "kg",
  unit_id: "kg",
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

describe("Bio am Artikel", () => {
  it("kennzeichnet den Artikel als Bio und zeigt den Hinweis zum Bestand", async () => {
    const hint = "Bestand dieses Bio-Artikels liegt noch in Lagern ohne Bio-Kennzeichen: ROH Rohkaffeelager. Der Bestand bleibt; neue Einlagerungen nur ins Biolager.";
    const calls = mockFetch((c) => {
      if (c.method === "PATCH") return json({ ...ITEM, is_organic: true, version: 2, organic_hint: hint });
      if (c.url.endsWith(`/items/${ITEM_ID}`)) return json(ITEM);
      if (c.url.endsWith("/units")) return json([{ id: "kg", code: "kg", name: "Kilogramm", dimension: "mass", is_active: true }]);
      if (c.url.includes("/stock/")) return json({ total: 0, movements: [], rows: [] });
      return undefined;
    });
    render(<Items me={LEAD} initial={ITEM_ID} />);
    const box = await screen.findByLabelText(/^Bio \(/);
    expect(box).not.toBeChecked();
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ version: 1, is_organic: true }));
    expect(await screen.findByText(hint)).toHaveAttribute("role", "status");
    expect(screen.getByLabelText(/^Bio \(/)).toBeChecked();
  });

  it("zeigt Bio in der Artikelliste; ohne Bearbeitungsrecht ist das Feld gesperrt", async () => {
    mockFetch((c) => {
      if (c.url.includes("/items?") || c.url.endsWith("/items"))
        return json({ total: 2, items: [{ ...ITEM, is_organic: true }, { ...ITEM, id: "i2", item_number: "100020", name1: "Rohkaffee Brasil" }] });
      if (c.url.endsWith(`/items/${ITEM_ID}`)) return json({ ...ITEM, is_organic: true });
      if (c.url.includes("/stock/")) return json({ total: 0, movements: [], rows: [] });
      return undefined;
    });
    const { unmount } = render(<Items me={STOCK} />);
    const peru = (await screen.findByText("Rohkaffee Peru")).closest("tr")!;
    expect(within(peru).getByText("Bio")).toHaveClass("badge");
    const brasil = screen.getByText("Rohkaffee Brasil").closest("tr")!;
    expect(within(brasil).queryByText("Bio")).toBeNull();
    unmount();

    render(<Items me={STOCK} initial={ITEM_ID} />);
    const box = await screen.findByLabelText(/^Bio \(/);
    await waitFor(() => expect(box).toBeChecked());
    expect(box).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
  });
});
