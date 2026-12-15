import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormSelect, FormsAdmin } from "./Forms";
import type { ErpForm, FormVersion } from "./types";

// Eigene Formulare (0.37.1, Nr. 66 F1–F10) – nur synthetische Daten

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const version = (over: Partial<FormVersion> = {}): FormVersion => ({
  id: "v1",
  valid_from: "2026-12-01",
  filename: "briefpapier.pdf",
  size_bytes: 12000,
  sha256: "ab",
  page_count: 2,
  margin_top_first: "52.0",
  margin_top_later: "40.0",
  margin_bottom: "36.0",
  margin_left: "20.0",
  margin_right: "15.0",
  deletable: false,
  ...over,
});

const FORM: ErpForm = {
  id: "f1",
  name: "Briefpapier Rösterei",
  kinds: ["invoice", "credit"],
  kind_labels: ["Rechnung", "Gutschrift"],
  is_active: true,
  user_ids: ["u1"],
  group_ids: [],
  versions: [
    version(),
    version({ id: "v2", valid_from: "2027-01-01", deletable: true }),
  ],
  current_version_id: "v1",
  in_use: true,
};

const PEOPLE = {
  users: [
    { id: "u1", name: "Sven Verkauf" },
    { id: "u2", name: "Monika Meyer" },
  ],
  groups: [{ id: "g1", name: "Verkauf Musterstadt", is_active: true }],
};

