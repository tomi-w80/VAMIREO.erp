import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, can, formatDate, type Me } from "../api";
import { Section } from "../components/admin/common";
import {
  BOM_STATUS,
  ERP,
  fmtNum,
  ITEM_TYPES,
  numInput,
  toNum,
  type BomDetail,
  type BomSummary,
  type Explosion,
  type ItemSummary,
  type Unit,
} from "./types";
import { ItemThumb } from "./ItemPhotos";
import { findItemByCode, ScanButton } from "./Scanner";

const HEAD_TYPES = ["manufactured", "semi_finished"];

function StatusBadge({ status }: { status: string }) {
  return <span className={`badge status-${status}`}>{BOM_STATUS[status] ?? status}</span>;
}

/** Stücklisten mit Versionen, Freigabe und Bedarfsrechnung (BOM-001 … BOM-007). */
export function Boms({ me, initial, onOpenItem }: { me: Me; initial?: string; onOpenItem: (id: string) => void }) {
  const [selected, setSelected] = useState<string | null>(initial && /^[0-9a-f-]{36}$/i.test(initial) ? initial : null);
  const [creating, setCreating] = useState(initial === "new");
  const [itemFilter, setItemFilter] = useState(initial?.startsWith("item:") ? initial.slice(5) : "");

  if (selected) {
    return <BomEditor me={me} id={selected} onOpen={setSelected} onClose={() => setSelected(null)} onOpenItem={onOpenItem} />;
  }
  if (creating) {
    return (
      <NewBom
        onCreated={(id) => {
          setCreating(false);
          setSelected(id);
        }}
        onCancel={() => setCreating(false)}
      />
    );
  }
  return <BomList me={me} itemId={itemFilter} onClearItem={() => setItemFilter("")} onOpen={setSelected} onNew={() => setCreating(true)} />;
}

