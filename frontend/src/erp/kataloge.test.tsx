import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Catalogs } from "./Catalogs";

/** Einheiten & Gruppen in Reitern, Bezeichnungen änderbar (0.5.1). */

const me = (permissions: string[]): Me => ({
  id: "u1",
  username: "erik.erp",
  display_name: "Erik ERP",
  roles: [],
  permissions,
  auth_source: "local",
  must_change_password: false,
  totp_enabled: false,
} as unknown as Me);

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

type Call = { url: string; method: string; body: unknown };
function mockApi(handler: (url: string, method: string) => Promise<Response>) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return handler(url, method);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

const term = { id: "z1", kind: "payment_terms", name: "14 Tage netot", code: "Z14", is_active: true, usage: 3 };

describe("Einheiten & Gruppen", () => {
  it("gliedert in Reiter Artikel, Lager, Auftragsbearbeitung und Fibu", async () => {
    mockApi((url) => {
      if (url.endsWith("/units")) return json([{ id: "u", code: "Stk", name: "Stück", dimension: "count", factor: null, unece_code: "H87", is_active: true, usage: 1 }]);
      if (url.includes("kind=payment_method")) return json([{ ...term, id: "p1", kind: "payment_method", name: "Überweisung", code: null }]);
      if (url.includes("kind=payment_terms")) return json([term]);
      return json([]);
    });
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Artikel", "Lager", "Auftragsbearbeitung", "Fibu"]);
    expect(await screen.findByRole("heading", { name: "Einheiten" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Preisgruppen" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Zahlungsbedingungen" })).toBeNull();

    const lager = screen.getByRole("tab", { name: "Lager" });
    fireEvent.keyDown(screen.getByRole("tab", { name: "Artikel" }), { key: "ArrowRight" });
    expect(lager).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByRole("heading", { name: "Buchungsgründe" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Chargenarten" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Auftragsbearbeitung" }));
    expect(await screen.findByRole("heading", { name: "Zahlungsbedingungen" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Versandbedingungen" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Zahlungsarten" })).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Fibu" }));
    expect(await screen.findByRole("heading", { name: "Zahlungsarten" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Sachkonten" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Steuersätze" })).toBeInTheDocument();
  });

  it("pflegt Sachkonten: anlegen, umbenennen, Nummer gesperrt sobald verwendet (0.8.0, Nr. 89)", async () => {
    let rows = [
      { id: "a1", number: "08400", name: "Erlöse 19 %", is_active: true, usage: 2, number_locked: true },
      { id: "a2", number: "8300", name: "Erlöse 7 %", is_active: true, usage: 0, number_locked: false },
    ];
    const calls = mockApi((url, method) => {
      if (url.endsWith("/gl-accounts") && method === "POST") {
        rows = [...rows, { id: "a3", number: "8410", name: "Lohnarbeiten", is_active: true, usage: 0, number_locked: false }];
        return json(rows[2], 201);
      }
      if (url.endsWith("/gl-accounts/a2") && method === "PATCH") {
        rows = rows.map((r) => (r.id === "a2" ? { ...r, is_active: false } : r));
        return json(rows[1]);
      }
      if (url.endsWith("/gl-accounts")) return json(rows);
      return json([]);
    });
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Fibu" }));
    const section = (await screen.findByRole("heading", { name: "Sachkonten" })).closest("section") as HTMLElement;
    const used = (await within(section).findByText("08400")).closest("tr") as HTMLElement;
    // verwendete Kontonummer nicht mehr änderbar, Bezeichnung schon
    expect(within(used).queryByRole("button", { name: "Kontonummer 08400 ändern" })).toBeNull();
    expect(within(used).getByRole("button", { name: "Bezeichnung des Sachkontos 08400 ändern" })).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Kontonummer 8300 ändern" })).toBeInTheDocument();

    fireEvent.change(within(section).getByLabelText("Kontonummer"), { target: { value: "8410" } });
    fireEvent.change(within(section).getByLabelText("Bezeichnung des Sachkontos"), { target: { value: "Lohnarbeiten" } });
    fireEvent.click(within(section).getByRole("button", { name: "Anlegen" }));
    expect(await within(section).findByText("Sachkonto angelegt.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ number: "8410", name: "Lohnarbeiten" });
    expect(await within(section).findByText("8410")).toBeInTheDocument();

    const row = within(section).getByText("8300").closest("tr") as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Deaktivieren" }));
    await waitFor(() => expect(within(row).getByText("inaktiv")).toBeInTheDocument());
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ is_active: false });
  });

  it("Revision sieht die Sachkonten, kann sie aber nicht ändern", async () => {
    mockApi((url) =>
      url.endsWith("/gl-accounts")
        ? json([{ id: "a1", number: "8400", name: "Erlöse 19 %", is_active: true, usage: 0, number_locked: false }])
        : json([]),
    );
    render(<Catalogs me={me(["erp.items.read"])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Fibu" }));
    expect(await screen.findByText("Erlöse 19 %")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Kontonummer 8400 ändern" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Anlegen" })).toBeNull();
  });

  it("ändert die Bezeichnung einer verwendeten Zahlungsbedingung", async () => {
    let current = term;
    const calls = mockApi((url, method) => {
      if (url.endsWith("/partner-terms/z1") && method === "PATCH") {
        current = { ...term, name: "14 Tage netto" };
        return json(current);
      }
      if (url.includes("/partner-terms?kind=payment_terms")) return json([current]);
      return json([]);
    });
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Auftragsbearbeitung" }));
    fireEvent.click(await screen.findByRole("button", { name: "Bezeichnung 14 Tage netot ändern" }));
    const input = screen.getByLabelText("Bezeichnung 14 Tage netot");
    const form = input.closest("form")!;
    // unverändert oder leer: nichts zu übernehmen
    expect(within(form).getByRole("button", { name: "Übernehmen" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "  " } });
    expect(within(form).getByRole("button", { name: "Übernehmen" })).toBeDisabled();
    fireEvent.change(input, { target: { value: " 14 Tage netto " } });
    fireEvent.click(within(form).getByRole("button", { name: "Übernehmen" }));
    await waitFor(() => expect(screen.getByText("Bezeichnung geändert.")).toBeInTheDocument());
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ name: "14 Tage netto" });
    expect(await screen.findByText("14 Tage netto")).toBeInTheDocument();
    // Kennung leeren wird null
    fireEvent.click(screen.getByRole("button", { name: "Kennung 14 Tage netto ändern" }));
    const code = screen.getByLabelText("Kennung 14 Tage netto");
    fireEvent.change(code, { target: { value: "" } });
    fireEvent.click(within(code.closest("form")!).getByRole("button", { name: "Übernehmen" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(2));
    expect(calls.filter((c) => c.method === "PATCH")[1].body).toEqual({ code: null });
  });

  it("ohne Pflegerecht: keine Schaltfläche zum Ändern; Fehler des Servers wird angezeigt", async () => {
    mockApi((url, method) => {
      if (method === "PATCH") return json({ detail: "Diesen Namen gibt es schon." }, 409);
      if (url.includes("/partner-terms?kind=payment_terms")) return json([term]);
      return json([]);
    });
    const { unmount } = render(<Catalogs me={me([])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Auftragsbearbeitung" }));
    expect(await screen.findByText("14 Tage netot")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /ändern$/ })).toBeNull();
    unmount();
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Auftragsbearbeitung" }));
    fireEvent.click(await screen.findByRole("button", { name: "Bezeichnung 14 Tage netot ändern" }));
    const input = screen.getByLabelText("Bezeichnung 14 Tage netot");
    fireEvent.change(input, { target: { value: "30 Tage" } });
    fireEvent.click(within(input.closest("form")!).getByRole("button", { name: "Übernehmen" }));
    expect(await screen.findByText("Diesen Namen gibt es schon.")).toBeInTheDocument();
    expect(screen.getByLabelText("Bezeichnung 14 Tage netot")).toHaveValue("30 Tage"); // Eingabe bleibt
  });
});
