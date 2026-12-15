import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  can,
  formatDate,
  formatDateTime,
  type Me,
} from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { LabelPanel } from "./Labels";
import { ScanButton } from "./Scanner";
import {
  ERP,
  fmtNum,
  QUALITY_LABELS,
  type BatchDetail,
  type BatchRelation,
  type BatchSummary,
  type BatchType,
  type QualityStatus,
  type Warehouse,
} from "./types";

type Open = (page: "items" | "production", extra?: string) => void;

const STATUS_CLASS: Record<QualityStatus, string> = {
  released: "status-badge--final",
  quarantine: "status-badge--follow",
  blocked: "status-badge--corrected",
  recalled: "status-badge--corrected",
};

const FIELD_LABELS: Record<string, string> = {
  supplier_batch_number: "Lieferantencharge",
  origin_country: "Ursprungsland",
  produced_on: "Herstellungsdatum",
  best_before: "MHD",
  note: "Bemerkung",
};

export function StatusBadge({ status }: { status: QualityStatus }) {
  return (
    <span className={`status-badge ${STATUS_CLASS[status]}`}>
      {QUALITY_LABELS[status]}
    </span>
  );
}

type Page = { total: number; batches: BatchSummary[] };

/**
 * Chargenverwaltung (0.30.0, CH-UI-001/002): Übersicht mit Suche, Filtern und Sortierung.
 * `initial`: Chargen-ID oder `number:<Chargennummer>` (QR-Code/Link).
 */
