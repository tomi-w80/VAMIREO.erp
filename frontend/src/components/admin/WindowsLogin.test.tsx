import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WindowsLoginSection, type KerberosStatus } from "./WindowsLogin";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const STATUS: KerberosStatus = {
  enabled: false,
  realm: "",
  auto_login: true,
  version: 0,
  active: false,
  keytab_present: true,
  keytab_entries: [
    { principal: "HTTP/erp.example.org@EXAMPLE.LOCAL", kvno: 3, enctype: "aes256-cts-hmac-sha1-96", strong: true },
    { principal: "HTTP/erp.example.org@EXAMPLE.LOCAL", kvno: 3, enctype: "arcfour-hmac (RC4)", strong: false },
  ],
  service_principal: "HTTP/erp.example.org@EXAMPLE.LOCAL",
  problems: ["Es ist kein Kerberos-Bereich (Realm) eingetragen, z. B. FIRMA.LOCAL."],
};

afterEach(() => vi.restoreAllMocks());

describe("Windows-Anmeldung in Sys (HL-403, TA-SSO24)", () => {
  it("zeigt Keytab ohne Schlüssel, Hinweise und speichert mit Version", async () => {
    const calls: { method: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      const method = init?.method ?? "GET";
      if (method === "PUT") {
        const body = JSON.parse(String(init?.body));
        calls.push({ method, body });
        return json({ ...STATUS, ...body, realm: "EXAMPLE.LOCAL", version: 1, active: true, problems: [] });
      }
      return json(STATUS);
    });
    render(<WindowsLoginSection />);
    expect(await screen.findByText("ausgeschaltet")).toBeInTheDocument();
    expect(screen.getByText(/kein Kerberos-Bereich/)).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getAllByText("HTTP/erp.example.org@EXAMPLE.LOCAL")).toHaveLength(2);
    expect(within(table).getByText(/RC4\) – unsicher/)).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Windows-Anmeldung einschalten"));
    fireEvent.change(screen.getByLabelText("Kerberos-Bereich (Realm)"), { target: { value: "example.local" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByText("eingeschaltet und nutzbar")).toBeInTheDocument();
    expect(screen.getByText("Gespeichert.")).toBeInTheDocument();
    expect(calls).toEqual([
      { method: "PUT", body: { enabled: true, realm: "example.local", auto_login: true, version: 0 } },
    ]);
    expect(screen.getByLabelText("Kerberos-Bereich (Realm)")).toHaveValue("EXAMPLE.LOCAL");
  });

  it("meldet einen Konflikt beim Speichern", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) =>
      init?.method === "PUT"
        ? json({ detail: "Die Einstellungen wurden inzwischen geändert. Bitte neu laden." }, 409)
        : json({ ...STATUS, keytab_present: false, keytab_entries: [] }),
    );
    render(<WindowsLoginSection />);
    expect(await screen.findByText("Keine Keytab hinterlegt.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("inzwischen geändert");
  });
});
