import { slug } from "./slug";

/** Abschnitt des Handbuchs zwischen zwei Überschriften der Ebenen 2 oder 3. */
export interface Section {
  id: string;
  title: string;
  /** Text ohne Markdown-Auszeichnung, für Suche und Ausschnitt. */
  text: string;
}

export interface Hit {
  section: Section;
  /** Anzahl der Fundstellen im Abschnitt (Titel und Text). */
  count: number;
  /** Ausschnitt um die erste Fundstelle im Text; leer, wenn nur der Titel trifft. */
  snippet: string;
}

/** Entfernt Markdown-Auszeichnung so weit, dass der Text lesbar durchsucht werden kann. */
export function plain(markdown: string): string {
  return markdown
    .replace(/```[\s\S]*?```/g, (code) => code.replace(/```\w*/g, " "))
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/^\s*\|?\s*:?-{3,}.*$/gm, " ")
    .replace(/[|*_`>#]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** Zerlegt das Handbuch in Abschnitte; Überschriften in Codeblöcken zählen nicht. */
export function sections(source: string): Section[] {
  const out: Section[] = [];
  let current: { id: string; title: string; lines: string[] } | null = null;
  let inCode = false;
  const flush = () => {
    if (current) out.push({ id: current.id, title: current.title, text: plain(current.lines.join("\n")) });
  };
  for (const line of source.split("\n")) {
    if (line.startsWith("```")) inCode = !inCode;
    const m = inCode ? null : /^(##|###) (.+)$/.exec(line);
    if (m?.[2]) {
      flush();
      const title = m[2].replace(/[`*_]/g, "").trim();
      current = { id: slug(title), title, lines: [] };
    } else if (current) {
      current.lines.push(line);
    }
  }
  flush();
  return out;
}

/** Vergleichsform: Kleinschreibung, Umlaute bleiben erhalten (deutschsprachige Suche). */
function norm(s: string): string {
  return s.toLocaleLowerCase("de-DE");
}

function countOf(haystack: string, needle: string): number {
  let n = 0;
  for (let i = haystack.indexOf(needle); i !== -1; i = haystack.indexOf(needle, i + needle.length)) n++;
  return n;
}

/**
 * Sucht alle Wörter der Anfrage (UND-Verknüpfung, Groß-/Kleinschreibung egal). Abschnitte mit
 * Treffer im Titel stehen vorn, danach nach Anzahl der Fundstellen.
 */
export function search(list: Section[], query: string, context = 70): Hit[] {
  const words = norm(query)
    .split(/\s+/)
    .filter((w) => w.length >= 2);
  if (words.length === 0) return [];
  const hits: (Hit & { inTitle: boolean })[] = [];
  for (const section of list) {
    const title = norm(section.title);
    const text = norm(section.text);
    if (!words.every((w) => title.includes(w) || text.includes(w))) continue;
    const count = words.reduce((sum, w) => sum + countOf(title, w) + countOf(text, w), 0);
    const first = Math.min(...words.map((w) => text.indexOf(w)).filter((i) => i >= 0));
    let snippet = "";
    if (Number.isFinite(first)) {
      const start = Math.max(0, first - context);
      const end = Math.min(section.text.length, first + context * 2);
      snippet =
        (start > 0 ? "… " : "") +
        section.text.slice(start, end).trim() +
        (end < section.text.length ? " …" : "");
    }
    hits.push({ section, count, snippet, inTitle: words.some((w) => title.includes(w)) });
  }
  hits.sort((a, b) => Number(b.inTitle) - Number(a.inTitle) || b.count - a.count);
  return hits.map(({ section, count, snippet }) => ({ section, count, snippet }));
}

/** Zerlegt einen Text in Teile mit und ohne Treffer, zum Hervorheben mit <mark>. */
export function highlight(text: string, query: string): { text: string; match: boolean }[] {
  const words = norm(query)
    .split(/\s+/)
    .filter((w) => w.length >= 2)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (words.length === 0) return [{ text, match: false }];
  const re = new RegExp(`(${words.join("|")})`, "giu");
  return text
    .split(re)
    .filter((part) => part !== "")
    .map((part) => ({ text: part, match: words.some((w) => new RegExp(`^${w}$`, "iu").test(part)) }));
}
