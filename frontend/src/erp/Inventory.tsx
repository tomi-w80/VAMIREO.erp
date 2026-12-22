import { useCallback, useEffect, useState } from "react";
import { api, ApiError, can, formatDate, formatDateTime, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { findItemByCode, ScanButton } from "./Scanner";
import {
  ERP,
  fmtNum,
  numInput,
  toNum,
  type BatchSummary,
  type CatalogEntry,
  type ItemSummary,
  type Warehouse,
} from "./types";

/** Inventur (0.4.0, Nr. 85; INV-001 … INV-010). Geprüft wird serverseitig. */
export const INVENTORIES = `${ERP}/inventories`;

type Ref = { id: string; code: string | null; name: string };

export type InventorySummary = {
  id: string;
  number: string;
  kind: "full" | "partial" | "initial";
  kind_label: string;
  status: "prepared" | "counting" | "review" | "booked" | "cancelled";
  status_label: string;
  count_date: string;
  responsible: string | null;
  note: string | null;
  warehouses: Ref[];
  groups: Ref[];
  threshold_percent: string | null;
  /** Einstellung „Kommentar Pflicht“ (0.8.1); sonst ist der Kommentar freiwillig */
  comment_required: boolean;
  lines_total: number;
  lines_counted: number;
  lines_found: number;
  lines_diff: number;
  lines_recount: number;
  created_at: string;
  started_at: string | null;
  submitted_at: string | null;
  booked_at: string | null;
  booked_by: string | null;
  cancelled_at: string | null;
  has_report: boolean;
  report_sha256: string | null;
  version: number;
  may_count: boolean;
  may_release: boolean;
  i_counted: boolean;
  open_points: string[];
};

export type InventoryLine = {
  id: string;
  position: number;
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  item_id: string;
  item_number: string;
  name: string;
  barcode: string | null;
  batch_id: string | null;
  batch: string | null;
  best_before: string | null;
  lot_managed: boolean;
  unit: string;
  pack_quantity: string | null;
  pack_unit: string | null;
  book_qty: string | null;
  counted_qty: string | null;
  difference: string | null;
  counted_at: string | null;
  counted_by_me: boolean;
  comment: string | null;
  /** Abweichung ab der Schwelle (markiert) */
  notable: boolean;
  comment_required: boolean;
  recount: boolean;
  is_found: boolean;
  unit_value: string | null;
  version: number;
};

const STATUS_CLASS: Record<string, string> = {
  prepared: "status-badge--draft",
  counting: "status-badge--follow",
  review: "status-badge--draft",
  booked: "status-badge--final",
  cancelled: "status-badge--corrected",
};

const isoToday = () => {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

// =================================================================== Liste

export function Inventories({ me, initial }: { me: Me; initial?: string }) {
  const [selected, setSelected] = useState<string | null>(
    initial && /^[0-9a-f-]{36}$/i.test(initial) ? initial : null,
  );
  const [state, setState] = useState<"open" | "all">("all");
  const [rows, setRows] = useState<InventorySummary[] | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    api<InventorySummary[]>(`${INVENTORIES}?state=${state}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <InventoryDetail
        me={me}
        id={selected}
        onBack={() => {
          setSelected(null);
          load();
        }}
      />
    );
  }
  return (
    <Section
      id="erp-inventories"
      title="Inventur"
      actions={
        can(me, "erp.inventory.count") && !creating ? (
          <button type="button" className="primary" onClick={() => setCreating(true)}>
            Neue Inventur
          </button>
        ) : undefined
      }
    >
      <p className="muted">
        Stichtagsinventur: Mit dem Start der Zählung werden die Buchbestände festgehalten und die
        Lager für alle anderen Buchungen gesperrt, bis die Inventur gebucht oder abgebrochen ist.
      </p>
      {creating && (
        <InventoryForm
          onCancel={() => setCreating(false)}
          onCreated={(inv) => {
            setCreating(false);
            setSelected(inv.id);
          }}
        />
      )}
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="inv-state" className="sr-only">
          Status
        </label>
        <select id="inv-state" value={state} onChange={(e) => setState(e.target.value as "open" | "all")}>
          <option value="all">Alle</option>
          <option value="open">Offen (vorbereitet, Zählung, Prüfung)</option>
        </select>
      </form>
      {rows && rows.length === 0 && <p className="muted">Keine Inventuren für diese Auswahl.</p>}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Inventuren</caption>
            <thead>
              <tr>
                <th scope="col">Inventur</th>
                <th scope="col">Stichtag</th>
                <th scope="col">Art</th>
                <th scope="col">Lager</th>
                <th scope="col" className="num">
                  Gezählt
                </th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <button type="button" className="link" onClick={() => setSelected(r.id)}>
                      {r.number}
                    </button>
                  </td>
                  <td>{formatDate(r.count_date)}</td>
                  <td>{r.kind_label}</td>
                  <td>{r.warehouses.map((w) => w.code).join(", ")}</td>
                  <td className="num">
                    {r.status === "prepared" ? "–" : `${r.lines_counted} / ${r.lines_total}`}
                  </td>
                  <td>
                    <span className={`status-badge ${STATUS_CLASS[r.status] ?? ""}`}>{r.status_label}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

// =================================================================== Anlegen

function InventoryForm({
  onCancel,
  onCreated,
}: {
  onCancel: () => void;
  onCreated: (inv: InventorySummary) => void;
}) {
  const [kind, setKind] = useState<"full" | "partial" | "initial">("full");
  const [day, setDay] = useState(isoToday());
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [groups, setGroups] = useState<CatalogEntry[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [chosenGroups, setChosenGroups] = useState<string[]>([]);
  const [responsible, setResponsible] = useState("");
  const [note, setNote] = useState("");
  const save = useSubmit();

  useEffect(() => {
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) => setWarehouses((Array.isArray(list) ? list : []).filter((w) => w.is_active)))
      .catch(() => {});
    api<CatalogEntry[]>(`${ERP}/item-groups`)
      .then((list) => setGroups((Array.isArray(list) ? list : []).filter((g) => g.is_active)))
      .catch(() => {});
  }, []);

  const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

  return (
    <form
      className="form-grid inventory-form"
      aria-label="Neue Inventur"
      onSubmit={(e) => {
        e.preventDefault();
        void save.run(async () => {
          const inv = await api<InventorySummary>(INVENTORIES, {
            method: "POST",
            body: {
              kind,
              count_date: day,
              warehouse_ids: chosen,
              group_ids: kind === "partial" ? chosenGroups : [],
              responsible: responsible.trim() || null,
              note: note.trim() || null,
            },
          });
          onCreated(inv);
        }, "Inventur angelegt.");
      }}
    >
      <label htmlFor="inv-kind">Art</label>
      <select id="inv-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
        <option value="full">Vollinventur – alle Bestände der Lager</option>
        <option value="partial">Teilinventur – nur bestimmte Artikelgruppen</option>
        <option value="initial">Erstinventur – Anfangsbestand für leere Lager</option>
      </select>
      <label htmlFor="inv-date">Stichtag</label>
      <input id="inv-date" type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
      <fieldset className="checkbox-list">
        <legend>Lager</legend>
        {warehouses.length === 0 && <p className="muted">Keine Lager sichtbar.</p>}
        {warehouses.map((w) => (
          <label key={w.id} className="checkbox">
            <input type="checkbox" checked={chosen.includes(w.id)} onChange={() => setChosen(toggle(chosen, w.id))} />
            {w.code} {w.name}
          </label>
        ))}
      </fieldset>
      {kind === "partial" && (
        <fieldset className="checkbox-list">
          <legend>Artikelgruppen</legend>
          {groups.length === 0 && <p className="muted">Keine Artikelgruppen angelegt.</p>}
          {groups.map((g) => (
            <label key={g.id} className="checkbox">
              <input
                type="checkbox"
                checked={chosenGroups.includes(g.id)}
                onChange={() => setChosenGroups(toggle(chosenGroups, g.id))}
              />
              {g.name}
            </label>
          ))}
        </fieldset>
      )}
      <label htmlFor="inv-resp">
        Verantwortlich <span className="field-hint">optional, z. B. Zählteams</span>
      </label>
      <input id="inv-resp" maxLength={200} value={responsible} onChange={(e) => setResponsible(e.target.value)} />
      <label htmlFor="inv-note">
        Notiz <span className="field-hint">optional</span>
      </label>
      <textarea id="inv-note" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      {save.feedback}
      <div className="button-row">
        <button type="submit" className="primary" disabled={save.busy || chosen.length === 0}>
          Anlegen
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
    </form>
  );
}

// =================================================================== Detail

function InventoryDetail({ me, id, onBack }: { me: Me; id: string; onBack: () => void }) {
  const [inv, setInv] = useState<InventorySummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const action = useSubmit();

  useEffect(() => {
    api<InventorySummary>(`${INVENTORIES}/${id}`)
      .then(setInv)
      .catch((e) => setError(message(e, "Die Inventur konnte nicht geladen werden.")));
  }, [id, reload]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!inv) return <p className="muted">Lade …</p>;

  const post = (path: string, body?: unknown) =>
    api<InventorySummary>(`${INVENTORIES}/${inv.id}/${path}`, { method: "POST", body }).then((next) => {
      setInv(next);
      setReload((n) => n + 1);
    });
  const confirmCancel = () =>
    window.confirm("Inventur wirklich abbrechen? Es wird nichts gebucht, die Sperre der Lager endet.");

  return (
    <Section
      id="erp-inventory"
      title={`Inventur ${inv.number}`}
      actions={
        <button type="button" className="secondary" onClick={onBack}>
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <span className={`status-badge ${STATUS_CLASS[inv.status] ?? ""}`}>{inv.status_label}</span>{" "}
        <span className="muted">
          {inv.kind_label} · Stichtag {formatDate(inv.count_date)}
        </span>
      </p>
      <dl className="facts">
        <dt>Lager</dt>
        <dd>{inv.warehouses.map((w) => `${w.code} ${w.name}`).join(", ")}</dd>
        {inv.groups.length > 0 && (
          <>
            <dt>Artikelgruppen</dt>
            <dd>{inv.groups.map((g) => g.name).join(", ")}</dd>
          </>
        )}
        {inv.responsible && (
          <>
            <dt>Verantwortlich</dt>
            <dd>{inv.responsible}</dd>
          </>
        )}
        {inv.note && (
          <>
            <dt>Notiz</dt>
            <dd className="pre-line">{inv.note}</dd>
          </>
        )}
        {inv.status !== "prepared" && inv.status !== "cancelled" && (
          <>
            <dt>Positionen</dt>
            <dd>
              {inv.lines_counted} von {inv.lines_total} gezählt
              {inv.lines_found > 0 && ` · ${inv.lines_found} Fund(e)`}
              {inv.lines_recount > 0 && ` · ${inv.lines_recount} zur Nachzählung`}
            </dd>
          </>
        )}
        {inv.threshold_percent !== null && inv.kind !== "initial" && (
          <>
            <dt>Auffällige Abweichung</dt>
            <dd>
              ab {fmtNum(inv.threshold_percent)} % (bei Buchbestand 0 jede Abweichung) · Kommentar{" "}
              {inv.comment_required ? "Pflicht" : "freiwillig"}
            </dd>
          </>
        )}
        {inv.booked_at && (
          <>
            <dt>Gebucht</dt>
            <dd>
              {formatDateTime(inv.booked_at)} von {inv.booked_by ?? "–"}
            </dd>
          </>
        )}
      </dl>

      {inv.status === "prepared" && (
        <p className="muted">
          Mit „Zählung starten“ werden die Buchbestände festgehalten und die Lager gesperrt. Danach gibt
          es die Inventurlisten zum Ausdrucken.
          {inv.kind === "initial" &&
            " Eine Erstinventur listet alle bestandsgeführten Artikel auf dem Standardplatz jedes Lagers; die gezählten Mengen werden als Anfangsbestand gebucht."}
        </p>
      )}
      {(inv.status === "counting" || inv.status === "review") && (
        <p className="info-box" role="note">
          Die Lager dieser Inventur sind gesperrt: Buchungen sind erst nach der Buchung oder dem Abbruch
          der Inventur möglich.
        </p>
      )}
      {inv.status === "cancelled" && (
        <p className="muted">Abgebrochen {formatDateTime(inv.cancelled_at)} – es wurde nichts gebucht.</p>
      )}

      {inv.status !== "prepared" && inv.status !== "cancelled" && inv.may_count && (
        <div className="button-row tight">
          <span>Inventurliste (PDF):</span>
          {inv.warehouses.map((w) => (
            <a
              key={w.id}
              className="button-link"
              href={`/api${INVENTORIES}/${inv.id}/sheet.pdf?warehouse_id=${w.id}`}
              target="_blank"
              rel="noopener"
            >
              {w.code}
            </a>
          ))}
        </div>
      )}
      {inv.status === "booked" && (
        <div className="button-row tight">
          <span>Inventurbericht:</span>
          {inv.has_report && (
            <a className="button-link" href={`/api${INVENTORIES}/${inv.id}/report.pdf`} target="_blank" rel="noopener">
              PDF
            </a>
          )}
          <a className="button-link" href={`/api${INVENTORIES}/${inv.id}/report.csv`}>
            CSV
          </a>
          {inv.report_sha256 && (
            <span className="muted small">Prüfsumme (SHA-256): {inv.report_sha256.slice(0, 16)}…</span>
          )}
        </div>
      )}

      {inv.open_points.length > 0 && (
        <ul className="hint-list" aria-label="Noch offen">
          {inv.open_points.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}

      {action.feedback}
      <div className="button-row">
        {inv.status === "prepared" && inv.may_count && (
          <button
            type="button"
            className="primary"
            disabled={action.busy}
            onClick={() => void action.run(() => post("start"), "Zählung gestartet – die Lager sind gesperrt.")}
          >
            Zählung starten
          </button>
        )}
        {inv.status === "counting" && inv.may_count && (
          <button
            type="button"
            className="primary"
            disabled={action.busy}
            onClick={() => void action.run(() => post("submit"), "Zur Prüfung übergeben.")}
          >
            Zur Prüfung übergeben
          </button>
        )}
        {inv.status === "review" && inv.may_release && (
          <button
            type="button"
            className="primary"
            disabled={action.busy || inv.i_counted}
            onClick={() => {
              if (!window.confirm("Inventur freigeben und die Differenzen buchen? Das lässt sich nicht rückgängig machen."))
                return;
              void action.run(() => post("book"), "Inventur gebucht, Bericht festgeschrieben.");
            }}
          >
            Freigeben und buchen
          </button>
        )}
        {(inv.status === "prepared" ? inv.may_count : inv.may_release) &&
          ["prepared", "counting", "review"].includes(inv.status) && (
            <button
              type="button"
              className="secondary"
              disabled={action.busy}
              onClick={() => {
                if (confirmCancel()) void action.run(() => post("cancel"), "Inventur abgebrochen.");
              }}
            >
              Inventur abbrechen
            </button>
          )}
      </div>
      {inv.status === "review" && inv.may_release && inv.i_counted && (
        <p className="muted">
          Vier-Augen-Prinzip: Sie haben in dieser Inventur gezählt und dürfen sie deshalb nicht selbst
          freigeben.
        </p>
      )}
      {inv.status === "review" && !inv.may_release && (
        <p className="muted">Die Inventur liegt zur Prüfung bei der Lagerleitung.</p>
      )}

      {inv.status === "counting" && inv.may_count && (
        <Counting me={me} inv={inv} onChanged={() => setReload((n) => n + 1)} key={`c-${reload}`} />
      )}
      {(inv.status === "review" || inv.status === "booked") && (
        <Differences inv={inv} key={`d-${reload}`} onRecount={(ids) => action.run(() => post("recount", { line_ids: ids }), "Nachzählung angefordert – die Inventur ist wieder in der Zählung.")} />
      )}
    </Section>
  );
}

// =================================================================== Zählung

function Counting({ me, inv, onChanged }: { me: Me; inv: InventorySummary; onChanged: () => void }) {
  const [warehouse, setWarehouse] = useState(inv.warehouses.length === 1 ? inv.warehouses[0].id : "");
  const [q, setQ] = useState("");
  const [only, setOnly] = useState<"all" | "open" | "recount">(inv.lines_recount > 0 ? "recount" : "all");
  const [rows, setRows] = useState<InventoryLine[] | null>(null);
  const [found, setFound] = useState(false);

  const load = useCallback(() => {
    const params = new URLSearchParams({ only });
    if (warehouse) params.set("warehouse_id", warehouse);
    if (q.trim()) params.set("q", q.trim());
    api<InventoryLine[]>(`${INVENTORIES}/${inv.id}/lines?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [inv.id, warehouse, q, only]);
  useEffect(load, [load]);

  return (
    <section className="inventory-count" aria-labelledby="inv-count-title">
      <h3 id="inv-count-title">Mengen erfassen</h3>
      <p className="muted">
        Bitte die tatsächlich vorhandene Menge eintragen, leere Plätze mit 0. Der Buchbestand wird hier
        nicht angezeigt.
      </p>
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        {inv.warehouses.length > 1 && (
          <>
            <label htmlFor="ic-wh" className="sr-only">
              Lager
            </label>
            <select id="ic-wh" value={warehouse} onChange={(e) => setWarehouse(e.target.value)}>
              <option value="">Alle Lager</option>
              {inv.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code}
                </option>
              ))}
            </select>
          </>
        )}
        <label htmlFor="ic-q" className="sr-only">
          Suche
        </label>
        <input
          id="ic-q"
          type="search"
          placeholder="Artikelnr., Barcode, Charge, Bezeichnung"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <ScanButton label="Artikel oder Charge scannen" onScan={(code) => setQ(code)} />
        <label htmlFor="ic-only" className="sr-only">
          Auswahl
        </label>
        <select id="ic-only" value={only} onChange={(e) => setOnly(e.target.value as typeof only)}>
          <option value="all">Alle Positionen</option>
          <option value="open">Nur noch nicht gezählte</option>
          <option value="recount">Nur Nachzählung</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">
          Keine Positionen für diese Auswahl.
          {q.trim() && " Nicht auf der Liste? Dann bitte als Fund hinzufügen."}
        </p>
      )}
      {rows && rows.length > 0 && (
        <ul className="count-list" aria-label="Positionen">
          {rows.map((row) => (
            <CountRow key={`${row.id}-${row.version}`} inv={inv} row={row} onSaved={onChanged} />
          ))}
        </ul>
      )}
      <div className="button-row">
        {!found && (
          <button type="button" className="secondary" onClick={() => setFound(true)}>
            Fund hinzufügen
          </button>
        )}
      </div>
      {found && (
        <FoundForm
          me={me}
          inv={inv}
          onClose={() => setFound(false)}
          onAdded={() => {
            setFound(false);
            onChanged();
          }}
        />
      )}
    </section>
  );
}

