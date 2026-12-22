import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Inventories, InventorySettings, type InventoryLine, type InventorySummary } from "./Inventory";

/** Inventur (0.4.0, Nr. 85): Zählung ohne Buchbestand, Prüfung, Vier-Augen, Bericht */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "lisa.lager",
  display_name: "Lisa Lager",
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

const ID = "11111111-1111-1111-1111-111111111111";
const inv = (over: Partial<InventorySummary> = {}): InventorySummary => ({
  id: ID,
  number: "IV-2026-00001",
  kind: "full",
  kind_label: "Vollinventur",
  status: "counting",
  status_label: "Zählung läuft",
  count_date: "2026-12-31",
  responsible: null,
  note: null,
  warehouses: [{ id: "w1", code: "ROH", name: "Rohwarenlager" }],
  groups: [],
  threshold_percent: "5",
  comment_required: false,
  lines_total: 1,
  lines_counted: 0,
  lines_found: 0,
  lines_diff: 0,
  lines_recount: 0,
  created_at: "2026-12-31T08:00:00Z",
  started_at: "2026-12-31T08:05:00Z",
  submitted_at: null,
  booked_at: null,
  booked_by: null,
  cancelled_at: null,
  has_report: false,
  report_sha256: null,
  version: 2,
  may_count: true,
  may_release: false,
  i_counted: false,
  open_points: [],
  ...over,
});

