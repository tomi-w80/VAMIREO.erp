import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Items } from "./Items";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const LAGER: Me = {
  id: "u",
  username: "lisa.lager",
  display_name: "Lisa Lager",
  roles: ["erp_storekeeper"],
  permissions: ["erp.items.read"],
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};

const item = (n: number, group: string | null = "Kaffee") => ({
  id: `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`,
  item_number: String(400000 + n),
  name1: `Artikel ${n}`,
  name2: null,
  item_type: "purchased",
  unit: "Stk",
  pack_quantity: null,
  pack_unit: null,
  barcode: null,
  group,
  is_passive: false,
  passive_since: null,
  passive_now: false,
});

const GROUPS = [
  { id: "g-kaffee", name: "Kaffee", is_active: true, kind: null, usage: 2 },
  { id: "g-alt", name: "Altbestand", is_active: false, kind: null, usage: 0 },
];
const FORMATS = [
  { key: "a4-3x8", label: "A4-Bogen, 3 × 8", per_page: 24 },
  { key: "roll-100x50", label: "Etikettendrucker 100 × 50 mm", per_page: 1 },
];

function mockApi(
  pages: (url: string) => { total: number; items: ReturnType<typeof item>[] },
) {
  const urls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);
    urls.push(url);
    if (url.includes("/item-groups")) return json(GROUPS);
    if (url.includes("/labels/formats")) return json(FORMATS);
    return json(pages(url));
  });
  return urls;
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("Artikelliste: Filter Artikelgruppe", () => {
  it("filtert nach Gruppe und nach „ohne Artikelgruppe“", async () => {
    const urls = mockApi(() => ({ total: 1, items: [item(1)] }));
    render(<Items me={LAGER} />);
    const select = await screen.findByLabelText("Artikelgruppe");
    expect(
      await screen.findByRole("option", { name: "Altbestand (deaktiviert)" }),
    ).toBeInTheDocument();
    fireEvent.change(select, { target: { value: "g-kaffee" } });
    await waitFor(() =>
      expect(urls.some((u) => u.includes("group_id=g-kaffee"))).toBe(true),
    );
    fireEvent.change(select, { target: { value: "none" } });
    await waitFor(() => expect(urls.at(-1)).toContain("no_group=true"));
    expect(urls.at(-1)).not.toContain("group_id");
    expect(
      screen.getByRole("columnheader", { name: "Gruppe" }),
    ).toBeInTheDocument();
  });
});

describe("Artikelliste: Etiketten für mehrere Artikel", () => {
  it("merkt sich die Auswahl über Seiten hinweg und druckt alle im selben Format", async () => {
    mockApi((url) =>
      url.includes("offset=50")
        ? { total: 60, items: [item(51)] }
        : { total: 60, items: [item(1), item(2), item(3)] },
    );
    render(<Items me={LAGER} />);
    fireEvent.click(
      await screen.findByLabelText("400001 für Etiketten auswählen"),
    );
    fireEvent.click(screen.getByLabelText("400003 für Etiketten auswählen"));
    fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
    fireEvent.click(
      await screen.findByLabelText("400051 für Etiketten auswählen"),
    );
    expect(
      screen.getByRole("region", { name: "Auswahl für Etiketten" }),
    ).toHaveTextContent("3 Artikel ausgewählt");

    fireEvent.click(screen.getByRole("button", { name: "Etiketten drucken" }));
    expect(
      await screen.findByText("Etiketten für 3 ausgewählte Artikel"),
    ).toBeInTheDocument();
    // ein Format für alle
    expect(screen.getAllByLabelText("Format")).toHaveLength(1);
    fireEvent.change(await screen.findByLabelText("Format"), {
      target: { value: "roll-100x50" },
    });
    fireEvent.change(screen.getByLabelText("Anzahl Etiketten 400003"), {
      target: { value: "4" },
    });
    const link = screen.getByRole("link", { name: "PDF öffnen und drucken" });
    const href = new URL(link.getAttribute("href") ?? "", "http://x");
    expect(href.pathname).toBe("/api/erp/v1/labels/items.pdf");
    expect(href.searchParams.get("format")).toBe("roll-100x50");
    expect(href.searchParams.getAll("items")).toEqual([
      `${item(1).id}:1`,
      `${item(3).id}:4`,
      `${item(51).id}:1`,
    ]);

    fireEvent.click(screen.getByRole("button", { name: "Auswahl aufheben" }));
    expect(
      screen.queryByRole("region", { name: "Auswahl für Etiketten" }),
    ).toBeNull();
    expect(
      screen.queryByRole("link", { name: "PDF öffnen und drucken" }),
    ).toBeNull();
  });

  it("wählt die ganze Seite aus, aber höchstens 100 Artikel je Druck", async () => {
    const many = Array.from({ length: 120 }, (_, i) => item(i + 1));
    mockApi(() => ({ total: 120, items: many }));
    render(<Items me={LAGER} />);
    fireEvent.click(
      await screen.findByLabelText(
        "Alle Artikel dieser Seite für Etiketten auswählen",
      ),
    );
    expect(
      screen.getByRole("region", { name: "Auswahl für Etiketten" }),
    ).toHaveTextContent("100 Artikel ausgewählt");
    expect(screen.getByText(/höchstens 100 je Druck/)).toBeInTheDocument();
    expect(
      screen.getByLabelText("400101 für Etiketten auswählen"),
    ).toBeDisabled();
    expect(
      screen.getByLabelText("400100 für Etiketten auswählen"),
    ).toBeChecked();
    // abwählen gibt wieder frei
    fireEvent.click(screen.getByLabelText("400100 für Etiketten auswählen"));
    expect(
      screen.getByLabelText("400101 für Etiketten auswählen"),
    ).toBeEnabled();
  });
});