function CountRow({ inv, row, onSaved }: { inv: InventorySummary; row: InventoryLine; onSaved: () => void }) {
  const [qty, setQty] = useState(numInput(row.counted_qty));
  const [packs, setPacks] = useState(false);
  const [comment, setComment] = useState(row.comment ?? "");
  const save = useSubmit();
  const qtyId = `ic-qty-${row.id}`;
  const commentId = `ic-cmt-${row.id}`;
  const label = `${row.item_number} ${row.name}${row.batch ? `, Charge ${row.batch}` : ""}`;
  return (
    <li className={`count-row${row.counted_qty !== null ? " count-row--done" : ""}${row.recount ? " count-row--recount" : ""}`}>
      <div className="count-row-head">
        <span className="muted">Pos. {row.position}</span> <strong>{row.item_number}</strong> {row.name}
        <div className="muted small">
          {row.warehouse} · {row.bin}
          {row.batch && ` · Charge ${row.batch}`}
          {row.best_before && ` · MHD ${formatDate(row.best_before)}`}
          {row.is_found && " · Fund"}
          {row.recount && " · Nachzählung angefordert"}
        </div>
      </div>
      <form
        className="count-row-form"
        aria-label={`Menge für ${label}`}
        onSubmit={(e) => {
          e.preventDefault();
          const value = toNum(qty);
          void save.run(async () => {
            await api<InventoryLine>(`${INVENTORIES}/${inv.id}/lines/${row.id}`, {
              method: "PUT",
              body: {
                version: row.version,
                ...(packs ? { packs: value } : { quantity: value }),
                comment: comment.trim() || null,
              },
            });
            onSaved();
          }, "Gespeichert.");
        }}
      >
        <label htmlFor={qtyId} className="sr-only">
          Gezählte Menge für {label}
        </label>
        <input
          id={qtyId}
          inputMode="decimal"
          className="qty"
          placeholder="gezählt"
          value={qty}
          onChange={(e) => setQty(e.target.value)}
        />
        {row.pack_quantity && row.pack_unit ? (
          <select aria-label={`Einheit für ${label}`} value={packs ? "pack" : "unit"} onChange={(e) => setPacks(e.target.value === "pack")}>
            <option value="unit">{row.unit}</option>
            <option value="pack">
              {row.pack_unit} à {fmtNum(row.pack_quantity)} {row.unit}
            </option>
          </select>
        ) : (
          <span>{row.unit}</span>
        )}
        <label htmlFor={commentId} className="sr-only">
          Kommentar zu {label}
        </label>
        <input
          id={commentId}
          maxLength={500}
          placeholder="Kommentar"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <button type="submit" className="secondary" disabled={save.busy || toNum(qty) === null}>
          {row.counted_qty === null ? "Speichern" : "Ändern"}
        </button>
      </form>
      {row.counted_qty !== null && (
        <div className="muted small">
          Erfasst: {fmtNum(row.counted_qty)} {row.unit}
          {row.counted_at && `, ${formatDateTime(row.counted_at)}`}
        </div>
      )}
      {save.feedback}
    </li>
  );
}

