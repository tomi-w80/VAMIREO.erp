import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api, ApiError } from "../api";
import { ConnectionBanner } from "./ConnectionBanner";
import { isOffline, resetConnectionForTests } from "./connection";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => resetConnectionForTests());
afterEach(() => {
  vi.restoreAllMocks();
  resetConnectionForTests();
});

describe("Verbindungszustand (TA-W02)", () => {
  it("meldet keine Verbindung, wenn eine Anfrage den Server nicht erreicht", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api("/erp/items")).rejects.toBeInstanceOf(ApiError);
    expect(isOffline()).toBe(true);
  });

  it("bleibt verbunden bei einer Fehlerantwort des Servers (z. B. 403 oder 500)", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ detail: "Keine Berechtigung." }, 403));
    await expect(api("/erp/items")).rejects.toMatchObject({ status: 403 });
    expect(isOffline()).toBe(false);
  });

  it("gilt wieder als verbunden, sobald eine Antwort kommt", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(api("/erp/items")).rejects.toBeInstanceOf(ApiError);
    expect(isOffline()).toBe(true);
    fetchMock.mockResolvedValueOnce(json([]));
    await api("/erp/items");
    expect(isOffline()).toBe(false);
  });

  it("folgt der Meldung des Browsers (offline/online)", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ status: "ok" }));
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(isOffline()).toBe(true);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(isOffline()).toBe(false);
  });
});

describe("Hinweis „Keine Verbindung zum Server“", () => {
  it("erscheint ohne Verbindung und verschwindet nach erfolgreicher Prüfung", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    render(<ConnectionBanner />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await act(async () => {
      await api("/erp/items").catch(() => undefined);
    });
    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent("Keine Verbindung zum Server.");
    expect(banner).toHaveTextContent("arbeitet nur mit Verbindung");

    fetchMock.mockResolvedValueOnce(json({ status: "ok" }));
    fireEvent.click(screen.getByRole("button", { name: "Erneut prüfen" }));
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(String(fetchMock.mock.calls.at(-1)?.[0])).toBe("/api/health");
  });

  it("bleibt sichtbar, wenn die Prüfung den Server weiter nicht erreicht", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    render(<ConnectionBanner />);
    await act(async () => {
      await api("/erp/items").catch(() => undefined);
    });
    fireEvent.click(screen.getByRole("button", { name: "Erneut prüfen" }));
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("Start ohne Verbindung", () => {
  it("zeigt die Seite „Keine Verbindung“ statt der Anmeldung", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Keine Verbindung" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Anmelden" })).not.toBeInTheDocument();
  });

  it("zeigt auf der Seite „Keine Verbindung“ keinen zusätzlichen Hinweisbalken", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    render(
      <>
        <ConnectionBanner />
        <App />
      </>,
    );
    expect(await screen.findByRole("heading", { name: "Keine Verbindung" })).toBeInTheDocument();
    expect(isOffline()).toBe(true);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("lädt nach „Erneut versuchen“ die Anmeldung, wenn der Server wieder erreichbar ist", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    render(<App />);
    const retry = await screen.findByRole("button", { name: "Erneut versuchen" });
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/auth/me") ? json({ detail: "x" }, 401) : json({}, 404),
    );
    fireEvent.click(retry);
    expect(await screen.findByRole("heading", { name: "Anmelden" })).toBeInTheDocument();
  });

  it("zeigt bei nicht angemeldeter Person weiterhin die Anmeldung (kein Fehlalarm)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).endsWith("/auth/me") ? json({ detail: "x" }, 401) : json({}, 404),
    );
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Anmelden" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Keine Verbindung" })).not.toBeInTheDocument();
  });
});
