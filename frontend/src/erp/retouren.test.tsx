import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Deliveries } from "./Deliveries";
import { Returns } from "./Returns";
import type { DeliveryDetail, ReturnDetail, ReturnOptions } from "./types";

// Retouren (0.36.1, Nr. 60 L6) – nur synthetische Daten

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "sven.verkauf",
  display_name: "Sven Verkauf",
  roles: ["erp_sales"],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});
const SALES = me([
  "erp.delivery.read",
  "erp.sales.read",
  "erp.returns.read",
  "erp.returns.create",
]);
const LEAD = me(["erp.delivery.read", "erp.returns.read", "erp.returns.check"]);

const DN = "00000000-0000-0000-0000-0000000000d1";
const RT = "00000000-0000-0000-0000-0000000000e1";

const posted = (over: Partial<DeliveryDetail> = {}): DeliveryDetail => ({
  id: DN,
  delivery_number: "LS-2026-00001",
  status: "posted",
  status_label: "Gebucht",
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  sales_order_id: "o1",
  order_number: "AU-2026-00001",
  delivery_date: "2026-12-01",
  customer_order_ref: null,
  posted_at: "2026-12-01T09:00:00Z",
  contact_id: null,
  form_id: null,
  form_name: null,
  contact_name: null,
  delivery_address_id: null,
  delivery_address: null,
  recipient_address: "Weltladen Musterstadt\nMarkt 3\n06484 Musterstadt",
  shipping_terms: null,
  packages: null,
  weight_kg: null,
  header_text: null,
  footer_text: null,
  note: null,
  version: 3,
  created_by: "Sven Verkauf",
  posted_by: "Sven Verkauf",
  movement_doc: "WA-2026-00001",
  cancelled_at: null,
  cancelled_by: null,
  cancel_reason: null,
  reversal_doc: null,
  lines: [],
  order_lines: [],
  problems: [],
  can_edit: false,
  can_pick: false,
  can_post: false,
  can_cancel: true,
  can_delete: false,
  can_send: false,
  mails: [],
  returns: [],
  can_return: true,
  ...over,
});

const OPTIONS: ReturnOptions = {
  delivery_id: DN,
  delivery_number: "LS-2026-00001",
  version: 3,
  order_number: "AU-2026-00001",
  can_replace: true,
  options: [
    {
      pick_id: "p1",
      position: 1,
      item_number: "300010",
      description: "Hausmischung 250 g",
      unit_code: "Stk",
      warehouse: "FW Fertigwarenlager",
      bin: "STANDARD",
      batch_id: "c1",
      batch_number: "VP-20261203-0002",
      best_before: "2027-01-31",
      delivered: "6",
      returned: "0",
      returnable: "6",
    },
    {
      pick_id: "p2",
      position: 1,
      item_number: "300010",
      description: "Hausmischung 250 g",
      unit_code: "Stk",
      warehouse: "FW Fertigwarenlager",
      bin: "REGAL-2",
      batch_id: "c2",
      batch_number: "VP-20261203-0001",
      best_before: "2027-12-31",
      delivered: "2",
      returned: "2",
      returnable: "0",
    },
  ],
  bins: [
    {
      warehouse_id: "s",
      warehouse: "SPERR Sperrlager",
      bin_id: "sb",
      bin: "STANDARD",
    },
  ],
};

const detail = (over: Partial<ReturnDetail> = {}): ReturnDetail => ({
  id: RT,
  return_number: "RT-2026-00001",
  status: "open",
  status_label: "In Prüfung",
  return_date: "2026-12-02",
  partner_id: "k",
  partner: "0815 Weltladen Musterstadt",
  delivery_id: DN,
  delivery_number: "LS-2026-00001",
  sales_order_id: "o1",
  order_number: "AU-2026-00001",
  replacement: true,
  reason: "Verpackung beschädigt",
  note: null,
  warehouse: "SPERR Sperrlager",
  bin: "STANDARD",
  version: 1,
  created_by: "Sven Verkauf",
  created_at: "2026-12-02T10:00:00Z",
  movement_doc: "RT-B-1",
  cancelled_at: null,
  cancelled_by: null,
  cancel_reason: null,
  reversal_doc: null,
  lines: [
    {
      id: "l1",
      position: 1,
      item_number: "300010",
      description: "Hausmischung 250 g",
      unit_code: "Stk",
      batch_number: "VP-20261203-0002",
      quantity: "4",
      checked: "0",
      open_quantity: "4",
      suggested_bin_id: "fb2",
      source: "FW Fertigwarenlager · STANDARD",
      checks: [],
    },
  ],
  can_check: true,
  can_cancel: true,
  release_bins: [
    {
      warehouse_id: "w",
      warehouse: "FW Fertigwarenlager",
      bin_id: "fb1",
      bin: "REGAL-1",
    },
    {
      warehouse_id: "w",
      warehouse: "FW Fertigwarenlager",
      bin_id: "fb2",
      bin: "STANDARD",
    },
  ],
  scrap_bins: [
    {
      warehouse_id: "a",
      warehouse: "AUS Ausschuss",
      bin_id: "ab",
      bin: "STANDARD",
    },
  ],
  ...over,
});