function FoundForm({
  inv,
  onClose,
  onAdded,
}: {
  me: Me;
  inv: InventorySummary;
  onClose: () => void;
  onAdded: () => void;
}) {
  const [code, setCode] = useState("");
  const [item, setItem] = useState<ItemSummary | null>(null);
  const [lookup, setLookup] = useState<string | null>(null);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [bin, setBin] = useState("");
  const [batches, setBatches] = useState<BatchSummary[]>([]);
  const [batch, setBatch] = useState("");
  const [batchNumber, setBatchNumber] = useState("");
  const [bestBefore, setBestBefore] = useState("");
  const [qty, setQty] = useState("");
  const [comment, setComment] = useState("");
  const save = useSubmit();

  useEffect(() => {
    const ids = new Set(inv.warehouses.map((w) => w.id));
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) => setWarehouses((Array.isArray(list) ? list : []).filter((w) => ids.has(w.id))))
      .catch(() => {});
  }, [inv]);

  const find = async (text: string) => {
    setLookup(null);
    setItem(null);
    setBatches([]);
    setBatch("");
    if (!text.trim()) return;
    try {
      const found = await findItemByCode(text.trim());
      if (!found) {
        setLookup("Kein Artikel mit dieser Artikelnummer oder diesem Barcode.");
        return;
      }
      setItem(found);
      if (found.lot_managed) {
        const page = await api<{ batches: BatchSummary[] }>(
          `${ERP}/batches?item_id=${found.id}&availability=all&sort=number`,
        ).catch(() => ({ batches: [] }));
        setBatches(page.batches ?? []);
        setBatch("new");
      }
    } catch (e) {
      setLookup(message(e, "Der Artikel konnte nicht gesucht werden."));
    }
  };
  const lotManaged = !!item?.lot_managed;

  return (
    <form
      className="form-grid inventory-found"
      aria-label="Fund hinzufügen"
      onSubmit={(e) => {
        e.preventDefault();
        if (!item) return;
        void save.run(async () => {
          await api<InventoryLine>(`${INVENTORIES}/${inv.id}/lines`, {
            method: "POST",
            body: {
              item_id: item.id,
              bin_id: bin,
              quantity: toNum(qty),
              comment: comment.trim() || null,
              ...(lotManaged && batch && batch !== "new" ? { batch_id: batch } : {}),
              ...(lotManaged && batch === "new"
                ? { new_batch: { batch_number: batchNumber.trim() || null, best_before: bestBefore || null } }
                : {}),
            },
          });
          onAdded();
        }, "Fund hinzugefügt.");
      }}
    >
      <h4>Fund hinzufügen</h4>
      <p className="muted small">Für Bestände, die nicht auf der Liste stehen (anderer Platz, andere Charge, neuer Artikel).</p>
      <label htmlFor="if-code">Artikelnummer oder Barcode</label>
      <div className="input-with-button">
        <input
          id="if-code"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          onBlur={() => void find(code)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void find(code);
            }
          }}
        />
        <ScanButton
          label="Artikel scannen"
          onScan={(value) => {
            setCode(value);
            void find(value);
          }}
        />
      </div>
      {lookup && (
        <p className="error" role="alert">
          {lookup}
        </p>
      )}
      {item && (
        <p className="muted">
          {item.item_number} · {item.name1} ({item.unit})
        </p>
      )}
      <label htmlFor="if-bin">Lagerplatz</label>
      <select id="if-bin" required value={bin} onChange={(e) => setBin(e.target.value)}>
        <option value="">– bitte wählen –</option>
        {warehouses.flatMap((w) =>
          w.bins
            .filter((b) => b.is_active)
            .map((b) => (
              <option key={b.id} value={b.id}>
                {w.code} · {b.code}
              </option>
            )),
        )}
      </select>
      {lotManaged && (
        <>
          <label htmlFor="if-batch">Charge</label>
          <select id="if-batch" value={batch} onChange={(e) => setBatch(e.target.value)}>
            <option value="new">Neue Charge anlegen</option>
            {batches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.batch_number}
              </option>
            ))}
          </select>
          {batch === "new" && (
            <>
              <label htmlFor="if-bnr">
                Chargennummer <span className="field-hint">leer = automatisch, sofern so eingestellt</span>
              </label>
              <input id="if-bnr" maxLength={40} value={batchNumber} onChange={(e) => setBatchNumber(e.target.value)} />
              <label htmlFor="if-mhd">
                MHD <span className="field-hint">optional</span>
              </label>
              <input id="if-mhd" type="date" value={bestBefore} onChange={(e) => setBestBefore(e.target.value)} />
            </>
          )}
        </>
      )}
      <label htmlFor="if-qty">Gezählte Menge{item ? ` (${item.unit})` : ""}</label>
      <input id="if-qty" inputMode="decimal" required value={qty} onChange={(e) => setQty(e.target.value)} />
      <label htmlFor="if-cmt">
        Kommentar{" "}
        <span className="field-hint">{inv.comment_required ? "bei auffälligen Abweichungen Pflicht" : "freiwillig"}</span>
      </label>
      <input id="if-cmt" maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)} />
      {save.feedback}
      <div className="button-row">
        <button type="submit" className="primary" disabled={save.busy || !item || !bin || toNum(qty) === null}>
          Fund hinzufügen
        </button>
        <button type="button" className="secondary" onClick={onClose}>
          Abbrechen
        </button>
      </div>
    </form>
  );
}

