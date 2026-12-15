import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Batches } from "./Batches";
import { Booking } from "./Booking";
import { Receipts } from "./Purchase";
import type { BatchDetail, BatchSuggestion, OrderDetail } from "./types";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "lisa.lager",
  display_name: "Lisa Lager",
  roles: ["erp_storekeeper"],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const STORE = me([
  "erp.items.read",
  "erp.stock.read",
  "erp.stock.post",
  "erp.stock.correct",
  "erp.batches.read",
  "erp.batches.create",
  "erp.batches.edit",
  "erp.batches.release",
  "erp.batches.block",
  "erp.purchase.read",
  "erp.purchase.receive",
]);
const ID = "00000000-0000-0000-0000-00000000ba01";

const ITEM = {
  id: "i1",
  item_number: "100010",
  name1: "Rohkaffee Arabica",
  name2: null,
  item_type: "purchased",
  unit: "kg",
  pack_quantity: "60",
  pack_unit: "Sack",
  barcode: null,
  group: null,
  is_passive: false,
  passive_since: null,
  passive_now: false,
  lot_managed: true,
  batch_numbering: "auto",
  best_before_required: false,
};
const WH = [
  {
    id: "w1",
    site_id: "s",
    site: "Werkstatt",
    code: "ROH",
    name: "Rohwaren",
    kind: "normal",
    is_active: true,
    bins: [
      {
        id: "b1",
        code: "STANDARD",
        name: null,
        is_default: true,
        is_active: true,
      },
    ],
  },
];
const REASONS = [
  { id: "r-in", name: "Wareneingang", direction: "in", is_active: true },
  { id: "r-out", name: "Verbrauch", direction: "out", is_active: true },
];
const suggestion = (over: Partial<BatchSuggestion> = {}): BatchSuggestion => ({
  batch_id: "bt1",
  batch_number: "RM-20261127-0001",
  supplier_batch_number: "BRA-47281",
  quality_status: "released",
  quality_label: "Freigegeben",
  received_on: "2026-11-27",
  best_before: null,
  warehouse_id: "w1",
  warehouse: "ROH Rohwaren",
  bin_id: "b1",
  bin: "STANDARD",
  quantity: "690",
  usable: true,
  ...over,
});
const movement = (batch_id: string, batch_number: string) => ({
  id: "m1",
  doc_number: "LB-2026-00009",
  movement_type: "issue",
  type_label: "Auslagern",
  reason: "Verbrauch",
  reference: null,
  note: null,
  booking_date: "2026-11-27",
  posted_at: "2026-11-27T08:00:00Z",
  posted_by: "Lisa",
  reversed_by: null,
  reverses: null,
  can_reverse: true,
  lines: [
    {
      item_id: "i1",
      item_number: "100010",
      item_name: "Rohkaffee Arabica",
      unit: "kg",
      warehouse_id: "w1",
      warehouse: "ROH Rohwaren",
      bin: "STANDARD",
      quantity: "-10",
      entered: null,
      batch_id,
      batch_number,
    },
  ],
});

