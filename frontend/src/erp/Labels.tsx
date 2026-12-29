import { useEffect, useId, useState } from "react";
import { api } from "../api";
import { ERP } from "./types";

export type LabelItem = { id: string; item_number: string; name1: string; copies?: number };
type LabelFormat = { key: string; label: string; per_page: number; carton?: boolean };

const STORAGE = "vamireo.erp.labelFormat";

/** Höchstzahl Artikel je Etikettendruck – hält die Adresse des PDFs kurz genug für jeden Webserver. */
export const MAX_LABEL_ITEMS = 100;

function savedFormat(): string {
  try {
    return localStorage.getItem(STORAGE) ?? "a4-3x8";
  } catch {
    return "a4-3x8";
  }
}

/** Adresse des Etiketten-PDFs (ART-007): QR-Code mit Artikelnummer, Bezeichnung 1 und 2. */
export function labelUrl(
  items: { id: string; copies: number }[],
  format: string,
  start: number,
  kind: "items" | "batches" = "items",
): string {
  const params = new URLSearchParams({ format, start: String(start) });
  for (const i of items) params.append(kind, `${i.id}:${i.copies}`);
  return `/api${ERP}/labels/${kind}.pdf?${params}`;
}

/**
 * Etiketten drucken: Format, Startposition auf dem Bogen und Anzahl je Artikel wählen,
 * dann das PDF in einem neuen Fenster öffnen und dort drucken.
 */
export function LabelPanel({
  items,
  onClose,
  title = "Etiketten drucken",
  kind = "items",
}: {
  items: LabelItem[];
  onClose?: () => void;
  title?: string;
  /** batches: Chargenetiketten mit Chargennummer, MHD und QR-Link (0.30.0) */
  kind?: "items" | "batches";
}) {
  const uid = useId();
  const [formats, setFormats] = useState<LabelFormat[]>([]);
  const [format, setFormat] = useState(savedFormat);
  const [start, setStart] = useState("1");
  const [copies, setCopies] = useState<Record<string, string>>(() =>
    Object.fromEntries(items.map((i) => [i.id, String(i.copies ?? 1)])),
  );
  useEffect(() => {
    api<LabelFormat[]>(`${ERP}/labels/formats`)
      // Kartonetiketten mit Foto (1.1.0) gibt es nur für Artikel
      .then((all) => {
        const usable = all.filter((f) => kind === "items" || !f.carton);
        setFormats(usable);
        setFormat((current) => (usable.some((f) => f.key === current) ? current : (usable[0]?.key ?? current)));
      })
      .catch(() => setFormats([]));
  }, [kind]);
  const chosen = formats.find((f) => f.key === format);
  const perPage = chosen?.per_page ?? 1;
  const list = items
    .map((i) => ({ id: i.id, copies: Math.floor(Number(copies[i.id] ?? "1")) }))
    .filter((i) => i.copies > 0);
  const total = list.reduce((sum, i) => sum + i.copies, 0);
  const startNum = Math.min(Math.max(1, Math.floor(Number(start)) || 1), perPage);
  const invalid = total === 0 || list.some((i) => !Number.isFinite(i.copies) || i.copies > 500) || total > 1000;

  const chooseFormat = (key: string) => {
    setFormat(key);
    setStart("1");
    try {
      localStorage.setItem(STORAGE, key);
    } catch {
      /* ohne Speicher geht es auch */
    }
  };

  return (
    <fieldset className="label-panel">
      <legend>{title}</legend>
      <div className="label-panel-grid">
        <label htmlFor={`${uid}-fmt`}>Format</label>
        <select id={`${uid}-fmt`} value={format} onChange={(e) => chooseFormat(e.target.value)}>
          {formats.length === 0 && <option value={format}>{format}</option>}
          {formats.map((f) => (
            <option key={f.key} value={f.key}>
              {f.label}
            </option>
          ))}
        </select>
        {chosen?.carton && (
          <p className="field-hint label-panel-note">
            Mit Artikelnummer, QR-Code, Hauptfoto und Bezeichnungen. Artikel ohne Foto erhalten das Etikett ohne Bild.
          </p>
        )}
        {perPage > 1 && (
          <>
            <label htmlFor={`${uid}-start`}>
              Beginnen bei Etikett <span className="field-hint">für angebrochene Bögen, 1 bis {perPage}</span>
            </label>
            <input id={`${uid}-start`} type="number" min={1} max={perPage} value={start} onChange={(e) => setStart(e.target.value)} />
          </>
        )}
      </div>
      <table className="label-table">
        <thead>
          <tr>
            <th scope="col">Artikel</th>
            <th scope="col" className="num">
              Anzahl
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id}>
              <td>
                <strong>{i.item_number}</strong> {i.name1}
              </td>
              <td className="num">
                <input
                  type="number"
                  min={0}
                  max={500}
                  aria-label={`Anzahl Etiketten ${i.item_number}`}
                  value={copies[i.id] ?? "1"}
                  onChange={(e) => setCopies((c) => ({ ...c, [i.id]: e.target.value }))}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted" role="status">
        {total} {total === 1 ? "Etikett" : "Etiketten"}
        {total > 1000 && " – höchstens 1000 je Druck"}
      </p>
      <div className="button-row">
        <a
          className={`button-link primary${invalid ? " disabled" : ""}`}
          href={invalid ? undefined : labelUrl(list, format, startNum, kind)}
          target="_blank"
          rel="noopener"
          aria-disabled={invalid}
        >
          PDF öffnen und drucken
        </a>
        {onClose && (
          <button type="button" onClick={onClose}>
            Schließen
          </button>
        )}
      </div>
    </fieldset>
  );
}
