/** Anker für Überschriften: „A4. E-Mail-Versand“ → „a4-e-mail-versand“ (TA-H05). */
export function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/ä/g, "ae")
    .replace(/ö/g, "oe")
    .replace(/ü/g, "ue")
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export type Heading = { level: number; text: string; id: string };

/** Überschriften der Ebenen 1 bis 3 (Teile, Kapitel, Abschnitte); Codeblöcke zählen nicht. */
export function headings(source: string): Heading[] {
  const out: Heading[] = [];
  let inCode = false;
  for (const line of source.split("\n")) {
    if (line.startsWith("```")) inCode = !inCode;
    if (inCode) continue;
    const m = /^(#{1,3}) (.+)$/.exec(line);
    if (m?.[1] && m[2]) {
      const text = m[2].replace(/[`*_]/g, "").trim();
      out.push({ level: m[1].length, text, id: slug(text) });
    }
  }
  return out;
}