// =================================================================== Prüfung und Bericht

function Differences({
  inv,
  onRecount,
}: {
  inv: InventorySummary;
  onRecount: (ids: string[]) => Promise<unknown>;
}) {
  const [onlyDiff, setOnlyDiff] = useState(true);
  const [rows, setRows] = useState<InventoryLine[] | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const sees = inv.may_release || inv.status === "booked";

  useEffect(() => {
    const only = onlyDiff && sees ? "diff" : "all";
    api<InventoryLine[]>(`${INVENTORIES}/${inv.id}/lines?only=${only}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [inv.id, onlyDiff, sees]);

  const reviewing = inv.status === "review" && inv.may_release;
  const total = (rows ?? []).reduce(
    (sum, r) => sum + (r.unit_value && r.difference ? Number(r.unit_value) * Number(r.difference) : 0),
    0,
  );
  return (
    <section className="inventory-diff" aria-labelledby="inv-diff-title">
      <h3 id="inv-diff-title">{inv.status === "booked" ? "Ergebnis" : "Differenzliste"}</h3>
      {sees && (
        <label className="checkbox">
          <input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} />
          Nur Positionen mit Differenz
        </label>
      )}
      {rows && rows.length === 0 && <p className="muted">Keine Positionen mit Differenz.</p>}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Positionen mit Buchbestand, gezählter Menge und Differenz</caption>
            <thead>
              <tr>
                {reviewing && <th scope="col">Nachzählen</th>}
                <th scope="col">Pos.</th>
                <th scope="col">Platz</th>
                <th scope="col">Artikel</th>
                <th scope="col">Charge</th>
                {sees && (
                  <th scope="col" className="num">
                    Buchbestand
                  </th>
                )}
                <th scope="col" className="num">
                  Gezählt
                </th>
                {sees && (
                  <th scope="col" className="num">
                    Differenz
                  </th>
                )}
                {inv.status === "booked" && (
                  <th scope="col" className="num">
                    Wert je Einheit
                  </th>
                )}
                <th scope="col">Kommentar</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  {reviewing && (
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Pos. ${r.position} nachzählen lassen`}
                        checked={chosen.includes(r.id)}
                        onChange={() =>
                          setChosen(chosen.includes(r.id) ? chosen.filter((x) => x !== r.id) : [...chosen, r.id])
                        }
                      />
                    </td>
                  )}
                  <td>{r.position}</td>
                  <td>
                    {r.warehouse} · {r.bin}
                  </td>
                  <td>
                    {r.item_number} · {r.name}
                    {r.is_found && <span className="muted"> (Fund)</span>}
                  </td>
                  <td>{r.batch ?? "–"}</td>
                  {sees && (
                    <td className="num">
                      {fmtNum(r.book_qty)} {r.unit}
                    </td>
                  )}
                  <td className="num">
                    {fmtNum(r.counted_qty)} {r.unit}
                  </td>
                  {sees && <td className={`num${r.difference ? " strong" : ""}`}>{fmtNum(r.difference)}</td>}
                  {inv.status === "booked" && <td className="num">{r.unit_value ? `${fmtNum(r.unit_value)} €` : "–"}</td>}
                  <td>
                    {r.comment ?? ""}
                    {r.comment_required && !r.comment && <span className="error"> Kommentar fehlt</span>}
                    {r.notable && !r.comment_required && !r.comment && <span className="field-hint"> auffällig</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {inv.status === "booked" && sees && rows && rows.length > 0 && (
        <p className="muted small">
          Wert der angezeigten Differenzen: {total.toLocaleString("de-DE", { style: "currency", currency: "EUR" })}{" "}
          (Hinweiswert aus dem letzten Einstandspreis, keine Bilanzbewertung).
        </p>
      )}
      {reviewing && (
        <div className="button-row">
          <button
            type="button"
            className="secondary"
            disabled={chosen.length === 0}
            onClick={() => void onRecount(chosen)}
          >
            Nachzählung anfordern ({chosen.length})
          </button>
        </div>
      )}
    </section>
  );
}

