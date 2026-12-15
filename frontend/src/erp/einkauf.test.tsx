import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { ItemSuppliers } from "./ItemSuppliers";
import { Orders, Proposals, Receipts } from "./Purchase";
import type { ItemDetail, OrderDetail, Proposal } from "./types";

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
  "erp.purchase.read",
  "erp.purchase.approve",
  "erp.purchase.send",
  "erp.purchase.receive",
  "erp.purchase.conditions",
]);

const proposal = (over: Partial<Proposal> = {}): Proposal => ({
  id: "p1",
  status: "open",
  item: {
    id: "i1",
    item_number: "400010",
    name1: "Schraube M6",
    name2: null,
    unit: "Stk",
  },
  stock: "8",
  on_order: "0",
  effective: "8",
  min_stock: "10",
  target_stock: "25",
  quantity: "17",
  partner_id: "s1",
  partner: "70001 Muster Schrauben GmbH",
  manual_partner_id: null,
  candidates: [
    {
      partner_id: "s1",
      partner: "70001 Muster Schrauben GmbH",
      preferred: false,
      lead_time_days: 3,
    },
  ],
  lead_time_days: 3,
  expected_date: "2026-12-02",
  price: {
    unit_price: "1.5",
    per_quantity: "1",
    currency: "EUR",
    tax_mode: "net",
    min_quantity: "10",
  },
  issues: [],
  can_release: true,
  snapshot: { quantity: "17" },
  checked_at: "2026-11-27T08:00:00Z",
  closed_at: null,
  released_at: null,
  order_id: null,
  order_number: null,
  ...over,
});

const order = (over: Partial<OrderDetail> = {}): OrderDetail => ({
  id: "00000000-0000-0000-0000-0000000000aa",
  order_number: "BE-2026-00001",
  order_date: "2026-11-27",
  partner_id: "s1",
  partner: "70001 Muster Schrauben GmbH",
  status: "partial",
  status_label: "Teilweise geliefert",
  mail_status: "error",
  mail_at: "2026-11-27T09:00:00Z",
  pdf_count: 1,
  items: "400010 Schraube M6",
  next_expected: "2026-12-02",
  supplier_address: "Muster Schrauben GmbH\nMusterweg 1",
  supplier_email: "bestellung@example.org",
  current_email: "bestellung@example.org",
  delivery_address: "Werkstatt Beispielhof",
  payment_terms: "30 Tage netto",
  shipping_terms: "frei Haus",
  payment_method: null,
  note: null,
  lines: [
    {
      id: "l1",
      position: 1,
      item: {
        id: "i1",
        item_number: "400010",
        name1: "Schraube M6",
        name2: null,
        unit: "Stk",
      },
      supplier_item_number: null,
      quantity: "17",
      received: "6",
      cancelled: "0",
      open: "11",
      unit: "Stk",
      unit_price: "1.5",
      per_quantity: "1",
      currency: "EUR",
      tax_mode: "net",
      tax_rate: "19",
      expected_date: "2026-12-02",
    },
  ],
  events: [
    {
      kind: "mail",
      status: "error",
      error: "Der Mailserver hat die Empfängeradresse abgelehnt.",
      recipient: "bestellung@example.org",
      created_at: "2026-11-27T09:00:00Z",
      created_by: "Leo Leitung",
    },
    {
      kind: "pdf",
      status: "ok",
      error: null,
      recipient: null,
      created_at: "2026-11-27T08:55:00Z",
      created_by: "Leo Leitung",
    },
  ],
  receipts: [],
  can_send: true,
  can_receive: true,
  can_cancel: true,
  can_edit_dates: true,
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("Bestellvorschläge", () => {
  it("zeigt Bestandswerte, Lieferant, Preis und sendet die angezeigten Werte mit", async () => {
    const calls: { url: string; body?: string }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push({ url, body: init?.body as string | undefined });
      if (url.includes("/release"))
        return json(order({ status: "ordered" }), 201);
      return json([proposal()]);
    });
    render(<Proposals me={LEAD} onOpen={() => {}} />);
    expect(
      await screen.findByText("70001 Muster Schrauben GmbH"),
    ).toBeInTheDocument();
    expect(screen.getByText(/1,50 €/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Freigeben" }));
    expect(await screen.findByText("BE-2026-00001")).toBeInTheDocument();
    const release = calls.find((c) => c.url.includes("/release"));
    expect(JSON.parse(release?.body ?? "{}")).toEqual({
      seen: { quantity: "17" },
    });
  });

  it("sperrt die Freigabe und zeigt den Klärungsgrund", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json([
        proposal({
          partner: null,
          price: null,
          can_release: false,
          issues: [
            {
              code: "no_supplier",
              text: "Kein gültiger Lieferant zugeordnet.",
            },
          ],
        }),
      ]),
    );
    render(<Proposals me={LEAD} onOpen={() => {}} />);
    expect(
      await screen.findByText("Kein gültiger Lieferant zugeordnet."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Freigeben" })).toBeDisabled();
  });

  it("zeigt Änderungen seit der Anzeige vor der erneuten Freigabe", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).includes("/release"))
        return json(
          {
            detail: {
              message: "Seit der Anzeige hat sich etwas geändert.",
              changes: [
                {
                  field: "quantity",
                  label: "Vorgeschlagene Menge",
                  before: "17",
                  after: "19",
                },
              ],
              issues: [],
            },
          },
          409,
        );
      return json([proposal()]);
    });
    render(<Proposals me={LEAD} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Freigeben" }));
    expect(
      await screen.findByText("Vorgeschlagene Menge: 17 → 19"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Mit neuen Werten freigeben" }),
    ).toBeEnabled();
  });

  it("ohne Freigaberecht kein Freigabeknopf", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json([proposal({ can_release: false, snapshot: {} })]),
    );
    render(<Proposals me={me(["erp.purchase.read"])} onOpen={() => {}} />);
    expect(
      await screen.findByText("Schraube M6", { exact: false }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Freigeben" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Bedarf prüfen" })).toBeNull();
  });
});

