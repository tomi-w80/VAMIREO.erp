import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { Partners } from "./Partners";
import type { Partner, PartnerAddress, PartnerContact } from "./types";

// Stammkarte Kunde/Lieferant in Reitern (0.37.2) – nur synthetische Daten

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const me = (permissions: string[]): Me =>
  ({
    id: "u1",
    username: "erik",
    display_name: "Erik Einkauf",
    roles: [],
    permissions,
    must_change_password: false,
    can_manage_users: false,
  }) as unknown as Me;
const EDITOR = me(["erp.partners.read", "erp.partners.edit"]);
const READER = me(["erp.partners.read"]);

const CUSTOMER: Partner = {
  id: "p1",
  partner_number: "0815",
  name: "Café Monika Meyer",
  name2: null,
  name3: null,
  is_customer: true,
  is_supplier: false,
  street: "Marktplatz",
  house_number: "3",
  postal_code: "06484",
  city: "Musterstadt",
  district: null,
  email: "cafe@example.org",
  phone: null,
  contact: null,
  billing_name: null,
  billing_name2: null,
  billing_street: null,
  billing_house_number: null,
  billing_postal_code: null,
  billing_city: null,
  billing_district: null,
  leitweg_id: null,
  payment_terms_id: null,
  shipping_terms_id: null,
  payment_method_id: null,
  price_display: "net",
  default_discount_percent: null,
  price_group_id: null,
  note: null,
  is_active: true,
};

const ADDRESS: PartnerAddress = {
  id: "a1",
  partner_id: "p1",
  label: "Filiale Bahnhof",
  name: "Café Monika Meyer",
  name2: null,
  street: "Bahnhofstraße",
  house_number: "1",
  postal_code: "06484",
  city: "Musterstadt",
  district: null,
  note: null,
  is_default: true,
  is_active: true,
};
const CONTACT: PartnerContact = {
  id: "c1",
  partner_id: "p1",
  salutation: "Frau",
  first_name: "Monika",
  last_name: "Meyer",
  function: "Inhaberin",
  phone: null,
  email: null,
  note: null,
  is_primary: true,
  is_active: true,
  full_name: "Frau Monika Meyer",
};

type Call = { url: string; method: string; body: unknown };
function mockApi(partner: Partner, extra: (url: string, method: string) => Response | null = () => null) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const own = extra(url, method);
    if (own) return own;
    if (url.includes("/partners?")) return json([partner]);
    if (url.endsWith("/contacts")) return json([CONTACT]);
    if (url.endsWith("/addresses")) return json([ADDRESS]);
    if (url.includes(`/partners/${partner.id}`) && method === "PUT") {
      return json({ ...partner, ...(calls.at(-1)!.body as object) });
    }
    return json([]);
  });
  return calls;
}

async function openPartner(partner: Partner, who: Me = EDITOR) {
  render(<Partners me={who} />);
  fireEvent.click(await screen.findByRole("button", { name: partner.partner_number }));
  return screen.getByRole("tablist", { name: "Bereiche des Geschäftspartners" });
}

afterEach(() => vi.restoreAllMocks());

