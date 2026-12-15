/**
 * Navigationsfarbe (TA-F01–F03): Kontraste der Variablen --nav-* in styles.css, für die helle und
 * beide Stellen der dunklen Palette. Text 4,5 : 1, Symbole, Fokus und Markierung 3 : 1.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(__dirname, "styles.css"), "utf8");

/** Variablen eines Blocks, der mit dem gegebenen Selektor beginnt. */
function block(selector: string): Record<string, string> {
  const start = css.indexOf(selector);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("\n}", start));
  const vars: Record<string, string> = {};
  for (const m of body.matchAll(/(--nav-[a-z0-9-]+):\s*([^;]+);/g)) vars[m[1]] = m[2].trim();
  return vars;
}

function luminance(hex: string): number {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) throw new Error(`Keine deckende Farbe: ${hex}`);
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(m[1].slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const PALETTES = {
  hell: block(":root {"),
  "dunkel (Wahl im Profil)": block(':root[data-theme="dark"] {'),
  "dunkel (Gerät)": block(':root:not([data-theme="light"]) {'),
};
const BACKGROUNDS = ["--nav-bg", "--nav-bg-2", "--nav-hover", "--nav-selected"];

describe.each(Object.entries(PALETTES))("Navigationsfarbe, Palette %s", (_, nav) => {
  it("hat alle Variablen", () => {
    for (const key of [...BACKGROUNDS, "--nav-text", "--nav-muted", "--nav-mark", "--nav-focus"])
      expect(nav[key], key).toBeDefined();
  });

  it.each(BACKGROUNDS)("Schrift auf %s mindestens 4,5 : 1", (bg) => {
    expect(contrast(nav["--nav-text"], nav[bg])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(nav["--nav-muted"], nav[bg])).toBeGreaterThanOrEqual(4.5);
  });

  it.each(BACKGROUNDS)("Markierung und Fokus auf %s mindestens 3 : 1", (bg) => {
    expect(contrast(nav["--nav-mark"], nav[bg])).toBeGreaterThanOrEqual(3);
    expect(contrast(nav["--nav-focus"], nav[bg])).toBeGreaterThanOrEqual(3);
  });

  it("ist in allen Paletten gleich (feste Farbe je Anwendung)", () => {
    expect(nav).toEqual(PALETTES.hell);
  });
});

it("Komponenten verwenden keine eigenen Navigationsfarben", () => {
  const rules = css.match(/\.sidebar--[a-z]+\s*\{[^}]*--nav-/g) ?? [];
  expect(rules).toEqual([]);
});