describe("Bestellungen", () => {
  it("zeigt Versandfehler und bietet erneuten Versand; PDF getrennt", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json(order()));
    render(
      <Orders
        me={LEAD}
        initial="00000000-0000-0000-0000-0000000000aa"
        onOpen={() => {}}
      />,
    );
    expect(
      await screen.findByRole("heading", { name: "Bestellung BE-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/Versandfehler/).length).toBeGreaterThan(0);
    expect(
      screen.getByText(
        /Fehler: Der Mailserver hat die Empfängeradresse abgelehnt/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Versand erneut versuchen" }),
    ).toBeEnabled();
    expect(screen.getByText("30 Tage netto")).toBeInTheDocument();
    expect(screen.getByText("frei Haus")).toBeInTheDocument();
    expect(screen.getByText("19 %")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "PDF öffnen und drucken" }),
    ).toHaveAttribute(
      "href",
      "/api/erp/v1/purchase/orders/00000000-0000-0000-0000-0000000000aa/pdf",
    );
  });
});

describe("Wareneingang", () => {
  it("weist Mehrmengen schon bei der Eingabe ab", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/orders?")) return json([order()]);
      if (url.includes("/warehouses"))
        return json([
          {
            id: "w",
            site_id: "s",
            site: "S",
            code: "ROH",
            name: "Rohwaren",
            kind: "normal",
            is_active: true,
            bins: [
              {
                id: "b",
                code: "STANDARD",
                name: null,
                is_default: true,
                is_active: true,
              },
            ],
          },
        ]);
      return json(order());
    });
    render(
      <Receipts
        me={LEAD}
        initial="00000000-0000-0000-0000-0000000000aa"
        onOpen={() => {}}
      />,
    );
    const qty = await screen.findByLabelText("Eingegangene Menge Position 1");
    fireEvent.change(screen.getByLabelText("Lieferscheinnummer"), {
      target: { value: "LS-1002" },
    });
    fireEvent.change(qty, { target: { value: "12" } });
    expect(
      await screen.findByText(/offen sind nur 11 Stk/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Wareneingang buchen" }),
    ).toBeDisabled();
    fireEvent.change(qty, { target: { value: "11" } });
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Wareneingang buchen" }),
      ).toBeEnabled(),
    );
  });
});

