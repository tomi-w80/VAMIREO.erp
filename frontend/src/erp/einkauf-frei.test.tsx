import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Orders, Proposals } from "./Purchase";
import type { OrderDetail, Proposal } from "./types";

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
]);
const READER = me(["erp.purchase.read"]);
const ID = "00000000-0000-0000-0000-0000000000d1";

const item = {
  id: "i1",
  item_number: "400010",
  name1: "Schraube M6",
  name2: null,
  unit: "Stk",
};

const proposal = (over: Partial<Proposal> = {}): Proposal => ({
  id: "p1",
  status: "open",
  item,
  stock: "8",
  on_order: "0",
  effective: "8",
  min_stock: "10",
  target_stock: "25",
  quantity: "17",
  calculated_quantity: "17",
  manual_quantity: null,
  partner_id: "s1",
  partner: "70001 Muster Schrauben GmbH",
  manual_partner_id: null,
  candidates: [],
  lead_time_days: 3,
  expected_date: "2026-12-02",
  price: null,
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

const draft = (over: Partial<OrderDetail> = {}): OrderDetail => ({
  id: ID,
  order_number: "BE-2026-00007",
  order_date: "2026-11-30",
  partner_id: "s1",
  partner: "70001 Muster Schrauben GmbH",
  status: "draft",
  status_label: "Entwurf",
  mail_status: "none",
  mail_at: null,
  pdf_count: 0,
  items: "400010 Schraube M6",
  next_expected: null,
  supplier_address: "Muster Schrauben GmbH\nMusterweg 1",
  supplier_email: null,
  current_email: null,
  delivery_address: null,
  payment_terms: null,
  shipping_terms: null,
  payment_method: null,
  note: null,
  lines: [
    {
      id: "l1",
      position: 1,
      item,
      supplier_item_number: "S-6",
      quantity: "12",
      received: "0",
      cancelled: "0",
      open: "12",
      unit: "Stk",
      unit_price: "1.5",
      per_quantity: "1",
      currency: "EUR",
      tax_mode: "net",
      tax_rate: "19",
      expected_date: "2026-12-03",
      price_source: "Lieferantenpreis",
      manual_expected_date: null,
      problems: [],
      hints: [],
    },
  ],
  events: [],
  receipts: [],
  can_send: false,
  can_receive: false,
  can_cancel: false,
  can_edit_dates: false,
  version: 2,
  from_proposal: false,
  can_edit: true,
  can_release: true,
  can_delete: true,
  problems: [],
  ...over,
});

function mockApi(
  handler: (url: string, init?: RequestInit) => Response | undefined,
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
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

describe("Menge im Bestellvorschlag", () => {
  it("speichert eine Handmenge und zeigt die berechnete daneben", async () => {
    const calls = mockApi((url) =>
      url.includes("/quantity")
        ? json(proposal({ quantity: "30", manual_quantity: "30" }))
        : json([proposal()]),
    );
    render(<Proposals me={LEAD} onOpen={() => {}} />);
    const input = await screen.findByLabelText("Bestellmenge 400010");
    expect(input).toHaveAttribute("placeholder", "17");
    fireEvent.change(input, { target: { value: "30" } });
    fireEvent.blur(input);
    await waitFor(() =>
      expect(calls.some((c) => c.url.includes("/quantity"))).toBe(true),
    );
    expect(calls.find((c) => c.url.includes("/quantity"))?.body).toEqual({
      quantity: "30",
    });
  });

  it("übernimmt die gespeicherte Handmenge nach dem Neuladen", async () => {
    let saved = false;
    mockApi((url) => {
      if (url.includes("/quantity")) {
        saved = true;
        return json(proposal({ quantity: "30", manual_quantity: "30" }));
      }
      return json([
        saved ? proposal({ quantity: "30", manual_quantity: "30" }) : proposal(),
      ]);
    });
    render(<Proposals me={LEAD} onOpen={() => {}} />);
    const input = await screen.findByLabelText("Bestellmenge 400010");
    fireEvent.change(input, { target: { value: "30" } });
    fireEvent.blur(input);
    await waitFor(() => expect(saved).toBe(true));
    await waitFor(() =>
      expect(screen.getByLabelText("Bestellmenge 400010")).toHaveValue("30"),
    );
  });

  it("zeigt ohne Freigaberecht nur die Menge", async () => {
    mockApi(() => json([proposal()]));
    render(<Proposals me={READER} onOpen={() => {}} />);
    expect(await screen.findByText(/17 Stk/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Bestellmenge 400010")).toBeNull();
  });
});

describe("Bestellung ohne Vorschlag", () => {
  it("bietet „Neue Bestellung“ nur mit Freigaberecht", async () => {
    mockApi(() => json([]));
    const { unmount } = render(<Orders me={READER} onOpen={() => {}} />);
    expect(
      await screen.findByText("Keine Bestellungen für diese Auswahl."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "+ Neue Bestellung" }),
    ).toBeNull();
    unmount();
    render(<Orders me={LEAD} onOpen={() => {}} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "+ Neue Bestellung" }),
    );
    expect(await screen.findByLabelText("Lieferant")).toBeInTheDocument();
  });

  it("bearbeitet den Entwurf und gibt ihn frei", async () => {
    const calls = mockApi((url, init) => {
      if (url.endsWith("/release"))
        return json(
          draft({
            status: "ordered",
            status_label: "Bestellt",
            can_edit: false,
          }),
        );
      if (init?.method === "PUT") return json(draft({ version: 3 }));
      if (url.endsWith(`/orders/${ID}`)) return json(draft());
      return undefined;
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Orders me={LEAD} initial={ID} onOpen={() => {}} />);
    expect(await screen.findByText("Entwurf")).toBeInTheDocument();
    const price = screen.getByLabelText("Einzelpreis 400010");
    expect(price).toHaveValue("");
    expect(price).toHaveAttribute("placeholder", "1,50");
    expect(screen.getByText(/aus Wiederbeschaffungszeit/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Menge 400010"), {
      target: { value: "20" },
    });
    fireEvent.change(price, { target: { value: "1,20" } });
    fireEvent.click(screen.getByRole("button", { name: "Freigeben" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/release"))).toBe(true),
    );
    const put = calls.find((c) => c.method === "PUT")?.body as {
      version: number;
      lines: {
        quantity: string;
        unit_price: string | null;
        expected_date: string | null;
      }[];
    };
    expect(put.version).toBe(2);
    expect(put.lines[0]).toMatchObject({
      quantity: "20",
      unit_price: "1.20",
      expected_date: null,
    });
    expect(
      await screen.findByText(/Bestellung freigegeben\. Jetzt drucken/),
    ).toBeInTheDocument();
    // Freigabe mit der Version nach dem Speichern
    expect(calls.find((c) => c.url.endsWith("/release"))?.body).toEqual({
      version: 3,
    });
  });

  it("sperrt die Freigabe bei Klärungsbedarf", async () => {
    mockApi((url) =>
      url.endsWith(`/orders/${ID}`)
        ? json(
            draft({
              can_release: false,
              lines: [
                {
                  ...draft().lines[0],
                  unit_price: null,
                  price_source: null,
                  problems: [
                    "Kein Lieferantenpreis für diese Menge – bitte Preis eintragen.",
                  ],
                  hints: [
                    "Der Artikel ist diesem Lieferanten nicht zugeordnet.",
                  ],
                },
              ],
            }),
          )
        : undefined,
    );
    render(<Orders me={LEAD} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText(/bitte Preis eintragen/),
    ).toBeInTheDocument();
    expect(screen.getByText(/nicht zugeordnet/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Freigeben" })).toBeDisabled();
  });
});

describe("Formular der Bestellung (0.37.5)", () => {
  const FORM = "00000000-0000-0000-0000-0000000000f1";
  const ordered = (over: Partial<OrderDetail> = {}) =>
    draft({
      status: "ordered",
      status_label: "Bestellt",
      can_edit: false,
      can_send: true,
      can_choose_form: true,
      form_id: null,
      form_name: null,
      ...over,
    });

  it("wählt nach der Freigabe ein Formular und speichert sofort", async () => {
    const calls = mockApi((url, init) => {
      if (url.includes("/forms/choices?kind=purchase"))
        return json([{ id: FORM, name: "Bestellung Briefpapier" }]);
      if (url.endsWith("/form") && init?.method === "PUT")
        return json(
          ordered({ form_id: FORM, form_name: "Bestellung Briefpapier" }),
        );
      if (url.endsWith(`/orders/${ID}`)) return json(ordered());
      return undefined;
    });
    render(<Orders me={LEAD} initial={ID} onOpen={() => {}} />);
    const select = await screen.findByLabelText("Formular");
    expect(select).toHaveValue("");
    expect(
      screen.getByRole("option", { name: "Briefkopf aus den Firmendaten" }),
    ).toBeInTheDocument();
    fireEvent.change(select, { target: { value: FORM } });
    expect(
      await screen.findByText("Formular gespeichert."),
    ).toBeInTheDocument();
    expect(
      calls.find((c) => c.url.endsWith(`/orders/${ID}/form`))?.body,
    ).toEqual({ form_id: FORM });
    expect(screen.getByLabelText("Formular")).toHaveValue(FORM);
  });

  it("zeigt ohne Freigaberecht nur das Formular", async () => {
    mockApi((url) =>
      url.endsWith(`/orders/${ID}`)
        ? json(
            ordered({
              can_choose_form: false,
              form_id: FORM,
              form_name: "Bestellung Briefpapier",
            }),
          )
        : undefined,
    );
    render(<Orders me={READER} initial={ID} onOpen={() => {}} />);
    expect(
      await screen.findByText("Bestellung Briefpapier"),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Formular")).not.toBeInTheDocument();
  });

  it("bietet im Entwurf die Wahl, ohne ungespeicherte Positionen zu verwerfen", async () => {
    const calls = mockApi((url, init) => {
      if (url.includes("/forms/choices?kind=purchase"))
        return json([{ id: FORM, name: "Bestellung Briefpapier" }]);
      if (url.endsWith("/form") && init?.method === "PUT")
        return json(
          draft({
            can_choose_form: true,
            form_id: FORM,
            form_name: "Bestellung Briefpapier",
          }),
        );
      if (url.endsWith(`/orders/${ID}`))
        return json(draft({ can_choose_form: true }));
      return undefined;
    });
    render(<Orders me={LEAD} initial={ID} onOpen={() => {}} />);
    const quantity = await screen.findByLabelText("Menge 400010");
    fireEvent.change(quantity, { target: { value: "30" } });
    fireEvent.change(await screen.findByLabelText("Formular"), {
      target: { value: FORM },
    });
    expect(
      await screen.findByText("Formular gespeichert."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Menge 400010")).toHaveValue("30");
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1);
  });

  it("lehnt ein nicht wählbares Formular mit Meldung ab", async () => {
    mockApi((url, init) => {
      if (url.includes("/forms/choices?kind=purchase"))
        return json([{ id: FORM, name: "Bestellung Briefpapier" }]);
      if (url.endsWith("/form") && init?.method === "PUT")
        return json(
          {
            detail: "Dieses Formular steht für diesen Beleg nicht zur Wahl.",
          },
          422,
        );
      if (url.endsWith(`/orders/${ID}`)) return json(ordered());
      return undefined;
    });
    render(<Orders me={LEAD} initial={ID} onOpen={() => {}} />);
    fireEvent.change(await screen.findByLabelText("Formular"), {
      target: { value: FORM },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "nicht zur Wahl",
    );
  });
});
