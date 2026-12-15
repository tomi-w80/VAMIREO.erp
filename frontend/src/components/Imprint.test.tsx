import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SoftwareInfo } from "./SoftwareInfo";
import { Imprint, legalPageFor, linkify } from "./Imprint";
import { Login } from "./Login";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("Impressum", () => {
  it("lädt ohne Anmeldung, zeigt Zeilen und verlinkt Adressen", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json({
        organization: "Lebenshilfe Musterkreis gGmbH",
        text: "Lebenshilfe Musterkreis gGmbH\nMusterstraße 1\nE-Mail: info@example.org\nhttps://www.example.org",
      }),
    );
    render(<Imprint />);
    expect(await screen.findByText(/Musterstraße 1/)).toBeInTheDocument();
    expect(String(fetch.mock.calls[0][0])).toBe("/api/public/imprint");
    expect(screen.getByRole("link", { name: "info@example.org" })).toHaveAttribute("href", "mailto:info@example.org");
    expect(screen.getByRole("link", { name: "https://www.example.org" })).toHaveAttribute("href", "https://www.example.org");
    expect(screen.getByRole("heading", { name: "Impressum" })).toBeInTheDocument();
  });

  it("zeigt einen Hinweis, wenn nichts hinterlegt ist", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ organization: null, text: null }));
    render(<Imprint />);
    expect(await screen.findByText("Es ist noch kein Impressum hinterlegt.")).toBeInTheDocument();
  });

  it("setzt kein HTML aus dem Text", () => {
    const { container } = render(<p>{linkify("<script>alert(1)</script> javascript:alert(1)")}</p>);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
  });

  it("Anmeldeseite verlinkt Impressum und Datenschutz", () => {
    render(<Login notice={null} onLoggedIn={() => {}} />);
    expect(screen.getByRole("link", { name: "Impressum" })).toHaveAttribute("href", "/impressum");
    expect(screen.getByRole("link", { name: "Datenschutz" })).toHaveAttribute("href", "/datenschutz");
    expect(screen.getByRole("link", { name: "Handbuch" })).toHaveAttribute("href", "/handbuch");
  });

  it("Datenschutzerklärung ohne Anmeldung unter /datenschutz", async () => {
    expect(legalPageFor("/datenschutz/")).toBe("privacy");
    expect(legalPageFor("/impressum")).toBe("imprint");
    expect(legalPageFor("/")).toBeNull();
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ organization: null, text: "Verantwortliche Stelle: …" }));
    render(<Imprint kind="privacy" />);
    expect(await screen.findByText("Verantwortliche Stelle: …")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Datenschutzerklärung" })).toBeInTheDocument();
    expect(String(fetch.mock.calls[0][0])).toBe("/api/public/privacy");
  });

  it("Software-Info erklärt VAMIREO auch als Text", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ name: "VAMIREO", version: "0.24.0" }));
    render(<SoftwareInfo />);
    expect(screen.getByRole("heading", { name: "Was bedeutet VAMIREO?" })).toBeInTheDocument();
    expect(screen.getByText("V – Verantwortung")).toBeInTheDocument();
    expect(screen.getByText("Struktur, Transparenz und Sicherheit im Alltag")).toBeInTheDocument();
  });
});