const receiptMocks = (onUpload: (url: string, form: FormData) => Response) =>
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (init?.body instanceof FormData) return onUpload(url, init.body);
    if (url.endsWith("/receipts") && init?.method === "POST")
      return json(
        {
          id: "r1",
          receipt_number: "WE-2026-00001",
          movement_number: "LB-2026-00020",
          documents: [],
        },
        201,
      );
    if (url.includes("/orders?")) return json([order()]);
    if (url.includes("/stock/items/")) return json([]);
    if (url.includes("/warehouses"))
      return json([
        {
          id: "w",
          site_id: "s",
          site: "S",
          code: "ROH",
          name: "Rohwaren",
          kind: "normal",
          is_active: true,
          bins: [
            {
              id: "b",
              code: "STANDARD",
              name: null,
              is_default: true,
              is_active: true,
            },
          ],
        },
      ]);
    return json(order());
  });

async function fillReceipt(files: File[]) {
  render(
    <Receipts
      me={LEAD}
      initial="00000000-0000-0000-0000-0000000000aa"
      onOpen={() => {}}
    />,
  );
  fireEvent.change(
    await screen.findByLabelText("Eingegangene Menge Position 1"),
    { target: { value: "6" } },
  );
  fireEvent.change(screen.getByLabelText("Lieferscheinnummer"), {
    target: { value: "LS-1001" },
  });
  fireEvent.change(screen.getByLabelText(/Dateien hinzufügen/), {
    target: { files },
  });
}

describe("Lieferpapiere beim Wareneingang", () => {
  it("bucht den Wareneingang und hängt mehrere Papiere mit Belegart an", async () => {
    const uploads: [string, string | null, string][] = [];
    receiptMocks((url, form) => {
      uploads.push([
        url,
        form.get("kind") as string | null,
        (form.get("file") as File).name,
      ]);
      return json({}, 201);
    });
    await fillReceipt([
      new File(["%PDF-1.4"], "Lieferschein-1001.pdf", {
        type: "application/pdf",
      }),
      new File(["%PDF-1.4"], "Zollanmeldung.pdf", { type: "application/pdf" }),
      new File(["%PDF-1.4"], "Analyse.pdf", { type: "application/pdf" }),
    ]);
    expect(
      screen.getByLabelText("Belegart für Lieferschein-1001.pdf"),
    ).toHaveValue("delivery_note");
    expect(screen.getByLabelText("Belegart für Zollanmeldung.pdf")).toHaveValue(
      "customs",
    );
    fireEvent.change(screen.getByLabelText("Belegart für Analyse.pdf"), {
      target: { value: "certificate" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Wareneingang buchen" }),
    );
    expect(
      await screen.findByText(/3 Lieferpapiere abgelegt/),
    ).toBeInTheDocument();
    expect(uploads.map(([, kind, name]) => [kind, name])).toEqual([
      ["delivery_note", "Lieferschein-1001.pdf"],
      ["customs", "Zollanmeldung.pdf"],
      ["certificate", "Analyse.pdf"],
    ]);
    expect(
      uploads.every(([url]) => url.includes("/purchase/receipts/r1/documents")),
    ).toBe(true);
  });

  it("meldet abgelehnte Papiere, der Wareneingang bleibt gebucht", async () => {
    receiptMocks(() => json({ detail: "Dateityp nicht erlaubt." }, 422));
    await fillReceipt([new File(["x"], "virus.exe")]);
    fireEvent.click(
      screen.getByRole("button", { name: "Wareneingang buchen" }),
    );
    expect(
      await screen.findByText(/„virus.exe“: Dateityp nicht erlaubt/),
    ).toBeInTheDocument();
    expect(screen.getByText(/WE-2026-00001/)).toBeInTheDocument();
  });
});

describe("Lieferanten im Artikel", () => {
  it("lehnt ein Enddatum vor dem Startdatum ab", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/partners")
        ? json([
            {
              id: "s1",
              partner_number: "70001",
              name: "Muster",
              is_supplier: true,
              is_active: true,
            },
          ])
        : json([]),
    );
    render(
      <ItemSuppliers
        me={LEAD}
        item={{ id: "i1", item_type: "purchased" } as ItemDetail}
      />,
    );
    fireEvent.change(await screen.findByLabelText("Gültig ab"), {
      target: { value: "2026-12-10" },
    });
    fireEvent.change(screen.getByLabelText(/Gültig bis/), {
      target: { value: "2026-12-01" },
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "„Gültig bis“ darf nicht vor „Gültig ab“ liegen.",
    );
    expect(screen.getByRole("button", { name: "Speichern" })).toBeDisabled();
  });
});
