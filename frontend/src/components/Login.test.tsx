import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NO_AUTO_WINDOWS_LOGIN, type Me } from "../api";
import { Login } from "./Login";

const json = (b: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json", ...headers } });

const ME = { id: "u1", username: "mmeyer", display_name: "Monika Meyer", roles: [], csrf_token: "t" } as unknown as Me;

type Setup = { available: boolean; auto_login: boolean; kerberos?: () => Response };

function mockServer({ available, auto_login, kerberos }: Setup) {
  const posts: { url: string; headers: Record<string, string> }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/auth/kerberos") && init?.method === "POST") {
      posts.push({ url, headers: init.headers as Record<string, string> });
      return kerberos ? kerberos() : json(ME);
    }
    if (url.endsWith("/auth/kerberos")) return json({ available, auto_login });
    return json({});
  });
  return posts;
}

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe("Anmeldeseite mit Windows-Anmeldung (HL-403, TA-SSO25)", () => {
  it("ohne Einrichtung keine Schaltfläche und kein Versuch", async () => {
    const posts = mockServer({ available: false, auto_login: false });
    render(<Login notice={null} onLoggedIn={() => {}} />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Mit Windows-Anmeldung anmelden" })).toBeNull();
    expect(posts).toHaveLength(0);
  });

  it("meldet automatisch an, mit eigenem Kopf", async () => {
    const posts = mockServer({ available: true, auto_login: true });
    const onLoggedIn = vi.fn();
    render(<Login notice={null} onLoggedIn={onLoggedIn} />);
    await waitFor(() => expect(onLoggedIn).toHaveBeenCalledWith(ME));
    expect(posts[0].headers["X-VAMIREO-Login"]).toBe("1");
  });

  it("nach bewusstem Abmelden kein automatischer Versuch, aber die Schaltfläche", async () => {
    sessionStorage.setItem(NO_AUTO_WINDOWS_LOGIN, "1");
    const posts = mockServer({ available: true, auto_login: true });
    const onLoggedIn = vi.fn();
    render(<Login notice="Sie wurden abgemeldet." onLoggedIn={onLoggedIn} />);
    const button = await screen.findByRole("button", { name: "Mit Windows-Anmeldung anmelden" });
    expect(posts).toHaveLength(0);
    fireEvent.click(button);
    await waitFor(() => expect(onLoggedIn).toHaveBeenCalledWith(ME));
    expect(sessionStorage.getItem(NO_AUTO_WINDOWS_LOGIN)).toBeNull();
  });

  it("scheitert der automatische Versuch, bleibt die normale Anmeldung ohne Fehlermeldung", async () => {
    const posts = mockServer({
      available: true,
      auto_login: true,
      kerberos: () => json({ detail: "Windows-Anmeldung wird angefordert.", code: "negotiate" }, 401, { "WWW-Authenticate": "Negotiate" }),
    });
    render(<Login notice={null} onLoggedIn={() => {}} />);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(screen.getByLabelText("Benutzername")).toBeEnabled();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("Schaltfläche ohne Ticket: verständliche Meldung", async () => {
    mockServer({
      available: true,
      auto_login: false,
      kerberos: () => json({ detail: "Windows-Anmeldung wird angefordert.", code: "negotiate" }, 401),
    });
    render(<Login notice={null} onLoggedIn={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Mit Windows-Anmeldung anmelden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("keine Windows-Anmeldung mitgeschickt");
    expect(screen.getByRole("button", { name: "Anmelden" })).toBeEnabled();
  });
});
