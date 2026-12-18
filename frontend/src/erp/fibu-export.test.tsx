import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Catalogs } from "./Catalogs";
import { FibuExport, MailTexts } from "./Fibu";
import { MailPanel } from "./SalesLines";

/** E-Mail-Texte der Belege und DATEV-Export (0.5.0, Nr. 86) – nur synthetische Daten */

const json = (b: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(b), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const me = (permissions: string[]): Me => ({
  id: "u",
  username: "leo.leitung",
  display_name: "Leo Leitung",
  roles: [],
  permissions,
  features: [],
  organization_name: "Musterorganisation gGmbH",
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

type Call = { url: string; method: string; body: unknown };

function mockApi(handler: (url: string, method: string, body: unknown) => Response) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return handler(url, method, body);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

const DRAFT = {
  to: "einkauf@weltladen.example",
  subject: "Rechnung RE-2026-00001",
  body: "Guten Tag,\n\nanbei erhalten Sie unsere Rechnung RE-2026-00001 als PDF.",
};

describe("Versand mit änderbarem Text", () => {
  it("sendet ohne Änderung nur den Empfänger – die Vorlage gilt", async () => {
    const calls = mockApi((url) => (url.endsWith("/mail-draft") ? json(DRAFT) : json({ ok: true })));
    render(
      <MailPanel id="inv-mail" what="Rechnung" defaultTo={DRAFT.to} mails={[]} canSend sendUrl="/erp/v1/sales/invoices/i1/send" onSent={() => {}} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Per E-Mail senden" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ to: null });
    expect(calls.some((c) => c.url.endsWith("/mail-draft"))).toBe(false);
  });

  it("lädt die Vorbelegung und sendet geänderten Betreff und Text", async () => {
    const calls = mockApi((url) => (url.endsWith("/mail-draft") ? json(DRAFT) : json({ ok: true })));
    render(
      <MailPanel id="inv-mail" what="Rechnung" defaultTo={DRAFT.to} mails={[]} canSend sendUrl="/erp/v1/sales/invoices/i1/send" onSent={() => {}} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Betreff und Text ansehen oder ändern" }));
    const subject = await screen.findByLabelText(/^Betreff/);
    expect(calls.some((c) => c.url.endsWith("/sales/invoices/i1/mail-draft"))).toBe(true);
    expect(subject).toHaveValue(DRAFT.subject);
    fireEvent.change(subject, { target: { value: "Ihre Rechnung RE-2026-00001" } });
    fireEvent.click(screen.getByRole("button", { name: "Per E-Mail senden" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      to: null,
      subject: "Ihre Rechnung RE-2026-00001",
      body: DRAFT.body,
    });
  });

  it("sperrt das Senden bei leerem Text", async () => {
    mockApi((url) => (url.endsWith("/mail-draft") ? json(DRAFT) : json({})));
    render(<MailPanel id="m" what="Angebot" defaultTo={DRAFT.to} mails={[]} canSend sendUrl="/erp/v1/sales/quotes/q1/send" onSent={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Betreff und Text ansehen oder ändern" }));
    fireEvent.change(await screen.findByLabelText("Text"), { target: { value: " " } });
    expect(screen.getByRole("button", { name: "Per E-Mail senden" })).toBeDisabled();
  });
});

describe("E-Mail-Texte für Belege", () => {
  it("zeigt die Vorlagen der Belegarten aus /mail-texts", async () => {
    const calls = mockApi(() =>
      json([
        {
          key: "invoice",
          label: "Rechnung",
          description: "Versand einer Rechnung",
          subject: "Rechnung {{belegnummer}}",
          body: "{{anrede}}",
          default_subject: "Rechnung {{belegnummer}}",
          default_body: "{{anrede}}",
          customized: false,
          placeholders: [{ name: "belegnummer", description: "Nummer des Belegs", required: true }],
        },
      ]),
    );
    render(<MailTexts />);
    expect(await screen.findByRole("heading", { name: "E-Mail-Texte für Belege" })).toBeInTheDocument();
    expect(await screen.findByLabelText("Betreff")).toHaveValue("Rechnung {{belegnummer}}");
    expect(calls[0].url).toContain("/erp/v1/mail-texts");
  });
});

const SETTINGS = { consultant_number: 1001, client_number: 4711, account_length: 4, fiscal_year_start: 1, complete: true };
const PREVIEW = {
  date_from: "2026-12-01",
  date_to: "2026-12-17",
  fiscal_year_begin: "2026-01-01",
  settings_complete: true,
  ready: 1,
  blocked: 1,
  rows: 2,
  balance: "82.44",
  already_exported: 0,
  entries: [
    {
      invoice_id: "i1",
      invoice_number: "RE-2026-00001",
      kind: "invoice",
      invoice_date: "2026-12-10",
      customer: "Weltladen Musterstadt",
      gross_total: "82.44",
      problems: [],
      bookings: [
        { amount: "28.89", side: "S", debtor: "10001", contra: "8300", bu_key: "2", cost_center: null, rate: "7" },
        { amount: "53.55", side: "S", debtor: "10001", contra: "8400", bu_key: null, cost_center: "100", rate: "19" },
      ],
    },
    {
      invoice_id: "i2",
      invoice_number: "RE-2026-00002",
      kind: "invoice",
      invoice_date: "2026-12-11",
      customer: "Monika Meyer",
      gross_total: "4.28",
      problems: ["Beim Kunden fehlt das Debitorenkonto."],
      bookings: [],
    },
  ],
};
const RUN = {
  id: "r1",
  number: "FE-2026-00001",
  date_from: "2026-12-01",
  date_to: "2026-12-17",
  invoice_count: 1,
  row_count: 2,
  balance: "82.44",
  filename: "EXTF_Buchungsstapel_FE-2026-00001.csv",
  sha256: "0".repeat(64),
  created_at: "2026-12-17T08:00:00Z",
  created_by_name: "Leo Leitung",
};

describe("Fibu-Export", () => {
  it("prüft den Zeitraum, nennt Probleme und legt den Lauf an", async () => {
    let runs: unknown[] = [];
    const calls = mockApi((url, method) => {
      if (url.includes("/fibu/settings")) return json(SETTINGS);
      if (url.includes("/fibu/preview")) return json(PREVIEW);
      if (url.endsWith("/fibu/exports") && method === "POST") {
        runs = [RUN];
        return json({ export: RUN, skipped: 1 }, 201);
      }
      if (url.endsWith("/fibu/exports")) return json(runs);
      return json({});
    });
    render(<FibuExport me={me(["erp.fibu.read", "erp.fibu.export"])} />);
    fireEvent.click(await screen.findByRole("button", { name: "Prüfen" }));
    expect(await screen.findByText(/1 Beleg\(e\) mit 2 Buchung\(en\) bereit/)).toBeInTheDocument();
    expect(screen.getByText("Beim Kunden fehlt das Debitorenkonto.")).toBeInTheDocument();
    expect(screen.getByText(/Debitor 10001 an 8300 · BU 2/)).toBeInTheDocument();
    expect(screen.getByText(/KOST1 100/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Exportlauf anlegen" }));
    const row = within((await screen.findByRole("cell", { name: "FE-2026-00001" })).closest("tr")!);
    expect(row.getByRole("link", { name: "Datei herunterladen" })).toHaveAttribute("href", "/api/erp/v1/sales/fibu/exports/r1/file");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ date_from: "2026-12-01", date_to: "2026-12-17" });
  });

  it("nur lesen: keine Schaltflächen zum Exportieren, Zurücknehmen oder Speichern", async () => {
    mockApi((url) => {
      if (url.includes("/fibu/settings")) return json(SETTINGS);
      if (url.includes("/fibu/preview")) return json(PREVIEW);
      if (url.endsWith("/fibu/exports")) return json([RUN]);
      return json({});
    });
    render(<FibuExport me={me(["erp.fibu.read"])} />);
    await screen.findByRole("cell", { name: "FE-2026-00001" });
    expect(screen.queryByRole("button", { name: "Zurücknehmen" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Speichern" })).toBeNull();
    expect(screen.getByLabelText("Beraternummer")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Prüfen" }));
    await screen.findByText(/bereit/);
    expect(screen.queryByRole("button", { name: "Exportlauf anlegen" })).toBeNull();
  });

  it("weist auf fehlende Einrichtung hin und speichert die Einstellungen", async () => {
    const calls = mockApi((url, method) => {
      if (url.includes("/fibu/settings") && method === "PUT") return json(SETTINGS);
      if (url.includes("/fibu/settings"))
        return json({ consultant_number: null, client_number: null, account_length: 4, fiscal_year_start: 1, complete: false });
      return json([]);
    });
    render(<FibuExport me={me(["erp.fibu.read", "erp.fibu.export"])} />);
    expect(await screen.findByText(/Berater- und Mandantennummer eintragen/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Beraternummer"), { target: { value: "1001" } });
    fireEvent.change(screen.getByLabelText("Mandantennummer"), { target: { value: "4711" } });
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
      consultant_number: 1001,
      client_number: 4711,
      account_length: 4,
      fiscal_year_start: 1,
    });
  });
});

describe("BU-Schlüssel am Steuersatz", () => {
  it("ändert den DATEV-BU-Schlüssel; leer wird null", async () => {
    const rate = { id: "t1", name: "Ermäßigt 7 %", rate: "7", code: null, datev_bu_key: "2", is_active: true, usage: 1 };
    const calls = mockApi((url, method) => {
      if (url.endsWith("/tax-rates/t1") && method === "PATCH") return json({ ...rate, datev_bu_key: null });
      if (url.endsWith("/tax-rates")) return json([rate]);
      return json([]);
    });
    render(<Catalogs me={me(["erp.catalogs.manage"])} />);
    fireEvent.click(screen.getByRole("tab", { name: "Fibu" }));
    const input = await screen.findByLabelText("DATEV-BU-Schlüssel Ermäßigt 7 %");
    expect(input).toHaveValue("2");
    fireEvent.change(input, { target: { value: "" } });
    fireEvent.click(within(input.closest("td")!).getByRole("button", { name: "Übernehmen" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ datev_bu_key: null });
  });
});
