/**
 * Versionshistorie von VAMIREO.erp – wird unter „Software-Info“ angezeigt.
 *
 * Einzige Quelle ist CHANGELOG.md im Wurzelverzeichnis (Keep a Changelog, TA-V02); Vite bindet
 * die Datei beim Bau ein (vite.config.ts). Schema: MAJOR.MINOR.PATCH – neue Funktionen erhöhen
 * MINOR, reine Fehlerbehebungen PATCH; 1.0.0 = abgenommener Echtbetrieb.
 */
export type ChangelogEntry = {
  version: string;
  /** Datum im Format JJJJ-MM-TT */
  date: string;
  title: string;
  changes: string[];
};

const HEADING = /^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})(?: – (.+))?$/;
const ITEM = /^- (.+)$/;

export function parseChangelog(text: string): ChangelogEntry[] {
  const entries: ChangelogEntry[] = [];
  let current: ChangelogEntry | null = null;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trimEnd();
    const heading = HEADING.exec(line);
    if (heading) {
      current = { version: heading[1], date: heading[2], title: heading[3] ?? "", changes: [] };
      entries.push(current);
      continue;
    }
    const item = current ? ITEM.exec(line) : null;
    if (current && item) current.changes.push(item[1]);
  }
  return entries;
}

export const CHANGELOG: ChangelogEntry[] = parseChangelog(__APP_CHANGELOG__);