type Call = { url: string; method: string; body: unknown };
function mockApi(handler: (url: string, method: string) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({
      url,
      method,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    return handler(url, method);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Retoure erfassen im Lieferschein", () => {
  it("bucht nur Entnahmen mit Menge, mit Grund, Sperrlager und „Ersatz liefern“", async () => {
    let created = false;
    const calls = mockApi((url, method) => {
      if (url.endsWith("/return-options")) return json(OPTIONS);
      if (url.endsWith(`/deliveries/${DN}/returns`) && method === "POST") {
        created = true;
        return json(detail(), 201);
      }
      return json(
        created
          ? posted({
              can_cancel: false,
              returns: [
                {
                  id: RT,
                  return_number: "RT-2026-00001",
                  status: "open",
                  status_label: "In Prüfung",
                  return_date: "2026-12-02",
                  replacement: true,
                },
              ],
            })
          : posted(),
      );
    });
    const onOpen = vi.fn();
    render(<Deliveries me={SALES} initial={DN} onOpen={onOpen} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Retoure erfassen" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Retoure erfassen" }),
    ).toBeInTheDocument();
    // vollständig zurückgegebene Entnahme wird nicht angeboten
    expect(screen.queryByText("REGAL-2", { exact: false })).toBeNull();
    const submit = screen.getByRole("button", { name: "Retoure buchen" });
    expect(submit).toBeDisabled();
    fireEvent.change(
      screen.getByLabelText(
        "Retourenmenge Position 1 STANDARD Charge VP-20261203-0002",
      ),
      { target: { value: "4" } },
    );
    expect(submit).toBeDisabled(); // Grund fehlt noch
    fireEvent.change(screen.getByLabelText("Grund"), {
      target: { value: "Verpackung beschädigt" },
    });
    fireEvent.click(screen.getByLabelText("Ersatz liefern"));
    fireEvent.change(screen.getByLabelText("Rückgabedatum"), {
      target: { value: "2026-12-02" },
    });
    fireEvent.click(submit);
    await waitFor(() =>
      expect(
        screen.getByText(
          "Retoure RT-2026-00001 gebucht – die Ware liegt im Sperrlager.",
        ),
      ).toBeInTheDocument(),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      version: 3,
      return_date: "2026-12-02",
      reason: "Verpackung beschädigt",
      replacement: true,
      bin_id: "sb",
      note: null,
      lines: [{ pick_id: "p1", quantity: "4" }],
    });
    // Liste im Lieferschein, Storno des Lieferscheins nicht mehr angeboten
    expect(screen.queryByRole("button", { name: "Stornieren" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "RT-2026-00001" }));
    expect(onOpen).toHaveBeenCalledWith("returns", RT);
  });

  it("bietet „Retoure erfassen“ ohne Recht nicht an und Ersatz nur mit Auftrag", async () => {
    mockApi(() => json(posted({ can_return: false })));
    const { unmount } = render(
      <Deliveries
        me={me(["erp.delivery.read"])}
        initial={DN}
        onOpen={() => {}}
      />,
    );
    expect(
      await screen.findByRole("link", { name: "Lieferschein (PDF)" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Retoure erfassen" }),
    ).toBeNull();
    unmount();
    vi.restoreAllMocks();

    mockApi((url) =>
      url.endsWith("/return-options")
        ? json({ ...OPTIONS, can_replace: false, order_number: null })
        : json(posted({ sales_order_id: null, order_number: null })),
    );
    render(<Deliveries me={SALES} initial={DN} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Retoure erfassen" }),
    );
    expect(await screen.findByLabelText("Ersatz liefern")).toBeDisabled();
    expect(
      screen.getByText("Nur bei Lieferscheinen zu einem Auftrag möglich."),
    ).toBeInTheDocument();
  });
});

