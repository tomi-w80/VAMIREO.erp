import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { MfaSetupPage, MfaVerifyPage } from "./Mfa";

const ME: Me = {
  id: "u1",
  username: "sabine.sys",
  display_name: "Sabine System",
  roles: [],
  permissions: [],
  features: [],
  organization_name: null,
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};
const json = (b: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("Zwei-Faktor-Anmeldung (HL-401)", () => {
  it("bestätigt die Anmeldung mit dem Code", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json(null, 204));
    const onDone = vi.fn();
    render(<MfaVerifyPage me={ME} onDone={onDone} onLogout={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Wiederherstellungscode/), { target: { value: " 123456 " } });
    fireEvent.click(screen.getByRole("button", { name: "Bestätigen" }));
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/api/auth/mfa/verify");
    expect(JSON.parse(init!.body as string)).toEqual({ code: "123456" });
  });

  it("zeigt einen falschen Code als Fehler und bleibt auf der Seite", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ detail: "Der Code stimmt nicht." }, 401));
    const onDone = vi.fn();
    render(<MfaVerifyPage me={ME} onDone={onDone} onLogout={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Wiederherstellungscode/), { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Bestätigen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Der Code stimmt nicht.");
    expect(onDone).not.toHaveBeenCalled();
  });

  it("richtet ein: QR-Code, Schlüssel, Code bestätigen, Wiederherstellungscodes sichern", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/setup"))
        return json({ secret: "ABCDEFGHIJKLMNOP", uri: "otpauth://totp/x", qr_svg: "<svg/>" });
      return json({ recovery_codes: ["aaaa1111-bbbb2222", "cccc3333-dddd4444"] });
    });
    const onDone = vi.fn();
    render(<MfaSetupPage me={ME} onDone={onDone} onLogout={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Einrichtung starten" }));
    expect(await screen.findByRole("img", { name: /QR-Code/ })).toHaveAttribute("src", expect.stringMatching(/^data:image\/svg\+xml/));
    expect(screen.getByText("ABCD EFGH IJKL MNOP")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Sechsstelliger Code aus der App"), { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: "Code bestätigen" }));
    expect(await screen.findByText("aaaa1111-bbbb2222")).toBeInTheDocument();
    // Erst nach Bestätigung, dass die Codes gesichert sind
    const next = screen.getByRole("button", { name: "Weiter" });
    expect(next).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/sicher aufbewahrt/));
    fireEvent.click(next);
    expect(onDone).toHaveBeenCalled();
  });
});