function BomList({
  me,
  itemId,
  onClearItem,
  onOpen,
  onNew,
}: {
  me: Me;
  itemId: string;
  onClearItem: () => void;
  onOpen: (id: string) => void;
  onNew: () => void;
}) {
  const [rows, setRows] = useState<BomSummary[] | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("current");
  const load = useCallback(() => {
    const params = new URLSearchParams({ status });
    if (q.trim()) params.set("q", q.trim());
    if (itemId) params.set("item_id", itemId);
    api<BomSummary[]>(`${ERP}/boms?${params}`)
      .then(setRows)
      .catch(() => setRows([]));
  }, [q, status, itemId]);
  useEffect(load, [load]);

  return (
    <Section
      id="erp-boms"
      title="Stücklisten"
      actions={
        can(me, "erp.bom.edit") ? (
          <button type="button" className="primary" onClick={onNew}>
            + Neue Stückliste
          </button>
        ) : undefined
      }
    >
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="bom-q" className="sr-only">
          Suche
        </label>
        <div className="scan-field">
          <input id="bom-q" type="search" placeholder="Artikelnummer oder Bezeichnung" value={q} onChange={(e) => setQ(e.target.value)} />
          <ScanButton label="Stückliste mit Kamera suchen" onScan={setQ} />
        </div>
        <label htmlFor="bom-status" className="sr-only">
          Status
        </label>
        <select id="bom-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="current">Freigegeben und Entwürfe</option>
          <option value="released">Nur freigegeben</option>
          <option value="draft">Nur Entwürfe</option>
          <option value="obsolete">Veraltet</option>
        </select>
        {itemId && (
          <button type="button" className="small" onClick={onClearItem}>
            Filter Artikel aufheben
          </button>
        )}
      </form>
      <p className="muted" role="status">
        {rows === null ? "Wird geladen …" : `${rows.length} Stücklisten`}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Artikel</th>
              <th scope="col">Version</th>
              <th scope="col">Status</th>
              <th scope="col" className="num">
                Bezugsmenge
              </th>
              <th scope="col" className="num">
                Positionen
              </th>
            </tr>
          </thead>
          <tbody>
            {rows?.map((b) => (
              <tr key={b.id}>
                <td>
                  <button type="button" className="link" onClick={() => onOpen(b.id)}>
                    {b.item_number}
                  </button>{" "}
                  {b.name1}
                  {b.name2 && <span className="muted"> · {b.name2}</span>}
                </td>
                <td>V{b.version}</td>
                <td>
                  <StatusBadge status={b.status} />
                </td>
                <td className="num">
                  {fmtNum(b.base_quantity)} {b.item_unit}
                </td>
                <td className="num">{b.line_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows?.length === 0 && <p className="muted">Keine Stücklisten für diese Auswahl.</p>}
    </Section>
  );
}

// ------------------------------------------------------------------ Artikelsuche

export function ItemPicker({
  id,
  label,
  onPick,
  only,
  autoFocus,
  partnerId,
}: {
  id: string;
  label: string;
  onPick: (item: ItemSummary) => void;
  only?: string[];
  autoFocus?: boolean;
  /** Kunde des Belegs: Suche auch über seine Kundenartikelnummern (0.7.0, Nr. 88) */
  partnerId?: string | null;
}) {
  const [search, setSearch] = useState("");
  const [hits, setHits] = useState<ItemSummary[]>([]);
  useEffect(() => {
    if (!search.trim()) return setHits([]);
    const t = window.setTimeout(() => {
      const customer = partnerId ? `&partner_id=${encodeURIComponent(partnerId)}` : "";
      api<{ items: ItemSummary[] }>(`${ERP}/items?limit=20&q=${encodeURIComponent(search.trim())}${customer}`)
        .then((page) => setHits(page.items.filter((i) => !only || only.includes(i.item_type)).slice(0, 8)))
        .catch(() => setHits([]));
    }, 200);
    return () => window.clearTimeout(t);
  }, [search, only, partnerId]);
  const pick = (item: ItemSummary) => {
    onPick(item);
    setSearch("");
    setHits([]);
  };
  return (
    <div className="item-picker">
      <label htmlFor={id}>{label}</label>
      <div className="scan-field">
        <input
          id={id}
          type="search"
          autoComplete="off"
          autoFocus={autoFocus}
          placeholder="Artikelnummer, Bezeichnung oder Barcode"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (hits.length === 1) pick(hits[0]);
            }
          }}
        />
        <ScanButton
          label={`${label} mit Kamera scannen`}
          onScan={async (code) => {
            const item = await findItemByCode(code).catch(() => null);
            if (item && (!only || only.includes(item.item_type))) pick(item);
            else setSearch(code);
          }}
        />
      </div>
      {hits.length > 0 && (
        <ul className="pick-list" aria-label="Treffer">
          {hits.map((h) => (
            <li key={h.id}>
              <button type="button" onClick={() => pick(h)}>
                <ItemThumb item={h} />
                <strong>{h.item_number}</strong> {h.name1}{" "}
                <span className="muted">
                  {h.customer_item_number ? `· Ihre Nr. ${h.customer_item_number} ` : ""}· {ITEM_TYPES[h.item_type]} · {h.unit}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function NewBom({ onCreated, onCancel }: { onCreated: (id: string) => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const create = async (item: ItemSummary) => {
    setError(null);
    try {
      const bom = await api<BomDetail>(`${ERP}/boms`, { method: "POST", body: { item_id: item.id, lines: [] } });
      onCreated(bom.id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Fehler.");
    }
  };
  return (
    <Section id="erp-bom-new" title="Neue Stückliste">
      <p className="muted">Kopfartikel wählen – nur Fertigungs- und Halbfertigteile. Gibt es schon Versionen, entsteht die nächste.</p>
      <div className="form-grid">
        <ItemPicker id="bom-head" label="Kopfartikel" only={HEAD_TYPES} onPick={(i) => void create(i)} autoFocus />
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="link" onClick={onCancel}>
        ← Zurück zur Liste
      </button>
    </Section>
  );
}

// ------------------------------------------------------------------ Bearbeiten

type Row = {
  key: string;
  component_id: string;
  item_number: string;
  name1: string;
  item_unit: string;
  quantity: string;
  unit_id: string;
  scrap: string;
  note: string;
};

function toRows(bom: BomDetail): Row[] {
  return bom.lines.map((l) => ({
    key: l.id,
    component_id: l.component_id,
    item_number: l.item_number,
    name1: l.name1,
    item_unit: l.item_unit,
    quantity: numInput(l.quantity),
    unit_id: l.unit_id,
    scrap: l.scrap_percent === "0" ? "" : numInput(l.scrap_percent),
    note: l.note ?? "",
  }));
}

function BomEditor({
  me,
  id,
  onOpen,
  onClose,
  onOpenItem,
}: {
  me: Me;
  id: string;
  onOpen: (id: string) => void;
  onClose: () => void;
  onOpenItem: (id: string) => void;
}) {
  const [bom, setBom] = useState<BomDetail | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [base, setBase] = useState("1");
  const [validFrom, setValidFrom] = useState("");
  const [note, setNote] = useState("");
  const [units, setUnits] = useState<Unit[]>([]);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);

  const show = useCallback((b: BomDetail) => {
    setBom(b);
    setRows(toRows(b));
    setBase(numInput(b.base_quantity));
    setValidFrom(b.valid_from ?? "");
    setNote(b.note ?? "");
    setDirty(false);
  }, []);
  useEffect(() => {
    setBom(null);
    api<BomDetail>(`${ERP}/boms/${id}`)
      .then(show)
      .catch((e) => setMessage({ kind: "error", text: e instanceof ApiError ? e.message : "Fehler." }));
  }, [id, show]);
  useEffect(() => {
    api<Unit[]>(`${ERP}/units`).then(setUnits).catch(() => {});
  }, []);

  const run = async (action: () => Promise<BomDetail | void>, success: string) => {
    setBusy(true);
    setMessage(null);
    try {
      const result = await action();
      if (result) {
        if (result.id !== id) onOpen(result.id);
        else show(result);
      }
      setMessage({ kind: "ok", text: success });
      return true;
    } catch (e) {
      setMessage({ kind: "error", text: e instanceof ApiError ? e.message : "Fehler." });
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (!bom) {
    return (
      <Section id="erp-bom" title="Stückliste">
        {message ? (
          <p className="error" role="alert">
            {message.text}
          </p>
        ) : (
          <p role="status">Wird geladen …</p>
        )}
        <button type="button" className="link" onClick={onClose}>
          ← Zurück zur Liste
        </button>
      </Section>
    );
  }

  const editable = bom.can_edit;
  const unitOptions = (itemUnit: string) => {
    const own = units.find((u) => u.code === itemUnit);
    if (!own) return [];
    if (!own.factor || own.dimension === "package") return [own];
    return units.filter((u) => u.id === own.id || (u.is_active && u.dimension === own.dimension && u.factor));
  };
  const change = (key: string, patch: Partial<Row>) => {
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));
    setDirty(true);
  };
  const add = (item: ItemSummary) => {
    if (rows.some((r) => r.component_id === item.id)) {
      setMessage({ kind: "error", text: `${item.item_number} ist bereits enthalten.` });
      return;
    }
    const unit = units.find((u) => u.code === item.unit);
    setRows((rs) => [
      ...rs,
      {
        key: `new-${item.id}`,
        component_id: item.id,
        item_number: item.item_number,
        name1: item.name1,
        item_unit: item.unit,
        quantity: "1",
        unit_id: unit?.id ?? "",
        scrap: "",
        note: "",
      },
    ]);
    setDirty(true);
    setMessage(null);
  };
  const move = (index: number, delta: number) => {
    setRows((rs) => {
      const next = [...rs];
      const [row] = next.splice(index, 1);
      next.splice(index + delta, 0, row);
      return next;
    });
    setDirty(true);
  };
  const save = (e?: FormEvent) => {
    e?.preventDefault();
    const baseQty = toNum(base);
    if (!baseQty || Number(baseQty) <= 0) return setMessage({ kind: "error", text: "Bitte eine Bezugsmenge größer als 0 eingeben." });
    const lines: { component_id: string; quantity: string; unit_id: string | null; scrap_percent: string; note: string | null }[] = [];
    for (const [i, r] of rows.entries()) {
      const qty = toNum(r.quantity);
      if (!qty || Number(qty) <= 0) return setMessage({ kind: "error", text: `Zeile ${i + 1}: Bitte eine Menge größer als 0 eingeben.` });
      lines.push({
        component_id: r.component_id,
        quantity: qty,
        unit_id: r.unit_id || null,
        scrap_percent: toNum(r.scrap) ?? "0",
        note: r.note.trim() || null,
      });
    }
    return run(
      () =>
        api<BomDetail>(`${ERP}/boms/${bom.id}`, {
          method: "PUT",
          body: { base_quantity: baseQty, valid_from: validFrom || null, note: note.trim() || null, lines },
        }),
      "Stückliste gespeichert.",
    );
  };
  const release = () => {
    if (dirty) return setMessage({ kind: "error", text: "Bitte zuerst speichern." });
    if (!window.confirm(`Version ${bom.version} freigeben? Eine bisher freigegebene Version wird damit veraltet.`)) return;
    void run(() => api<BomDetail>(`${ERP}/boms/${bom.id}/release`, { method: "POST" }), "Stückliste freigegeben.");
  };

  return (
    <>
      <Section
        id="erp-bom"
        title={`Stückliste ${bom.item_number} · Version ${bom.version}`}
        actions={<StatusBadge status={bom.status} />}
      >
        <button type="button" className="link" onClick={onClose}>
          ← Zurück zur Liste
        </button>
        <p>
          <button type="button" className="link" onClick={() => onOpenItem(bom.item_id)}>
            {bom.item_number}
          </button>{" "}
          {bom.name1}
          {bom.name2 && <span className="muted"> · {bom.name2}</span>}
          {bom.released_at && <span className="muted"> · freigegeben am {formatDate(bom.released_at)}</span>}
        </p>
        {!editable && bom.status === "draft" && <p className="muted">Entwurf – Ändern erfordert das Recht „Stücklisten anlegen und Entwürfe ändern“.</p>}
        {bom.status !== "draft" && (
          <p className="muted">
            {bom.status === "released" ? "Freigegebene" : "Veraltete"} Versionen sind unveränderlich. Für Änderungen eine neue Version anlegen.
          </p>
        )}

        <form onSubmit={save}>
          <div className="form-grid">
            <label htmlFor="bom-base">
              Bezugsmenge <span className="field-hint">die Mengen unten gelten für diese Menge in {bom.item_unit}</span>
            </label>
            <input id="bom-base" inputMode="decimal" value={base} disabled={!editable} onChange={(e) => (setBase(e.target.value), setDirty(true))} />
            <label htmlFor="bom-valid">
              Gültig ab <span className="field-hint">optional</span>
            </label>
            <input id="bom-valid" type="date" value={validFrom} disabled={!editable} onChange={(e) => (setValidFrom(e.target.value), setDirty(true))} />
            <label htmlFor="bom-note">
              Bemerkung <span className="field-hint">optional</span>
            </label>
            <textarea id="bom-note" rows={2} maxLength={500} value={note} disabled={!editable} onChange={(e) => (setNote(e.target.value), setDirty(true))} />
          </div>

          <h3>Komponenten</h3>
          <div className="table-wrap">
            <table className="bom-lines">
              <thead>
                <tr>
                  <th scope="col">Pos.</th>
                  <th scope="col">Komponente</th>
                  <th scope="col">Menge</th>
                  <th scope="col">Einheit</th>
                  <th scope="col">Ausschuss %</th>
                  <th scope="col">Bemerkung</th>
                  {editable && <th scope="col">Aktion</th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const line = bom.lines.find((l) => l.component_id === r.component_id);
                  const options = unitOptions(r.item_unit);
                  return (
                    <tr key={r.key}>
                      <td>{(i + 1) * 10}</td>
                      <td>
                        <strong>{r.item_number}</strong> {r.name1}
                        {line?.has_bom && <span className="badge">eigene Stückliste</span>}
                      </td>
                      <td>
                        <input
                          inputMode="decimal"
                          aria-label={`Menge ${r.item_number}`}
                          value={r.quantity}
                          disabled={!editable}
                          onChange={(e) => change(r.key, { quantity: e.target.value })}
                        />
                      </td>
                      <td>
                        {editable && options.length > 1 ? (
                          <select aria-label={`Einheit ${r.item_number}`} value={r.unit_id} onChange={(e) => change(r.key, { unit_id: e.target.value })}>
                            {options.map((u) => (
                              <option key={u.id} value={u.id}>
                                {u.code}
                              </option>
                            ))}
                          </select>
                        ) : (
                          (units.find((u) => u.id === r.unit_id)?.code ?? r.item_unit)
                        )}
                      </td>
                      <td>
                        <input
                          inputMode="decimal"
                          aria-label={`Ausschuss in Prozent ${r.item_number}`}
                          placeholder="0"
                          value={r.scrap}
                          disabled={!editable}
                          onChange={(e) => change(r.key, { scrap: e.target.value })}
                        />
                      </td>
                      <td>
                        <input
                          aria-label={`Bemerkung ${r.item_number}`}
                          maxLength={300}
                          value={r.note}
                          disabled={!editable}
                          onChange={(e) => change(r.key, { note: e.target.value })}
                        />
                      </td>
                      {editable && (
                        <td className="nowrap">
                          <button type="button" className="small" aria-label={`${r.item_number} nach oben`} disabled={i === 0} onClick={() => move(i, -1)}>
                            ↑
                          </button>{" "}
                          <button type="button" className="small" aria-label={`${r.item_number} nach unten`} disabled={i === rows.length - 1} onClick={() => move(i, 1)}>
                            ↓
                          </button>{" "}
                          <button
                            type="button"
                            className="small"
                            aria-label={`${r.item_number} entfernen`}
                            onClick={() => (setRows((rs) => rs.filter((x) => x.key !== r.key)), setDirty(true))}
                          >
                            Entfernen
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {rows.length === 0 && <p className="muted">Noch keine Komponenten.</p>}
          {editable && (
            <div className="form-grid spaced">
              <ItemPicker id="bom-add" label="Komponente hinzufügen" onPick={add} />
            </div>
          )}
          <p className="field-hint">Ausschuss ist ein Zuschlag: Bedarf = Menge × (1 + Ausschuss / 100).</p>

          <div className="button-row">
            {editable && (
              <button type="submit" className="primary" disabled={busy}>
                Speichern
              </button>
            )}
            {bom.status === "draft" && bom.can_approve && (
              <button type="button" disabled={busy} onClick={release}>
                Freigeben
              </button>
            )}
            {can(me, "erp.bom.edit") && bom.status !== "draft" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() => api<BomDetail>(`${ERP}/boms/${bom.id}/copy`, { method: "POST" }), "Neue Version als Entwurf angelegt.")}
              >
                Neue Version anlegen
              </button>
            )}
            {bom.status === "released" && bom.can_approve && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  window.confirm("Als veraltet kennzeichnen? Danach gibt es keine freigegebene Version mehr.") &&
                  void run(() => api<BomDetail>(`${ERP}/boms/${bom.id}/obsolete`, { method: "POST" }), "Als veraltet gekennzeichnet.")
                }
              >
                Als veraltet kennzeichnen
              </button>
            )}
            {editable && (
              <button
                type="button"
                className="danger"
                disabled={busy}
                onClick={async () => {
                  if (!window.confirm(`Entwurf Version ${bom.version} löschen?`)) return;
                  if (await run(() => api<void>(`${ERP}/boms/${bom.id}`, { method: "DELETE" }), "Entwurf gelöscht.")) onClose();
                }}
              >
                Entwurf löschen
              </button>
            )}
          </div>
        </form>
        {message && (
          <p className={message.kind === "ok" ? "success" : "error"} role={message.kind === "ok" ? "status" : "alert"}>
            {message.text}
          </p>
        )}
        {bom.versions.length > 1 && (
          <>
            <h3>Versionen</h3>
            <ul className="plain-list">
              {bom.versions.map((v) => (
                <li key={v.id}>
                  {v.id === bom.id ? (
                    <strong>Version {v.version}</strong>
                  ) : (
                    <button type="button" className="link" onClick={() => onOpen(v.id)}>
                      Version {v.version}
                    </button>
                  )}{" "}
                  <StatusBadge status={v.status} /> <span className="muted">{v.line_count} Positionen</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </Section>
      <Requirement bom={bom} />
    </>
  );
}

// ------------------------------------------------------------------ Bedarf

const ACTIONS: Record<string, string> = {
  buy: "beschaffen",
  make: "fertigen",
  supply: "vom Kunden beistellen",
  none: "ausreichend",
};

/** Anzeige mit höchstens drei Nachkommastellen, aufgerundet – nie zu knapp (E-07). */
export function fmtNeed(value: string | null): string {
  if (value === null) return "–";
  const [, frac = ""] = value.split(".");
  if (frac.length <= 3) return fmtNum(value);
  const up = Math.ceil(Number(value) * 1000 - 1e-9) / 1000;
  return fmtNum(up.toFixed(3).replace(/\.?0+$/, ""));
}

/** Bedarfsrechnung: mehrstufige Auflösung mit Bestand und Fehlmenge (BOM-003, -006, -007). */
function Requirement({ bom }: { bom: BomDetail }) {
  const [quantity, setQuantity] = useState(numInput(bom.base_quantity));
  const [useStock, setUseStock] = useState(true);
  const [result, setResult] = useState<Explosion | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setResult(null), [bom.id, bom.status]);
  if (bom.status === "obsolete") return null;

  const calculate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const qty = toNum(quantity);
    if (!qty || Number(qty) <= 0) return setError("Bitte eine Menge größer als 0 eingeben.");
    const params = new URLSearchParams({ item_id: bom.item_id, quantity: qty, use_stock: String(useStock), bom_id: bom.id });
    setBusy(true);
    try {
      setResult(await api<Explosion>(`${ERP}/boms/explode?${params}`));
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : "Fehler.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Section id="erp-bom-need" title="Bedarf berechnen">
      <p className="muted">
        Löst die Stückliste über alle Stufen auf. Unterstufen verwenden ihre freigegebene Version. Bestände nur aus Ihren Lagern, ohne Sperr- und Ausschusslager.
      </p>
      <form className="filter-bar" onSubmit={calculate}>
        <label htmlFor="need-qty">
          Menge {bom.item_number} in {bom.item_unit}
        </label>
        <input id="need-qty" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
        <label className="checkbox" htmlFor="need-stock">
          <input id="need-stock" type="checkbox" checked={useStock} onChange={(e) => setUseStock(e.target.checked)} />
          Vorhandene Halbfertigteile verwenden
        </label>
        <button type="submit" className="primary" disabled={busy}>
          Berechnen
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <div role="region" aria-label="Ergebnis der Bedarfsrechnung">
          {!result.stock_known && <p className="muted">Ohne Recht „Bestände ansehen“ wird kein Bestand berücksichtigt.</p>}
          {result.warnings.map((w) => (
            <p key={w} className="row-warning">
              {w}
            </p>
          ))}
          <h3>Materialbedarf</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Artikel</th>
                  <th scope="col" className="num">
                    Bedarf
                  </th>
                  <th scope="col" className="num">
                    Verfügbar
                  </th>
                  <th scope="col" className="num">
                    Fehlmenge
                  </th>
                  <th scope="col">Vorschlag</th>
                </tr>
              </thead>
              <tbody>
                {result.summary.map((s) => (
                  <tr key={s.item_id} className={s.action !== "none" ? "row-warn" : ""}>
                    <td>
                      <strong>{s.item_number}</strong> {s.name1} <span className="muted">· {ITEM_TYPES[s.item_type]}</span>
                    </td>
                    <td className="num">
                      {fmtNeed(s.required)} {s.unit}
                    </td>
                    <td className="num">
                      {s.available === null ? "–" : `${fmtNeed(s.available)} ${s.unit}`}
                      {s.has_bom && s.from_stock !== "0" && <span className="muted"> ({fmtNeed(s.from_stock)} verwendet)</span>}
                    </td>
                    <td className="num">{s.shortage === null ? "–" : `${fmtNeed(s.shortage)} ${s.unit}`}</td>
                    <td>{ACTIONS[s.action]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="spaced">
            <summary>Auflösung nach Stufen</summary>
            <div className="table-wrap">
              <table className="bom-tree">
                <thead>
                  <tr>
                    <th scope="col">Stufe</th>
                    <th scope="col">Artikel</th>
                    <th scope="col" className="num">
                      Bedarf
                    </th>
                    <th scope="col" className="num">
                      aus Bestand
                    </th>
                    <th scope="col" className="num">
                      zu fertigen
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {result.tree.map((t, i) => (
                    <tr key={i}>
                      <td>
                        <span className="bom-level" style={{ paddingLeft: `${(t.level - 1) * 1.2}rem` }}>
                          {t.level}
                        </span>
                      </td>
                      <td style={{ paddingLeft: `${(t.level - 1) * 1.2 + 0.5}rem` }}>
                        <strong>{t.item_number}</strong> {t.name1}
                        {t.bom_version && <span className="muted"> · V{t.bom_version}</span>}
                      </td>
                      <td className="num">
                        {fmtNeed(t.required)} {t.unit}
                      </td>
                      <td className="num">{t.has_bom ? fmtNeed(t.from_stock) : "–"}</td>
                      <td className="num">{t.has_bom ? fmtNeed(t.to_make) : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </div>
      )}
    </Section>
  );
}