// =================================================================== Einstellungen

type InventorySettingsData = { threshold_percent: string; comment_required: boolean };

export function InventorySettings() {
  const [value, setValue] = useState<string | null>(null);
  const [required, setRequired] = useState(false);
  const save = useSubmit();
  useEffect(() => {
    api<InventorySettingsData>(`${INVENTORIES}/settings`)
      .then((s) => {
        setValue(numInput(s.threshold_percent));
        setRequired(Boolean(s.comment_required));
      })
      .catch(() => setValue(""));
  }, []);
  return (
    <Section id="erp-inventory-settings" title="Inventurschwelle">
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void save.run(async () => {
            const s = await api<InventorySettingsData>(`${INVENTORIES}/settings`, {
              method: "PUT",
              body: { threshold_percent: toNum(value ?? ""), comment_required: required },
            });
            setValue(numInput(s.threshold_percent));
            setRequired(Boolean(s.comment_required));
          }, "Gespeichert.");
        }}
      >
        <label htmlFor="is-threshold">
          Auffällige Abweichung ab (%){" "}
          <span className="field-hint">
            markiert in der Prüfung; gilt für Inventuren, deren Zählung danach startet; bei Buchbestand 0
            ist jede Abweichung auffällig
          </span>
        </label>
        <input
          id="is-threshold"
          inputMode="decimal"
          required
          value={value ?? ""}
          onChange={(e) => setValue(e.target.value)}
        />
        <label className="checkbox" htmlFor="is-comment">
          <input id="is-comment" type="checkbox" checked={required} onChange={(e) => setRequired(e.target.checked)} />
          Kommentar bei auffälligen Abweichungen verlangen{" "}
          <span className="field-hint">sonst freiwillig; gilt sofort, auch für laufende Inventuren</span>
        </label>
        {save.feedback}
        <div className="button-row">
          <button type="submit" className="primary" disabled={save.busy || value === null}>
            Speichern
          </button>
        </div>
      </form>
    </Section>
  );
}