type Call = { url: string; method: string; body: unknown };
function mockApi(handler: (url: string, method: string) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const raw = init?.body;
    calls.push({
      url,
      method,
      body:
        raw instanceof FormData
          ? raw
          : raw
            ? JSON.parse(String(raw))
            : undefined,
    });
    return handler(url, method);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Formulare für Belege", () => {
  it("legt ein Formular mit Belegarten und Zuordnung an", async () => {
    const calls = mockApi((url, method) => {
      if (url.endsWith("/sales/forms/assignable")) return json(PEOPLE);
      if (url.endsWith("/sales/forms") && method === "POST")
        return json(
          { ...FORM, id: "f2", name: "Lieferschein Rösterei", versions: [] },
          201,
        );
      if (url.endsWith("/sales/forms")) return json([]);
      return json([]);
    });
    render(<FormsAdmin />);
    expect(
      await screen.findByText("Noch keine Formulare angelegt."),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Neues Formular" }));
    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "Lieferschein Rösterei" },
    });
    const create = screen.getByRole("button", { name: "Anlegen" });
    expect(create).toBeDisabled(); // ohne Belegart
    fireEvent.click(screen.getByLabelText("Lieferschein"));
    // Belegart „Bestellung“ (0.37.5) steht zur Wahl, hier nicht angekreuzt
    expect(screen.getByLabelText("Bestellung")).not.toBeChecked();
    fireEvent.click(await screen.findByLabelText("Monika Meyer"));
    fireEvent.click(screen.getByLabelText("Verkauf Musterstadt"));
    fireEvent.click(create);
    expect(
      await screen.findByText(/Formular „Lieferschein Rösterei“ angelegt/),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "Lieferschein Rösterei",
      kinds: ["delivery"],
      is_active: true,
      user_ids: ["u2"],
      group_ids: ["g1"],
    });
  });

  it("zeigt Fassungen, lädt eine neue hoch und öffnet den Probedruck", async () => {
    const calls = mockApi((url, method) => {
      if (url.endsWith("/sales/forms/assignable")) return json(PEOPLE);
      if (url.endsWith("/sales/forms/test-print"))
        return new Response(new Blob(["%PDF"]), {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      if (url.endsWith("/sales/forms/f1/versions") && method === "POST")
        return json(FORM, 201);
      if (url.endsWith("/sales/forms")) return json([FORM]);
      return json([]);
    });
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    URL.createObjectURL = vi.fn(() => "blob:probedruck");
    URL.revokeObjectURL = vi.fn();
    render(<FormsAdmin />);
    const row = (await screen.findByText("Briefpapier Rösterei")).closest(
      "tr",
    )!;
    expect(within(row).getByText("Rechnung, Gutschrift")).toBeInTheDocument();
    expect(within(row).getByText("01.12.2026")).toBeInTheDocument();
    fireEvent.click(within(row).getByRole("button", { name: "Bearbeiten" }));

    // gültige Fassung: nur Probedruck; künftige Fassung: auch löschbar
    expect(
      await screen.findByText(/01\.12\.2026 \(gilt heute\)/),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Löschen" })).toHaveLength(1);
    expect(screen.getAllByText("52 / 40 / 36 / 20 / 15")).toHaveLength(2);
    fireEvent.click(screen.getAllByRole("button", { name: "Probedruck" })[0]);
    await waitFor(() =>
      expect(open).toHaveBeenCalledWith(
        "blob:probedruck",
        "_blank",
        "noopener",
      ),
    );
    const printed = calls.find((c) => c.url.endsWith("/test-print"))
      ?.body as FormData;
    expect(printed.get("version_id")).toBe("v1");
    expect(printed.get("margin_top_first")).toBe("52");

    // neue Fassung mit eigenem Rand
    const file = new File(["%PDF-1.7"], "neu.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("PDF-Datei"), {
      target: { files: [file] },
    });
    fireEvent.change(screen.getByLabelText("Gültig ab"), {
      target: { value: "2027-02-01" },
    });
    fireEvent.change(screen.getByLabelText("Rand links (mm)"), {
      target: { value: "25" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Fassung hochladen" }));
    await waitFor(() =>
      expect(screen.getByText("Fassung hochgeladen.")).toBeInTheDocument(),
    );
    const sent = calls.find((c) => c.url.endsWith("/f1/versions"))
      ?.body as FormData;
    expect(sent.get("file")).toBeInstanceOf(File);
    expect(sent.get("valid_from")).toBe("2027-02-01");
    expect(sent.get("margin_left")).toBe("25");
    expect(sent.get("margin_right")).toBe("15");
  });

  it("meldet einen abgelehnten Upload verständlich", async () => {
    mockApi((url, method) => {
      if (url.endsWith("/sales/forms/assignable")) return json(PEOPLE);
      if (url.endsWith("/sales/forms/f1/versions") && method === "POST")
        return json({ detail: "Das Formular muss A4 hoch sein." }, 422);
      if (url.endsWith("/sales/forms"))
        return json([{ ...FORM, versions: [] }]);
      return json([]);
    });
    render(<FormsAdmin />);
    fireEvent.click(await screen.findByRole("button", { name: "Bearbeiten" }));
    expect(screen.getByText(/Noch keine Fassung/)).toBeInTheDocument();
    const file = new File(["%PDF-1.7"], "a5.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("PDF-Datei"), {
      target: { files: [file] },
    });
    fireEvent.click(screen.getByRole("button", { name: "Fassung hochladen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A4 hoch");
  });
});

describe("Formular im Belegkopf", () => {
  it("entfällt ohne Wahl und zeigt ein nicht mehr wählbares Formular weiter an", async () => {
    mockApi(() => json([]));
    const { container, unmount } = render(
      <FormSelect
        id="x"
        kind="quote"
        value=""
        currentName={null}
        onChange={() => {}}
      />,
    );
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
    unmount();

    const onChange = vi.fn();
    render(
      <FormSelect
        id="x"
        kind="quote"
        value="old"
        currentName="Altes Briefpapier"
        onChange={onChange}
      />,
    );
    expect(
      await screen.findByRole("option", {
        name: "Altes Briefpapier (nicht mehr zur Wahl)",
      }),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Formular"), {
      target: { value: "" },
    });
    expect(onChange).toHaveBeenCalledWith("");
  });
});
