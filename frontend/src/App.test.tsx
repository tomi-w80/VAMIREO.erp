import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const ME = {
  id: "u1",
  username: "anna.beispiel",
  display_name: "Anna Beispiel",
  roles: ["erp_storekeeper"],
  permissions: ["erp.items.read", "erp.stock.read", "erp.stock.post"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "csrf-123",
};
function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Simuliert die API: nicht angemeldet, bis /auth/login aufgerufen wurde. */
function mockApi() {
  let loggedIn = false;
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/auth/me")) return loggedIn ? json(ME) : json({ detail: "x" }, 401);
    if (url.endsWith("/auth/login")) {
      const body = JSON.parse(String(init?.body));
      if (body.password !== "richtig") {
        return json({ detail: "Benutzername oder Passwort ist falsch." }, 401);
      }
      loggedIn = true;
      return json(ME);
    }
    if (url.endsWith("/auth/logout")) {
      loggedIn = false;
      return new Response(null, { status: 204 });
    }
    return json({ detail: "unbekannt" }, 404);
  });
}

afterEach(() => vi.restoreAllMocks());

async function login(password: string) {
  fireEvent.change(await screen.findByLabelText("Benutzername"), {
    target: { value: "anna.beispiel" },
  });
  fireEvent.change(screen.getByLabelText("Passwort"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Anmelden" }));
}

describe("App", () => {
  it("zeigt die Anmeldung, wenn niemand angemeldet ist", async () => {
    mockApi();
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Anmelden" })).toBeInTheDocument();
  });

  it("zeigt Fehlermeldung bei falschem Passwort", async () => {
    mockApi();
    render(<App />);
    await login("falsch");
    expect(await screen.findByRole("alert")).toHaveTextContent("falsch");
  });

  it("zeigt nach Anmeldung die ERP-Übersicht und die Navigation", async () => {
    mockApi();
    render(<App />);
    await login("richtig");
    expect(await screen.findByRole("heading", { name: "Guten Tag, Anna Beispiel" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Hauptnavigation" });
    expect(nav).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["erp", "sys"]);
  });

  it("sendet das CSRF-Token beim Abmelden", async () => {
    const fetchMock = mockApi();
    render(<App />);
    await login("richtig");
    fireEvent.click(await screen.findByRole("button", { name: "Abmelden" }));
    expect(await screen.findByText("Sie wurden abgemeldet.")).toBeInTheDocument();
    const logoutCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/auth/logout"));
    const headers = logoutCall?.[1]?.headers as Record<string, string>;
    expect(headers["X-CSRF-Token"]).toBe("csrf-123");
  });
});
