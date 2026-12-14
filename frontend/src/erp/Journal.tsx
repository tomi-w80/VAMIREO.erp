import { useCallback, useEffect, useState } from "react";
import { api, ApiError, formatDate } from "../api";
import { Section } from "../components/admin/common";
import { ERP, fmtNum, MOVEMENT_LABELS, type Movement, type Warehouse } from "./types";

/** Bewegungsjournal (LAG-004, Mindestbericht „Lagerbewegungsjournal“) mit Storno. */
export function Journal({ itemId }: { itemId?: string }) {
  const [page, setPage] = useState<{ total: number; movements: Movement[] } | null>(null);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [filter, setFilter] = useState({ date_from: "", date_to: "", warehouse_id: "", movement_type: "", mine: false });
  const [offset, setOffset] = useState(0);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const limit = 50;
  useEffect(() => {
    api<Warehouse[]>(`${ERP}/warehouses`).then(setWarehouses).catch(() => {});
  }, []);
  const query = () => {
    const p = new URLSearchParams();
    Object.entries(filter).forEach(([k, v]) => {
      if (v) p.set(k, String(v));
    });
    if (itemId) p.set("item_id", itemId);
    return p;
  };
  const load = useCallback(() => {
    const p = query();
    p.set("limit", String(limit));
    p.set("offset", String(offset));
    api<{ total: number; movements: Movement[] }>(`${ERP}/stock/movements?${p}`).then(setPage).catch(() => setPage({ total: 0, movements: [] }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, offset, itemId]);
  useEffect(load, [load]);
  const set = (patch: Partial<typeof filter>) => {
    setOffset(0);
    setFilter((f) => ({ ...f, ...patch }));
  };
  const reverse = async (m: Movement) => {
    if (!window.confirm(`Beleg ${m.doc_number} stornieren? Es wird eine Gegenbuchung angelegt.`)) return;
    try {
      const storno = await api<Movement>(`${ERP}/stock/movements/${m.id}/reverse`, { method: "POST" });
      setMessage({ ok: true, text: `${m.doc_number} storniert durch ${storno.doc_number}.` });
      load();
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Storno fehlgeschlagen." });
    }
  };

  return (
    <Section
      id="erp-journal"
      title={itemId ? "Letzte Bewegungen" : "Bewegungen"}
      actions={
        <a className="button-link" href={`/api${ERP}/stock/movements-export?${query()}`} download>
          Als CSV
        </a>
      }
    >
      {!itemId && (
        <form className="filter-bar" onSubmit={(e) => e.preventDefault()}>
          <label htmlFor="jr-from">Von</label>
          <input id="jr-from" type="date" value={filter.date_from} onChange={(e) => set({ date_from: e.target.value })} />
          <label htmlFor="jr-to">bis</label>
          <input id="jr-to" type="date" value={filter.date_to} onChange={(e) => set({ date_to: e.target.value })} />
          <label htmlFor="jr-wh" className="sr-only">
            Lager
          </label>
          <select id="jr-wh" value={filter.warehouse_id} onChange={(e) => set({ warehouse_id: e.target.value })}>
            <option value="">Alle meine Lager</option>
            {warehouses.map((w) => (
              <option key={w.id} value={w.id}>
                {w.code} {w.name}
              </option>
            ))}
          </select>
          <label htmlFor="jr-type" className="sr-only">
            Art
          </label>
          <select id="jr-type" value={filter.movement_type} onChange={(e) => set({ movement_type: e.target.value })}>
            <option value="">Alle Arten</option>
            {Object.entries(MOVEMENT_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <label className="checkbox" htmlFor="jr-mine">
            <input id="jr-mine" type="checkbox" checked={filter.mine} onChange={(e) => set({ mine: e.target.checked })} />
            Nur meine
          </label>
        </form>
      )}
      {message && (
        <p className={message.ok ? "success" : "error"} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Beleg</th>
              <th scope="col">Datum</th>
              <th scope="col">Art / Grund</th>
              <th scope="col">Artikel</th>
              <th scope="col" className="num">
                Menge
              </th>
              <th scope="col">Lager / Platz</th>
              <th scope="col">Von</th>
              <th scope="col">
                <span className="sr-only">Aktion</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {page?.movements.flatMap((m) =>
              m.lines.map((l, i) => (
                <tr key={`${m.id}-${i}`} className={m.reversed_by || m.movement_type === "reversal" ? "row-muted" : ""}>
                  <td className="nowrap">
                    {i === 0 && m.doc_number}
                    {i === 0 && m.reversed_by && <div className="field-hint">storniert: {m.reversed_by}</div>}
                    {i === 0 && m.reverses && <div className="field-hint">Storno von {m.reverses}</div>}
                  </td>
                  <td>
                    {i === 0 && formatDate(m.booking_date)}
                    {i === 0 && m.booking_date < m.posted_at.slice(0, 10) && <div className="field-hint">rückwirkend</div>}
                  </td>
                  <td>
                    {i === 0 && (
                      <>
                        {m.type_label}
                        {m.reason && m.reason !== m.type_label && <span className="muted"> · {m.reason}</span>}
                        {m.reference && <div className="field-hint">Ref.: {m.reference}</div>}
                      </>
                    )}
                  </td>
                  <td>
                    {l.item_number} <span className="muted">{l.item_name}</span>
                  </td>
                  <td className={`num ${Number(l.quantity) < 0 ? "qty-out" : "qty-in"}`}>
                    {Number(l.quantity) > 0 ? "+" : ""}
                    {fmtNum(l.quantity)} {l.unit}
                    {l.entered && <div className="field-hint">{l.entered}</div>}
                  </td>
                  <td>
                    {l.warehouse} / {l.bin}
                  </td>
                  <td>{i === 0 && m.posted_by}</td>
                  <td>
                    {i === 0 && m.can_reverse && (
                      <button type="button" className="small" onClick={() => void reverse(m)}>
                        Stornieren
                      </button>
                    )}
                  </td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      {page?.movements.length === 0 && <p className="muted">Keine Bewegungen.</p>}
      {page && page.total > limit && (
        <div className="pager">
          <button type="button" className="small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
            Zurück
          </button>
          <span>
            {offset + 1}–{Math.min(offset + limit, page.total)} von {page.total} Belegen
          </span>
          <button type="button" className="small" disabled={offset + limit >= page.total} onClick={() => setOffset(offset + limit)}>
            Weiter
          </button>
        </div>
      )}
    </Section>
  );
}
