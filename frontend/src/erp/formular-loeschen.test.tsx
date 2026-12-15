import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormsAdmin } from "./Forms";
import type { ErpForm, FormVersion } from "./types";

/** Formulare löschen (0.37.4) – nur synthetische Daten. */

const json = (b: unknown, status = 200) =>
  new Response(b === null ? null : JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const version = (over: Partial<FormVersion> = {}): FormVersion => ({
  id: "v1",
  valid_from: "2026-12-07",
  filename: "test.pdf",
  size_bytes: 12000,
  sha256: "ab",
  page_count: 1,
  margin_top_first: "52.0",
  margin_top_later: "40.0",
  margin_bottom: "36.0",
  margin_left: "20.0",
  margin_right: "15.0",
  deletable: true,
  ...over,
});

const TEST: ErpForm = {
  id: "f1",
  name: "Testformular",
  kinds: ["invoice"],
  kind_labels: ["Rechnung"],
  is_active: true,
  user_ids: [],
  group_ids: [],
  versions: [version()],
  current_version_id: "v1",
  in_use: false,
};
const USED: ErpForm = {
  ...TEST,
  id: "f2",
  name: "Briefpapier Rösterei",
  versions: [version({ id: "v2", valid_from: "2026-12-01", deletable: false })],
  current_version_id: "v2",
  in_use: true,
};

type Call = { url: string; method: string };
function mockApi(forms: ErpForm[], onDelete?: (url: string) => Response) {
  const calls: Call[] = [];
  let list = forms;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({ url, method });
    if (method === "DELETE") {
      const response = onDelete ? onDelete(url) : json(null, 204);
      if (response.status === 204) list = list.filter((f) => !url.endsWith(`/forms/${f.id}`));
      return response;
    }
    if (url.endsWith("/forms/assignable")) return json({ users: [], groups: [] });
    if (url.endsWith("/forms")) return json(list);
    return json([]);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Formular löschen", () => {
  it("löscht ein Formular ohne Belege nach Rückfrage aus der Liste", async () => {
    const calls = mockApi([TEST, USED]);
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<FormsAdmin />);
    const row = (await screen.findByText("Testformular")).closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: "Formular Testformular löschen" }));
    expect(ask).toHaveBeenCalledWith(expect.stringContaining("Testformular"));
    await waitFor(() => expect(calls.find((c) => c.method === "DELETE")?.url).toMatch(/\/sales\/forms\/f1$/));
    expect(await screen.findByText("Formular „Testformular“ gelöscht.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Testformular")).toBeNull());
  });

  it("fragt nach und sendet bei Abbruch nichts", async () => {
    const calls = mockApi([TEST]);
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<FormsAdmin />);
    const row = (await screen.findByText("Testformular")).closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: /löschen/ }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    expect(screen.getByText("Testformular")).toBeInTheDocument();
  });

  it("Formular auf Belegen: kein Löschknopf, Hinweis auf Deaktivieren", async () => {
    mockApi([USED]);
    render(<FormsAdmin />);
    const row = (await screen.findByText("Briefpapier Rösterei")).closest("tr")!;
    expect(within(row).queryByRole("button", { name: /löschen/ })).toBeNull();
    fireEvent.click(within(row).getByRole("button", { name: "Bearbeiten" }));
    expect(await screen.findByText(/steht schon auf Belegen und lässt sich nicht löschen/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Formular löschen" })).toBeNull();
    // die gültige Fassung auf Belegen hat keinen Löschknopf
    const versions = screen.getByRole("heading", { name: "Fassungen" }).closest("section")!;
    expect(within(versions).queryByRole("button", { name: "Löschen" })).toBeNull();
  });

  it("löscht aus der Bearbeitung und schließt sie; Ablehnung des Servers wird gemeldet", async () => {
    let refuse = true;
    const calls = mockApi([TEST], () =>
      refuse ? json({ detail: "Das Formular steht schon auf Belegen und bleibt erhalten – Sie können es deaktivieren." }, 409) : json(null, 204),
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<FormsAdmin />);
    const row = (await screen.findByText("Testformular")).closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: "Bearbeiten" }));
    // heute hochgeladene, noch auf keinem Beleg stehende Fassung ist löschbar
    const versions = screen.getByRole("heading", { name: "Fassungen" }).closest("section")!;
    expect(within(versions).getByRole("button", { name: "Löschen" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Formular löschen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("bleibt erhalten");
    expect(screen.getByRole("heading", { name: "Formular „Testformular“" })).toBeInTheDocument();
    refuse = false;
    fireEvent.click(screen.getByRole("button", { name: "Formular löschen" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "DELETE")).toHaveLength(2));
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Formular „Testformular“" })).toBeNull());
    expect(screen.getByText("Noch keine Formulare angelegt.")).toBeInTheDocument();
  });
});
