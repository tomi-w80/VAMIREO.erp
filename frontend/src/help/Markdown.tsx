import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { highlight } from "./search";
import { slug } from "./slug";

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement(node)) return textOf((node.props as { children?: ReactNode }).children);
  return "";
}

/** Markiert Suchtreffer im Text (TA-H04); Elemente werden rekursiv durchlaufen. */
function marked(children: ReactNode, query: string): ReactNode {
  if (query.trim().length < 2) return children;
  return Children.map(children, (child) => {
    if (typeof child === "string") {
      return highlight(child, query).map((part, i) => (part.match ? <mark key={i}>{part.text}</mark> : part.text));
    }
    if (isValidElement(child)) {
      const props = child.props as { children?: ReactNode };
      if (props.children === undefined) return child;
      return cloneElement(child as ReactElement<{ children?: ReactNode }>, {}, marked(props.children, query));
    }
    return child;
  });
}

type Props = {
  source: string;
  /** Suchbegriff – Fundstellen werden hervorgehoben */
  query?: string;
  /** Adressen der Bilder (bilder/x.jpg → /assets/…) */
  images?: Record<string, string>;
  /** Kapitel-Link kopieren; ohne Angabe keine Schaltfläche */
  onCopyLink?: (id: string) => void;
};

/**
 * Stellt ein Handbuch aus dem Repository dar. react-markdown erzeugt React-Elemente; eingebettetes
 * HTML wird nicht ausgeführt (skipHtml). Überschriften erhalten feste Anker (TA-H05); die
 * Ebenen werden um eins versetzt, damit die Seitenüberschrift (h1) eindeutig bleibt.
 */
export function Markdown({ source, query = "", images = {}, onCopyLink }: Props) {
  const heading =
    (Tag: "h2" | "h3" | "h4", copy: boolean) =>
    ({ children }: { children?: ReactNode }) => {
      const id = slug(textOf(children));
      return (
        <Tag id={id} tabIndex={-1}>
          {marked(children, query)}
          {copy && onCopyLink && (
            <button type="button" className="hb-copy no-print" onClick={() => onCopyLink(id)}>
              Link kopieren
              <span className="sr-only"> zu „{textOf(children)}“</span>
            </button>
          )}
        </Tag>
      );
    };
  const withMarks =
    (Tag: "p" | "li" | "td" | "th" | "blockquote") =>
    ({ children }: { children?: ReactNode }) => <Tag>{marked(children, query)}</Tag>;

  const components: Components = {
    h1: heading("h2", false),
    h2: heading("h3", true),
    h3: heading("h4", false),
    p: withMarks("p"),
    li: withMarks("li"),
    td: withMarks("td"),
    th: withMarks("th"),
    // Lange Befehlszeilen sind waagerecht scrollbar und müssen per Tastatur erreichbar sein (WCAG 2.1.1)
    pre: ({ children }) => (
      <pre tabIndex={0}>
        {children}
      </pre>
    ),
    table: ({ children }) => (
      // Breite Tabellen scrollen waagerecht und sind per Tastatur erreichbar (WCAG 2.1.1).
      <div className="table-wrap" role="region" aria-label="Tabelle" tabIndex={0}>
        <table>{children}</table>
      </div>
    ),
    a: ({ href, children }) => {
      if (href?.startsWith("#")) return <a href={href}>{children}</a>;
      if (href && /^(https?:|mailto:)/.test(href))
        return (
          <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        );
      // Verweise auf Dateien im Repository sind in der Anwendung nicht abrufbar.
      return <span>{children}</span>;
    },
    img: ({ src, alt }) => {
      const url = typeof src === "string" ? images[src] : undefined;
      if (!url) return null;
      return (
        <span className="hb-figure">
          <img src={url} alt={alt ?? ""} loading="lazy" />
          {alt && (
            <span className="hb-caption" aria-hidden="true">
              {alt}
            </span>
          )}
        </span>
      );
    },
  };

  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
        {source}
      </ReactMarkdown>
    </div>
  );
}
