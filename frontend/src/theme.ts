/** Darstellung: hell, dunkel oder automatisch nach Einstellung des Geräts (je Gerät gemerkt). */
export type ThemeMode = "auto" | "light" | "dark";

const KEY = "vamireo.theme";
const THEME_COLOR = { light: "#ffffff", dark: "#18202a" };

export function getTheme(): ThemeMode {
  try {
    const value = window.localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "auto";
  } catch {
    return "auto";
  }
}

/** Tatsächlich angezeigte Variante (löst „automatisch“ über das Gerät auf). */
export function resolvedTheme(mode: ThemeMode = getTheme()): "light" | "dark" {
  if (mode !== "auto") return mode;
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function paint(mode: ThemeMode): void {
  const root = document.documentElement;
  if (mode === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", mode);
  // Farbe der Browser-/App-Leiste (PWA) passend zur Darstellung
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", THEME_COLOR[resolvedTheme(mode)]);
}

export function setTheme(mode: ThemeMode): void {
  try {
    if (mode === "auto") window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, mode);
  } catch {
    // gilt dann nur bis zum Neuladen
  }
  paint(mode);
}

/** Beim Start: gespeicherte Wahl anwenden und bei „automatisch“ dem Gerät folgen. */
export function initTheme(): void {
  paint(getTheme());
  if (typeof window.matchMedia !== "function") return;
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => {
    if (getTheme() === "auto") paint("auto");
  });
}
