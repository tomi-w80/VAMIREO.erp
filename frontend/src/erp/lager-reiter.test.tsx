import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import type { Warehouse } from "./types";
import { Warehouses } from "./Warehouses";

/** Lagermaske in Reitern (0.37.4) – nur synthetische Daten. */

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (roles: string[], permissions: string[]): Me => ({
  id: "u",
  username: "erik.erp",
  display_name: "Erik ERP",
  roles,
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

const ADMIN = me(["erp_admin"], ["erp.warehouses.manage", "erp.warehouses.tax"]);
const STOCK = me(["erp_stock"], ["erp.stock.read"]);
const TAX = me(["erp_lead"], ["erp.warehouses.tax"]);

const SITES = [
  { id: "s1", name: "Rösterei", department_id: null, department: null, is_active: true },
  { id: "s2", name: "Außenlager", department_id: "d1", department: "Logistik", is_active: false },
];
const WAREHOUSES: Warehouse[] = [
  {
    id: "w1",
    site_id: "s1",
    site: "Rösterei",
    code: "ROH",
    name: "Rohkaffeelager",
    kind: "normal",
    is_active: true,
    is_organic: false,
    bins: [
      { id: "b1", code: "STANDARD", name: null, is_default: true, is_active: true },
      { id: "b2", code: "A-01", name: "Regal A", is_default: false, is_active: true },
    ],
  },
  {
    id: "w2",
    site_id: "s1",
    site: "Rösterei",
    code: "FW-1",
    name: "Freilager",
    kind: "normal",
    is_active: true,
    is_free_warehouse: true,
    free_warehouse_reference: "AZ-0815",
    customs_office: "Hauptzollamt Musterstadt",
    free_warehouse_since: "2026-01-01",
    bins: [{ id: "b3", code: "STANDARD", name: null, is_default: true, is_active: true }],
  },
] as Warehouse[];

type Call = { url: string; method: string; body: unknown };
function mockFetch() {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = { url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
    calls.push(call);
    if (call.method === "PATCH" && call.url.includes("/bins/")) return json(WAREHOUSES[0]);
    if (call.method !== "GET") return json({}, 201);
    if (call.url.endsWith("/sites")) return json(SITES);
    if (call.url.endsWith("/warehouses")) return json(WAREHOUSES);
    if (call.url.endsWith("/admin/departments")) return json([{ id: "d1", name: "Logistik" }]);
    return json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Lagermaske in Reitern", () => {
  it("gliedert in Lagerübersicht, Freilager, Standort, Lager anlegen und Lagerplätze", async () => {
    mockFetch();
    render(<Warehouses me={ADMIN} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Lagerübersicht", "Freilager", "Standort", "Lager anlegen", "Lagerplätze"]);
    expect(screen.getByRole("tab", { name: "Lagerübersicht" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", "wh-tab-overview");
    // Übersicht: Lager mit Kennzeichen und Plätzen, keine Anlageformulare
    expect(await screen.findByText("ROH")).toBeInTheDocument();
    expect(screen.getByText("Freilager", { selector: ".badge" })).toBeInTheDocument();
    expect(screen.getByText("A-01")).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Kürzel/)).toBeNull();
    expect(screen.queryByLabelText("Name des Standorts")).toBeNull();

    // Pfeiltasten wechseln den Reiter (WAI-ARIA)
    fireEvent.keyDown(screen.getByRole("tab", { name: "Lagerübersicht" }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Freilager" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Freilager" })).toHaveFocus();
    fireEvent.change(screen.getByLabelText("Lager", { selector: "select" }), { target: { value: "w2" } });
    expect(screen.getByLabelText("Aktenzeichen der Bestätigung")).toHaveValue("AZ-0815");
    expect(screen.getByLabelText("Zuständiges Hauptzollamt")).toHaveValue("Hauptzollamt Musterstadt");
    expect(screen.getByLabelText(/^Gültig ab/)).toHaveValue("2026-01-01");
    fireEvent.keyDown(screen.getByRole("tab", { name: "Freilager" }), { key: "End" });
    expect(screen.getByRole("tab", { name: "Lagerplätze" })).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getByRole("tab", { name: "Lagerplätze" }), { key: "Home" });
    expect(screen.getByRole("tab", { name: "Lagerübersicht" })).toHaveFocus();
  });

  it("Standort: Liste mit Fachbereich und Umbenennen, Anlage mit Fachbereich", async () => {
    const calls = mockFetch();
    vi.spyOn(window, "prompt").mockReturnValue("Rösterei Nord");
    render(<Warehouses me={ADMIN} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Standort" }));
    const row = screen.getByText("Außenlager").closest("tr")!;
    expect(within(row).getByText("Logistik")).toBeInTheDocument();
    expect(within(row).getByText("inaktiv")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Standort Rösterei umbenennen" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")).toMatchObject({ body: { name: "Rösterei Nord" } }));
    expect(calls.find((c) => c.method === "PATCH")?.url).toMatch(/\/sites\/s1$/);

    fireEvent.change(screen.getByLabelText("Name des Standorts"), { target: { value: "Lager Süd" } });
    fireEvent.change(await screen.findByLabelText(/^Fachbereich/), { target: { value: "d1" } });
    fireEvent.click(screen.getByRole("button", { name: "Standort anlegen" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Lager Süd", department_id: "d1" }));
  });

  it("Lager anlegen: alle Felder im eigenen Reiter", async () => {
    const calls = mockFetch();
    render(<Warehouses me={ADMIN} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Lager anlegen" }));
    const form = screen.getByRole("button", { name: "Lager anlegen" }).closest("form")!;
    // nur aktive Standorte wählbar
    await waitFor(() => expect(within(form).getByRole("option", { name: "Rösterei" })).toBeInTheDocument());
    expect(within(form).queryByRole("option", { name: "Außenlager" })).toBeNull();
    fireEvent.change(within(form).getByLabelText("Standort"), { target: { value: "s1" } });
    fireEvent.change(within(form).getByLabelText(/^Kürzel/), { target: { value: "SPE" } });
    fireEvent.change(within(form).getByLabelText("Bezeichnung"), { target: { value: "Sperrlager" } });
    fireEvent.change(within(form).getByLabelText("Lagerart"), { target: { value: "quarantine" } });
    expect(within(form).getByLabelText("Biolager")).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Lager anlegen" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({ site_id: "s1", code: "SPE", name: "Sperrlager", kind: "quarantine", is_organic: false }),
    );
  });

  it("Lagerplätze: aus der Übersicht geöffnet, ändern, Standard setzen und anlegen", async () => {
    const calls = mockFetch();
    render(<Warehouses me={ADMIN} />);
    fireEvent.click(await screen.findByRole("button", { name: "Lagerplätze von ROH" }));
    expect(screen.getByRole("tab", { name: "Lagerplätze" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Lager", { selector: "select" })).toHaveValue("w1");
    fireEvent.change(screen.getByLabelText("Bezeichnung A-01"), { target: { value: "Regal A links" } });
    const row = screen.getByLabelText("Kürzel A-01").closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")).toMatchObject({ body: { code: "A-01", name: "Regal A links" } }));
    expect(calls.find((c) => c.method === "PATCH")?.url).toMatch(/\/bins\/b2$/);
    fireEvent.click(within(row).getByRole("button", { name: "Als Standard" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH")[1]?.body).toEqual({ is_default: true }));

    fireEvent.change(screen.getByLabelText(/^Platz/), { target: { value: "B-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Lagerplatz anlegen" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")).toMatchObject({ body: { code: "B-02", name: null } }));
    expect(calls.find((c) => c.method === "POST")?.url).toMatch(/\/warehouses\/w1\/bins$/);
  });

  it("Lagerplätze ohne gewähltes Lager: kein Formular, nichts gesendet", async () => {
    const calls = mockFetch();
    render(<Warehouses me={ADMIN} />);
    fireEvent.click(await screen.findByRole("tab", { name: "Lagerplätze" }));
    expect(screen.getByText(/Wählen Sie ein Lager/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Lagerplatz anlegen" })).toBeNull();
    expect(calls.some((c) => c.method !== "GET")).toBe(false);
  });

  it("Bearbeiten in der Übersicht ändert das Lager, Lagerplätze über eigenen Reiter", async () => {
    mockFetch();
    render(<Warehouses me={ADMIN} />);
    const row = (await screen.findByText("ROH")).closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: "Bearbeiten" }));
    const editor = screen.getByText("Lager ROH").closest("fieldset")!;
    expect(within(editor).getByLabelText(/^Kürzel/)).toHaveValue("ROH");
    expect(within(editor).getByLabelText("Lagerart")).toHaveValue("normal");
    fireEvent.click(within(editor).getByRole("button", { name: "Lagerplätze bearbeiten" }));
    expect(screen.getByRole("tab", { name: "Lagerplätze" })).toHaveAttribute("aria-selected", "true");
    // Standardplatz: weder „Als Standard“ noch „Deaktivieren“
    const std = screen.getByLabelText("Kürzel STANDARD").closest("tr")!;
    expect(within(std).getByText("Standard")).toBeInTheDocument();
    expect(within(std).queryByRole("button", { name: "Deaktivieren" })).toBeNull();
    expect(within(std).queryByRole("button", { name: "Als Standard" })).toBeNull();
  });

  it("Lager-Rolle ohne Verwaltungs- und Steuerrecht: nur die Übersicht, keine Reiter", async () => {
    mockFetch();
    render(<Warehouses me={STOCK} />);
    expect(await screen.findByText("ROH")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Meine Lager" })).toBeInTheDocument();
    expect(screen.queryByRole("tab")).toBeNull();
    expect(screen.queryByRole("button", { name: /umbenennen/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Lagerplätze/ })).toBeNull();
    expect(screen.queryByLabelText("Lager")).toBeNull();
  });

  it("nur Steuerrecht: Übersicht und Freilager, keine Verwaltungsreiter", async () => {
    mockFetch();
    render(<Warehouses me={TAX} />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Lagerübersicht", "Freilager"]);
    expect(screen.queryByRole("button", { name: "Bearbeiten" })).toBeNull();
  });
});