describe("Retouren prüfen", () => {
  it("schlägt den Ursprungsplatz vor, bucht Freigabe und Ausschuss als Teilmengen", async () => {
    const calls = mockApi((_url, method) =>
      method === "POST"
        ? json(
            detail({
              version: 2,
              lines: [
                {
                  ...detail().lines[0],
                  checked: "3",
                  open_quantity: "1",
                  checks: [
                    {
                      id: "c1",
                      decision: "release",
                      decision_label: "Freigabe",
                      quantity: "3",
                      warehouse: "FW Fertigwarenlager",
                      bin: "STANDARD",
                      movement_doc: "UM-1",
                      checked_at: "2026-12-03T08:00:00Z",
                      checked_by: "Lea Leitung",
                    },
                  ],
                },
              ],
            }),
          )
        : json(detail()),
    );
    render(<Returns me={LEAD} initial={RT} onOpen={() => {}} />);
    expect(
      await screen.findByRole("heading", { name: "Retoure RT-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Lagerplatz Position 1")).toHaveValue("fb2");
    expect(screen.getByLabelText("Menge Position 1")).toHaveValue("4");
    fireEvent.change(screen.getByLabelText("Menge Position 1"), {
      target: { value: "3" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Buchen" }));
    await waitFor(() =>
      expect(screen.getByText("Prüfung gebucht.")).toBeInTheDocument(),
    );
    expect(calls.find((c) => c.method === "POST")).toMatchObject({
      url: expect.stringContaining(`/returns/${RT}/checks`),
      body: {
        version: 1,
        line_id: "l1",
        decision: "release",
        quantity: "3",
        bin_id: "fb2",
      },
    });
    // Rest als Ausschuss: Lagerplatz wechselt auf das Ausschusslager
    expect(
      screen.getByText(/3 Freigabe → FW Fertigwarenlager/),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Menge Position 1")).toHaveValue("1");
    fireEvent.change(screen.getByLabelText("Entscheidung Position 1"), {
      target: { value: "scrap" },
    });
    expect(screen.getByLabelText("Lagerplatz Position 1")).toHaveValue("ab");
  });

  it("zeigt ohne Prüfrecht kein Prüfformular und storniert nur mit Grund", async () => {
    const prompt = vi.spyOn(window, "prompt").mockReturnValueOnce("");
    const calls = mockApi((_url, method) =>
      method === "POST"
        ? json(
            detail({
              status: "cancelled",
              status_label: "Storniert",
              can_check: false,
              can_cancel: false,
              cancelled_at: "2026-12-03T09:00:00Z",
              cancelled_by: "Sven Verkauf",
              cancel_reason: "falsch erfasst",
              reversal_doc: "ST-1",
            }),
          )
        : json(detail({ can_check: false, release_bins: [], scrap_bins: [] })),
    );
    render(<Returns me={SALES} initial={RT} onOpen={() => {}} />);
    expect(
      await screen.findByRole("heading", { name: "Retoure RT-2026-00001" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Buchen" })).toBeNull();
    expect(screen.getByText("offen: 4")).toBeInTheDocument();
    const cancel = screen.getByRole("button", { name: "Stornieren" });
    fireEvent.click(cancel); // leerer Grund: nichts passiert
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    prompt.mockReturnValueOnce("falsch erfasst");
    fireEvent.click(cancel);
    await waitFor(() =>
      expect(screen.getByText("Retoure storniert.")).toBeInTheDocument(),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      version: 1,
      reason: "falsch erfasst",
    });
    expect(screen.getByText(/zurückgebucht mit ST-1/)).toBeInTheDocument();
  });

  it("listet Retouren mit Statusfilter und öffnet das Detail", async () => {
    const calls = mockApi((url) =>
      url.includes(`/returns/${RT}`)
        ? json(detail())
        : json([
            {
              ...detail(),
              lines: undefined,
            },
          ]),
    );
    render(<Returns me={SALES} onOpen={() => {}} />);
    fireEvent.change(await screen.findByLabelText("Status"), {
      target: { value: "open" },
    });
    await waitFor(() =>
      expect(calls.some((c) => c.url.includes("status=open"))).toBe(true),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "RT-2026-00001" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Retoure RT-2026-00001" }),
    ).toBeInTheDocument();
  });
});
