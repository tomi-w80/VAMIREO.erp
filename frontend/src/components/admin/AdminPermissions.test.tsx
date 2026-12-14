import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminPermissions } from "./AdminPermissions";

const MATRIX = {
  roles: [
    { key: "staff", label: "Betreuungskraft" },
    { key: "lead", label: "Leitung" },
    { key: "org_admin", label: "Organisationsadministration" },
  ],
  permissions: [
    { key: "contacts.archive", area: "Kontakte", label: "Kontaktpersonen archivieren", assignable: ["staff", "lead", "org_admin"], defaults: ["lead", "org_admin"], hint: null },
    { key: "clients.manage", area: "Klienten & Gruppen", label: "Klientenstammdaten", assignable: ["org_admin"], defaults: ["org_admin"], hint: "betrifft alle Klienten" },
  ],
  grants: { staff: [], lead: ["contacts.archive"], org_admin: ["clients.manage", "contacts.archive"] },
};

const json = (b: unknown) => new Response(JSON.stringify(b), { headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("Rollen & Rechte", () => {
  it("setzt ein Häkchen und speichert die vollständige Matrix", async () => {
    const puts: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/history")) return json([]);
      if (init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return json(MATRIX);
      }
      return json(MATRIX);
    });
    const onSaved = vi.fn();
    render(<AdminPermissions onSaved={onSaved} />);
    const box = await screen.findByLabelText("Betreuungskraft: Kontaktpersonen archivieren");
    expect(box).not.toBeChecked();
    // nicht vergebbar: keine Checkbox für Leitung bei Klientenstammdaten
    expect(screen.queryByLabelText("Leitung: Klientenstammdaten")).toBeNull();
    expect(screen.getByRole("button", { name: "Keine Änderungen" })).toBeDisabled();

    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "1 Änderung speichern" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(puts).toEqual([
      {
        grants: {
          staff: ["contacts.archive"],
          lead: ["contacts.archive"],
          org_admin: ["clients.manage", "contacts.archive"],
        },
      },
    ]);
  });
});
