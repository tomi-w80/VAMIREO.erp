import { useEffect, useId, useMemo, useState } from "react";
import { body, BOOKS, IMAGES, stand, type BookKey } from "./docs";
import { Markdown } from "./Markdown";
import { highlight, search, sections } from "./search";
import { headings, slug } from "./slug";

const MAX_HITS = 30;

type Chapter = { id: string; title: string; markdown: string };

/** Zerlegt ein Handbuch in Kapitel (Überschrift „## …“) für den Druck einzelner Kapitel (TA-H06). */
export function chapters(source: string): Chapter[] {
  const out: Chapter[] = [];
  let current: Chapter | null = null;
  let inCode = false;
  for (const line of source.split("\n")) {
    if (line.startsWith("```")) inCode = !inCode;
    const part = !inCode && /^# /.test(line);
    const m = inCode ? null : /^## (.+)$/.exec(line);
    if (m?.[1]) {
      const title = m[1].replace(/[`*_]/g, "").trim();
      current = { id: slug(title), title, markdown: "" };
      out.push(current);
    } else if (part) {
      current = null; // Teil-Überschrift beendet das Kapitel
      continue;
    }
    if (current) current.markdown += `${line}\n`;
  }
  return out;
}

function Marked({ text, query }: { text: string; query: string }) {
  return <>{highlight(text, query).map((p, i) => (p.match ? <mark key={i}>{p.text}</mark> : p.text))}</>;
}

/** Springt zum Abschnitt mit dieser Kennung und setzt den Fokus dorthin. */
export function scrollToSection(id: string) {
  const target = document.getElementById(id);
  if (!target) return;
  target.scrollIntoView?.({ block: "start" });
  target.focus({ preventScroll: true });
}

type Props = {
  book: BookKey;
  /** Administrationshandbuch zugänglich (Sys-Rechte, TA-H09) */
  canAdmin: boolean;
  /** Wechsel zwischen den Handbüchern; ohne Angabe per Adresse */
  onOpenBook?: (book: BookKey, section?: string) => void;
  /** Abschnitt, zu dem nach dem Öffnen gesprungen wird */
  section?: string;
};

/**
 * Handbücher in der Anwendung (HL-406, TA-H01–H09): Suche über beide Handbücher mit
 * Hervorhebung, Inhaltsverzeichnis mit festen Adressen, Druck des ganzen Handbuchs oder eines
 * Kapitels. Das Administrationshandbuch nur mit Sys-Rechten.
 */
export function HandbookPage({ book: requested, canAdmin, onOpenBook, section }: Props) {
  const book: BookKey = requested === "admin" && canAdmin ? "admin" : "user";
  const meta = BOOKS[book];
  const text = useMemo(() => body(meta.source), [meta]);
  const info = stand(meta.source);
  const list = useMemo(() => chapters(text), [text]);
  const [scope, setScope] = useState("");
  const shown = scope ? (list.find((c) => c.id === scope)?.markdown ?? text) : text;
  const toc = useMemo(() => headings(shown), [shown]);
  const [query, setQuery] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const [target, setTarget] = useState<string | undefined>(section ?? (window.location.hash.slice(1) || undefined));
  const searchId = useId();
  const scopeId = useId();

  const index = useMemo(
    () =>
      (canAdmin ? (["user", "admin"] as BookKey[]) : (["user"] as BookKey[])).map((key) => ({
        key,
        sections: sections(body(BOOKS[key].source)),
      })),
    [canAdmin],
  );
  const q = query.trim();
  const hits = useMemo(
    () => (q.length < 2 ? [] : index.flatMap(({ key, sections: s }) => search(s, q).map((hit) => ({ key, hit })))),
    [q, index],
  );

  useEffect(() => {
    setScope("");
  }, [book]);
  useEffect(() => {
    if (section) setTarget(section);
  }, [section]);
  // Nach dem Darstellen zum gewünschten Abschnitt springen (Suchtreffer, Adresse, „?“).
  useEffect(() => {
    if (!target) return;
    const id = decodeURIComponent(target);
    const t = window.setTimeout(() => scrollToSection(id), 0);
    return () => window.clearTimeout(t);
  }, [target, book, scope]);

  const go = (key: BookKey, id: string) => {
    setScope("");
    if (key !== book && onOpenBook) onOpenBook(key, id);
    else if (key !== book) window.location.href = `${BOOKS[key].path}#${id}`;
    else {
      window.history.replaceState(null, "", `#${id}`);
      setTarget(undefined);
      window.setTimeout(() => setTarget(id), 0);
    }
  };
  const copyLink = (id: string) => {
    const url = `${window.location.origin}${meta.path}#${id}`;
    void navigator.clipboard
      ?.writeText(url)
      .then(() => setCopied(id))
      .catch(() => setCopied(null));
  };
  const print = () => {
    // Kurz warten, damit ein eben gewähltes Kapitel dargestellt ist.
    window.setTimeout(() => window.print(), 50);
  };

  return (
    <div className="handbook-page">
      <div className="hb-head">
        <div>
          <h1>{meta.title}</h1>
          <p className="muted">
            VAMIREO.erp {info ? `· Stand: Version ${info.version} · ${info.date}` : ""}
            {info && info.version !== __APP_VERSION__ && ` (installiert: ${__APP_VERSION__})`}
          </p>
        </div>
        <div className="hb-actions no-print">
          <label htmlFor={scopeId}>Umfang</label>
          <select id={scopeId} value={scope} onChange={(e) => setScope(e.target.value)}>
            <option value="">Ganzes Handbuch</option>
            {list.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>
          <button type="button" className="secondary" onClick={print}>
            Drucken / als PDF speichern
          </button>
        </div>
      </div>

      {canAdmin && (
        <nav className="hb-tabs no-print" aria-label="Handbücher">
          {(["user", "admin"] as BookKey[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-current={key === book ? "page" : undefined}
              className={key === book ? "active" : undefined}
              onClick={() => (onOpenBook ? onOpenBook(key) : (window.location.href = BOOKS[key].path))}
            >
              {BOOKS[key].title}
            </button>
          ))}
        </nav>
      )}

      <section className="card hb-search no-print" aria-label="Suche im Handbuch">
        <form role="search" onSubmit={(e) => e.preventDefault()}>
          <label htmlFor={searchId}>Im Handbuch suchen</label>
          <input
            id={searchId}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="z. B. Wareneingang, Charge, Rechnung"
            autoComplete="off"
          />
        </form>
        <p className="field-hint" aria-live="polite">
          {q.length === 0
            ? `Durchsucht ${canAdmin ? "Benutzer- und Administrationshandbuch" : "das Benutzerhandbuch"}. Mehrere Wörter müssen alle vorkommen.`
            : q.length < 2
              ? "Bitte mindestens zwei Zeichen eingeben."
              : hits.length === 0
                ? "Keine Treffer."
                : `${hits.length} ${hits.length === 1 ? "Abschnitt" : "Abschnitte"} gefunden${hits.length > MAX_HITS ? `, die ersten ${MAX_HITS} werden angezeigt` : ""}.`}
        </p>
        {hits.length > 0 && (
          <ol className="hb-hits">
            {hits.slice(0, MAX_HITS).map(({ key, hit }) => (
              <li key={`${key}#${hit.section.id}`}>
                <a
                  href={`${BOOKS[key].path}#${hit.section.id}`}
                  onClick={(e) => {
                    e.preventDefault();
                    go(key, hit.section.id);
                  }}
                >
                  <Marked text={hit.section.title} query={q} />
                </a>
                {canAdmin && <span className="field-hint field-hint--inline">{BOOKS[key].title}</span>}
                {hit.snippet && (
                  <p className="hb-snippet">
                    <Marked text={hit.snippet} query={q} />
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>

      <div className="hb-layout">
        <nav className="card hb-toc" aria-label="Inhalt">
          <h2>Inhalt</h2>
          <ul>
            {toc.map((h) => (
                <li key={h.id} className={`hb-toc-${h.level}`}>
                  <a
                    href={`#${h.id}`}
                    onClick={(e) => {
                      e.preventDefault();
                      go(book, h.id);
                    }}
                  >
                    {h.text}
                  </a>
                </li>
              ))}
          </ul>
        </nav>
        <article className="card hb-body" aria-label={meta.title}>
          <p className="print-only">
            {meta.title} · VAMIREO.erp · Stand: Version {info?.version} · {info?.date} · gedruckt am{" "}
            {new Date().toLocaleDateString("de-DE")}
          </p>
          {copied && (
            <p className="success no-print" role="status">
              Link zum Abschnitt kopiert.
            </p>
          )}
          <Markdown source={shown} query={q} images={IMAGES} onCopyLink={copyLink} />
        </article>
      </div>
    </div>
  );
}
