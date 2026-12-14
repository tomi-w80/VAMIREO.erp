import { Fragment, useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { BrandHeader } from "./Brand";

type ImprintData = { organization: string | null; text: string | null };

export const IMPRINT_PATH = "/impressum";
export const PRIVACY_PATH = "/datenschutz";
/** Benutzerhandbuch in der Anwendung, ohne Anmeldung (Nr. 49, HL-406) */
export const HANDBOOK_URL = "/handbuch";

/** Öffentliche Rechtstexte – ohne Anmeldung (§ 5 DDG, Art. 13 DSGVO) */
export const LEGAL_PAGES = {
  imprint: { path: IMPRINT_PATH, api: "/public/imprint", title: "Impressum", empty: "Es ist noch kein Impressum hinterlegt." },
  privacy: {
    path: PRIVACY_PATH,
    api: "/public/privacy",
    title: "Datenschutzerklärung",
    empty: "Es ist noch keine Datenschutzerklärung hinterlegt.",
  },
} as const;
export type LegalKind = keyof typeof LEGAL_PAGES;

/** Welche Rechtsseite gehört zur aktuellen Adresse? */
export function legalPageFor(pathname: string): LegalKind | null {
  const path = pathname.replace(/\/$/, "");
  return (Object.keys(LEGAL_PAGES) as LegalKind[]).find((k) => LEGAL_PAGES[k].path === path) ?? null;
}

const LINK = /(https?:\/\/[^\s<>()]+[^\s<>().,;:!?]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)/g;

/** Klartext mit Zeilenumbrüchen; Web- und E-Mail-Adressen werden zu Links (kein HTML). */
export function linkify(text: string): ReactNode[] {
  return text.split(LINK).map((part, i) => {
    if (i % 2 === 0) return <Fragment key={i}>{part}</Fragment>;
    const href = part.includes("@") && !part.startsWith("http") ? `mailto:${part}` : part;
    return (
      <a key={i} href={href} rel="noopener noreferrer">
        {part}
      </a>
    );
  });
}

/** Impressum bzw. Datenschutzerklärung – ohne Anmeldung erreichbar. */
export function Imprint({ kind = "imprint" }: { kind?: LegalKind }) {
  const page = LEGAL_PAGES[kind];
  const [data, setData] = useState<ImprintData | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    document.title = `${page.title} – VAMIREO`;
    api<ImprintData>(page.api, { skipAuthRedirect: true })
      .then(setData)
      .catch(() => setError(true));
  }, [page]);
  return (
    <>
      <BrandHeader center={data?.organization} />
      <main className="app-main narrow" id="main">
        <article className="card imprint" aria-labelledby="imprint-title">
          <h2 id="imprint-title">{page.title}</h2>
          {error && (
            <p className="error" role="alert">
              Die Seite konnte nicht geladen werden. Bitte später erneut versuchen.
            </p>
          )}
          {!data && !error && <p role="status">Wird geladen …</p>}
          {data && !data.text && <p className="muted">{page.empty}</p>}
          {data?.text && <div className="imprint-text">{linkify(data.text)}</div>}
          <p className="spaced legal-links">
            <a href="/">← Zu VAMIREO</a>
            <LegalLinks />
          </p>
        </article>
      </main>
    </>
  );
}

/** Links zu Impressum und Datenschutzerklärung für Anmeldeseite und Navigation. */
export function LegalLinks({
  newTab = false,
  className,
  withHandbook = false,
}: {
  newTab?: boolean;
  className?: string;
  /** Benutzerhandbuch (ohne Anmeldung abrufbar) */
  withHandbook?: boolean;
}) {
  const extra = newTab ? { target: "_blank", rel: "noopener" } : {};
  return (
    <span className={className}>
      {withHandbook && (
        <a href={HANDBOOK_URL} {...extra}>
          Handbuch
        </a>
      )}
      <a href={IMPRINT_PATH} {...extra}>
        Impressum
      </a>
      <a href={PRIVACY_PATH} {...extra}>
        Datenschutz
      </a>
    </span>
  );
}
