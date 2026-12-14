import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import type { Me } from "../api";
import { Items } from "./Items";
import { fmtMoney, fmtNum, toNum } from "./types";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const LAGER: Me = {
  id: "u-lager",
  username: "lisa.lager",
  display_name: "Lisa Lager",
  roles: ["erp_storekeeper"],
  permissions: ["erp.items.read"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};
const LEITUNG: Me = {
  ...LAGER,
  id: "u-leitung",
  display_name: "Leo Leitung",
  roles: ["erp_lead"],
  permissions: ["erp.items.read", "erp.items.edit", "erp.prices.read", "erp.prices.edit", "erp.items.csv", "erp.partners.read"],
};
const DASHBOARD = {
  roles: ["erp_storekeeper"],
  items_active: 12,
  items_passive: 1,
  items_without_barcode: 3,
  partners: null,
  warehouses: [{ id: "w1", code: "ROH", name: "Rohwaren", kind: "normal" }],
  below_min_stock: null,
};
const ITEM = {
  id: "i1",
  item_number: "000815",
  name1: "Rohkaffee Arabica",
  name2: "Brasilien",
  item_type: "purchased",
  unit: "kg",
  pack_quantity: "60",
  pack_unit: "Sack",
  barcode: null,
  group: null,
  is_passive: false,
  passive_since: null,
  passive_now: false,
};

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("VAMIREO.erp", () => {
  it("Lagerkraft startet auf der ERP-Übersicht und sieht kein VAMIREO.doku", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return json(LAGER);
      if (url.endsWith("/erp/v1/dashboard")) return json(DASHBOARD);
      if (url.includes("/me/notifications")) return json({ total: 0, notifications: [] });
      return json({ detail: "nicht erlaubt" }, 403);
    });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Guten Tag, Lisa Lager" })).toBeInTheDocument();
    expect(await screen.findByText("aktive Artikel")).toBeInTheDocument();
    expect(await screen.findByText(/Rohwaren/)).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabs).toEqual(["erp", "sys"]);
    expect(screen.getByRole("tab", { name: /erp/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("button", { name: "Meine Klienten" })).toBeNull();
    // Ohne Berechtigung keine Kachel „Neuer Artikel“ und kein CSV-Import
    expect(screen.queryByRole("button", { name: /Neuer Artikel/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /CSV-Import/ })).toBeNull();
  });

  it("Artikelliste sucht und zeigt Verpackung; ohne Recht kein Anlegen", async () => {
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      calls.push(String(input));
      return json({ total: 1, items: [ITEM] });
    });
    render(<Items me={LAGER} />);
    expect(await screen.findByRole("button", { name: "000815" })).toBeInTheDocument();
    expect(screen.getByText("60 kg je Sack")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Neuer Artikel/ })).toBeNull();
    fireEvent.change(screen.getByLabelText("Suche"), { target: { value: "arabica" } });
    await waitFor(() => expect(calls.some((c) => c.includes("q=arabica"))).toBe(true));
  });

  it("legt einen Artikel mit deutschen Zahlen an", async () => {
    const posts: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/units"))
        return json([
          { id: "kg", code: "kg", name: "Kilogramm", dimension: "mass", factor: "1", is_active: true, usage: 0 },
          { id: "sack", code: "Sack", name: "Sack", dimension: "package", factor: null, is_active: true, usage: 0 },
        ]);
      if (url.endsWith("/item-groups") || url.endsWith("/price-groups") || url.includes("/partners")) return json([]);
      if (url.endsWith("/erp/v1/items/neu"))
        return json({ ...ITEM, id: "neu", unit_id: "kg", pack_unit_id: "sack", group_id: null, stock_managed: true, lot_managed: false, min_stock: "1200.5", target_stock: null, note: null, version: 1, prices: [] });
      if (url.endsWith("/erp/v1/items") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return json({ ...ITEM, id: "neu" }, 201);
      }
      return json({ total: 0, items: [] });
    });
    render(<Items me={LEITUNG} initial="new" />);
    fireEvent.change(await screen.findByLabelText("Artikelnummer"), { target: { value: "000815" } });
    fireEvent.change(screen.getByLabelText("Bezeichnung 1"), { target: { value: "Rohkaffee Arabica" } });
    fireEvent.change(screen.getByLabelText("Artikelart"), { target: { value: "purchased" } });
    // Einheit und Verpackung stehen im zweiten Reiter (0.37.3); Eingaben bleiben beim Wechsel erhalten
    fireEvent.click(screen.getByRole("tab", { name: "Einheit und Verpackung" }));
    await screen.findAllByRole("option", { name: "kg – Kilogramm" });
    fireEvent.change(screen.getByLabelText("Einheit"), { target: { value: "kg" } });
    const form = screen.getByRole("button", { name: "Artikel anlegen" }).closest("form") as HTMLFormElement;
    fireEvent.change(within(form).getByLabelText(/^Verpackungseinheit/), { target: { value: "sack" } });
    fireEvent.change(within(form).getByLabelText(/^Verpackungsmenge/), { target: { value: "60" } });
    fireEvent.change(within(form).getByLabelText(/^Mindestbestand/), { target: { value: "1.200,5" } });
    fireEvent.click(screen.getByRole("button", { name: "Artikel anlegen" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({
      item_number: "000815",
      unit_id: "kg",
      pack_unit_id: "sack",
      pack_quantity: "60",
      min_stock: "1200.5",
      item_type: "purchased",
      is_passive: false,
      passive_since: null,
    });
  });
});

