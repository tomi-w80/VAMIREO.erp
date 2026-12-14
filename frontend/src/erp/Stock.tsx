import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Section } from "../components/admin/common";
import { LabelPanel, MAX_LABEL_ITEMS } from "./Labels";
import { ScanButton } from "./Scanner";
import { ERP, fmtNum, type StockRow, type Warehouse } from "./types";

/** Bestandsübersicht je Artikel und Lager (LAG-006) – nur sichtbare Lager. */
export function Stock({ initial, onOpenItem }: { initial?: string; onOpenItem: (id: string) => void }) {
  const [rows, setRows] = useState<StockRow[] | null>(null);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [q, setQ] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [low, setLow] = useState(initial === "low");
  const [labels, setLabels] = useState(false);
  useEffect(() => {
    api<Warehouse[]>(`${ERP}/warehouses`).then(setWarehouses).catch(() => {});
  }, []);
  const filters = useCallback(() => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (warehouse) params.set("warehouse_id", warehouse);
    if (low) params.set("below_min", "true");
    return params;
  }, [q, warehouse, low]);
  const load = useCallback(() => {
    const params = filters();
    params.set("limit", "500");
    api<{ total: number; rows: StockRow[] }>(`${ERP}/stock?${params}`)
      .then((page) => setRows(page.rows))
      .catch(() => setRows([]));
  }, [filters]);
  useEffect(load, [load]);

  return (
    <Section
      id="erp-stock"
      title="Bestände"
      actions={
        <div className="button-row tight">
          <a className="button-link" href={`/api${ERP}/stock/report.pdf?${filters()}`} target="_blank" rel="noopener">
            Als PDF drucken
          </a>
          <button type="button" className="secondary" aria-expanded={labels} disabled={!rows?.length} onClick={() => setLabels(!labels)}>
            Etiketten
          </button>
        </div>
      }
    >
      {labels && rows && rows.length > 0 && (
        <LabelPanel
          key={rows.map((r) => r.item_id).join()}
          items={rows.slice(0, MAX_LABEL_ITEMS).map((r) => ({ id: r.item_id, item_number: r.item_number, name1: r.name1 }))}
          onClose={() => setLabels(false)}
          title={
            rows.length > MAX_LABEL_ITEMS
              ? `Etiketten für die ersten ${MAX_LABEL_ITEMS} von ${rows.length} angezeigten Artikeln`
              : "Etiketten für die angezeigten Artikel"
          }
        />
      )}
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="st-q" className="sr-only">
          Suche
        </label>
        <div className="scan-field">
          <input id="st-q" type="search" placeholder="Artikelnummer, Bezeichnung oder Barcode" value={q} onChange={(e) => setQ(e.target.value)} />
          <ScanButton label="Bestand mit Kamera suchen" onScan={setQ} />
        </div>
        <label htmlFor="st-wh" className="sr-only">
          Lager
        </label>
        <select id="st-wh" value={warehouse} onChange={(e) => setWarehouse(e.target.value)}>
          <option value="">Alle meine Lager</option>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} {w.name}
            </option>
          ))}
        </select>
        <label className="checkbox" htmlFor="st-low">
          <input id="st-low" type="checkbox" checked={low} onChange={(e) => setLow(e.target.checked)} />
          Nur unter Mindestbestand
        </label>
      </form>
      <p className="muted" role="status">
        {rows === null ? "Wird geladen …" : `${rows.length} Artikel`} · Verfügbar = ohne Sperrlager und Ausschuss
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Artikel</th>
              <th scope="col" className="num">
                Bestand
              </th>
              <th scope="col" className="num">
                Verfügbar
              </th>
              <th scope="col" className="num">
                Mindestbestand
              </th>
              <th scope="col">Lager</th>
            </tr>
          </thead>
          <tbody>
            {rows?.map((r) => (
              <tr key={r.item_id} className={r.below_min ? "row-warn" : ""}>
                <td>
                  <button type="button" className="link" onClick={() => onOpenItem(r.item_id)}>
                    {r.item_number}
                  </button>{" "}
                  {r.name1}
                  {r.name2 && <span className="muted"> · {r.name2}</span>}
                </td>
                <td className="num">
                  {fmtNum(r.total)} {r.unit}
                </td>
                <td className="num">
                  {fmtNum(r.available)} {r.unit}
                  {r.below_min && <span className="badge badge--warn"> zu wenig</span>}
                </td>
                <td className="num">{r.min_stock ? `${fmtNum(r.min_stock)} ${r.unit}` : "–"}</td>
                <td>
                  {r.warehouses.map((w) => (
                    <span key={w.warehouse_id} className={`chip${w.kind === "quarantine" || w.kind === "scrap" ? " chip--off" : ""}`} title={w.name}>
                      {w.code}: {fmtNum(w.quantity)}
                    </span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows?.length === 0 && <p className="muted">{low ? "Kein Artikel unter Mindestbestand." : "Noch keine Bestände – über „Buchen“ einlagern."}</p>}
    </Section>
  );
}
