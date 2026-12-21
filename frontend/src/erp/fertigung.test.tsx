import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Batches } from "./Batches";
import { Production } from "./Production";
import type { BatchDetail, ProductionDetail } from "./types";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "leo.leitung",
  display_name: "Leo Leitung",
  roles: ["erp_lead"],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const LEAD = me([
  "erp.production.read",
  "erp.production.manage",
  "erp.production.report",
  "erp.batches.read",
  "erp.items.read",
]);
const AUDIT = me(["erp.production.read", "erp.batches.read"]);
const ID = "00000000-0000-0000-0000-0000000000fa";
const FE1 = "00000000-0000-0000-0000-0000000000fe";

const WH = [
  {
    id: "w1",
    site_id: "s",
    site: "Werkstatt",
    code: "PROD",
    name: "Produktion",
    kind: "production",
    is_active: true,
    bins: [
      {
        id: "b-prod",
        code: "STANDARD",
        name: null,
        is_default: true,
        is_active: true,
      },
    ],
  },
];

function order(patch: Partial<ProductionDetail> = {}): ProductionDetail {
  return {
    id: ID,
    order_number: "FA-2026-00001",
    item_id: "rk",
    item_number: "RK-100",
    item_name: "Röstkaffee Hausmischung",
    unit: "kg",
    quantity: "100",
    produced_quantity: "0",
    status: "released",
    status_label: "Freigegeben",
    priority: 2,
    start_date: null,
    due_date: "2026-12-31",
    version: 3,
    bom_id: "bom",
    bom_version: 1,
    scrap_quantity: "0",
    lot_managed: true,
    target_bin_id: "b-prod",
    target_bin: "PROD Produktion · STANDARD",
    material_warehouse_id: null,
    material_warehouse: null,
    note: null,
    cancel_reason: null,
    created_at: "2026-12-01T08:00:00Z",
    created_by: "Leo Leitung",
    released_at: "2026-12-01T09:00:00Z",
    released_by: "Leo Leitung",
    completed_at: null,
    completed_by: null,
    components: [
      {
        id: "c1",
        position: 1,
        item_id: "roh",
        item_number: "100010",
        item_name: "Rohkaffee Arabica",
        unit: "kg",
        lot_managed: true,
        stock_managed: true,
        per_unit: "1.2",
        scrap_percent: "0",
        planned_quantity: "120",
        consumed_quantity: "0",
        target_for_produced: "0",
        difference: "0",
        reserved: "120",
        open_need: "120",
        note: null,
        reservations: [
          {
            id: "r1",
            warehouse_id: "w0",
            warehouse: "ROH Rohwaren",
            bin_id: "b-a",
            bin: "A-01",
            batch_id: "bat1",
            batch_number: "RM-20261201-0001",
            quality_status: "released",
            best_before: null,
            quantity: "100",
          },
          {
            id: "r2",
            warehouse_id: "w0",
            warehouse: "ROH Rohwaren",
            bin_id: "b-s",
            bin: "STANDARD",
            batch_id: "bat2",
            batch_number: "RM-20261201-0002",
            quality_status: "released",
            best_before: null,
            quantity: "20",
          },
        ],
      },
    ],
    reports: [],
    shortages: [],
    closing: null,
    can_manage: true,
    can_report: true,
    can_overproduce: true,
    ...patch,
  };
}

type Call = { url: string; method: string; body?: Record<string, unknown> };

