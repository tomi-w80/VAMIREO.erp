import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { ProductionProposals } from "./Planning";
import type { MakeProposal } from "./types";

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
const LEAD = me(["erp.production.read", "erp.production.manage"]);
const READ = me(["erp.production.read"]);

const PROPOSAL: MakeProposal = {
  id: "p1",
  status: "open",
  item_id: "rk",
  item_number: "RK-100",
  item_name: "Röstkaffee Hausmischung",
  item_type: "semi_finished",
  unit: "kg",
  stock: "0",
  in_production: "0",
  demand: "40",
  effective: "-40",
  min_stock: "50",
  target_stock: "130",
  min_lot: "60",
  lot_rounding: "25",
  quantity: "175",
  calculated_quantity: "175",
  manual_quantity: null,
  sources: [
    { kind: "sales_order", label: "AU-2026-00003", quantity: "40", id: "so1" },
    { kind: "min_stock", label: "Mindestbestand", quantity: "50" },
  ],
  issues: [],
  checked_at: "2026-12-03T08:00:00Z",
  closed_at: null,
  released_at: null,
  order_id: null,
  order_number: null,
  can_release: true,
};

type Call = { url: string; method: string; body?: Record<string, unknown> };

function mockApi(
  handle: (url: string, method: string) => Response | undefined,
) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({
      url,
      method,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    return handle(url, method) ?? json([PROPOSAL]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Fertigungsvorschläge", () => {
  it("zeigt Bedarf, Herkunft und Losgröße und öffnet den Kundenauftrag", async () => {
    mockApi(() => undefined);
    const onOpen = vi.fn();
    render(<ProductionProposals me={LEAD} onOpen={onOpen} />);
    expect(
      await screen.findByRole("button", { name: "RK-100" }),
    ).toBeInTheDocument();
    expect(screen.getByText("-40")).toBeInTheDocument();
    expect(screen.getByText(/Mindestlos 60 · Rundung 25/)).toBeInTheDocument();
    expect(screen.getByText(/Mindestbestand 50 kg/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "AU-2026-00003" }));
    expect(onOpen).toHaveBeenCalledWith("sales-orders", "so1");
  });

  it("Handmenge speichern und freigeben öffnet den Fertigungsauftrag", async () => {
    const calls = mockApi((url, method) => {
      if (url.endsWith("/release") && method === "POST")
        return json({ order_id: "fa1", order_number: "FA-2026-00007" });
      if (url.endsWith("/quantity") && method === "PUT")
        return json({ ...PROPOSAL, manual_quantity: "200", quantity: "200" });
      return undefined;
    });
    const onOpen = vi.fn();
    render(<ProductionProposals me={LEAD} onOpen={onOpen} />);
    const input = await screen.findByLabelText("Fertigungsmenge RK-100");
    expect(input).toHaveAttribute("placeholder", "175");
    fireEvent.change(input, { target: { value: "200" } });
    fireEvent.blur(input);
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT")).toBe(true),
    );
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
      quantity: "200",
    });
    fireEvent.click(screen.getByRole("button", { name: "Freigeben" }));
    await waitFor(() =>
      expect(onOpen).toHaveBeenCalledWith("production", "fa1"),
    );
  });

  it("ohne Verwalten-Recht nur lesen", async () => {
    mockApi(() => undefined);
    render(<ProductionProposals me={READ} onOpen={() => {}} />);
    await screen.findByRole("button", { name: "RK-100" });
    expect(screen.queryByRole("button", { name: "Freigeben" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Bedarf prüfen" })).toBeNull();
    expect(screen.queryByLabelText("Fertigungsmenge RK-100")).toBeNull();
  });

  it("Klärung sperrt die Freigabe", async () => {
    mockApi((url) =>
      url.includes("production-proposals?")
        ? json([
            {
              ...PROPOSAL,
              quantity: null,
              calculated_quantity: null,
              can_release: false,
              issues: [
                {
                  code: "no_target",
                  text: "Kein Sollbestand (Zielbestand) gepflegt.",
                },
              ],
            },
          ])
        : undefined,
    );
    render(<ProductionProposals me={LEAD} onOpen={() => {}} />);
    expect(await screen.findByText(/Kein Sollbestand/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Freigeben" })).toBeDisabled();
  });
});