function mockApi(
  handler: (url: string, init?: RequestInit) => Response | undefined,
) {
  const calls: {
    url: string;
    method: string;
    body: Record<string, unknown> | undefined;
  }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({
      url,
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    return handler(url, init) ?? json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Buchen mit Charge", () => {
  it("Auslagern: schlägt die freigegebene Charge vor, gesperrte sind nicht wählbar", async () => {
    const calls = mockApi((url, init) => {
      if (url.endsWith("/stock/movements") && init?.method === "POST")
        return json(movement("bt1", "RM-20261127-0001"), 201);
      if (url.endsWith("/warehouses")) return json(WH);
      if (url.endsWith("/stock/reasons")) return json(REASONS);
      if (url.includes("/stock/items/"))
        return json([
          {
            warehouse_id: "w1",
            warehouse: "ROH Rohwaren",
            kind: "normal",
            bin_id: "b1",
            bin: "STANDARD",
            quantity: "700",
          },
        ]);
      if (url.includes("/batches-suggest"))
        return json([
          suggestion(),
          suggestion({
            batch_id: "bt2",
            batch_number: "RM-20261127-0002",
            quality_status: "quarantine",
            quality_label: "In Quarantäne",
            quantity: "10",
            usable: false,
          }),
        ]);
      return json({ total: 1, items: [ITEM] });
    });
    render(<Booking me={STORE} initial="issue" />);
    fireEvent.change(screen.getByLabelText("Artikel"), {
      target: { value: "100010" },
    });
    fireEvent.click(await screen.findByRole("button", { name: /100010/ }));
    await screen.findByRole("option", { name: /STANDARD/ });
    fireEvent.change(screen.getByLabelText("Aus Lagerplatz"), {
      target: { value: "b1" },
    });
    const select = await screen.findByLabelText("Charge");
    await waitFor(() => expect(select).toHaveValue("bt1"));
    expect(
      screen.getByRole("option", { name: /RM-20261127-0002.*In Quarantäne/ }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Menge"), {
      target: { value: "10" },
    });
    fireEvent.change(screen.getByLabelText("Grund"), {
      target: { value: "r-out" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
    expect(await screen.findByText("RM-20261127-0001")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Jetzt buchen" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST")).toBe(true),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
      kind: "issue",
      batch_id: "bt1",
    });
  });

  it("Anfangsbestand: Altbestand ohne Lieferantencharge legt eine neue Charge an", async () => {
    const calls = mockApi((url, init) => {
      if (url.endsWith("/stock/movements") && init?.method === "POST")
        return json(movement("bt9", "RM-20261127-0009"), 201);
      if (url.endsWith("/warehouses")) return json(WH);
      if (url.endsWith("/stock/reasons")) return json(REASONS);
      if (url.includes("/stock/items/") || url.includes("/batches-suggest"))
        return json([]);
      return json({ total: 1, items: [ITEM] });
    });
    render(<Booking me={STORE} initial="initial" />);
    fireEvent.change(screen.getByLabelText("Artikel"), {
      target: { value: "100010" },
    });
    fireEvent.click(await screen.findByRole("button", { name: /100010/ }));
    await screen.findByRole("option", { name: /STANDARD/ });
    fireEvent.change(screen.getByLabelText("In Lagerplatz"), {
      target: { value: "b1" },
    });
    fireEvent.click(
      screen.getByLabelText("Altbestand – Lieferantencharge unbekannt"),
    );
    expect(
      screen.queryByLabelText(/Lieferantencharge/, {
        selector: "input#bk-sbatch",
      }),
    ).toBeNull();
    fireEvent.change(screen.getByLabelText("Ursprungsland", { exact: false }), {
      target: { value: "Brasilien" },
    });
    fireEvent.change(screen.getByLabelText("Menge"), {
      target: { value: "120" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
    expect(
      await screen.findByText(/Altbestand, Lieferantencharge unbekannt/),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Jetzt buchen" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST")).toBe(true),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
      kind: "initial",
      new_batch: {
        legacy: true,
        supplier_batch_number: null,
        origin_country: "Brasilien",
      },
    });
    expect(await screen.findByText("RM-20261127-0009")).toBeInTheDocument();
  });
});

describe("Wareneingang mit Chargen", () => {
  const order: OrderDetail = {
    id: "00000000-0000-0000-0000-00000000ee01",
    order_number: "BE-2026-00003",
    order_date: "2026-11-27",
    partner_id: "s1",
    partner: "L-0001 Kaffeehandel Muster GmbH",
    status: "ordered",
    status_label: "Bestellt",
    mail_status: "none",
    mail_at: null,
    pdf_count: 0,
    items: "100010 Rohkaffee Arabica",
    next_expected: "2026-12-01",
    supplier_address: "Kaffeehandel Muster GmbH",
    supplier_email: null,
    current_email: null,
    delivery_address: null,
    payment_terms: null,
    shipping_terms: null,
    payment_method: null,
    note: null,
    lines: [
      {
        id: "ol1",
        position: 1,
        item: {
          id: "i1",
          item_number: "100010",
          name1: "Rohkaffee Arabica",
          name2: null,
          unit: "kg",
          lot_managed: true,
          batch_numbering: "auto",
          pack_quantity: "60",
        },
        supplier_item_number: null,
        quantity: "690",
        received: "0",
        cancelled: "0",
        open: "690",
        unit: "kg",
        unit_price: "6.8",
        per_quantity: "1",
        currency: "EUR",
        tax_mode: "net",
        tax_rate: "7",
        expected_date: "2026-12-01",
      },
    ],
    events: [],
    receipts: [],
    can_send: true,
    can_receive: true,
    can_cancel: true,
    can_edit_dates: true,
  };

  it("erfasst Gebinde × Menge je Gebinde und sendet die Chargen", async () => {
    const calls = mockApi((url, init) => {
      if (url.includes("/receipts") && init?.method === "POST")
        return json(
          {
            id: "r1",
            receipt_number: "WE-2026-00001",
            order_id: order.id,
            order_number: order.order_number,
            delivery_date: "2026-11-27",
            delivery_note: "LS-4711",
            movement_number: "LB-2026-00010",
            posted_at: "2026-11-27T09:00:00Z",
            posted_by: "Lisa",
            reversed_at: null,
            can_reverse: true,
            documents: [],
            lines: [
              {
                order_line_id: "ol1",
                position: 1,
                item_number: "100010",
                quantity: "690",
                unit: "kg",
                warehouse: "ROH Rohwaren",
                bin: "STANDARD",
                batch_id: "bt1",
                batch_number: "RM-20261127-0001",
                supplier_batch_number: "BRA-47281",
                quality_status: "quarantine",
              },
            ],
          },
          201,
        );
      if (url.endsWith("/batches/release"))
        return json({ released: ["RM-20261127-0001"], skipped: [] });
      if (url.includes("/orders?state=open"))
        return json([{ ...order, status: "ordered" }]);
      if (url.endsWith(`/orders/${order.id}`)) return json(order);
      if (url.endsWith("/warehouses")) return json(WH);
      return json([]);
    });
    render(<Receipts me={STORE} initial={order.id} onOpen={() => {}} />);
    const packs = await screen.findByLabelText(
      "Anzahl Gebinde Pos. 1 Charge 1",
    );
    expect(
      screen.getByLabelText("Menge je Gebinde Pos. 1 Charge 1"),
    ).toHaveValue("60");
    fireEvent.change(packs, { target: { value: "10" } });
    fireEvent.change(
      screen.getByLabelText("Menge je Gebinde Pos. 1 Charge 1"),
      { target: { value: "69" } },
    );
    fireEvent.change(
      screen.getByLabelText("Lieferantencharge Pos. 1 Charge 1"),
      { target: { value: "BRA-47281" } },
    );
    expect(screen.getByLabelText("Eingegangene Menge Position 1")).toHaveValue(
      "690",
    );
    fireEvent.change(screen.getByLabelText("Lieferscheinnummer"), {
      target: { value: "LS-4711" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Wareneingang buchen" }),
    );
    expect(await screen.findByText("RM-20261127-0001")).toBeInTheDocument();
    const post = calls.find(
      (c) => c.url.includes("/receipts") && c.method === "POST",
    )?.body as {
      lines: { quantity?: string; batches: Record<string, unknown>[] }[];
    };
    expect(post.lines[0].quantity).toBeUndefined();
    expect(post.lines[0].batches).toEqual([
      expect.objectContaining({
        supplier_batch_number: "BRA-47281",
        packages: 10,
        per_package: "69",
        quantity: null,
      }),
    ]);
    fireEvent.click(
      screen.getByRole("button", { name: "Geprüft – Chargen freigeben" }),
    );
    expect(await screen.findByText(/Chargen freigegeben/)).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/batches/release"))?.body).toEqual(
      { batch_ids: ["bt1"] },
    );
  });

  it("zeigt Bestellentwürfe nicht als offene Bestellung", async () => {
    mockApi((url) => {
      if (url.includes("/orders?state=open"))
        return json([
          {
            ...order,
            id: "d1",
            order_number: "BE-2026-00099",
            status: "draft",
          },
          { ...order, status: "ordered" },
        ]);
      if (url.endsWith("/warehouses")) return json(WH);
      return json([]);
    });
    render(<Receipts me={STORE} onOpen={() => {}} />);
    expect(
      await screen.findByRole("option", { name: /BE-2026-00003/ }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /BE-2026-00099/ })).toBeNull();
  });
});

describe("Chargenverwaltung", () => {
  const detail = (over: Partial<BatchDetail> = {}): BatchDetail => ({
    id: ID,
    batch_number: "RM-20261127-0001",
    supplier_batch_number: "BRA-47281",
    item_id: "i1",
    item_number: "100010",
    item_name: "Rohkaffee Arabica",
    unit: "kg",
    batch_type: "Rohmaterialcharge",
    batch_type_prefix: "RM",
    supplier: "L-0001 Kaffeehandel Muster GmbH",
    origin_country: "Brasilien",
    received_on: "2026-11-27",
    produced_on: null,
    best_before: null,
    quality_status: "quarantine",
    quality_label: "In Quarantäne",
    stock: "690",
    stock_state: "available",
    stock_label: "Verfügbar",
    is_legacy: false,
    batch_type_id: "t1",
    supplier_id: "s1",
    initial_quantity: "690",
    note: null,
    version: 1,
    goods_receipt_id: "r1",
    goods_receipt_number: "WE-2026-00001",
    order_number: "BE-2026-00003",
    created_at: "2026-11-27T09:00:00Z",
    created_by: "Lisa Lager",
    best_before_required: false,
    stocks: [
      {
        warehouse_id: "w1",
        warehouse: "ROH Rohwaren",
        warehouse_kind: "normal",
        bin_id: "b1",
        bin: "STANDARD",
        quantity: "690",
      },
    ],
    movements: [],
    events: [
      {
        kind: "created",
        created_at: "2026-11-27T09:00:00Z",
        created_by: "Lisa Lager",
        from_status: null,
        to_status: "quarantine",
        changes: null,
        reason: null,
      },
    ],
    documents: [],
    can_edit: true,
    can_release: true,
    can_block: true,
    ...over,
  });

  it("listet Chargen und öffnet die Detailansicht mit Freigabe nach Prüfung", async () => {
    const calls = mockApi((url, init) => {
      if (url.includes(`/batches/${ID}/status`) && init?.method === "POST")
        return json(
          detail({
            quality_status: "released",
            quality_label: "Freigegeben",
            can_release: false,
          }),
        );
      if (url.endsWith(`/batches/${ID}`)) return json(detail());
      if (url.includes("/batches?"))
        return json({ total: 1, batches: [detail()] });
      return json([]);
    });
    render(<Batches me={STORE} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "RM-20261127-0001" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Charge RM-20261127-0001" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/In Quarantäne: Die Charge ist gesperrt/),
    ).toBeInTheDocument();
    expect(
      screen.getByText("WE-2026-00001", { exact: false }),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Geprüft – freigeben" }),
    );
    expect(await screen.findByText("Status: Freigegeben.")).toBeInTheDocument();
    expect(calls.find((c) => c.url.includes("/status"))?.body).toEqual({
      status: "released",
      reason: null,
    });
  });

  it("Sperren fragt nach dem Grund; ohne Grund passiert nichts", async () => {
    const calls = mockApi((url) =>
      url.endsWith(`/batches/${ID}`)
        ? json(
            detail({
              quality_status: "released",
              quality_label: "Freigegeben",
            }),
          )
        : undefined,
    );
    const prompt = vi.spyOn(window, "prompt").mockReturnValue("");
    render(<Batches me={STORE} initial={ID} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Sperren" }));
    expect(prompt).toHaveBeenCalled();
    expect(calls.some((c) => c.url.includes("/status"))).toBe(false);
  });

  it("Lesende ohne Rechte sehen keine Statusknöpfe", async () => {
    mockApi((url) =>
      url.endsWith(`/batches/${ID}`)
        ? json(
            detail({ can_edit: false, can_release: false, can_block: false }),
          )
        : undefined,
    );
    render(
      <Batches me={me(["erp.batches.read"])} initial={ID} onOpen={() => {}} />,
    );
    await screen.findByRole("heading", { name: "Charge RM-20261127-0001" });
    expect(screen.queryByRole("button", { name: /freigeben/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Sperren" })).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Stammdaten ändern" }),
    ).toBeNull();
  });
});
