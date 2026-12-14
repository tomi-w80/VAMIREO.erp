/**
 * Handbücher, die beim Bauen aus dem Repository übernommen werden (TA-H01, TA-H02). Quelle bleiben
 * `docs/BENUTZERHANDBUCH.md` und `docs/ADMINISTRATION.md`; im Container liegen sie unter /docs.
 */
import adminHandbook from "../../../docs/ADMINISTRATION.md?raw";
import userHandbook from "../../../docs/BENUTZERHANDBUCH.md?raw";

/** Bildschirmfotos (nur Demodaten) – Vite liefert sie als eigene Dateien unter /assets/ aus. */
const files = import.meta.glob("../../../docs/bilder/*.{jpg,png}", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

export const IMAGES: Record<string, string> = Object.fromEntries(
  Object.entries(files).map(([path, url]) => [`bilder/${path.split("/").pop()}`, url]),
);

export type BookKey = "user" | "admin";

export const BOOKS: Record<BookKey, { title: string; source: string; path: string }> = {
  user: { title: "Benutzerhandbuch", source: userHandbook, path: "/handbuch" },
  admin: { title: "Administrationshandbuch", source: adminHandbook, path: "/handbuch/administration" },
};

/** Ohne Titelzeile (die Seite hat ihre eigene) und ohne Stand-Zeile (steht im Kopf). */
export function body(source: string): string {
  return source.replace(/^# .*\n/, "").replace(/^\s*Stand: Version .*\n/, "");
}

/** „Stand: Version 0.4.0 · 12.12.2026“ aus dem Kopf des Handbuchs. */
export function stand(source: string): { version: string; date: string } | null {
  const m = /^Stand: Version (\S+) · (\S+)$/m.exec(source);
  return m?.[1] && m[2] ? { version: m[1], date: m[2] } : null;
}