describe("Stammkarte in Reitern", () => {
  it("gliedert in Warenwirtschaft, Rechnungsanschrift, Lieferanschriften und Ansprechpartner", async () => {
    mockApi(CUSTOMER);
    const tablist = await openPartner(CUSTOMER);
    const tabs = within(tablist).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Warenwirtschaft", "Rechnungsanschrift", "Lieferanschriften", "Ansprechpartner"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    // Anzahl der Einträge erscheint im Reiter
    expect(await within(tablist).findByRole("tab", { name: "Lieferanschriften (1)" })).toBeInTheDocument();
    expect(within(tablist).getByRole("tab", { name: "Ansprechpartner (1)" })).toBeInTheDocument();

    // Hauptdaten nur im ersten Reiter
    expect(screen.getByLabelText("Partnernummer")).toHaveValue("0815");
    expect(screen.queryByLabelText(/Leitweg-ID/)).not.toBeInTheDocument();

    fireEvent.click(within(tablist).getByRole("tab", { name: /Ansprechpartner/ }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Frau Monika Meyer");
    expect(screen.queryByLabelText("Partnernummer")).not.toBeInTheDocument();

    fireEvent.click(within(tablist).getByRole("tab", { name: /Lieferanschriften/ }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Filiale Bahnhof");
  });

  it("wechselt die Reiter mit den Pfeiltasten, Pos1 und Ende", async () => {
    mockApi(CUSTOMER);
    const tablist = await openPartner(CUSTOMER);
    const first = within(tablist).getByRole("tab", { name: "Warenwirtschaft" });
    expect(first).toHaveAttribute("tabindex", "0");
    fireEvent.keyDown(first, { key: "ArrowRight" });
    const billing = within(tablist).getByRole("tab", { name: "Rechnungsanschrift" });
    expect(billing).toHaveAttribute("aria-selected", "true");
    expect(billing).toHaveFocus();
    expect(first).toHaveAttribute("tabindex", "-1");
    fireEvent.keyDown(billing, { key: "End" });
    expect(within(tablist).getByRole("tab", { name: /Ansprechpartner/ })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "ArrowRight" });
    expect(first).toHaveFocus();
    fireEvent.keyDown(first, { key: "ArrowLeft" });
    expect(within(tablist).getByRole("tab", { name: /Ansprechpartner/ })).toHaveAttribute("aria-selected", "true");
  });

  it("behält Eingaben beim Reiterwechsel und speichert beide Reiter zusammen", async () => {
    const calls = mockApi(CUSTOMER);
    const tablist = await openPartner(CUSTOMER);
    fireEvent.change(screen.getByLabelText(/^Telefon/), { target: { value: "0345 123" } });

    fireEvent.click(within(tablist).getByRole("tab", { name: "Rechnungsanschrift" }));
    const target = screen.getByText(/Rechnungen gehen an/).parentElement!;
    expect(target).toHaveTextContent("Anschrift aus dem Reiter Warenwirtschaft");
    expect(target).toHaveTextContent("Marktplatz 3");
    fireEvent.change(screen.getByLabelText(/^Name\s+optional/), { target: { value: "Stadtkasse Musterstadt" } });
    fireEvent.change(screen.getByLabelText(/^PLZ/), { target: { value: "06480" } });
    fireEvent.change(screen.getByLabelText(/^Ort\s/), { target: { value: "Musterstadt" } });
    expect(target).toHaveTextContent("abweichende Rechnungsanschrift");
    expect(target).toHaveTextContent("Stadtkasse Musterstadt");
    fireEvent.change(screen.getByLabelText(/Leitweg-ID/), { target: { value: "04011000-12345-03" } });
    fireEvent.change(screen.getByLabelText(/Debitorenkonto/), { target: { value: "10001" } });

    // ungespeichert: Hinweis in den Listenreitern
    fireEvent.click(within(tablist).getByRole("tab", { name: /Ansprechpartner/ }));
    expect(screen.getByText(/noch nicht gespeichert/)).toBeInTheDocument();
    fireEvent.click(within(tablist).getByRole("tab", { name: "Warenwirtschaft" }));
    expect(screen.getByLabelText(/^Telefon/)).toHaveValue("0345 123");

    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByText("Gespeichert.")).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.url).toMatch(/\/partners\/p1$/);
    expect(put?.body).toMatchObject({
      partner_number: "0815",
      phone: "0345 123",
      billing_name: "Stadtkasse Musterstadt",
      billing_postal_code: "06480",
      billing_city: "Musterstadt",
      leitweg_id: "04011000-12345-03",
      debtor_account: "10001",
    });
    expect(screen.queryByText("Ungespeicherte Änderungen")).not.toBeInTheDocument();
  });

  it("speichert nicht ohne Pflichtfelder und springt zum Reiter Warenwirtschaft", async () => {
    const calls = mockApi(CUSTOMER);
    const tablist = await openPartner(CUSTOMER);
    fireEvent.change(screen.getByLabelText("Name / Firma"), { target: { value: " " } });
    fireEvent.click(within(tablist).getByRole("tab", { name: "Rechnungsanschrift" }));
    fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Partnernummer und Name / Firma sind Pflicht.");
    expect(within(tablist).getByRole("tab", { name: "Warenwirtschaft" })).toHaveAttribute("aria-selected", "true");
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("zeigt Lieferanschriften nur bei Kunden", async () => {
    mockApi({ ...CUSTOMER, id: "p2", partner_number: "70001", name: "Rohkaffee Import", is_customer: false, is_supplier: true });
    const tablist = await openPartner({ ...CUSTOMER, partner_number: "70001" });
    expect(document.querySelector(".partner-kind")).toHaveTextContent(/^Lieferant$/);
    fireEvent.click(within(tablist).getByRole("tab", { name: "Lieferanschriften" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Lieferanschriften gibt es nur bei Kunden");
    expect(screen.queryByRole("button", { name: "+ Lieferanschrift" })).not.toBeInTheDocument();
  });

  it("bleibt nach dem Anlegen in der Karte, damit Ansprechpartner folgen können", async () => {
    const created = { ...CUSTOMER, id: "p9", partner_number: "0816", name: "Weltladen" };
    mockApi(CUSTOMER, (url, method) => {
      if (url.endsWith("/partners") && method === "POST") return json(created, 201);
      if (url.includes("/partners/p9/")) return json([]);
      return null;
    });
    render(<Partners me={EDITOR} />);
    fireEvent.click(await screen.findByRole("button", { name: "+ Neuer Partner" }));
    const tablist = screen.getByRole("tablist");
    fireEvent.click(within(tablist).getByRole("tab", { name: "Ansprechpartner" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Legen Sie den Partner zuerst an");
    fireEvent.click(within(tablist).getByRole("tab", { name: "Warenwirtschaft" }));
    fireEvent.change(screen.getByLabelText("Partnernummer"), { target: { value: "0816" } });
    fireEvent.change(screen.getByLabelText("Name / Firma"), { target: { value: "Weltladen" } });
    fireEvent.click(screen.getByRole("button", { name: "Partner anlegen" }));
    expect(await screen.findByText("Partner angelegt.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "0816 Weltladen" })).toBeInTheDocument();
    fireEvent.click(within(tablist).getByRole("tab", { name: "Ansprechpartner" }));
    expect(await screen.findByRole("button", { name: "+ Ansprechpartner" })).toBeInTheDocument();
  });

  it("zeigt Lesenden alle Reiter ohne Bearbeiten", async () => {
    mockApi(CUSTOMER);
    const tablist = await openPartner(CUSTOMER, READER);
    expect(screen.getByLabelText("Partnernummer")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Speichern" })).not.toBeInTheDocument();
    fireEvent.click(within(tablist).getByRole("tab", { name: "Rechnungsanschrift" }));
    expect(screen.getByLabelText(/Leitweg-ID/)).toBeDisabled();
    fireEvent.click(within(tablist).getByRole("tab", { name: /Ansprechpartner/ }));
    await waitFor(() => expect(screen.getByRole("tabpanel")).toHaveTextContent("Frau Monika Meyer"));
    expect(screen.queryByRole("button", { name: /ändern$/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "+ Ansprechpartner" })).not.toBeInTheDocument();
  });
});