const line = (over: Partial<InventoryLine> = {}): InventoryLine => ({
  id: "l1",
  position: 1,
  warehouse_id: "w1",
  warehouse: "ROH",
  bin_id: "b1",
  bin: "A-01",
  item_id: "i1",
  item_number: "0815",
  name: "Rohkaffee Arabica",
  barcode: null,
  batch_id: null,
  batch: null,
  best_before: null,
  lot_managed: false,
  unit: "kg",
  pack_quantity: "60",
  pack_unit: "Sack",
  book_qty: null,
  counted_qty: null,
  difference: null,
  counted_at: null,
  counted_by_me: false,
  comment: null,
  notable: false,
  comment_required: false,
  recount: false,
  is_found: false,
  unit_value: null,
  version: 1,
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("Inventur (Nr. 85)", () => {
  it("erfasst Mengen ohne Buchbestand, auch in Verpackungseinheiten", async () => {
    const calls = mockApi((url, method) => {
      if (url.includes(`/inventories/${ID}/lines/l1`) && method === "PUT") return json(line({ counted_qty: "120", version: 2 }));
      if (url.includes(`/inventories/${ID}/lines`)) return json([line()]);
      if (url.endsWith(`/inventories/${ID}`)) return json(inv());
      return json([]);
    });
    render(<Inventories me={me(["erp.stock.read", "erp.inventory.count"])} initial={ID} />);
    await screen.findByRole("heading", { name: "Inventur IV-2026-00001" });
    expect(screen.getByRole("note")).toHaveTextContent(/gesperrt/);
    expect(screen.getByRole("link", { name: "ROH" })).toHaveAttribute(
      "href",
      `/api/erp/v1/inventories/${ID}/sheet.pdf?warehouse_id=w1`,
    );
    const row = within(await screen.findByRole("form", { name: /Menge für 0815/ }));
    expect(screen.queryByText(/Buchbestand:/)).toBeNull();
    fireEvent.change(row.getByLabelText(/Gezählte Menge/), { target: { value: "2" } });
    fireEvent.change(row.getByLabelText(/Einheit für/), { target: { value: "pack" } });
    fireEvent.click(row.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")).toBeTruthy());
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ version: 1, packs: "2", comment: null });
    expect(screen.getByRole("button", { name: "Zur Prüfung übergeben" })).toBeInTheDocument();
  });

  it("Prüfung: Differenzliste, Nachzählung und Vier-Augen-Hinweis", async () => {
    const review = inv({ status: "review", status_label: "Zur Prüfung", may_release: true, i_counted: true, lines_diff: 1 });
    const diff = line({ book_qty: "137", counted_qty: "133", difference: "-4", comment: "Sack beschädigt" });
    const calls = mockApi((url, method) => {
      if (url.endsWith("/recount") && method === "POST") return json(inv({ lines_recount: 1 }));
      if (url.includes(`/inventories/${ID}/lines`)) return json([diff]);
      if (url.endsWith(`/inventories/${ID}`)) return json(review);
      return json([]);
    });
    render(<Inventories me={me(["erp.stock.read", "erp.inventory.count", "erp.inventory.release"])} initial={ID} />);
    const book = await screen.findByRole("button", { name: "Freigeben und buchen" });
    expect(book).toBeDisabled();
    expect(screen.getByText(/Vier-Augen-Prinzip/)).toBeInTheDocument();
    const cell = await screen.findByRole("cell", { name: "-4" });
    expect(cell).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "137 kg" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Pos. 1 nachzählen lassen" }));
    fireEvent.click(screen.getByRole("button", { name: "Nachzählung anfordern (1)" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/recount"))?.body).toEqual({ line_ids: ["l1"] }));
  });

  it("Prüfung: auffällige Abweichung ohne Kommentar ist nur markiert, mit Pflicht fehlt er", async () => {
    const review = inv({ status: "review", status_label: "Zur Prüfung", may_release: true, lines_diff: 1 });
    const diff = line({ book_qty: "137", counted_qty: "120", difference: "-17", notable: true });
    mockApi((url) => {
      if (url.includes(`/inventories/${ID}/lines`)) return json([diff]);
      if (url.endsWith(`/inventories/${ID}`)) return json(review);
      return json([]);
    });
    const perms = ["erp.stock.read", "erp.inventory.count", "erp.inventory.release"];
    const { unmount } = render(<Inventories me={me(perms)} initial={ID} />);
    expect(await screen.findByText(/auffällig/)).toBeInTheDocument();
    expect(screen.queryByText(/Kommentar fehlt/)).toBeNull();
    expect(screen.getByText(/Kommentar freiwillig/)).toBeInTheDocument();
    unmount();
    vi.restoreAllMocks();
    mockApi((url) => {
      if (url.includes(`/inventories/${ID}/lines`)) return json([{ ...diff, comment_required: true }]);
      if (url.endsWith(`/inventories/${ID}`)) return json({ ...review, comment_required: true });
      return json([]);
    });
    render(<Inventories me={me(perms)} initial={ID} />);
    expect(await screen.findByText(/Kommentar fehlt/)).toBeInTheDocument();
    expect(screen.getByText(/Kommentar Pflicht/)).toBeInTheDocument();
  });

  it("gebuchte Inventur bietet Bericht als PDF und CSV", async () => {
    mockApi((url) => {
      if (url.includes(`/inventories/${ID}/lines`)) return json([line({ book_qty: "137", counted_qty: "133", difference: "-4", unit_value: "8.5" })]);
      if (url.endsWith(`/inventories/${ID}`))
        return json(inv({ status: "booked", status_label: "Gebucht", has_report: true, report_sha256: "ab".repeat(32), booked_at: "2026-12-31T12:00:00Z", booked_by: "Leo Leitung" }));
      return json([]);
    });
    render(<Inventories me={me(["erp.stock.read"])} initial={ID} />);
    expect(await screen.findByRole("link", { name: "PDF" })).toHaveAttribute("href", `/api/erp/v1/inventories/${ID}/report.pdf`);
    expect(screen.getByRole("link", { name: "CSV" })).toBeInTheDocument();
    expect(await screen.findByText(/Hinweiswert/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /buchen|abbrechen/i })).toBeNull();
  });

  it("legt eine Teilinventur nur mit Artikelgruppe an", async () => {
    const calls = mockApi((url, method) => {
      if (url.endsWith("/inventories") && method === "POST") return json(inv({ status: "prepared", status_label: "Vorbereitet" }), 201);
      if (url.includes("/inventories?")) return json([]);
      if (url.endsWith("/warehouses")) return json([{ id: "w1", code: "ROH", name: "Rohwarenlager", is_active: true, bins: [] }]);
      if (url.endsWith("/item-groups")) return json([{ id: "g1", name: "Verpackung", is_active: true, kind: null }]);
      if (url.endsWith(`/inventories/${ID}`)) return json(inv({ status: "prepared", status_label: "Vorbereitet" }));
      return json([]);
    });
    render(<Inventories me={me(["erp.stock.read", "erp.inventory.count"])} />);
    fireEvent.click(await screen.findByRole("button", { name: "Neue Inventur" }));
    const form = within(screen.getByRole("form", { name: "Neue Inventur" }));
    fireEvent.change(form.getByLabelText("Art"), { target: { value: "partial" } });
    fireEvent.click(await form.findByRole("checkbox", { name: /ROH/ }));
    fireEvent.click(await form.findByRole("checkbox", { name: "Verpackung" }));
    fireEvent.click(form.getByRole("button", { name: "Anlegen" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")).toBeTruthy());
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
      kind: "partial",
      warehouse_ids: ["w1"],
      group_ids: ["g1"],
    });
    expect(await screen.findByRole("button", { name: "Zählung starten" })).toBeInTheDocument();
  });

  it("ohne Zählrecht keine neue Inventur", async () => {
    mockApi(() => json([]));
    render(<Inventories me={me(["erp.stock.read"])} />);
    await screen.findByText("Keine Inventuren für diese Auswahl.");
    expect(screen.queryByRole("button", { name: "Neue Inventur" })).toBeNull();
  });

  it("Einstellung: Schwelle und Kommentar freiwillig oder Pflicht", async () => {
    const calls = mockApi((_url, method, body) =>
      method === "PUT" ? json(body) : json({ threshold_percent: "5", comment_required: false }),
    );
    render(<InventorySettings />);
    const input = await screen.findByLabelText(/Auffällige Abweichung ab/);
    await waitFor(() => expect(input).toHaveValue("5"));
    const box = screen.getByRole("checkbox", { name: /Kommentar bei auffälligen Abweichungen verlangen/ });
    expect(box).not.toBeChecked();
    fireEvent.change(input, { target: { value: "7,5" } });
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ threshold_percent: "7.5", comment_required: true }),
    );
    await waitFor(() => expect(box).toBeChecked());
  });
});
