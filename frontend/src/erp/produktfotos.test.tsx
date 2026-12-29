import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";
import { LabelPanel } from "./Labels";

/** Produktfotos zum Artikel und Kartonetikett (1.1.0, Nr. 90) – nur synthetische Daten. */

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
  permissions: ["erp.items.read", "erp.items.edit"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};

const ITEM_ID = "00000000-0000-0000-0000-0000000000f1";
const P1 = "00000000-0000-0000-0000-0000000000a1";
const P2 = "00000000-0000-0000-0000-0000000000a2";
const ITEM = {
  id: ITEM_ID,
  item_number: "0815",
  name1: "Röstkaffee Hausmischung",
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
  prices: null,
  photo_id: P1,
};
const photo = (id: string, position: number) => ({
  id,
  position,
  filename: `foto-${position}.jpg`,
  content_type: "image/jpeg",
  size_bytes: 20480,
  width: 800,
  height: 600,
  created_at: "2026-12-29T10:00:00Z",
});
const LIST = { photos: [photo(P1, 1), photo(P2, 2)], max_photos: 5, max_bytes: 10 * 1024 * 1024 };

type Call = { url: string; method: string; body: unknown };
function mockFetch(opts: { uploadStatus?: number } = {}) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const body = init?.body;
    const call = {
      url: String(input),
      method: init?.method ?? "GET",
      body: typeof body === "string" ? JSON.parse(body) : (body ?? null),
    };
    calls.push(call);
    if (call.url.includes("/photos/order")) {
      const ids = (call.body as { ids: string[] }).ids;
      return json({ ...LIST, photos: ids.map((id, i) => photo(id, i + 1)) });
    }
    if (call.url.endsWith("/photos") && call.method === "POST") {
      if (opts.uploadStatus) return json({ detail: "Als Produktfoto sind nur JPG oder PNG erlaubt." }, opts.uploadStatus);
      return json({ ...LIST, photos: [...LIST.photos, photo("00000000-0000-0000-0000-0000000000a3", 3)] }, 201);
    }
    if (call.method === "DELETE" && call.url.includes("/photos/")) return json({ ...LIST, photos: [photo(P2, 1)] });
    if (call.url.endsWith("/photos")) return json(LIST);
    if (call.url.endsWith("/units")) return json([{ id: "stk", code: "Stk", name: "Stück", dimension: "count", factor: "1", is_active: true, usage: 0 }]);
    if (call.url.endsWith(`/items/${ITEM_ID}`)) return json(ITEM);
    if (call.url.includes("/items?") || call.url.endsWith("/items")) return json({ total: 2, items: [ITEM, { ...ITEM, id: "x2", item_number: "0816", photo_id: null }] });
    if (call.url.endsWith("/labels/formats"))
      return json([
        { key: "a4-3x8", label: "A4-Bogen, 3 × 8", per_page: 24, carton: false },
        { key: "carton-a6", label: "Kartonetikett mit Foto, A6", per_page: 1, carton: true },
      ]);
    return json([]);
  });
  return calls;
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("Produktfotos", () => {
  it("zeigt das Hauptfoto in der Artikelansicht und Vorschaubilder in der Liste", async () => {
    mockFetch();
    const { unmount } = render(<Items me={LEAD} initial={ITEM_ID} />);
    const main = await screen.findByAltText("Produktfoto 0815 Röstkaffee Hausmischung");
    expect(main.getAttribute("src")).toContain(`/items/${ITEM_ID}/photos/${P1}?size=full`);
    unmount();
    render(<Items me={LEAD} />);
    const thumb = await screen.findByAltText("Foto 0815");
    expect(thumb.getAttribute("src")).toContain(`/photos/${P1}?size=thumb`);
    expect(screen.queryByAltText("Foto 0816")).toBeNull(); // ohne Foto nur ein leerer Platz
  });

  it("Reiter Fotos: Hauptfoto wechseln, Foto löschen, hochladen", async () => {
    const calls = mockFetch();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Fotos" }));
    expect(await screen.findByText("Hauptfoto")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Als Hauptfoto" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.url.endsWith("/photos/order"))).toBe(true));
    const order = calls.find((c) => c.method === "PUT")!;
    expect(order.body).toEqual({ ids: [P2, P1] });
    expect(await screen.findByText("Hauptfoto geändert.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Löschen" })[1]);
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.url.includes(`/photos/`))).toBe(true));

    const file = new File([new Uint8Array([255, 216, 255])], "kaffee.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText(/Fotos hinzufügen/), { target: { files: [file] } });
    expect(await screen.findByText("Foto hinzugefügt.")).toBeInTheDocument();
    const upload = calls.find((c) => c.method === "POST" && c.url.endsWith("/photos"))!;
    expect(upload.body).toBeInstanceOf(FormData);
  });

  it("meldet abgelehnte Dateien mit Namen", async () => {
    mockFetch({ uploadStatus: 422 });
    render(<Items me={LEAD} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Fotos" }));
    const file = new File(["%PDF"], "datenblatt.pdf", { type: "application/pdf" });
    fireEvent.change(await screen.findByLabelText(/Fotos hinzufügen/), { target: { files: [file] } });
    expect(await screen.findByText(/„datenblatt.pdf“: Als Produktfoto sind nur JPG oder PNG erlaubt/)).toBeInTheDocument();
  });

  it("ohne Bearbeitungsrecht nur ansehen", async () => {
    mockFetch();
    render(<Items me={{ ...LEAD, permissions: ["erp.items.read"] }} initial={ITEM_ID} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Fotos" }));
    expect(await screen.findByText("Hauptfoto")).toBeInTheDocument();
    expect(screen.queryByLabelText(/Fotos hinzufügen/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Löschen" })).toBeNull();
  });
});

describe("Kartonetikett", () => {
  it("bietet das Kartonetikett für Artikel an, mit Hinweis", async () => {
    mockFetch();
    render(<LabelPanel items={[{ id: ITEM_ID, item_number: "0815", name1: "Röstkaffee" }]} />);
    const select = await screen.findByLabelText("Format");
    await screen.findByRole("option", { name: "Kartonetikett mit Foto, A6" });
    fireEvent.change(select, { target: { value: "carton-a6" } });
    expect(screen.getByText(/Artikel ohne Foto erhalten das Etikett ohne Bild/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PDF|Etikett/ }).getAttribute("href")).toContain("format=carton-a6");
  });

  it("nicht bei Chargenetiketten", async () => {
    mockFetch();
    render(<LabelPanel kind="batches" items={[{ id: "b1", item_number: "CH-1", name1: "Charge" }]} />);
    await screen.findByRole("option", { name: "A4-Bogen, 3 × 8" });
    expect(screen.queryByRole("option", { name: "Kartonetikett mit Foto, A6" })).toBeNull();
  });
});