describe("Zahlen", () => {
  it("liest und zeigt deutsche Schreibweise", () => {
    expect(toNum("1.234,5")).toBe("1234.5");
    expect(toNum("0,001")).toBe("0.001");
    expect(toNum("12.5")).toBe("12.5");
    expect(toNum("  ")).toBeNull();
    expect(fmtNum("1234.5")).toBe("1.234,5");
    expect(fmtNum(null)).toBe("–");
    expect(fmtMoney("6.9")).toBe("6,90 €");
    expect(fmtMoney("0.125")).toBe("0,125 €");
  });
});

describe("Lagerzuordnung", () => {
  it("ordnet Mitarbeitende einer Gruppe zu und zeigt Lager über Gruppen", async () => {
    const { Assignments } = await import("./Assignments");
    const puts: { url: string; body: unknown }[] = [];
    const groups = [{ id: "g1", name: "Rösterei", is_active: true, user_ids: [], warehouse_ids: ["w1"] }];
    const users = [
      { user_id: "u1", display_name: "Lisa Lager", username: "lisa", roles: ["erp_storekeeper"], warehouse_ids: [], group_ids: ["g1"], effective_warehouse_ids: ["w1"], all_warehouses: false },
      { user_id: "u2", display_name: "Leo Leitung", username: "leo", roles: ["erp_lead"], warehouse_ids: [], group_ids: [], effective_warehouse_ids: [], all_warehouses: true },
    ];
    const warehouses = [
      { id: "w1", site_id: "s", site: "Werkstatt", code: "ROH", name: "Rohwaren", kind: "normal", is_active: true, bins: [] },
      { id: "w2", site_id: "s", site: "Werkstatt", code: "FW", name: "Fertigwaren", kind: "normal", is_active: true, bins: [] },
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "PUT") {
        puts.push({ url, body: JSON.parse(String(init.body)) });
        return json(groups[0]);
      }
      if (url.endsWith("/warehouse-groups")) return json(groups);
      if (url.endsWith("/assignments")) return json(users);
      return json(warehouses);
    });
    render(<Assignments />);
    expect(await screen.findByRole("cell", { name: "Rösterei" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Mitarbeiter/Gruppe" }));
    fireEvent.click(await screen.findByLabelText(/Lisa Lager/));
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0].url).toContain("/warehouse-groups/g1/users");
    expect(puts[0].body).toEqual({ user_ids: ["u1"] });

    fireEvent.click(screen.getByRole("tab", { name: "Mitarbeiter/Lager (direkt)" }));
    expect(await screen.findByText("über Rösterei")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Mitarbeiter/in"), { target: { value: "u2" } });
    expect(screen.getByText(/sieht aufgrund der Rolle alle Lager/)).toBeInTheDocument();
  });
});

