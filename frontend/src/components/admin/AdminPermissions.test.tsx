import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminPermissions } from "./AdminPermissions";

const MATRIX = {
  roles: [
    { key: "erp_storekeeper", label: "Lager" },
    { key: "erp_lead", label: "Lagerleitung" },
    { key: "erp_admin", label: "ERP-Administration" },
  ],
  permissions: [
    { key: "erp.stock.correct", area: "Lager", label: "Bestand korrigieren", assignable: ["erp_storekeeper", "erp_lead", "erp_admin"], defaults: ["erp_lead", "erp_admin"], hint: null },
    { key: "erp.forms.manage", area: "Auftragsbearbeitung", label: "Formulare für Belege pflegen", assignable: ["erp_admin"], defaults: ["erp_admin"], hint: "betrifft alle Belege" },
  ],
  grants: { erp_storekeeper: [], erp_lead: ["erp.stock.correct"], erp_admin: ["erp.forms.manage", "erp.stock.correct"] },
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
    const box = await screen.findByLabelText("Lager: Bestand korrigieren");
    expect(box).not.toBeChecked();
    // nicht vergebbar: keine Checkbox für Lagerleitung bei Formularen
    expect(screen.queryByLabelText("Lagerleitung: Formulare für Belege pflegen")).toBeNull();
    expect(screen.getByRole("button", { name: "Keine Änderungen" })).toBeDisabled();

    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "1 Änderung speichern" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(puts).toEqual([
      {
        grants: {
          erp_storekeeper: ["erp.stock.correct"],
          erp_lead: ["erp.stock.correct"],
          erp_admin: ["erp.forms.manage", "erp.stock.correct"],
        },
      },
    ]);
  });
});
