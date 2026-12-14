import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getTheme, initTheme, resolvedTheme, setTheme } from "./theme";

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
});
afterEach(() => vi.restoreAllMocks());

describe("Darstellung hell/dunkel/automatisch", () => {
  it("merkt sich die Wahl je Gerät und setzt sie am Dokument", () => {
    expect(getTheme()).toBe("auto");
    setTheme("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(window.localStorage.getItem("vamireo.theme")).toBe("dark");
    expect(resolvedTheme()).toBe("dark");
    setTheme("light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    setTheme("auto"); // automatisch: kein Attribut, kein Eintrag – das Gerät entscheidet
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
    expect(window.localStorage.getItem("vamireo.theme")).toBeNull();
  });

  it("folgt bei „automatisch“ der Einstellung des Geräts", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("dark"), addEventListener: () => {} }));
    expect(resolvedTheme("auto")).toBe("dark");
    expect(resolvedTheme("light")).toBe("light");
    vi.unstubAllGlobals();
  });

  it("wendet beim Start die gespeicherte Wahl an und ignoriert ungültige Werte", () => {
    window.localStorage.setItem("vamireo.theme", "dark");
    initTheme();
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    window.localStorage.setItem("vamireo.theme", "pink");
    expect(getTheme()).toBe("auto");
  });
});
