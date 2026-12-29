import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";

/** Artikelkarte in Reitern (0.37.3) – nur synthetische Daten. */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (roles: string[], permissions: string[]): Me => ({
  id: "u",
  username: "leo.leitung",
  display_name: "Leo Leitung",
  roles,
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

const LEAD = me(["erp_lead"], ["erp.items.read", "erp.items.edit", "erp.prices.read", "erp.purchase.read"]);
const STOCK = me(["erp_stock"], ["erp.items.read"]);

const ITEM_ID = "00000000-0000-0000-0000-0000000000c1";
const ITEM = {
  id: ITEM_ID,
  item_number: "0815",
  name1: "Rohkaffee Peru",
  name2: null,
  item_type: "manufactured",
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
  version: 3,
  prices: [],
};
const UNITS = [{ id: "kg", code: "kg", name: "Kilogramm", dimension: "mass", factor: "1", is_active: true, usage: 0 }];

type Call = { url: string; method: string; body: unknown };
function mockFetch(item: unknown, onPatch?: (body: unknown) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = { url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    if (call.method === "PATCH") return onPatch ? onPatch(call.body) : json(item);
    if (call.method === "POST") return json({ ...ITEM, id: "neu" }, 201);
    if (call.url.endsWith("/units")) return json(UNITS);
    if (call.url.includes("/stock/items/"))
      return json([{ warehouse_id: "w1", warehouse: "BIO Biolager Rohkaffee", kind: "normal", bin_id: "b1", bin: "STANDARD", quantity: "120" }]);
    if (call.url.includes("/stock/movements")) return json({ total: 0, movements: [] });
    if (call.url.endsWith(`/items/${ITEM_ID}`)) return json(item);
    return json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Artikelkarte in Reitern", () => {
  it("gliedert in Stammdaten (mit Status), Einheit und Verpackung, Einkauf und Preise", async () => {
    mockFetch(ITEM);
    render(<Items me={LEAD} initial={ITEM_ID} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Stammdaten", "Einheit und Verpackung", "Fotos", "Einkauf", "Preise"]);
    expect(screen.getByRole("tab", { name: "Stammdaten" })).toHaveAttribute("aria-selected", "true");
    // Stammdaten enthalten den Status
    expect(screen.getByLabelText("Bezeichnung 1")).toHaveValue("Rohkaffee Peru");
    expect(screen.getByLabelText(/^Passiv/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Bemerkung/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Einheit")).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Einheit und Verpackung" }));
    expect(screen.getByLabelText("Einheit")).toBeInTheDocument();
    expect(screen.getByLabelText(/^Mindestbestand/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Fertigungsstufe/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Chargenpflichtig/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Bezeichnung 1")).toBeNull();

    // Pfeiltasten wechseln den Reiter (WAI-ARIA)
    fireEvent.keyDown(screen.getByRole("tab", { name: "Einheit und Verpackung" }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Fotos" })).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getByRole("tab", { name: "Fotos" }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Einkauf" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Einkauf" })).toHaveFocus();
    expect(screen.getByText(/Lieferanten gibt es nur bei Einkaufsteilen/)).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("tab", { name: "Einkauf" }), { key: "End" });
    expect(screen.getByRole("heading", { name: "Preise" })).toBeInTheDocument();
  });

  it("speichert Eingaben aus beiden Reitern gemeinsam und zeigt ungespeicherte Änderungen", async () => {
    const calls = mockFetch(ITEM, (body) => json({ ...ITEM, ...(body as object), version: 4 }));
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.change(await screen.findByLabelText("Bezeichnung 1"), { target: { value: "Rohkaffee Peru Hochland" } });
    expect(screen.getByText("Ungespeicherte Änderungen")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Einheit und Verpackung" }));
    fireEvent.change(screen.getByLabelText(/^Mindestbestand/), { target: { value: "60" } });
    fireEvent.click(screen.getByRole("tab", { name: "Preise" }));
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent("noch nicht gespeichert");
    fireEvent.click(screen.getByRole("tab", { name: "Stammdaten" }));
    expect(screen.getByLabelText("Bezeichnung 1")).toHaveValue("Rohkaffee Peru Hochland");
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ version: 3, name1: "Rohkaffee Peru Hochland", min_stock: "60" }));
    await waitFor(() => expect(screen.queryByText("Ungespeicherte Änderungen")).toBeNull());
  });

  it("neuer Artikel: fehlende Einheit öffnet den Reiter und sendet nichts", async () => {
    const calls = mockFetch(ITEM);
    render(<Items me={LEAD} initial="new" />);
    fireEvent.change(await screen.findByLabelText("Artikelnummer"), { target: { value: "0815" } });
    fireEvent.change(screen.getByLabelText("Bezeichnung 1"), { target: { value: "Rohkaffee Peru" } });
    fireEvent.click(screen.getByRole("button", { name: "Artikel anlegen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pflicht");
    expect(screen.getByRole("tab", { name: "Einheit und Verpackung" })).toHaveAttribute("aria-selected", "true");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    // Einkauf und Preise erst nach dem Anlegen
    fireEvent.click(screen.getByRole("tab", { name: "Preise" }));
    expect(screen.getByText(/zuerst an/)).toBeInTheDocument();
  });

  it("Bestand und Bewegungen als eigene Reiter mit Leserecht Lager", async () => {
    const calls = mockFetch(ITEM);
    render(<Items me={me(["erp_lead"], [...LEAD.permissions, "erp.stock.read"])} initial={ITEM_ID} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Stammdaten", "Einheit und Verpackung", "Fotos", "Einkauf", "Preise", "Bestand", "Bewegungen"]);
    // erst beim Öffnen des Reiters geladen
    expect(calls.some((c) => c.url.includes("/stock/items/"))).toBe(false);
    fireEvent.click(screen.getByRole("tab", { name: "Bestand" }));
    expect(await screen.findByText("BIO Biolager Rohkaffee")).toBeInTheDocument();
    expect(screen.queryByLabelText("Bezeichnung 1")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Bewegungen" }));
    await waitFor(() => expect(calls.some((c) => c.url.includes("/stock/movements") && c.url.includes(ITEM_ID))).toBe(true));
    expect(screen.queryByText("BIO Biolager Rohkaffee")).toBeNull();
  });

  it("Dienstleistung ohne Lagerführung: keine Reiter Bestand und Bewegungen", async () => {
    mockFetch({ ...ITEM, item_type: "service", stock_managed: false });
    render(<Items me={me(["erp_lead"], [...LEAD.permissions, "erp.stock.read"])} initial={ITEM_ID} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Stammdaten", "Einheit und Verpackung", "Fotos", "Einkauf", "Preise"]);
  });

  it("ohne Einkaufs- und Preisrecht nur Stammdaten, Einheit und Fotos, Felder gesperrt", async () => {
    mockFetch({ ...ITEM, prices: null });
    render(<Items me={STOCK} initial={ITEM_ID} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Stammdaten", "Einheit und Verpackung", "Fotos"]);
    expect(screen.getByLabelText("Bezeichnung 1")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
  });
});
