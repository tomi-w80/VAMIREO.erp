import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminAudit } from "./AdminAudit";
import { AdminSettings } from "./AdminSettings";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("Sys → Einstellungen: VAMIREO-Anwendungen (HL-405)", () => {
  const APPS = { apps: [{ name: "VAMIREO.doku", url: "" }, { name: "VAMIREO.project", url: "" }] };

  it("speichert Adressen und Reihenfolge", async () => {
    const calls: { method: string; body?: string }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_, init) => {
      calls.push({ method: init?.method ?? "GET", body: init?.body as string });
      return json(APPS);
    });
    render(<AdminSettings />);
    fireEvent.change(await screen.findByLabelText("Adresse von VAMIREO.doku"), { target: { value: "https://doku.example" } });
    fireEvent.click(screen.getByRole("button", { name: "VAMIREO.project nach oben" }));
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(screen.getByText(/Gespeichert/)).toBeInTheDocument());
    const put = calls.find((c) => c.method === "PUT")!;
    expect(JSON.parse(put.body!)).toEqual({
      apps: [
        { name: "VAMIREO.project", url: "" },
        { name: "VAMIREO.doku", url: "https://doku.example" },
      ],
    });
  });

  it("zeigt die Ablehnung des Servers an", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_, init) =>
      init?.method === "PUT" ? json({ detail: "Nur Adressen mit https:// sind erlaubt." }, 422) : json(APPS),
    );
    render(<AdminSettings />);
    fireEvent.click(await screen.findByRole("button", { name: "Speichern" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("https://");
  });
});

describe("Sys → Audit-Protokoll", () => {
  const PAGE = {
    total: 2,
    actions: ["auth.login", "user.created"],
    entries: [
      { id: "1", occurred_at: "2026-12-12T09:00:00Z", actor_id: "a1", actor_name: "Sabine System", action: "user.created", entity: "user", entity_id: "u9", details: null },
      { id: "2", occurred_at: "2026-12-12T08:00:00Z", actor_id: null, actor_name: "System", action: "auth.login", entity: null, entity_id: null, details: { reason: "test" } },
    ],
  };

  it("filtert nach Aktion und Person", async () => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(String(input));
      return json(PAGE);
    });
    render(<AdminAudit />);
    expect(await screen.findByText("user.created", { selector: "code" })).toBeInTheDocument();
    expect(screen.getByText("reason: test")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Aktion"), { target: { value: "auth." } });
    await waitFor(() => expect(urls.at(-1)).toContain("action=auth."));
    fireEvent.click(screen.getByRole("button", { name: "Sabine System" }));
    await waitFor(() => expect(urls.at(-1)).toContain("actor_id=a1"));
    fireEvent.click(screen.getByRole("button", { name: "Filter aufheben" }));
    await waitFor(() => expect(urls.at(-1)).not.toContain("actor_id"));
  });

  it("zeigt Fehler des Servers", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ detail: "Keine Berechtigung." }, 403));
    render(<AdminAudit />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Keine Berechtigung.");
  });
});