describe("Buchen", () => {
  const STORE: Me = { ...LAGER, permissions: ["erp.items.read", "erp.stock.read", "erp.stock.post"] };
  const WH = [
    {
      id: "w1", site_id: "s", site: "Werkstatt", code: "ROH", name: "Rohwaren", kind: "normal", is_active: true,
      bins: [{ id: "b1", code: "STANDARD", name: null, is_default: true, is_active: true }],
    },
  ];
  const REASONS = [
    { id: "r-in", name: "Wareneingang", direction: "in", is_active: true },
    { id: "r-out", name: "Verbrauch", direction: "out", is_active: true },
  ];

  it("bucht 2 Sack mit Zusammenfassung; Wiederholung nutzt denselben Schlüssel", async () => {
    const { Booking } = await import("./Booking");
    const posts: Record<string, unknown>[] = [];
    let fail = true;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/stock/movements") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        if (fail) {
          fail = false;
          throw new TypeError("Netzwerk weg");
        }
        return json(
          {
            id: "m1", doc_number: "LB-2026-00001", movement_type: "receipt", type_label: "Einlagern", reason: "Wareneingang",
            reference: null, note: null, booking_date: "2026-11-19", posted_at: "2026-11-19T08:00:00Z", posted_by: "Lisa",
            reversed_by: null, reverses: null, can_reverse: true,
            lines: [{ item_id: "i1", item_number: "000815", item_name: "Rohkaffee Arabica", unit: "kg", warehouse_id: "w1", warehouse: "ROH Rohwaren", bin: "STANDARD", quantity: "120", entered: "2 Sack" }],
          },
          201,
        );
      }
      if (url.endsWith("/warehouses")) return json(WH);
      if (url.endsWith("/stock/reasons")) return json(REASONS);
      if (url.includes("/stock/items/")) return json([]);
      return json({ total: 1, items: [ITEM] });
    });
    render(<Booking me={STORE} />);
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Einlagern", "Auslagern", "Umlagern"]);
    fireEvent.change(screen.getByLabelText("Artikel"), { target: { value: "000815" } });
    fireEvent.click(await screen.findByRole("button", { name: /000815/ }));
    await screen.findByRole("option", { name: /STANDARD/ });
    fireEvent.change(screen.getByLabelText("In Lagerplatz"), { target: { value: "b1" } });
    fireEvent.change(screen.getByLabelText("Menge"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Einheit"), { target: { value: "pack" } });
    await screen.findByRole("option", { name: "Wareneingang" });
    fireEvent.change(screen.getByLabelText("Grund"), { target: { value: "r-in" } });
    fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
    expect(await screen.findByRole("heading", { name: "Bitte prüfen" })).toBeInTheDocument();
    expect(screen.getByText("+120 kg")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Verbrauch" })).toBeNull(); // nur passende Gründe

    fireEvent.click(screen.getByRole("button", { name: "Jetzt buchen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Server nicht erreichbar|fehlgeschlagen/);
    fireEvent.click(screen.getByRole("button", { name: "Jetzt buchen" }));
    expect(await screen.findByText(/LB-2026-00001/)).toBeInTheDocument();
    expect(posts).toHaveLength(2);
    expect(posts[0]).toMatchObject({ kind: "receipt", item_id: "i1", bin_id: "b1", quantity: "2", unit: "pack", reason_id: "r-in" });
    expect(posts[1].idempotency_key).toBe(posts[0].idempotency_key);
    expect(screen.getByRole("button", { name: "Stornieren" })).toBeInTheDocument();
  });

  it("ohne Buchungsrecht keine Maske", async () => {
    const { Booking } = await import("./Booking");
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json([]));
    render(<Booking me={{ ...LAGER, permissions: ["erp.stock.read"] }} />);
    expect(screen.getByText(/nicht buchen/)).toBeInTheDocument();
    expect(screen.queryByRole("tab")).toBeNull();
  });
});

describe("Stücklisten und Etiketten", () => {
  const BOM = {
    id: "11111111-2222-3333-4444-5555555555b1",
    item_id: "a1",
    item_number: "A-100",
    name1: "Geschenkkarton",
    name2: null,
    item_unit: "Stk",
    version: 1,
    status: "draft",
    status_label: "Entwurf",
    base_quantity: "1",
    valid_from: null,
    line_count: 1,
    released_at: null,
    note: null,
    lines: [
      {
        id: "l1",
        position: 10,
        component_id: "i1",
        item_number: "000815",
        name1: "Rohkaffee Arabica",
        name2: null,
        item_type: "purchased",
        quantity: "0.25",
        unit_id: "kg",
        unit: "kg",
        item_unit: "kg",
        scrap_percent: "5",
        note: null,
        has_bom: false,
      },
    ],
    versions: [],
    can_edit: true,
    can_approve: true,
  };
  const UNITS = [
    { id: "kg", code: "kg", name: "Kilogramm", dimension: "mass", factor: "1", is_active: true, usage: 1 },
    { id: "g", code: "g", name: "Gramm", dimension: "mass", factor: "0.001", is_active: true, usage: 0 },
    { id: "stk", code: "Stk", name: "Stück", dimension: "count", factor: "1", is_active: true, usage: 1 },
  ];

  it("speichert einen Entwurf mit deutschen Zahlen und zeigt den Bedarf", async () => {
    const { Boms } = await import("./Boms");
    const calls: { url: string; method: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
      if (url.endsWith("/erp/v1/units")) return json(UNITS);
      if (url.includes("/boms/explode")) {
        return json({
          item_id: "a1",
          item_number: "A-100",
          name1: "Geschenkkarton",
          quantity: "10",
          bom_version: 1,
          use_stock: true,
          stock_known: true,
          tree: [],
          summary: [
            {
              item_id: "i1",
              item_number: "000815",
              name1: "Rohkaffee Arabica",
              unit: "kg",
              item_type: "purchased",
              required: "2.625",
              available: "1",
              from_stock: "0",
              shortage: "1.625",
              action: "buy",
              has_bom: false,
            },
          ],
          warnings: [],
        });
      }
      if (url.endsWith("/boms/11111111-2222-3333-4444-5555555555b1") && method === "PUT") return json({ ...BOM, base_quantity: "2" });
      if (url.endsWith("/boms/11111111-2222-3333-4444-5555555555b1")) return json(BOM);
      return json({ detail: "?" }, 404);
    });
    render(<Boms me={{ ...LEITUNG, permissions: [...LEITUNG.permissions, "erp.bom.read", "erp.bom.edit"] }} initial="11111111-2222-3333-4444-5555555555b1" onOpenItem={() => {}} />);
    const qty = await screen.findByLabelText("Menge 000815");
    expect(qty).toHaveValue("0,25");
    fireEvent.change(qty, { target: { value: "0,3" } });
    fireEvent.change(screen.getByLabelText(/Bezugsmenge/), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByText("Stückliste gespeichert.")).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.body).toEqual({
      base_quantity: "2",
      valid_from: null,
      note: null,
      lines: [{ component_id: "i1", quantity: "0.3", unit_id: "kg", scrap_percent: "5", note: null }],
    });
    // Einheit nur innerhalb der Dimension wählbar
    const unit = screen.getByLabelText("Einheit 000815");
    expect(within(unit).getAllByRole("option").map((o) => o.textContent)).toEqual(["kg", "g"]);

    fireEvent.change(screen.getByLabelText(/Menge A-100 in Stk/), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Berechnen" }));
    const result = await screen.findByRole("region", { name: "Ergebnis der Bedarfsrechnung" });
    expect(within(result).getByText("2,625 kg")).toBeInTheDocument();
    expect(within(result).getByText("1,625 kg")).toBeInTheDocument();
    expect(within(result).getByText("beschaffen")).toBeInTheDocument();
    const explode = calls.find((c) => c.url.includes("/boms/explode"));
    expect(explode?.url).toContain("quantity=10");
    expect(explode?.url).toContain("use_stock=true");
  });

  it("freigegebene Version ist schreibgeschützt; ohne Freigaberecht kein Freigeben", async () => {
    const { Boms } = await import("./Boms");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/erp/v1/units")) return json(UNITS);
      if (url.endsWith("/boms/11111111-2222-3333-4444-5555555555b1")) return json({ ...BOM, status: "released", can_edit: false, can_approve: false });
      return json({ detail: "?" }, 404);
    });
    render(<Boms me={{ ...LAGER, permissions: ["erp.bom.read"] }} initial="11111111-2222-3333-4444-5555555555b1" onOpenItem={() => {}} />);
    expect(await screen.findByLabelText("Menge 000815")).toBeDisabled();
    expect(screen.getByText(/Freigegebene Versionen sind unveränderlich/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Freigeben" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Neue Version anlegen" })).toBeNull();
  });

  it("Etikettenlink enthält Artikel, Anzahl, Format und Startposition", async () => {
    const { LabelPanel, labelUrl } = await import("./Labels");
    expect(labelUrl([{ id: "i1", copies: 3 }], "a4-3x8", 5)).toBe("/api/erp/v1/labels/items.pdf?format=a4-3x8&start=5&items=i1%3A3");
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json([
        { key: "a4-3x8", label: "A4-Bogen, 3 × 8", per_page: 24 },
        { key: "roll-100x50", label: "Etikettendrucker", per_page: 1 },
      ]),
    );
    render(<LabelPanel items={[{ id: "i1", item_number: "000815", name1: "Rohkaffee", copies: 2 }]} />);
    const link = await screen.findByRole("link", { name: "PDF öffnen und drucken" });
    await screen.findByRole("option", { name: "Etikettendrucker" });
    expect(link).toHaveAttribute("href", "/api/erp/v1/labels/items.pdf?format=a4-3x8&start=1&items=i1%3A2");
    fireEvent.change(screen.getByLabelText(/Beginnen bei Etikett/), { target: { value: "7" } });
    fireEvent.change(screen.getByLabelText("Anzahl Etiketten 000815"), { target: { value: "4" } });
    expect(link.getAttribute("href")).toContain("start=7&items=i1%3A4");
    fireEvent.change(screen.getByLabelText("Format"), { target: { value: "roll-100x50" } });
    expect(screen.queryByLabelText(/Beginnen bei Etikett/)).toBeNull();
    expect(link.getAttribute("href")).toContain("format=roll-100x50&start=1");
    expect(window.localStorage.getItem("vamireo.erp.labelFormat")).toBe("roll-100x50");
    fireEvent.change(screen.getByLabelText("Anzahl Etiketten 000815"), { target: { value: "0" } });
    expect(link).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("0 Etiketten")).toBeInTheDocument();
  });
});

describe("Bedarfsanzeige", () => {
  it("rundet auf drei Nachkommastellen auf, nie ab", async () => {
    const { fmtNeed } = await import("./Boms");
    expect(fmtNeed("3.278572")).toBe("3,279");
    expect(fmtNeed("1234.5")).toBe("1.234,5");
    expect(fmtNeed("0.000001")).toBe("0,001");
    expect(fmtNeed("100.0001")).toBe("100,001");
    expect(fmtNeed(null)).toBe("–");
  });
});