export function Batches({
  me,
  initial,
  onOpen,
}: {
  me: Me;
  initial?: string;
  onOpen: Open;
}) {
  const [selected, setSelected] = useState<string | null>(
    initial && /^[0-9a-f-]{36}$/i.test(initial) ? initial : null,
  );
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [availability, setAvailability] = useState("in_stock");
  const [typeId, setTypeId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [bestBeforeTo, setBestBeforeTo] = useState("");
  const [sort, setSort] = useState("received");
  const [types, setTypes] = useState<BatchType[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [page, setPage] = useState<Page | null>(null);

  // QR-Code / Link: Charge zur Nummer öffnen
  useEffect(() => {
    if (!initial?.startsWith("number:")) return;
    const number = initial.slice(7);
    api<BatchDetail>(
      `${ERP}/batches/by-number?number=${encodeURIComponent(number)}`,
    )
      .then((b) => setSelected(b.id))
      .catch(() =>
        setLookupError(
          `Keine Charge „${number}“ gefunden – oder sie liegt nicht in Ihren Lagern.`,
        ),
      );
  }, [initial]);
  useEffect(() => {
    api<BatchType[]>(`${ERP}/batch-types`)
      .then((list) => setTypes(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) => setWarehouses(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  const load = useCallback(() => {
    const params = new URLSearchParams({ availability, sort, limit: "200" });
    if (q.trim()) params.set("q", q.trim());
    if (status) params.set("quality_status", status);
    if (typeId) params.set("batch_type_id", typeId);
    if (warehouseId) params.set("warehouse_id", warehouseId);
    if (bestBeforeTo) params.set("best_before_to", bestBeforeTo);
    if (sort === "best_before" || sort === "number")
      params.set("descending", "false");
    api<Page>(`${ERP}/batches?${params}`)
      .then((p) =>
        setPage(p && Array.isArray(p.batches) ? p : { total: 0, batches: [] }),
      )
      .catch(() => setPage({ total: 0, batches: [] }));
  }, [q, status, availability, typeId, warehouseId, bestBeforeTo, sort]);
  useEffect(() => {
    const t = window.setTimeout(load, 200);
    return () => window.clearTimeout(t);
  }, [load]);

  const scanned = async (code: string) => {
    setLookupError(null);
    try {
      const b = await api<BatchDetail>(
        `${ERP}/batches/by-number?number=${encodeURIComponent(code)}`,
      );
      setSelected(b.id);
    } catch {
      setQ(code);
    }
  };

  if (selected) {
    return (
      <BatchView
        me={me}
        id={selected}
        onOpen={onOpen}
        onBack={() => {
          setSelected(null);
          load();
        }}
      />
    );
  }
  return (
    <Section id="erp-batches" title="Chargenverwaltung">
      {lookupError && (
        <p className="error" role="alert">
          {lookupError}
        </p>
      )}
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <div className="scan-field">
          <label htmlFor="ba-q" className="sr-only">
            Suche
          </label>
          <input
            id="ba-q"
            type="search"
            placeholder="Charge, Lieferantencharge, Artikel"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <ScanButton
            label="Charge scannen"
            onScan={(code) => void scanned(code)}
          />
        </div>
        <label htmlFor="ba-status" className="sr-only">
          Status
        </label>
        <select
          id="ba-status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Alle Status</option>
          {(Object.keys(QUALITY_LABELS) as QualityStatus[]).map((k) => (
            <option key={k} value={k}>
              {QUALITY_LABELS[k]}
            </option>
          ))}
        </select>
        <label htmlFor="ba-avail" className="sr-only">
          Verfügbarkeit
        </label>
        <select
          id="ba-avail"
          value={availability}
          onChange={(e) => setAvailability(e.target.value)}
        >
          <option value="in_stock">Mit Bestand</option>
          <option value="empty">Aufgebraucht</option>
          <option value="all">Alle Chargen</option>
        </select>
        <label htmlFor="ba-type" className="sr-only">
          Chargenart
        </label>
        <select
          id="ba-type"
          value={typeId}
          onChange={(e) => setTypeId(e.target.value)}
        >
          <option value="">Alle Chargenarten</option>
          {types.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.prefix})
            </option>
          ))}
        </select>
        <label htmlFor="ba-wh" className="sr-only">
          Lager
        </label>
        <select
          id="ba-wh"
          value={warehouseId}
          onChange={(e) => setWarehouseId(e.target.value)}
        >
          <option value="">Alle Lager</option>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} {w.name}
            </option>
          ))}
        </select>
        <label htmlFor="ba-mhd">MHD bis</label>
        <input
          id="ba-mhd"
          type="date"
          value={bestBeforeTo}
          onChange={(e) => setBestBeforeTo(e.target.value)}
        />
        <label htmlFor="ba-sort" className="sr-only">
          Sortierung
        </label>
        <select
          id="ba-sort"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="received">Neueste Eingänge zuerst</option>
          <option value="best_before">Kürzestes MHD zuerst</option>
          <option value="produced">Neueste Herstellung zuerst</option>
          <option value="number">Nach Chargennummer</option>
        </select>
      </form>
      {page && page.batches.length === 0 && (
        <p className="muted">Keine Chargen für diese Auswahl.</p>
      )}
      {page && page.batches.length > 0 && (
        <>
          <p className="muted">
            {page.total} {page.total === 1 ? "Charge" : "Chargen"}
            {page.total > page.batches.length &&
              ` – die ersten ${page.batches.length} werden angezeigt`}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Charge</th>
                  <th scope="col">Artikel</th>
                  <th scope="col">Lieferant / Herkunft</th>
                  <th scope="col">Eingang</th>
                  <th scope="col">MHD</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="num">
                    Bestand
                  </th>
                </tr>
              </thead>
              <tbody>
                {page.batches.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <button
                        type="button"
                        className="link"
                        onClick={() => setSelected(b.id)}
                      >
                        {b.batch_number}
                      </button>
                      {b.supplier_batch_number && (
                        <span className="field-hint block">
                          Lief. {b.supplier_batch_number}
                        </span>
                      )}
                      {b.is_legacy && (
                        <span className="field-hint block">Altbestand</span>
                      )}
                    </td>
                    <td>
                      {b.item_number} {b.item_name}
                    </td>
                    <td>
                      {b.supplier ?? "–"}
                      {b.origin_country && (
                        <span className="field-hint block">
                          {b.origin_country}
                        </span>
                      )}
                    </td>
                    <td>{formatDate(b.received_on ?? b.produced_on)}</td>
                    <td>{formatDate(b.best_before)}</td>
                    <td>
                      <StatusBadge status={b.quality_status} />
                    </td>
                    <td className="num">
                      {fmtNum(b.stock)} {b.unit}
                      {b.stock_state === "empty" && (
                        <span className="field-hint block">
                          {b.stock_label}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Section>
  );
}

type Tab =
  | "overview"
  | "stock"
  | "movements"
  | "genealogy"
  | "documents"
  | "history";

/** Chargendetail (CH-UI-003): Registerkarten, Status, Stammdaten, Etiketten. */
function BatchView({
  me,
  id,
  onBack,
  onOpen,
}: {
  me: Me;
  id: string;
  onBack: () => void;
  onOpen: Open;
}) {
  const [batch, setBatch] = useState<BatchDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [editing, setEditing] = useState(false);
  const [labels, setLabels] = useState(false);
  const [form, setForm] = useState({
    supplier_batch_number: "",
    origin_country: "",
    produced_on: "",
    best_before: "",
    note: "",
  });
  const action = useSubmit();

  const apply = (b: BatchDetail) => {
    setBatch(b);
    setForm({
      supplier_batch_number: b.supplier_batch_number ?? "",
      origin_country: b.origin_country ?? "",
      produced_on: b.produced_on ?? "",
      best_before: b.best_before ?? "",
      note: b.note ?? "",
    });
  };
  useEffect(() => {
    api<BatchDetail>(`${ERP}/batches/${id}`)
      .then(apply)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Charge konnte nicht geladen werden.",
        ),
      );
  }, [id]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!batch) return <p className="muted">Lade …</p>;

  const setStatus = (status: QualityStatus, ask?: string) => {
    let reason: string | null = null;
    if (ask) {
      reason = window.prompt(ask);
      if (!reason?.trim()) return;
    }
    void action.run(
      async () =>
        apply(
          await api<BatchDetail>(`${ERP}/batches/${batch.id}/status`, {
            method: "POST",
            body: { status, reason },
          }),
        ),
      `Status: ${QUALITY_LABELS[status]}.`,
    );
  };
  const save = () =>
    void action.run(async () => {
      const body: Record<string, unknown> = { version: batch.version };
      for (const [k, v] of Object.entries(form))
        body[k] = v.trim() ? v.trim() : null;
      if (batch.is_legacy) delete body.supplier_batch_number;
      apply(
        await api<BatchDetail>(`${ERP}/batches/${batch.id}`, {
          method: "PATCH",
          body,
        }),
      );
      setEditing(false);
    }, "Gespeichert.");

  const tabs: [Tab, string][] = [
    ["overview", "Übersicht"],
    ["stock", `Lagerbestände (${batch.stocks.length})`],
    ["movements", `Warenbewegungen (${batch.movements.length})`],
    [
      "genealogy",
      `Herkunft & Verwendung (${(batch.parents?.length ?? 0) + (batch.children?.length ?? 0)})`,
    ],
    ["documents", `Dokumente (${batch.documents.length})`],
    ["history", "Änderungshistorie"],
  ];

  return (
    <Section
      id="erp-batch"
      title={`Charge ${batch.batch_number}`}
      actions={
        <button type="button" className="link" onClick={onBack}>
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <StatusBadge status={batch.quality_status} />{" "}
        <span className="muted">
          {batch.item_number} {batch.item_name} · Bestand{" "}
          <strong>
            {fmtNum(batch.stock)} {batch.unit}
          </strong>{" "}
          ({batch.stock_label})
        </span>
      </p>
      {batch.quality_status === "quarantine" && (
        <p className="changes" role="status">
          In Quarantäne: Die Charge ist gesperrt, bis jemand den Wareneingang
          geprüft und sie freigegeben hat. Umlagern ist möglich, Entnehmen
          nicht.
        </p>
      )}
      {action.feedback}
      <div className="button-row">
        {batch.can_release && batch.quality_status !== "released" && (
          <button
            type="button"
            className="primary"
            disabled={action.busy}
            onClick={() => setStatus("released")}
          >
            {batch.quality_status === "quarantine"
              ? "Geprüft – freigeben"
              : "Freigeben"}
          </button>
        )}
        {batch.can_block && batch.quality_status !== "blocked" && (
          <button
            type="button"
            className="danger"
            disabled={action.busy}
            onClick={() => setStatus("blocked", "Charge sperren – Grund:")}
          >
            Sperren
          </button>
        )}
        {batch.can_block && batch.quality_status === "released" && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => setStatus("quarantine")}
          >
            In Quarantäne setzen
          </button>
        )}
        {batch.can_block && batch.quality_status !== "recalled" && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => setStatus("recalled", "Rückruf – Grund:")}
          >
            Als zurückgerufen kennzeichnen
          </button>
        )}
        <button
          type="button"
          aria-expanded={labels}
          onClick={() => setLabels(!labels)}
        >
          Etiketten drucken
        </button>
      </div>
      {labels && (
        <LabelPanel
          kind="batches"
          title="Chargenetiketten"
          items={[
            {
              id: batch.id,
              item_number: batch.batch_number,
              name1: `${batch.item_number} ${batch.item_name}`,
            },
          ]}
          onClose={() => setLabels(false)}
        />
      )}

      <div className="akte-tabs" role="tablist" aria-label="Charge">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            className="akte-tab"
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && !editing && (
        <>
          <dl className="facts">
            <dt>Chargennummer</dt>
            <dd>{batch.batch_number}</dd>
            <dt>Lieferantencharge</dt>
            <dd>
              {batch.is_legacy
                ? "unbekannt (Altbestand)"
                : (batch.supplier_batch_number ?? "–")}
            </dd>
            <dt>Artikel</dt>
            <dd>
              <button
                type="button"
                className="link"
                onClick={() => onOpen("items", batch.item_id)}
              >
                {batch.item_number}
              </button>{" "}
              {batch.item_name}
            </dd>
            <dt>Chargenart</dt>
            <dd>
              {batch.batch_type} ({batch.batch_type_prefix})
            </dd>
            <dt>Lieferant</dt>
            <dd>{batch.supplier ?? "–"}</dd>
            <dt>Ursprungsland</dt>
            <dd>{batch.origin_country ?? "–"}</dd>
            <dt>Wareneingang</dt>
            <dd>
              {formatDate(batch.received_on)}
              {batch.goods_receipt_number && ` · ${batch.goods_receipt_number}`}
              {batch.order_number && ` (Bestellung ${batch.order_number})`}
            </dd>
            <dt>Herstellungsdatum</dt>
            <dd>{formatDate(batch.produced_on)}</dd>
            <dt>Mindesthaltbarkeit</dt>
            <dd>{formatDate(batch.best_before)}</dd>
            <dt>Ursprüngliche Menge</dt>
            <dd>
              {fmtNum(batch.initial_quantity)} {batch.unit}
            </dd>
            <dt>Aktueller Bestand</dt>
            <dd>
              {fmtNum(batch.stock)} {batch.unit}
              {Number(batch.reserved ?? 0) > 0 && (
                <span className="muted">
                  {" "}
                  (davon {fmtNum(batch.reserved)} {batch.unit} für
                  Fertigungsaufträge reserviert)
                </span>
              )}
            </dd>
            {batch.note && (
              <>
                <dt>Bemerkung</dt>
                <dd className="pre-line">{batch.note}</dd>
              </>
            )}
            <dt>Angelegt</dt>
            <dd>
              {formatDateTime(batch.created_at)} von {batch.created_by ?? "–"}
            </dd>
          </dl>
          <p className="field-hint">
            Bestände ergeben sich nur aus Buchungen und lassen sich hier nicht
            ändern.
          </p>
          {batch.can_edit && (
            <button type="button" onClick={() => setEditing(true)}>
              Stammdaten ändern
            </button>
          )}
        </>
      )}
      {tab === "overview" && editing && (
        <form
          className="form-grid"
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          {!batch.is_legacy && (
            <>
              <label htmlFor="bd-sb">Lieferantencharge</label>
              <input
                id="bd-sb"
                maxLength={60}
                value={form.supplier_batch_number}
                onChange={(e) =>
                  setForm({ ...form, supplier_batch_number: e.target.value })
                }
              />
            </>
          )}
          <label htmlFor="bd-origin">Ursprungsland</label>
          <input
            id="bd-origin"
            maxLength={60}
            value={form.origin_country}
            onChange={(e) =>
              setForm({ ...form, origin_country: e.target.value })
            }
          />
          <label htmlFor="bd-prod">Herstellungsdatum</label>
          <input
            id="bd-prod"
            type="date"
            value={form.produced_on}
            onChange={(e) => setForm({ ...form, produced_on: e.target.value })}
          />
          <label htmlFor="bd-mhd">
            Mindesthaltbarkeit{" "}
            {batch.best_before_required && (
              <span className="field-hint">Pflicht</span>
            )}
          </label>
          <input
            id="bd-mhd"
            type="date"
            value={form.best_before}
            onChange={(e) => setForm({ ...form, best_before: e.target.value })}
          />
          <label htmlFor="bd-note">Bemerkung</label>
          <textarea
            id="bd-note"
            rows={2}
            maxLength={2000}
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
          />
          <div className="button-row">
            <button type="submit" className="primary" disabled={action.busy}>
              Speichern
            </button>
            <button type="button" onClick={() => setEditing(false)}>
              Abbrechen
            </button>
          </div>
        </form>
      )}

      {tab === "stock" &&
        (batch.stocks.length === 0 ? (
          <p className="muted">Kein Bestand in Ihren Lagern.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Lager</th>
                  <th scope="col">Lagerplatz</th>
                  <th scope="col" className="num">
                    Menge
                  </th>
                </tr>
              </thead>
              <tbody>
                {batch.stocks.map((s) => (
                  <tr key={s.bin_id}>
                    <td>
                      {s.warehouse}
                      {s.warehouse_kind === "quarantine" && (
                        <span className="field-hint block">Sperrlager</span>
                      )}
                    </td>
                    <td>{s.bin}</td>
                    <td className="num">
                      {fmtNum(s.quantity)} {batch.unit}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}

      {tab === "movements" &&
        (batch.movements.length === 0 ? (
          <p className="muted">Noch keine Buchungen.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Beleg</th>
                  <th scope="col">Datum</th>
                  <th scope="col">Art</th>
                  <th scope="col">Lager / Platz</th>
                  <th scope="col" className="num">
                    Menge
                  </th>
                  <th scope="col">von</th>
                </tr>
              </thead>
              <tbody>
                {batch.movements.map((m, i) => (
                  <tr key={`${m.movement_id}-${i}`}>
                    <td>
                      {m.doc_number}
                      {m.reference && (
                        <span className="field-hint block">{m.reference}</span>
                      )}
                    </td>
                    <td>{formatDate(m.booking_date)}</td>
                    <td>{m.type_label}</td>
                    <td>
                      {m.warehouse} / {m.bin}
                    </td>
                    <td className="num">
                      {Number(m.quantity) > 0 ? "+" : ""}
                      {fmtNum(m.quantity)} {batch.unit}
                    </td>
                    <td>{m.posted_by ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}

      {tab === "genealogy" && (
        <>
          <h3>Herkunft</h3>
          <Relations
            rows={batch.parents ?? []}
            empty="Keine Vorgängerchargen – die Charge stammt aus einem Zugang (z. B. Wareneingang)."
            onOpen={onOpen}
          />
          <h3>Verwendet in</h3>
          <Relations
            rows={batch.children ?? []}
            empty="Noch nicht in einer Fertigung verwendet."
            onOpen={onOpen}
            used
          />
          <p className="field-hint">
            Mengen sind die tatsächlich verbrauchten Mengen der Vorgängercharge.
            Stornierte Rückmeldungen sind durchgestrichen und zählen nicht.
          </p>
        </>
      )}

      {tab === "documents" &&
        (batch.documents.length === 0 ? (
          <p className="muted">
            Keine Dokumente. Lieferpapiere des Wareneingangs erscheinen hier.
          </p>
        ) : (
          <ul className="plain-list">
            {batch.documents.map((d) => (
              <li key={d.id}>
                <a
                  href={`/api${ERP}/purchase/receipts/${d.receipt_id}/documents/${d.id}`}
                  target="_blank"
                  rel="noopener"
                >
                  {d.filename}
                </a>{" "}
                <span className="muted">· {formatDateTime(d.uploaded_at)}</span>
              </li>
            ))}
          </ul>
        ))}

      {tab === "history" && (
        <ul className="plain-list">
          {batch.events.map((e, i) => (
            <li key={i}>
              <span className="muted">
                {formatDateTime(e.created_at)} · {e.created_by ?? "–"}:
              </span>{" "}
              {e.kind === "created" && (
                <>angelegt ({e.to_status ? QUALITY_LABELS[e.to_status] : ""})</>
              )}
              {e.kind === "status" && (
                <>
                  Status {e.from_status ? QUALITY_LABELS[e.from_status] : "–"} →{" "}
                  <strong>
                    {e.to_status ? QUALITY_LABELS[e.to_status] : "–"}
                  </strong>
                  {e.reason && ` – ${e.reason}`}
                </>
              )}
              {e.kind === "edited" &&
                Object.entries(e.changes ?? {}).map(([k, [a, b]]) => (
                  <span key={k} className="block">
                    {FIELD_LABELS[k] ?? k}: {a ?? "–"} → {b ?? "–"}
                  </span>
                ))}
            </li>
          ))}
        </ul>
      )}
      {!can(me, "erp.batches.edit") && !can(me, "erp.batches.release") && (
        <p className="muted">Sie können Chargen ansehen, aber nicht ändern.</p>
      )}
    </Section>
  );
}

/** Chargenbeziehungen (CH-GEN-001/002): Vorgänger oder Folgechargen mit Fertigungsauftrag. */
function Relations({
  rows,
  empty,
  onOpen,
  used,
}: {
  rows: BatchRelation[];
  empty: string;
  onOpen: Open;
  used?: boolean;
}) {
  if (rows.length === 0) return <p className="muted">{empty}</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Charge</th>
            <th scope="col">Artikel</th>
            <th scope="col" className="num">
              {used ? "Verbraucht von dieser Charge" : "Verbraucht"}
            </th>
            <th scope="col">Fertigungsauftrag</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={`${r.batch_id}-${i}`}
              className={r.reversed ? "reversed" : undefined}
            >
              <td>
                {r.batch_number}
                {r.reversed && (
                  <span className="field-hint block">storniert</span>
                )}
              </td>
              <td>
                {r.item_number} {r.item_name}
              </td>
              <td className="num">
                {fmtNum(r.quantity)} {r.unit}
              </td>
              <td>
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("production", r.order_id)}
                >
                  {r.order_number}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