function mockApi(
  handle: (
    url: string,
    method: string,
    body?: Record<string, unknown>,
  ) => Response | undefined,
) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return (
      handle(url, method, body) ??
      (url.includes("/warehouses") ? json(WH) : json(order()))
    );
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Fertigungsaufträge", () => {
  it("zeigt die Liste mit Status und öffnet den Auftrag", async () => {
    mockApi((url) =>
      url.includes("/production-orders?")
        ? json({
            total: 1,
            orders: [
              {
                ...order(),
                status: "partial",
                status_label: "Teilfertig",
                produced_quantity: "50",
              },
            ],
          })
        : undefined,
    );
    render(<Production me={LEAD} onOpen={() => {}} />);
    expect(
      await screen.findByRole("button", { name: "FA-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Teilfertig")).toBeInTheDocument();
    expect(screen.getByText("50 / 100 kg")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "+ Neuer Fertigungsauftrag" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "FA-2026-00001" }));
    expect(
      await screen.findByRole("heading", {
        name: "Fertigungsauftrag FA-2026-00001",
      }),
    ).toBeInTheDocument();
    // Reservierungen je Charge
    expect(
      screen.getByRole("button", { name: "RM-20261201-0001" }),
    ).toBeInTheDocument();
  });

  it("legt einen Auftrag ohne Stückliste an und zeigt ihn so an (0.7.0)", async () => {
    const LF = {
      id: "lf",
      item_number: "LF-4711",
      name1: "Montage Gehäuse",
      name2: null,
      item_type: "manufactured",
      unit: "Stk",
    };
    const calls = mockApi((url, method) => {
      if (url.includes("/items?")) return json({ total: 1, items: [LF] });
      if (url.includes("/production-orders?"))
        return json({ total: 0, orders: [] });
      if (method === "POST" && url.endsWith("/production-orders"))
        return json(order({ id: ID, bom_id: null, bom_version: null }), 201);
      if (url.includes("/production-orders/"))
        return json(order({ bom_id: null, bom_version: null, components: [] }));
      return undefined;
    });
    render(<Production me={LEAD} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "+ Neuer Fertigungsauftrag" }),
    );
    fireEvent.change(screen.getByLabelText(/^Artikel/), {
      target: { value: "LF" },
    });
    fireEvent.click(await screen.findByRole("button", { name: /LF-4711/ }));
    fireEvent.change(screen.getByLabelText(/Sollmenge/), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByLabelText("ohne Stückliste fertigen"));
    expect(
      screen.getByText(/keine Materialliste; gebucht wird nur die Fertigmeldung/),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Auftrag anlegen" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST")).toBe(true),
    );
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toMatchObject({ item_id: "lf", without_bom: true });
    expect(await screen.findByText("ohne Stückliste")).toBeInTheDocument();
  });

  it("Revision sieht keine Aktionen", async () => {
    mockApi((url) =>
      url.includes("/production-orders/")
        ? json(
            order({
              can_manage: false,
              can_report: false,
              can_overproduce: false,
            }),
          )
        : url.includes("/production-orders?")
          ? json({ total: 0, orders: [] })
          : undefined,
    );
    render(<Production me={AUDIT} initial={ID} onOpen={() => {}} />);
    await screen.findByRole("heading", {
      name: "Fertigungsauftrag FA-2026-00001",
    });
    expect(screen.queryByRole("button", { name: "Rückmelden" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Stornieren" })).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Reservierung .* ändern/ }),
    ).toBeNull();
  });

  it("Freigabe mit Fehlmenge zeigt die Fehlmengen und gibt erst ausdrücklich frei", async () => {
    let forced = false;
    const calls = mockApi((url, method, body) => {
      if (url.endsWith("/release") && method === "POST") {
        if (!body?.allow_shortage)
          return json(
            {
              detail: {
                message:
                  "Nicht genug freies Material – Freigabe nur ausdrücklich trotz Fehlmenge.",
                shortages: [
                  {
                    item_number: "100010",
                    name1: "Rohkaffee Arabica",
                    needed: "120",
                    reserved: "30",
                    missing: "90",
                  },
                ],
              },
            },
            409,
          );
        forced = true;
        return json(order({ status: "released", status_label: "Freigegeben" }));
      }
      if (url.includes(`/production-orders/${ID}`) && method === "GET")
        return json(
          order({ status: "planned", status_label: "Geplant", version: 2 }),
        );
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Freigeben und reservieren" }),
    );
    expect(await screen.findByText(/es fehlen 90/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("trotz Fehlmenge");
    fireEvent.click(
      screen.getByRole("button", { name: "Trotz Fehlmenge freigeben" }),
    );
    await waitFor(() => expect(forced).toBe(true));
    const last = calls.filter((c) => c.url.endsWith("/release")).at(-1);
    expect(last?.body).toMatchObject({ version: 2, allow_shortage: true });
  });

  it("Rückmeldung bucht den vorgeschlagenen Verbrauch je Charge mit Schlüssel gegen Doppelbuchung", async () => {
    const calls = mockApi((url, method) => {
      if (url.includes("/report-proposal"))
        return json([
          {
            component_id: "c1",
            missing: "0",
            rows: [
              {
                bin_id: "b-a",
                bin: "A-01",
                warehouse: "ROH Rohwaren",
                batch_id: "bat1",
                batch_number: "RM-20261201-0001",
                quantity: "60",
                reserved: "100",
              },
            ],
          },
        ]);
      if (url.endsWith("/reports") && method === "POST")
        return json(
          order({
            status: "partial",
            status_label: "Teilfertig",
            produced_quantity: "50",
            version: 4,
          }),
          201,
        );
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Rückmelden" }));
    const qty = screen.getByLabelText("Gutmenge (kg)");
    expect(qty).toHaveValue("100");
    fireEvent.change(qty, { target: { value: "50" } });
    const used = await screen.findByLabelText(
      "Verbrauch 100010 ROH Rohwaren · A-01 · RM-20261201-0001",
    );
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.includes("report-proposal?quantity=50")),
      ).toBe(true),
    );
    await waitFor(() => expect(used).toHaveValue("60"));
    fireEvent.change(used, { target: { value: "61,5" } });
    expect(screen.getByLabelText(/abschließen/)).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Rückmeldung buchen" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.endsWith("/reports") && c.method === "POST"),
      ).toBe(true),
    );
    const post = calls.find((c) => c.url.endsWith("/reports"))?.body as Record<
      string,
      unknown
    >;
    expect(post).toMatchObject({
      version: 3,
      quantity: "50",
      bin_id: "b-prod",
      finish: false,
      consumptions: [
        {
          component_id: "c1",
          bin_id: "b-a",
          batch_id: "bat1",
          quantity: "61.5",
        },
      ],
    });
    expect(typeof post.idempotency_key).toBe("string");
    expect(await screen.findByText(/^Rückmeldung gebucht/)).toBeInTheDocument();
  });

  it("Rückmeldung: Arbeitsgruppe vorbelegt, je Rückmeldung änderbar und Pflicht (0.8.0, Nr. 89)", async () => {
    const groups = [
      { id: "g1", name: "Rösterei", cost_center: "0815", is_active: true, items: 0, production_orders: 1 },
      { id: "g2", name: "Verpackung", cost_center: "0816", is_active: true, items: 0, production_orders: 0 },
      { id: "g3", name: "Alt", cost_center: "0001", is_active: false, items: 0, production_orders: 0 },
    ];
    let current = order({ work_group_id: "g1", work_group: "Rösterei (Kostenstelle 0815)" });
    const calls = mockApi((url, method) => {
      if (url.endsWith("/work-groups")) return json(groups);
      if (url.includes("/report-proposal")) return json([]);
      if (url.endsWith("/reports") && method === "POST")
        return json(order({ status: "partial", status_label: "Teilfertig", version: 4 }), 201);
      if (url.includes(`/production-orders/${ID}`)) return json(current);
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Rückmelden" }));
    const group = await screen.findByLabelText(/^Arbeitsgruppe/);
    await waitFor(() => expect(group).toHaveValue("g1"));
    // inaktive Gruppen werden nicht angeboten
    expect(within(group).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "– bitte wählen –",
      "Rösterei (Kostenstelle 0815)",
      "Verpackung (Kostenstelle 0816)",
    ]);
    fireEvent.change(group, { target: { value: "g2" } });
    fireEvent.click(screen.getByRole("button", { name: "Rückmeldung buchen" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/reports") && c.method === "POST")).toBe(true),
    );
    expect(calls.find((c) => c.url.endsWith("/reports"))?.body).toMatchObject({ work_group_id: "g2" });

    // Auftrag ohne Arbeitsgruppe: ohne Auswahl wird nicht gebucht
    cleanup();
    vi.restoreAllMocks();
    current = order();
    const calls2 = mockApi((url) => {
      if (url.endsWith("/work-groups")) return json(groups);
      if (url.includes("/report-proposal")) return json([]);
      if (url.includes(`/production-orders/${ID}`)) return json(current);
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Rückmelden" }));
    const empty = await screen.findByLabelText(/^Arbeitsgruppe/);
    expect(empty).toHaveValue("");
    fireEvent.submit(empty.closest("form")!);
    expect(await screen.findByText("Bitte die Arbeitsgruppe dieser Rückmeldung wählen.")).toBeInTheDocument();
    expect(calls2.some((c) => c.url.endsWith("/reports") && c.method === "POST")).toBe(false);
  });

  it("zeigt die Arbeitsgruppe je Rückmeldung in der Liste (0.8.0, Nr. 89)", async () => {
    const report = {
      id: "rep1",
      doc_number: "LB-2026-00050",
      booking_date: "2026-12-01",
      quantity: "5",
      scrap_quantity: "0",
      batch_id: null,
      batch_number: null,
      bin: "STANDARD",
      note: null,
      reported_at: "2026-12-01T10:00:00Z",
      reported_by: "Lisa Lager",
      reversed: false,
      reversal_doc: null,
      can_reverse: false,
      consumptions: [],
      work_group_id: "g2",
      work_group: "Verpackung (Kostenstelle 0816)",
    };
    mockApi((url) =>
      url.includes(`/production-orders/${ID}`)
        ? json(order({ status: "partial", reports: [report] }))
        : undefined,
    );
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    const row = (await screen.findByText("LB-2026-00050")).closest("tr") as HTMLElement;
    expect(within(row).getByText("Verpackung (Kostenstelle 0816)")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Arbeitsgruppe" })).toBeInTheDocument();
  });

  it("Rückmeldungen werden im Auftrag storniert", async () => {
    const report = {
      id: "rep1",
      doc_number: "LB-2026-00042",
      booking_date: "2026-12-01",
      quantity: "50",
      scrap_quantity: "0",
      batch_id: "fe1",
      batch_number: "FE-20261201-0001",
      bin: "STANDARD",
      note: null,
      reported_at: "2026-12-01T10:00:00Z",
      reported_by: "Lisa Lager",
      reversed: false,
      reversal_doc: null,
      can_reverse: true,
      consumptions: [
        {
          item_number: "100010",
          item_name: "Rohkaffee",
          unit: "kg",
          batch_number: "RM-20261201-0001",
          batch_id: "bat1",
          bin: "A-01",
          quantity: "60",
        },
      ],
    };
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const calls = mockApi((url, method) => {
      if (url.endsWith("/reverse") && method === "POST")
        return json(
          order({
            reports: [
              {
                ...report,
                reversed: true,
                reversal_doc: "LB-2026-00043",
                can_reverse: false,
              },
            ],
          }),
        );
      if (url.includes(`/production-orders/${ID}`))
        return json(order({ status: "partial", reports: [report] }));
      return undefined;
    });
    const onOpen = vi.fn();
    render(<Production me={LEAD} initial={ID} onOpen={onOpen} />);
    const row = (await screen.findByText("LB-2026-00042")).closest(
      "tr",
    ) as HTMLElement;
    fireEvent.click(
      within(row).getByRole("button", { name: "FE-20261201-0001" }),
    );
    expect(onOpen).toHaveBeenCalledWith("batches", "fe1");
    fireEvent.click(within(row).getByRole("button", { name: "Stornieren" }));
    expect(
      await screen.findByText(/storniert \(LB-2026-00043\)/),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/reverse"))?.body).toEqual({
      version: 3,
    });
  });
});

describe("Charge: Herkunft und Verwendung", () => {
  it("zeigt Vorgänger und Folgechargen mit Fertigungsauftrag", async () => {
    const batch = {
      id: FE1,
      batch_number: "FE-20261201-0002",
      item_id: "rk",
      item_number: "RK-100",
      item_name: "Röstkaffee",
      unit: "kg",
      batch_type: "Allgemeine Fertigungscharge",
      batch_type_prefix: "FE",
      batch_type_id: "t",
      supplier_batch_number: null,
      supplier: null,
      supplier_id: null,
      origin_country: null,
      received_on: null,
      produced_on: "2026-12-01",
      best_before: "2027-05-30",
      quality_status: "released",
      quality_label: "Freigegeben",
      is_legacy: false,
      stock: "50",
      stock_state: "available",
      stock_label: "Verfügbar",
      initial_quantity: "50",
      note: null,
      version: 1,
      goods_receipt_id: null,
      goods_receipt_number: null,
      order_number: null,
      created_at: "2026-12-01T10:00:00Z",
      created_by: "Lisa Lager",
      best_before_required: false,
      stocks: [],
      movements: [],
      events: [],
      documents: [],
      reserved: "0",
      parents: [
        {
          batch_id: "bat1",
          batch_number: "RM-20261201-0001",
          item_number: "100010",
          item_name: "Rohkaffee",
          quantity: "40",
          unit: "kg",
          order_id: ID,
          order_number: "FA-2026-00001",
          reversed: false,
        },
        {
          batch_id: "bat2",
          batch_number: "RM-20261201-0002",
          item_number: "100010",
          item_name: "Rohkaffee",
          quantity: "20",
          unit: "kg",
          order_id: ID,
          order_number: "FA-2026-00001",
          reversed: false,
        },
      ],
      children: [],
      can_edit: false,
      can_release: false,
      can_block: false,
    } as unknown as BatchDetail;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes(`/batches/${FE1}`)) return json(batch);
      return json([]);
    });
    const onOpen = vi.fn();
    render(<Batches me={AUDIT} initial={FE1} onOpen={onOpen} />);
    fireEvent.click(
      await screen.findByRole("tab", { name: "Herkunft & Verwendung (2)" }),
    );
    expect(screen.getByText("RM-20261201-0002")).toBeInTheDocument();
    expect(
      screen.getByText("Noch nicht in einer Fertigung verwendet."),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getAllByRole("button", { name: "FA-2026-00001" })[0],
    );
    expect(onOpen).toHaveBeenCalledWith("production", ID);
  });
});

describe("Fertigungsauftrag: Druck und Unterstufen", () => {
  it("druckt als PDF, legt Unterstufen an und verlinkt sie", async () => {
    const child = {
      id: "00000000-0000-0000-0000-0000000000c1",
      order_number: "FA-2026-00002",
      item_number: "RK-100",
      item_name: "Röstkaffee",
      quantity: "30",
      produced_quantity: "0",
      status: "planned" as const,
      status_label: "Geplant",
    };
    const calls = mockApi((url, method) => {
      if (url.endsWith("/children") && method === "POST")
        return json(
          order({
            status: "draft",
            children: [child],
            created_children: ["FA-2026-00002"],
            can_create_children: true,
          }),
        );
      if (url.includes(`/production-orders/${ID}`))
        return json(order({ status: "draft", can_create_children: true }));
      return undefined;
    });
    const onOpen = vi.fn();
    render(<Production me={LEAD} initial={ID} onOpen={onOpen} />);
    const pdf = await screen.findByRole("link", { name: "Drucken (PDF)" });
    expect(pdf).toHaveAttribute(
      "href",
      `/api/erp/v1/production-orders/${ID}/pdf`,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Unterstufen anlegen" }),
    );
    expect(
      await screen.findByText(/Unterstufen angelegt: FA-2026-00002/),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/children"))?.body).toEqual({
      version: 3,
    });
    fireEvent.click(screen.getByRole("button", { name: "FA-2026-00002" }));
    expect(onOpen).toHaveBeenCalledWith("production", child.id);
  });

  it("öffnet einen Auftrag über den QR-Code (Nummer)", async () => {
    const calls = mockApi((url) =>
      url.includes("/by-number") ? json(order()) : undefined,
    );
    render(
      <Production me={LEAD} initial="number:FA-2026-00001" onOpen={() => {}} />,
    );
    expect(
      await screen.findByRole("heading", {
        name: "Fertigungsauftrag FA-2026-00001",
      }),
    ).toBeInTheDocument();
    expect(
      calls.some((c) => c.url.includes("by-number?number=FA-2026-00001")),
    ).toBe(true);
  });
});

describe("Röstung (0.33.0)", () => {
  const ROASTERS = [
    {
      id: "m1",
      name: "Röster 1",
      kind: "roaster",
      capacity_kg: "25",
      is_active: true,
    },
    {
      id: "m2",
      name: "Röster 2",
      kind: "roaster",
      capacity_kg: "25",
      is_active: true,
    },
  ];
  const roastOrder = () =>
    order({
      production_kind: "roasting",
      roast_loss_target: "16",
      planned_roasts: 2,
      roast_summary: {
        count: 0,
        input_kg: "0",
        output_kg: "0",
        loss_kg: "0",
        loss_percent: null,
      },
    });

  it("Röstmeldung berechnet den Einbrand live und bucht Röster und Röstzeit", async () => {
    const calls = mockApi((url, method) => {
      if (url.includes("/machines")) return json(ROASTERS);
      if (url.includes("/report-proposal"))
        return json([
          {
            component_id: "c1",
            missing: "0",
            rows: [
              {
                bin_id: "b-a",
                bin: "A-01",
                warehouse: "ROH Rohwaren",
                batch_id: "bat1",
                batch_number: "RM-20261201-0001",
                quantity: "25",
                reserved: "100",
              },
            ],
          },
        ]);
      if (url.endsWith("/reports") && method === "POST")
        return json(roastOrder(), 201);
      if (url.includes(`/production-orders/${ID}`)) return json(roastOrder());
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText(/Röstauftrag · Röstvorgänge gebucht/),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Rückmelden" }));
    expect(
      await screen.findByRole("heading", { name: "Röstmeldung" }),
    ).toBeInTheDocument();
    // Einsatz vorbelegt: min(Kapazität 25, offener Bedarf 120) → Vorschlag für 25 / 1,2 kg
    await waitFor(() =>
      expect(screen.getByLabelText(/Rohkaffee-Einsatz/)).toHaveValue("25"),
    );
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.includes("report-proposal?quantity=20.833333")),
      ).toBe(true),
    );
    fireEvent.change(screen.getByLabelText("Röster"), {
      target: { value: "m2" },
    });
    fireEvent.change(screen.getByLabelText("Röstkaffee gewogen (kg)"), {
      target: { value: "21" },
    });
    expect(await screen.findByText(/= 16 %/)).toBeInTheDocument();
    // 19 kg = 24 % → Warnung, Buchen bleibt möglich
    fireEvent.change(screen.getByLabelText("Röstkaffee gewogen (kg)"), {
      target: { value: "19" },
    });
    expect(
      await screen.findByText(/weicht vom Richtwert ab/),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Röstzeit"), {
      target: { value: "2026-11-28T09:15" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Rückmeldung buchen" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.endsWith("/reports") && c.method === "POST"),
      ).toBe(true),
    );
    expect(calls.find((c) => c.url.endsWith("/reports"))?.body).toMatchObject({
      quantity: "19",
      machine_id: "m2",
      roasted_at: "2026-11-28T09:15",
      consumptions: [{ component_id: "c1", batch_id: "bat1", quantity: "25" }],
    });
  });

  it("Arbeitsgruppe: Vorschlag anzeigen, vor der Freigabe per Auswahl ändern (Nr. 65)", async () => {
    const groups = [
      {
        id: "g1",
        name: "Rösterei",
        cost_center: "0815",
        is_active: true,
        items: 1,
        production_orders: 1,
      },
      {
        id: "g2",
        name: "Verpackung",
        cost_center: null,
        is_active: true,
        items: 0,
        production_orders: 0,
      },
      {
        id: "g3",
        name: "Alt",
        cost_center: null,
        is_active: false,
        items: 0,
        production_orders: 0,
      },
    ];
    const draft = order({
      status: "draft",
      status_label: "Entwurf",
      work_group_id: "g1",
      work_group: "Rösterei (Kostenstelle 0815)",
    });
    const calls = mockApi((url, method) => {
      if (url.includes("/work-groups")) return json(groups);
      if (url.includes(`/production-orders/${ID}`) && method === "PUT")
        return json({
          ...draft,
          work_group_id: "g2",
          work_group: "Verpackung",
        });
      if (url.includes(`/production-orders/${ID}`)) return json(draft);
      return undefined;
    });
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText("Rösterei (Kostenstelle 0815)"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Bearbeiten" }));
    const select = await screen.findByLabelText(/Arbeitsgruppe/);
    await waitFor(() => expect(select).toHaveValue("g1"));
    // deaktivierte Gruppen stehen nicht zur Auswahl
    expect(screen.queryByRole("option", { name: /Alt/ })).toBeNull();
    fireEvent.change(select, { target: { value: "g2" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
        work_group_id: "g2",
      }),
    );
  });

  it("nach der Freigabe ist die Arbeitsgruppe nur noch sichtbar", async () => {
    mockApi((url) =>
      url.includes(`/production-orders/${ID}`)
        ? json(
            order({
              work_group_id: "g1",
              work_group: "Rösterei (Kostenstelle 0815)",
            }),
          )
        : undefined,
    );
    render(<Production me={LEAD} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText("Rösterei (Kostenstelle 0815)"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bearbeiten" })).toBeNull();
    expect(screen.queryByLabelText(/Arbeitsgruppe/)).toBeNull();
  });
});
