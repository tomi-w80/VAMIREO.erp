import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { FirstPassword } from "./FirstPassword";

const ME: Me = {
  id: "u1",
  username: "neu.kollegin",
  display_name: "Erika Neumann",
  roles: ["staff"],
  permissions: [],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: true,
  csrf_token: "t",
};

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

function fill(current: string, next: string, repeat: string) {
  fireEvent.change(screen.getByLabelText(/Bisheriges Passwort/), { target: { value: current } });
  fireEvent.change(screen.getByLabelText(/^Neues Passwort\s*mindestens/), { target: { value: next } });
  fireEvent.change(screen.getByLabelText("Neues Passwort wiederholen"), { target: { value: repeat } });
  fireEvent.click(screen.getByRole("button", { name: "Passwort festlegen" }));
}

describe("Eigenes Passwort bei der ersten Anmeldung", () => {
  it("setzt das neue Passwort und meldet den Erfolg", async () => {
    const calls: { url: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), body: JSON.parse(String(init?.body)) });
      return new Response(null, { status: 204 });
    });
    const onChanged = vi.fn();
    render(<FirstPassword me={ME} onChanged={onChanged} onLogout={() => {}} />);
    expect(screen.getByText(/Guten Tag Erika Neumann/)).toBeInTheDocument();
    fill("Start-Passwort-2026", "Mein-eigenes-Passwort-1", "Mein-eigenes-Passwort-1");
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(calls[0].url).toContain("/me/password");
    expect(calls[0].body).toEqual({
      current_password: "Start-Passwort-2026",
      new_password: "Mein-eigenes-Passwort-1",
    });
  });

  it("prüft die Wiederholung, bevor etwas gesendet wird", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<FirstPassword me={ME} onChanged={() => {}} onLogout={() => {}} />);
    fill("Start-Passwort-2026", "Mein-eigenes-Passwort-1", "Anderes-Passwort-22");
    expect(screen.getByRole("alert")).toHaveTextContent("stimmen nicht überein");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("zeigt die Meldung des Servers und erlaubt das Abmelden", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ detail: "Das aktuelle Passwort ist nicht richtig." }, 422),
    );
    const onChanged = vi.fn();
    const onLogout = vi.fn();
    render(<FirstPassword me={ME} onChanged={onChanged} onLogout={onLogout} />);
    fill("falsch-falsch-1", "Mein-eigenes-Passwort-1", "Mein-eigenes-Passwort-1");
    expect(await screen.findByRole("alert")).toHaveTextContent("nicht richtig");
    expect(onChanged).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Abmelden" }));
    expect(onLogout).toHaveBeenCalled();
  });
});
