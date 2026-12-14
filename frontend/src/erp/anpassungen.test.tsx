import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { ErpImport } from "./ErpImport";
import { Partners } from "./Partners";
import { cleanCode, findItemByCode, ScanButton, scanSupported } from "./Scanner";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const LEITUNG: Me = {
  id: "u",
  username: "leo.leitung",
  display_name: "Leo Leitung",
  roles: ["erp_lead"],
  permissions: ["erp.items.csv", "erp.items.edit", "erp.partners.edit", "erp.partners.read"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};

const item = (item_number: string, barcode: string | null = null) => ({
  id: `id-${item_number}`,
  item_number,
  name1: "Testartikel",
  name2: null,
  item_type: "purchased",
  unit: "Stk",
  pack_quantity: null,
  pack_unit: null,
  barcode,
  group: null,
  is_passive: false,
  passive_since: null,
  passive_now: false,
});

afterEach(() => {
  vi.restoreAllMocks();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

describe("Kamera-Scan", () => {
  it("säubert gelesene Codes", () => {
    expect(cleanCode("  000815\r\n")).toBe("000815");
    expect(cleanCode("A\u0000B")).toBe("AB");
    expect(cleanCode("")).toBeNull();
    expect(cleanCode("x".repeat(201))).toBeNull();
  });

  it("findet Artikel nur bei exakter Nummer oder exaktem Barcode", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ total: 3, items: [item("0008150"), item("000815"), item("1", "4012345678901")] }),
    );
    expect((await findItemByCode("000815"))?.item_number).toBe("000815");
    expect((await findItemByCode("4012345678901"))?.item_number).toBe("1");
    expect(await findItemByCode("00081")).toBeNull();
  });

  it("Knopf erscheint nur, wenn das Gerät eine Kamera anbietet", () => {
    const { rerender } = render(<ScanButton onScan={() => {}} />);
    expect(scanSupported()).toBe(false);
    expect(screen.queryByRole("button", { name: "Mit Kamera scannen" })).toBeNull();
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia: vi.fn() }, configurable: true });
    rerender(<ScanButton onScan={() => {}} label="Artikel scannen" />);
    expect(screen.getByRole("button", { name: "Scannen – Artikel scannen" })).toBeInTheDocument();
  });

  it("meldet verweigerten Kamerazugriff verständlich", async () => {
    const denied = Object.assign(new Error("denied"), { name: "NotAllowedError" });
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: vi.fn().mockRejectedValue(denied) },
      configurable: true,
    });
    render(<ScanButton onScan={() => {}} label="Artikel scannen" />);
    fireEvent.click(screen.getByRole("button", { name: "Scannen – Artikel scannen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Zugriff auf die Kamera ist nicht erlaubt");
    expect(screen.getByRole("dialog", { name: "Artikel scannen" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Partner-Import", () => {
  it("schickt die gewählte Art (Kunden) mit Vorschau und Import", async () => {
    const forms: FormData[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      forms.push(init?.body as FormData);
      return json({
        kind: "partners",
        checksum: "c".repeat(64),
        delimiter: ";",
        columns: { "Kunden-Nr.": "Partnernummer" },
        counts: { new: 1, changed: 0, unchanged: 0, error: 0 },
        file_errors: [],
        file_warnings: [],
        rows: [{ line: 2, key: "0815", status: "new", errors: [], changes: {} }],
        executed: false,
      });
    });
    render(<ErpImport me={LEITUNG} initial="partners" />);
    expect(screen.getByLabelText("Kunden und Lieferanten")).toBeChecked();
    fireEvent.click(screen.getByLabelText("Kunden"));
    const file = new File(["Kunden-Nr.;Name1\n0815;Weltladen\n"], "kunden.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("CSV-Datei"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /Datei prüfen/ }));
    await waitFor(() => expect(forms).toHaveLength(1));
    expect(forms[0].get("role")).toBe("customer");
  });
});

describe("Konditionen", () => {
  it("bietet nur aktive Einträge der passenden Art zur Auswahl", async () => {
    const terms = [
      { id: "t1", kind: "payment_terms", name: "14 Tage netto", code: "Z14", is_active: true, usage: 0 },
      { id: "t2", kind: "payment_terms", name: "alt", code: null, is_active: false, usage: 0 },
      { id: "t3", kind: "payment_method", name: "Überweisung", code: null, is_active: true, usage: 0 },
    ];
    const sent: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/partner-terms")) return json(terms);
      if (init?.method === "POST") {
        sent.push(JSON.parse(String(init.body)));
        return json({ id: "p" }, 201);
      }
      return json([]);
    });
    render(<Partners me={LEITUNG} />);
    fireEvent.click(await screen.findByRole("button", { name: "+ Neuer Partner" }));
    const select = await screen.findByLabelText(/Zahlungsbedingung/);
    await screen.findByRole("option", { name: "14 Tage netto" });
    expect(Array.from((select as HTMLSelectElement).options).map((o) => o.textContent)).toEqual(["– keine –", "14 Tage netto"]);
    fireEvent.change(select, { target: { value: "t1" } });
    fireEvent.change(screen.getByLabelText("Partnernummer"), { target: { value: "0815" } });
    fireEvent.change(screen.getByLabelText("Name / Firma"), { target: { value: "Weltladen" } });
    fireEvent.click(screen.getByRole("button", { name: "Partner anlegen" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ partner_number: "0815", payment_terms_id: "t1", shipping_terms_id: null, payment_method_id: null });
  });
});
