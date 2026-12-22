import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  ApiError,
  can,
  formatDate,
  formatDateTime,
  type Me,
} from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ItemPicker } from "./Boms";
import { SourceList } from "./Planning";
import type { ErpPage } from "./ErpHome";
import {
  ERP,
  fmtNum,
  numInput,
  PRIORITY_LABELS,
  PRODUCTION_STATUS_LABELS,
  type ItemSummary,
  type Machine,
  type ProductionComponent,
  type ProductionDetail,
  type ProductionPlace,
  type ProductionProposal,
  type ProductionStatus,
  type ProductionSummary,
  type Shortage,
  type Warehouse,
  type WorkGroup,
  workGroupLabel,
} from "./types";

type Open = (page: ErpPage, extra?: string) => void;
const BASE = `${ERP}/production-orders`;
const HEAD_TYPES = ["manufactured", "semi_finished"];
const REPORTABLE: ProductionStatus[] = ["released", "in_progress", "partial"];

const STATUS_CLASS: Record<ProductionStatus, string> = {
  draft: "status-badge--draft",
  planned: "status-badge--draft",
  released: "status-badge--follow",
  in_progress: "status-badge--follow",
  partial: "status-badge--follow",
  completed: "status-badge--final",
  cancelled: "status-badge--corrected",
};

function ProductionBadge({ status }: { status: ProductionStatus }) {
  return (
    <span className={`status-badge ${STATUS_CLASS[status]}`}>
      {PRODUCTION_STATUS_LABELS[status]}
    </span>
  );
}

/** Termine: „01.12. – 04.12.2026“, „bis 04.12.2026“, „ab 01.12.2026“ oder „–“ */
function dateRange(start: string | null, due: string | null): string {
  if (start && due) return `${formatDate(start)} – ${formatDate(due)}`;
  if (due) return `bis ${formatDate(due)}`;
  if (start) return `ab ${formatDate(start)}`;
  return "–";
}

/** Gewichtseinheit → Faktor nach kg (kg 1, g 0,001, t 1000); sonst null. */
function massFactor(unit: string): number | null {
  const u = unit.trim().toLowerCase();
  if (u === "kg") return 1;
  if (u === "g") return 0.001;
  if (u === "t") return 1000;
  return null;
}

function round3(value: number): string {
  return String(Math.round(value * 1000) / 1000);
}

/** Jetzt als Wert für datetime-local (Ortszeit, ohne Sekunden) */
function localNow(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

/** Eingabe „1,5“ → „1.5“; leer bleibt leer. */
const dec = (value: string) =>
  value.trim().replace(/\./g, "").replace(",", ".");
const isNum = (value: string) => /^\d+(\.\d+)?$/.test(dec(value));

function useWarehouses() {
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  useEffect(() => {
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) =>
        setWarehouses(
          Array.isArray(list) ? list.filter((w) => w.is_active) : [],
        ),
      )
      .catch(() => {});
  }, []);
  return warehouses;
}

/** Aktive Arbeitsgruppen (Nr. 65); die bisherige Gruppe bleibt wählbar, auch wenn deaktiviert. */
function useWorkGroups() {
  const [groups, setGroups] = useState<WorkGroup[]>([]);
  useEffect(() => {
    api<WorkGroup[]>(`${ERP}/work-groups`)
      .then((list) => setGroups(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  return groups;
}

function BinSelect({
  id,
  value,
  onChange,
  warehouses,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  warehouses: Warehouse[];
}) {
  return (
    <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">– bitte wählen –</option>
      {warehouses
        .filter((w) => w.kind !== "quarantine" && w.kind !== "scrap")
        .flatMap((w) =>
          (w.bins ?? [])
            .filter((b) => b.is_active)
            .map((b) => (
              <option key={b.id} value={b.id}>
                {w.code} {w.name} · {b.code}
              </option>
            )),
        )}
    </select>
  );
}

// ------------------------------------------------------------------ Liste

type Page = { total: number; orders: ProductionSummary[] };

/** Fertigungsaufträge (0.31.0, PROD-001 … 009): Liste, Anlage und Auftrag. */
export function Production({
  me,
  initial,
  onOpen,
}: {
  me: Me;
  initial?: string;
  onOpen: Open;
}) {
  const [selected, setSelected] = useState<string | null>(
    initial && initial !== "new" ? initial : null,
  );
  const [creating, setCreating] = useState(initial === "new");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("open");
  const [page, setPage] = useState<Page | null>(null);
  const canManage = can(me, "erp.production.manage");

  const load = useCallback(() => {
    const params = new URLSearchParams({ status, limit: "200" });
    if (q.trim()) params.set("q", q.trim());
    api<Page>(`${BASE}?${params}`)
      .then((p) =>
        setPage(p && Array.isArray(p.orders) ? p : { total: 0, orders: [] }),
      )
      .catch(() => setPage({ total: 0, orders: [] }));
  }, [q, status]);
  useEffect(() => {
    const t = window.setTimeout(load, 200);
    return () => window.clearTimeout(t);
  }, [load]);

  if (creating)
    return (
      <NewOrder
        onCancel={() => setCreating(false)}
        onCreated={(id) => {
          setCreating(false);
          setSelected(id);
        }}
      />
    );
  if (selected)
    return (
      <ProductionView
        id={selected}
        onOpen={onOpen}
        onBack={() => {
          setSelected(null);
          load();
        }}
      />
    );
  return (
    <Section
      id="erp-production"
      title="Fertigungsaufträge"
      actions={
        canManage ? (
          <button
            type="button"
            className="primary"
            onClick={() => setCreating(true)}
          >
            + Neuer Fertigungsauftrag
          </button>
        ) : undefined
      }
    >
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="pr-q" className="sr-only">
          Suche
        </label>
        <input
          id="pr-q"
          type="search"
          placeholder="Auftrag, Artikel"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="pr-status" className="sr-only">
          Status
        </label>
        <select
          id="pr-status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="open">Offene Aufträge</option>
          <option value="draft">Entwürfe</option>
          <option value="planned">Geplant</option>
          <option value="released">Freigegeben</option>
          <option value="running">In Produktion / teilfertig</option>
          <option value="done">Abgeschlossen</option>
          <option value="cancelled">Storniert</option>
          <option value="all">Alle</option>
        </select>
      </form>
      {page && page.orders.length === 0 && (
        <p className="muted">Keine Fertigungsaufträge für diese Auswahl.</p>
      )}
      {page && page.orders.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Auftrag</th>
                <th scope="col">Artikel</th>
                <th scope="col" className="num">
                  Gefertigt / Soll
                </th>
                <th scope="col">Status</th>
                <th scope="col">Priorität</th>
                <th scope="col">Termin</th>
              </tr>
            </thead>
            <tbody>
              {page.orders.map((o) => (
                <tr key={o.id}>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => setSelected(o.id)}
                    >
                      {o.order_number}
                    </button>
                  </td>
                  <td>
                    {o.item_number} {o.item_name}
                  </td>
                  <td className="num">
                    {fmtNum(o.produced_quantity)} / {fmtNum(o.quantity)}{" "}
                    {o.unit}
                  </td>
                  <td>
                    <ProductionBadge status={o.status} />
                  </td>
                  <td>{PRIORITY_LABELS[o.priority]}</td>
                  <td>{dateRange(o.start_date, o.due_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ Anlage und Kopfdaten

type HeadForm = {
  quantity: string;
  priority: string;
  start_date: string;
  due_date: string;
  target_bin_id: string;
  material_warehouse_id: string;
  note: string;
  work_group_id: string;
};

/** Ohne Gruppe beim Anlegen: der Server schlägt die Gruppe des Artikels vor. */
function headBody(form: HeadForm, withGroup = false) {
  return {
    ...(withGroup ? { work_group_id: form.work_group_id || null } : {}),
    quantity: dec(form.quantity),
    priority: Number(form.priority),
    start_date: form.start_date || null,
    due_date: form.due_date || null,
    target_bin_id: form.target_bin_id || null,
    material_warehouse_id: form.material_warehouse_id || null,
    note: form.note.trim() || null,
  };
}

function HeadFields({
  form,
  set,
  unit,
  warehouses,
  workGroups,
}: {
  form: HeadForm;
  set: (p: Partial<HeadForm>) => void;
  unit: string;
  warehouses: Warehouse[];
  /** nur beim Ändern vor der Freigabe; beim Anlegen kommt der Vorschlag aus dem Artikel */
  workGroups?: WorkGroup[];
}) {
  return (
    <>
      <label htmlFor="pf-qty">Sollmenge ({unit})</label>
      <input
        id="pf-qty"
        inputMode="decimal"
        className="qty-input"
        value={form.quantity}
        onChange={(e) => set({ quantity: e.target.value })}
        required
      />
      <label htmlFor="pf-prio">Priorität</label>
      <select
        id="pf-prio"
        value={form.priority}
        onChange={(e) => set({ priority: e.target.value })}
      >
        <option value="1">hoch</option>
        <option value="2">normal</option>
        <option value="3">niedrig</option>
      </select>
      <label htmlFor="pf-start">Starttermin</label>
      <input
        id="pf-start"
        type="date"
        value={form.start_date}
        onChange={(e) => set({ start_date: e.target.value })}
      />
      <label htmlFor="pf-due">Endtermin</label>
      <input
        id="pf-due"
        type="date"
        value={form.due_date}
        onChange={(e) => set({ due_date: e.target.value })}
      />
      <label htmlFor="pf-bin">
        Lagerplatz für die Fertigware{" "}
        <span className="field-hint">für die Freigabe nötig</span>
      </label>
      <BinSelect
        id="pf-bin"
        value={form.target_bin_id}
        onChange={(v) => set({ target_bin_id: v })}
        warehouses={warehouses}
      />
      <label htmlFor="pf-mat">
        Materiallager <span className="field-hint">leer = alle Lager</span>
      </label>
      <select
        id="pf-mat"
        value={form.material_warehouse_id}
        onChange={(e) => set({ material_warehouse_id: e.target.value })}
      >
        <option value="">alle Lager</option>
        {warehouses
          .filter((w) => w.kind !== "quarantine" && w.kind !== "scrap")
          .map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} {w.name}
            </option>
          ))}
      </select>
      {workGroups && (
        <>
          <label htmlFor="pf-group">
            Arbeitsgruppe{" "}
            <span className="field-hint">
              Vorschlag aus dem Artikel, bis zur Freigabe änderbar
            </span>
          </label>
          <select
            id="pf-group"
            value={form.work_group_id}
            onChange={(e) => set({ work_group_id: e.target.value })}
          >
            <option value="">– keine –</option>
            {workGroups
              .filter((g) => g.is_active || g.id === form.work_group_id)
              .map((g) => (
                <option key={g.id} value={g.id}>
                  {workGroupLabel(g)}
                  {g.is_active ? "" : " (deaktiviert)"}
                </option>
              ))}
          </select>
        </>
      )}
      <label htmlFor="pf-note">
        Bemerkung <span className="field-hint">optional</span>
      </label>
      <textarea
        id="pf-note"
        rows={2}
        maxLength={5000}
        value={form.note}
        onChange={(e) => set({ note: e.target.value })}
      />
    </>
  );
}

const EMPTY_HEAD: HeadForm = {
  quantity: "",
  priority: "2",
  start_date: "",
  due_date: "",
  target_bin_id: "",
  material_warehouse_id: "",
  note: "",
  work_group_id: "",
};

function NewOrder({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const warehouses = useWarehouses();
  const [item, setItem] = useState<ItemSummary | null>(null);
  const [form, setForm] = useState<HeadForm>(EMPTY_HEAD);
  const [withoutBom, setWithoutBom] = useState(false);
  const action = useSubmit();
  const set = (p: Partial<HeadForm>) => setForm((f) => ({ ...f, ...p }));
  const submit = () =>
    void action.run(async () => {
      if (!item) throw new ApiError(422, "Bitte einen Artikel wählen.");
      if (!isNum(form.quantity) || Number(dec(form.quantity)) <= 0)
        throw new ApiError(422, "Bitte eine Menge größer als 0 eintragen.");
      const created = await api<ProductionDetail>(BASE, {
        method: "POST",
        body: { item_id: item.id, without_bom: withoutBom, ...headBody(form) },
      });
      onCreated(created.id);
    }, "Angelegt.");
  return (
    <Section
      id="erp-production-new"
      title="Neuer Fertigungsauftrag"
      actions={
        <button type="button" className="link" onClick={onCancel}>
          Abbrechen
        </button>
      }
    >
      {!item ? (
        <ItemPicker
          id="pf-item"
          label="Artikel (Fertigungs- oder Halbfertigteil)"
          only={HEAD_TYPES}
          onPick={setItem}
          autoFocus
        />
      ) : (
        <form
          className="form-grid"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <span>Artikel</span>
          <span>
            <strong>{item.item_number}</strong> {item.name1}{" "}
            <button
              type="button"
              className="link"
              onClick={() => setItem(null)}
            >
              ändern
            </button>
          </span>
          <HeadFields
            form={form}
            set={set}
            unit={item.unit}
            warehouses={warehouses}
          />
          <span>Stückliste</span>
          <label className="checkbox" htmlFor="pf-without-bom">
            <input
              id="pf-without-bom"
              type="checkbox"
              checked={withoutBom}
              onChange={(e) => setWithoutBom(e.target.checked)}
            />{" "}
            ohne Stückliste fertigen
          </label>
          <p className="field-hint">
            {withoutBom
              ? "Der Auftrag hat keine Materialliste; gebucht wird nur die Fertigmeldung (z. B. Lohnfertigung mit Material des Kunden)."
              : "Die Materialliste wird aus der freigegebenen Stückliste übernommen und im Auftrag festgeschrieben."}{" "}
            Die Arbeitsgruppe wird aus dem Artikel vorgeschlagen und ist bis
            zur Freigabe änderbar.
          </p>
          {action.feedback}
          <div className="button-row">
            <button type="submit" className="primary" disabled={action.busy}>
              Auftrag anlegen
            </button>
          </div>
        </form>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ Auftrag

function ProductionView({
  id,
  onBack,
  onOpen,
}: {
  id: string;
  onBack: () => void;
  onOpen: Open;
}) {
  const [order, setOrder] = useState<ProductionDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [shortages, setShortages] = useState<Shortage[]>([]);
  const [reporting, setReporting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useSubmit();

  useEffect(() => {
    api<ProductionDetail>(
      id.startsWith("number:")
        ? `${BASE}/by-number?number=${encodeURIComponent(id.slice(7))}`
        : `${BASE}/${id}`,
    )
      .then(setOrder)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Der Fertigungsauftrag konnte nicht geladen werden.",
        ),
      );
  }, [id]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!order) return <p className="muted">Lade …</p>;

  const post = (path: string, body: Record<string, unknown>, success: string) =>
    void action.run(async () => {
      const next = await api<ProductionDetail>(`${BASE}/${order.id}${path}`, {
        method: "POST",
        body: { version: order.version, ...body },
      });
      setOrder(next);
      setShortages(next.shortages ?? []);
    }, success);

  const release = (allow = false) =>
    void action.run(
      async () => {
        try {
          const next = await api<ProductionDetail>(
            `${BASE}/${order.id}/release`,
            {
              method: "POST",
              body: { version: order.version, allow_shortage: allow },
            },
          );
          setOrder(next);
          setShortages(next.shortages ?? []);
        } catch (e) {
          const detail =
            e instanceof ApiError
              ? (e.detail as { shortages?: Shortage[] } | undefined)
              : undefined;
          if (detail?.shortages) setShortages(detail.shortages);
          throw e;
        }
      },
      allow
        ? "Trotz Fehlmenge freigegeben – Material ist reserviert, soweit frei."
        : "Freigegeben – Material ist reserviert.",
    );

  const cancel = () => {
    const reason = window.prompt("Fertigungsauftrag stornieren – Grund:");
    if (!reason?.trim()) return;
    post("/cancel", { reason: reason.trim() }, "Storniert.");
  };

  const s = order.status;
  const open = s !== "completed" && s !== "cancelled";
  return (
    <Section
      id="erp-production-order"
      title={`Fertigungsauftrag ${order.order_number}`}
      actions={
        <button type="button" className="link" onClick={onBack}>
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <ProductionBadge status={s} />{" "}
        <span className="muted">
          {order.item_number} {order.item_name} · gefertigt{" "}
          <strong>
            {fmtNum(order.produced_quantity)} von {fmtNum(order.quantity)}{" "}
            {order.unit}
          </strong>
          {Number(order.scrap_quantity) > 0 &&
            ` · Ausschuss ${fmtNum(order.scrap_quantity)} ${order.unit}`}
        </span>
      </p>
      {order.production_kind === "roasting" && (
        <p className="muted">
          Röstauftrag · Röstvorgänge gebucht{" "}
          <strong>{order.roast_summary?.count ?? 0}</strong>
          {order.planned_roasts != null &&
            ` · noch offen ca. ${order.planned_roasts}`}
          {order.roast_summary?.loss_percent && (
            <>
              {" "}
              · Einbrand{" "}
              <strong>
                {fmtNum(
                  String(
                    Math.round(Number(order.roast_summary.loss_percent) * 10) /
                      10,
                  ),
                )}{" "}
                %
              </strong>{" "}
              ({fmtNum(order.roast_summary.loss_kg)} kg von{" "}
              {fmtNum(order.roast_summary.input_kg)} kg)
            </>
          )}
          {order.roast_loss_target &&
            ` · Richtwert ${fmtNum(order.roast_loss_target)} %`}
        </p>
      )}
      {notice && (
        <p className="success" role="status">
          {notice}
        </p>
      )}
      {action.feedback}
      {(order.notices ?? []).map((n) => (
        <p key={n} className="changes" role="status">
          {n}
        </p>
      ))}
      {shortages.length > 0 && (
        <div className="changes" role="status">
          <p>
            <strong>Fehlmengen:</strong> Nicht genug freies Material.
          </p>
          <ul>
            {shortages.map((x) => (
              <li key={x.item_number}>
                {x.item_number} {x.name1}: benötigt {fmtNum(x.needed)},
                reserviert {fmtNum(x.reserved)} – es fehlen {fmtNum(x.missing)}
              </li>
            ))}
          </ul>
          {(s === "draft" || s === "planned") && order.can_manage && (
            <button
              type="button"
              disabled={action.busy}
              onClick={() => release(true)}
            >
              Trotz Fehlmenge freigeben
            </button>
          )}
        </div>
      )}
      {order.closing && (
        <div className="changes" role="status">
          <p>
            Abgeschlossen. Aufgehobene Reservierungen:{" "}
            {fmtNum(order.closing.released_reservations)}.
          </p>
          {order.closing.open_components.length > 0 && (
            <ul>
              {order.closing.open_components.map((c) => (
                <li key={c.item_number}>
                  {c.item_number}: Soll {fmtNum(c.target)}, verbraucht{" "}
                  {fmtNum(c.consumed)} (Abweichung {fmtNum(c.difference)})
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="button-row">
        {order.can_manage && (s === "draft" || s === "planned") && !editing && (
          <button type="button" onClick={() => setEditing(true)}>
            Bearbeiten
          </button>
        )}
        {order.can_manage && s === "draft" && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => post("/plan", {}, "Geplant.")}
          >
            Planen
          </button>
        )}
        {order.can_manage && (s === "draft" || s === "planned") && (
          <button
            type="button"
            className="primary"
            disabled={action.busy}
            onClick={() => release(false)}
          >
            Freigeben und reservieren
          </button>
        )}
        {(order.can_manage || order.can_report) && s === "released" && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => post("/start", {}, "Produktion gestartet.")}
          >
            Produktion starten
          </button>
        )}
        {order.can_report && REPORTABLE.includes(s) && !reporting && (
          <button
            type="button"
            className="primary"
            onClick={() => setReporting(true)}
          >
            Rückmelden
          </button>
        )}
        {s !== "cancelled" && (
          <a
            className="button-link"
            href={`/api${BASE}/${order.id}/pdf`}
            target="_blank"
            rel="noopener"
          >
            Drucken (PDF)
          </a>
        )}
        {order.can_create_children && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() =>
              void action
                .run(async () => {
                  const next = await api<ProductionDetail>(
                    `${BASE}/${order.id}/children`,
                    { method: "POST", body: { version: order.version } },
                  );
                  setOrder(next);
                  const made = next.created_children ?? [];
                  setNotice(
                    made.length
                      ? `Unterstufen angelegt: ${made.join(", ")} (Status Geplant).`
                      : "Keine Unterstufe nötig – Bestand, Reservierung oder vorhandene Unterstufen decken den Bedarf.",
                  );
                }, "Unterstufen geprüft.")
                // die ausführliche Meldung steht schon oben (notice)
                .then((ok) => ok && action.clear())
            }
          >
            Unterstufen anlegen
          </button>
        )}
        {order.can_manage && REPORTABLE.includes(s) && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => post("/reserve", {}, "Neu reserviert.")}
          >
            Neu reservieren
          </button>
        )}
        {order.can_manage && REPORTABLE.includes(s) && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() => {
              if (
                window.confirm(
                  "Auftrag abschließen? Offene Reservierungen werden aufgehoben.",
                )
              )
                post("/complete", {}, "Abgeschlossen.");
            }}
          >
            Abschließen
          </button>
        )}
        {order.can_manage && open && order.reports.every((r) => r.reversed) && (
          <button
            type="button"
            className="danger"
            disabled={action.busy}
            onClick={cancel}
          >
            Stornieren
          </button>
        )}
      </div>

      {editing ? (
        <EditHead
          order={order}
          onDone={(next) => {
            if (next) setOrder(next);
            setEditing(false);
          }}
        />
      ) : (
        <dl className="facts">
          <dt>Artikel</dt>
          <dd>
            <button
              type="button"
              className="link"
              onClick={() => onOpen("items", order.item_id)}
            >
              {order.item_number}
            </button>{" "}
            {order.item_name}
          </dd>
          <dt>Stückliste</dt>
          <dd>
            {order.bom_id ? (
              <>
                Version {order.bom_version}{" "}
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("boms", order.bom_id ?? undefined)}
                >
                  öffnen
                </button>
              </>
            ) : (
              "ohne Stückliste"
            )}
          </dd>
          {(order.origin ?? []).length > 0 && (
            <>
              <dt>Herkunft</dt>
              <dd>
                <SourceList
                  sources={order.origin}
                  unit={order.unit}
                  onOpen={onOpen}
                />
              </dd>
            </>
          )}
          {order.parent && (
            <>
              <dt>Für Auftrag</dt>
              <dd>
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("production", order.parent?.id)}
                >
                  {order.parent.order_number}
                </button>{" "}
                {order.parent.item_number} {order.parent.item_name} ·{" "}
                {order.parent.status_label}
              </dd>
            </>
          )}
          {(order.children ?? []).length > 0 && (
            <>
              <dt>Unterstufen</dt>
              <dd>
                <ul className="plain-list">
                  {(order.children ?? []).map((c) => (
                    <li key={c.id}>
                      <button
                        type="button"
                        className="link"
                        onClick={() => onOpen("production", c.id)}
                      >
                        {c.order_number}
                      </button>{" "}
                      {c.item_number} {c.item_name} ·{" "}
                      {fmtNum(c.produced_quantity)} von {fmtNum(c.quantity)} ·{" "}
                      {c.status_label}
                    </li>
                  ))}
                </ul>
              </dd>
            </>
          )}
          <dt>Priorität</dt>
          <dd>{PRIORITY_LABELS[order.priority]}</dd>
          <dt>Termine</dt>
          <dd>{dateRange(order.start_date, order.due_date)}</dd>
          <dt>Fertigware nach</dt>
          <dd>{order.target_bin ?? "–"}</dd>
          <dt>Materiallager</dt>
          <dd>{order.material_warehouse ?? "alle Lager"}</dd>
          <dt>Arbeitsgruppe</dt>
          <dd>{order.work_group ?? "–"}</dd>
          {order.note && (
            <>
              <dt>Bemerkung</dt>
              <dd className="pre-line">{order.note}</dd>
            </>
          )}
          {order.cancel_reason && (
            <>
              <dt>Stornogrund</dt>
              <dd>{order.cancel_reason}</dd>
            </>
          )}
          <dt>Angelegt</dt>
          <dd>
            {formatDateTime(order.created_at)} von {order.created_by ?? "–"}
          </dd>
          {order.released_at && (
            <>
              <dt>Freigegeben</dt>
              <dd>
                {formatDateTime(order.released_at)} von{" "}
                {order.released_by ?? "–"}
              </dd>
            </>
          )}
          {order.completed_at && (
            <>
              <dt>Abgeschlossen</dt>
              <dd>
                {formatDateTime(order.completed_at)} von{" "}
                {order.completed_by ?? "–"}
              </dd>
            </>
          )}
        </dl>
      )}

      {reporting && (
        <ReportForm
          order={order}
          onDone={(next) => {
            if (next) {
              action.clear();
              setOrder(next);
              const last = next.reports.at(-1);
              setNotice(
                `${next.production_kind === "roasting" ? "Röstmeldung" : "Rückmeldung"} gebucht${last ? ` (Beleg ${last.doc_number}${last.batch_number ? `, neue Charge ${last.batch_number}` : ""})` : ""}.`,
              );
            }
            setReporting(false);
          }}
        />
      )}

      <h3>Material</h3>
      <MaterialTable order={order} onChanged={setOrder} onOpen={onOpen} />

      <h3>Rückmeldungen</h3>
      <Reports order={order} onChanged={setOrder} onOpen={onOpen} />
    </Section>
  );
}

function EditHead({
  order,
  onDone,
}: {
  order: ProductionDetail;
  onDone: (next?: ProductionDetail) => void;
}) {
  const warehouses = useWarehouses();
  const [form, setForm] = useState<HeadForm>({
    quantity: numInput(order.quantity),
    priority: String(order.priority),
    start_date: order.start_date ?? "",
    due_date: order.due_date ?? "",
    target_bin_id: order.target_bin_id ?? "",
    material_warehouse_id: order.material_warehouse_id ?? "",
    note: order.note ?? "",
    work_group_id: order.work_group_id ?? "",
  });
  const workGroups = useWorkGroups();
  const action = useSubmit();
  const set = (p: Partial<HeadForm>) => setForm((f) => ({ ...f, ...p }));
  return (
    <form
      className="form-grid"
      onSubmit={(e) => {
        e.preventDefault();
        void action.run(async () => {
          if (!isNum(form.quantity))
            throw new ApiError(422, "Bitte eine gültige Menge eintragen.");
          onDone(
            await api<ProductionDetail>(`${BASE}/${order.id}`, {
              method: "PUT",
              body: { version: order.version, ...headBody(form, true) },
            }),
          );
        }, "Gespeichert.");
      }}
    >
      <HeadFields
        form={form}
        set={set}
        unit={order.unit}
        warehouses={warehouses}
        workGroups={workGroups}
      />
      {action.feedback}
      <div className="button-row">
        <button type="submit" className="primary" disabled={action.busy}>
          Speichern
        </button>
        {order.status === "draft" && (
          <button
            type="button"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                onDone(
                  await api<ProductionDetail>(
                    `${BASE}/${order.id}/refresh-bom`,
                    { method: "POST", body: { version: order.version } },
                  ),
                );
              }, "Stückliste neu übernommen.")
            }
          >
            Stückliste neu übernehmen
          </button>
        )}
        <button type="button" onClick={() => onDone()}>
          Abbrechen
        </button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ Material und Reservierungen

function MaterialTable({
  order,
  onChanged,
  onOpen,
}: {
  order: ProductionDetail;
  onChanged: (o: ProductionDetail) => void;
  onOpen: Open;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const reservable = REPORTABLE.includes(order.status);
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Pos.</th>
            <th scope="col">Artikel</th>
            <th scope="col" className="num">
              Soll
            </th>
            <th scope="col" className="num">
              Verbraucht
            </th>
            <th scope="col" className="num">
              Offen
            </th>
            <th scope="col">Reserviert (Platz · Charge)</th>
          </tr>
        </thead>
        <tbody>
          {order.components.map((c) => (
            <MaterialRow
              key={c.id}
              order={order}
              comp={c}
              editing={editing === c.id}
              canEdit={order.can_manage && reservable}
              onEdit={() => setEditing(c.id)}
              onDone={(next) => {
                if (next) onChanged(next);
                setEditing(null);
              }}
              onOpen={onOpen}
            />
          ))}
        </tbody>
      </table>
      <p className="field-hint">
        Soll inklusive Ausschusszuschlag aus der Stückliste. Reservierte Mengen
        sind für andere Buchungen gesperrt; verbraucht wird erst bei der
        Rückmeldung.
      </p>
    </div>
  );
}

function MaterialRow({
  order,
  comp,
  editing,
  canEdit,
  onEdit,
  onDone,
  onOpen,
}: {
  order: ProductionDetail;
  comp: ProductionComponent;
  editing: boolean;
  canEdit: boolean;
  onEdit: () => void;
  onDone: (next?: ProductionDetail) => void;
  onOpen: Open;
}) {
  const missing = Number(comp.open_need) - Number(comp.reserved);
  return (
    <tr>
      <td>{comp.position}</td>
      <td>
        {comp.item_number} {comp.item_name}
        {comp.lot_managed && (
          <span className="field-hint block">chargenpflichtig</span>
        )}
        {(comp.supplied_by ?? []).map((c) => (
          <span key={c.id} className="field-hint block">
            aus{" "}
            <button
              type="button"
              className="link"
              onClick={() => onOpen("production", c.id)}
            >
              {c.order_number}
            </button>{" "}
            ({c.status_label})
          </span>
        ))}
        {Number(comp.scrap_percent) > 0 && (
          <span className="field-hint block">
            +{fmtNum(comp.scrap_percent)} % Ausschuss
          </span>
        )}
      </td>
      <td className="num">
        {fmtNum(comp.planned_quantity)} {comp.unit}
      </td>
      <td className="num">
        {fmtNum(comp.consumed_quantity)} {comp.unit}
        {Number(comp.difference) !== 0 &&
          Number(order.produced_quantity) > 0 && (
            <span className="field-hint block">
              Soll für Gutmenge {fmtNum(comp.target_for_produced)} (
              {Number(comp.difference) > 0 ? "+" : ""}
              {fmtNum(comp.difference)})
            </span>
          )}
      </td>
      <td className="num">
        {fmtNum(comp.open_need)} {comp.unit}
      </td>
      <td>
        {editing ? (
          <ReservationEditor order={order} comp={comp} onDone={onDone} />
        ) : (
          <>
            {comp.reservations.length === 0 && <span className="muted">–</span>}
            <ul className="plain-list">
              {comp.reservations.map((r) => (
                <li key={r.id}>
                  {fmtNum(r.quantity)} {comp.unit} · {r.bin}
                  {r.batch_number && (
                    <>
                      {" · "}
                      <button
                        type="button"
                        className="link"
                        onClick={() =>
                          onOpen("batches", r.batch_id ?? undefined)
                        }
                      >
                        {r.batch_number}
                      </button>
                      {r.best_before && (
                        <span className="muted">
                          {" "}
                          (MHD {formatDate(r.best_before)})
                        </span>
                      )}
                    </>
                  )}
                </li>
              ))}
            </ul>
            {comp.stock_managed &&
              missing > 0 &&
              REPORTABLE.includes(order.status) && (
                <span className="error block">
                  Fehlmenge {fmtNum(String(missing))} {comp.unit}
                </span>
              )}
            {canEdit && comp.stock_managed && (
              <button
                type="button"
                className="small"
                onClick={onEdit}
                aria-label={`Reservierung ${comp.item_number} ändern`}
              >
                Ändern
              </button>
            )}
          </>
        )}
      </td>
    </tr>
  );
}

function placeLabel(p: {
  warehouse: string;
  bin: string;
  batch_number: string | null;
}) {
  return `${p.warehouse} · ${p.bin}${p.batch_number ? ` · ${p.batch_number}` : ""}`;
}

/** Reservierungen einer Materialposition ändern (CH-FA-001): Plätze/Chargen mit freiem Bestand. */
function ReservationEditor({
  order,
  comp,
  onDone,
}: {
  order: ProductionDetail;
  comp: ProductionComponent;
  onDone: (next?: ProductionDetail) => void;
}) {
  const [places, setPlaces] = useState<ProductionPlace[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const action = useSubmit();
  const key = (bin: string, batch: string | null) => `${bin}|${batch ?? ""}`;
  useEffect(() => {
    api<ProductionPlace[]>(`${BASE}/${order.id}/components/${comp.id}/places`)
      .then((list) => setPlaces(Array.isArray(list) ? list : []))
      .catch(() => setPlaces([]));
    const start: Record<string, string> = {};
    for (const r of comp.reservations)
      start[key(r.bin_id, r.batch_id)] = numInput(r.quantity);
    setValues(start);
  }, [order.id, comp.id, comp.reservations]);
  // eigene Reservierungen sind beim freien Bestand schon abgezogen → wieder hinzurechnen
  const rows = useMemo(() => {
    const map = new Map<string, ProductionPlace & { own: number }>();
    for (const p of places)
      map.set(key(p.bin_id, p.batch_id), { ...p, own: 0 });
    for (const r of comp.reservations) {
      const k = key(r.bin_id, r.batch_id);
      const found = map.get(k);
      if (found) found.own += Number(r.quantity);
      else
        map.set(k, {
          warehouse_id: r.warehouse_id,
          warehouse: r.warehouse,
          bin_id: r.bin_id,
          bin: r.bin,
          batch_id: r.batch_id,
          batch_number: r.batch_number,
          best_before: r.best_before,
          free: "0",
          own: Number(r.quantity),
        });
    }
    return [...map.values()];
  }, [places, comp.reservations]);
  const total = Object.values(values).reduce(
    (sum, v) => sum + (isNum(v) ? Number(dec(v)) : 0),
    0,
  );
  const save = () =>
    void action.run(async () => {
      const body = rows
        .map((p) => ({
          bin_id: p.bin_id,
          batch_id: p.batch_id,
          quantity: dec(values[key(p.bin_id, p.batch_id)] ?? ""),
        }))
        .filter((r) => r.quantity && Number(r.quantity) > 0);
      onDone(
        await api<ProductionDetail>(
          `${BASE}/${order.id}/components/${comp.id}/reservations`,
          { method: "PUT", body: { version: order.version, rows: body } },
        ),
      );
    }, "Reservierung gespeichert.");
  return (
    <div className="reservation-editor">
      {rows.length === 0 && <p className="muted">Kein freier Bestand.</p>}
      {rows.map((p) => {
        const k = key(p.bin_id, p.batch_id);
        const label = placeLabel(p);
        return (
          <label key={k} className="reservation-row">
            <span>
              {label}{" "}
              <span className="muted">
                (frei {fmtNum(String(Number(p.free) + p.own))})
              </span>
            </span>
            <input
              aria-label={`Reservieren ${label}`}
              className="qty-input"
              inputMode="decimal"
              value={values[k] ?? ""}
              onChange={(e) =>
                setValues((v) => ({ ...v, [k]: e.target.value }))
              }
            />
          </label>
        );
      })}
      <p className="field-hint">
        Summe {fmtNum(String(total))} von {fmtNum(comp.open_need)} {comp.unit}
      </p>
      {action.feedback}
      <div className="button-row">
        <button
          type="button"
          className="primary small"
          disabled={action.busy}
          onClick={save}
        >
          Übernehmen
        </button>
        <button type="button" className="small" onClick={() => onDone()}>
          Abbrechen
        </button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Rückmeldung

type UseRow = {
  key: string;
  component_id: string;
  bin_id: string;
  batch_id: string | null;
  label: string;
  quantity: string;
};

/** Rückmeldung (PROD-005/006, Nr. 56): tatsächlicher Verbrauch je Charge und Gutmenge in einer Buchung. */
function ReportForm({
  order,
  onDone,
}: {
  order: ProductionDetail;
  onDone: (next?: ProductionDetail) => void;
}) {
  const warehouses = useWarehouses();
  const rest = Math.max(
    Number(order.quantity) - Number(order.produced_quantity),
    0,
  );
  const roasting = order.production_kind === "roasting";
  const [quantity, setQuantity] = useState(
    roasting ? "" : numInput(String(rest)),
  );
  const [scrap, setScrap] = useState("");
  // Röstmeldung (0.33.0): Röster, Röstzeit, Rohkaffee-Einsatz
  const [machines, setMachines] = useState<Machine[]>([]);
  const [machineId, setMachineId] = useState("");
  const [roastedAt, setRoastedAt] = useState(localNow());
  const [rawInput, setRawInput] = useState("");
  const [binId, setBinId] = useState(order.target_bin_id ?? "");
  // Arbeitsgruppe je Rückmeldung (0.8.0, Nr. 89): vorbelegt aus dem Auftrag
  const allGroups = useWorkGroups();
  const activeGroups = allGroups.filter((g) => g.is_active);
  const [groupId, setGroupId] = useState(order.work_group_id ?? "");
  const [bookingDate, setBookingDate] = useState("");
  const [bestBefore, setBestBefore] = useState("");
  const [note, setNote] = useState("");
  const [finish, setFinish] = useState(rest > 0);
  const [rows, setRows] = useState<UseRow[]>([]);
  const [places, setPlaces] = useState<Record<string, ProductionPlace[]>>({});
  const [key] = useState(() =>
    globalThis.crypto?.randomUUID
      ? globalThis.crypto.randomUUID()
      : `${Date.now()}-${Math.random()}`,
  );
  const action = useSubmit();
  const qty = isNum(quantity) ? Number(dec(quantity)) : NaN;
  const headFactor = massFactor(order.unit) ?? 1;
  const massComps = order.components.filter((c) => massFactor(c.unit) !== null);
  // Rohkaffee je kg Röstkaffee laut Stückliste (z. B. 1,19)
  const rawPerKg =
    massComps.reduce(
      (sum, c) => sum + Number(c.per_unit) * (massFactor(c.unit) ?? 0),
      0,
    ) / headFactor;
  const rawKg = isNum(rawInput) ? Number(dec(rawInput)) : NaN;
  const massFactors = new Map(
    massComps.map((c) => [c.id, massFactor(c.unit) ?? 0] as const),
  );
  // Vorschlag für den Verbrauch: bei der Röstung aus dem Rohkaffee-Einsatz
  const proposalQty = roasting
    ? rawPerKg > 0 && Number.isFinite(rawKg)
      ? Math.round((rawKg / rawPerKg) * 1e6) / 1e6
      : NaN
    : qty;

  useEffect(() => {
    if (!roasting) return;
    api<Machine[]>(`${ERP}/machines`)
      .then((list) => {
        const active = (Array.isArray(list) ? list : []).filter(
          (m) => m.is_active,
        );
        setMachines(active);
        if (active.length === 1) setMachineId(active[0].id);
        const openRaw = massComps.reduce(
          (sum, c) => sum + Number(c.open_need) * (massFactor(c.unit) ?? 0),
          0,
        );
        const cap = Math.max(...active.map((m) => Number(m.capacity_kg)), 0);
        if (cap > 0 && openRaw > 0)
          setRawInput(
            (current) =>
              current ||
              numInput(
                String(Math.round(Math.min(cap, openRaw) * 1000) / 1000),
              ),
          );
      })
      .catch(() => setMachines([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roasting, order.id]);

  const propose = useCallback(() => {
    if (!Number.isFinite(proposalQty)) return;
    api<ProductionProposal[]>(
      `${BASE}/${order.id}/report-proposal?quantity=${proposalQty}`,
    )
      .then((list) => {
        const next = (Array.isArray(list) ? list : []).flatMap((entry) =>
          entry.rows.map((r) => ({
            key: `${entry.component_id}|${r.bin_id}|${r.batch_id ?? ""}`,
            component_id: entry.component_id,
            bin_id: r.bin_id,
            batch_id: r.batch_id,
            label: placeLabel(r),
            quantity: r.quantity,
          })),
        );
        // Röstmeldung: der Vorschlag rundet je Sorte auf – auf den eingetragenen
        // Einsatz abgleichen, sonst läge er knapp über der Rösterkapazität.
        const covered = [...massFactors.keys()].every((id) =>
          next.some((r) => r.component_id === id),
        );
        if (roasting && Number.isFinite(rawKg) && covered) {
          const mass = next.filter((r) => massFactors.has(r.component_id));
          const total = mass.reduce(
            (sum, r) =>
              sum + Number(r.quantity) * (massFactors.get(r.component_id) ?? 0),
            0,
          );
          const last = mass[mass.length - 1];
          if (last) {
            const factor = massFactors.get(last.component_id) ?? 1;
            const corrected = Number(last.quantity) + (rawKg - total) / factor;
            if (corrected > 0)
              last.quantity = String(Math.round(corrected * 1e6) / 1e6);
          }
        }
        setRows(next.map((r) => ({ ...r, quantity: numInput(r.quantity) })));
      })
      .catch(() => setRows([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order.id, proposalQty]);
  useEffect(() => {
    const t = window.setTimeout(propose, 300);
    return () => window.clearTimeout(t);
  }, [propose]);
  useEffect(() => {
    setFinish(
      Number.isFinite(qty) &&
        Number(order.produced_quantity) + qty >= Number(order.quantity),
    );
  }, [qty, order.produced_quantity, order.quantity]);

  const loadPlaces = (compId: string) => {
    if (places[compId]) return;
    api<ProductionPlace[]>(`${BASE}/${order.id}/components/${compId}/places`)
      .then((list) =>
        setPlaces((p) => ({ ...p, [compId]: Array.isArray(list) ? list : [] })),
      )
      .catch(() => {});
  };
  const addRow = (comp: ProductionComponent, value: string) => {
    const place = (places[comp.id] ?? []).find(
      (p) => `${p.bin_id}|${p.batch_id ?? ""}` === value,
    );
    if (!place) return;
    const k = `${comp.id}|${place.bin_id}|${place.batch_id ?? ""}`;
    if (rows.some((r) => r.key === k)) return;
    setRows((r) => [
      ...r,
      {
        key: k,
        component_id: comp.id,
        bin_id: place.bin_id,
        batch_id: place.batch_id,
        label: placeLabel(place),
        quantity: "",
      },
    ]);
  };
  const over =
    Number.isFinite(qty) &&
    Number(order.produced_quantity) + qty > Number(order.quantity);
  // Einbrand live (CH-ROE-002): Einsatz aus dem eingetragenen Verbrauch
  const massIds = new Set(massComps.map((c) => c.id));
  const inputKg = rows
    .filter((r) => massIds.has(r.component_id) && isNum(r.quantity))
    .reduce((sum, r) => {
      const comp = massComps.find((c) => c.id === r.component_id);
      return (
        sum + Number(dec(r.quantity)) * (massFactor(comp?.unit ?? "") ?? 0)
      );
    }, 0);
  const outKg = Number.isFinite(qty) ? qty * headFactor : NaN;
  const scrapKg = isNum(scrap) ? Number(dec(scrap)) * headFactor : 0;
  const lossKg = inputKg - outKg - scrapKg;
  const lossPct =
    inputKg > 0 && Number.isFinite(outKg) ? (lossKg / inputKg) * 100 : NaN;
  const target = order.roast_loss_target
    ? Number(order.roast_loss_target)
    : null;
  const tolerance = order.roast_loss_tolerance
    ? Number(order.roast_loss_tolerance)
    : 3;
  const machine = machines.find((m) => m.id === machineId);
  const overCapacity = machine
    ? inputKg > Number(machine.capacity_kg) + 1e-9
    : false;
  const deviates =
    target !== null &&
    Number.isFinite(lossPct) &&
    Math.abs(lossPct - target) > tolerance;

  const submit = () =>
    void action.run(
      async () => {
        if (!Number.isFinite(qty))
          throw new ApiError(
            422,
            roasting
              ? "Bitte das Gewicht des Röstkaffees eintragen."
              : "Bitte eine gültige Gutmenge eintragen.",
          );
        if (roasting && !machineId)
          throw new ApiError(422, "Bitte den Röster wählen.");
        if (activeGroups.length > 0 && !groupId)
          throw new ApiError(
            422,
            "Bitte die Arbeitsgruppe dieser Rückmeldung wählen.",
          );
        const bad = rows.find((r) => r.quantity.trim() && !isNum(r.quantity));
        if (bad) throw new ApiError(422, `Ungültige Menge bei ${bad.label}.`);
        const body = {
          version: order.version,
          quantity: String(qty),
          scrap_quantity: scrap.trim() ? dec(scrap) : "0",
          bin_id: binId,
          booking_date: bookingDate || null,
          work_group_id: groupId || null,
          consumptions: rows
            .filter((r) => r.quantity.trim() && Number(dec(r.quantity)) > 0)
            .map((r) => ({
              component_id: r.component_id,
              bin_id: r.bin_id,
              batch_id: r.batch_id,
              quantity: dec(r.quantity),
            })),
          new_batch: order.lot_managed
            ? { best_before: bestBefore || null }
            : null,
          note: note.trim() || null,
          finish,
          idempotency_key: key,
          ...(roasting
            ? { machine_id: machineId, roasted_at: roastedAt || null }
            : {}),
        };
        onDone(
          await api<ProductionDetail>(`${BASE}/${order.id}/reports`, {
            method: "POST",
            body,
          }),
        );
      },
      roasting ? "Röstmeldung gebucht." : "Rückmeldung gebucht.",
    );

  return (
    <form
      className="report-form"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <h3>{roasting ? "Röstmeldung" : "Rückmelden"}</h3>
      {roasting && (
        <p className="field-hint">
          Je Röstvorgang eine Meldung: Röster, Zeit, eingesetzter Rohkaffee und
          das Gewicht des Röstkaffees nach dem Abkühlen. VAMIREO berechnet den
          Einbrand und bucht Rohkaffee ab und Röstkaffee als neue Röstcharge zu.
        </p>
      )}
      <div className="report-fields">
        {roasting && (
          <>
            <div className="field">
              <label htmlFor="rf-machine">Röster</label>
              <select
                id="rf-machine"
                value={machineId}
                onChange={(e) => setMachineId(e.target.value)}
              >
                <option value="">– bitte wählen –</option>
                {machines.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({fmtNum(m.capacity_kg)} kg)
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="rf-time">Röstzeit</label>
              <input
                id="rf-time"
                type="datetime-local"
                value={roastedAt}
                onChange={(e) => setRoastedAt(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="rf-raw">
                Rohkaffee-Einsatz (kg){" "}
                <span className="field-hint">verteilt auf die Chargen</span>
              </label>
              <input
                id="rf-raw"
                className="qty-input"
                inputMode="decimal"
                value={rawInput}
                onChange={(e) => setRawInput(e.target.value)}
              />
            </div>
          </>
        )}
        <div className="field">
          <label htmlFor="rf-qty">
            {roasting
              ? `Röstkaffee gewogen (${order.unit})`
              : `Gutmenge (${order.unit})`}
          </label>
          <input
            id="rf-qty"
            className="qty-input"
            inputMode="decimal"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="rf-scrap">Ausschuss ({order.unit})</label>
          <input
            id="rf-scrap"
            className="qty-input"
            inputMode="decimal"
            value={scrap}
            onChange={(e) => setScrap(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="rf-bin">Lagerplatz Fertigware</label>
          <BinSelect
            id="rf-bin"
            value={binId}
            onChange={setBinId}
            warehouses={warehouses}
          />
        </div>
        {(activeGroups.length > 0 || groupId) && (
          <div className="field">
            <label htmlFor="rf-group">
              Arbeitsgruppe{" "}
              <span className="field-hint">wer hat gefertigt</span>
            </label>
            <select
              id="rf-group"
              value={groupId}
              required={activeGroups.length > 0}
              onChange={(e) => setGroupId(e.target.value)}
            >
              <option value="">– bitte wählen –</option>
              {allGroups
                .filter((g) => g.is_active || g.id === groupId)
                .map((g) => (
                  <option key={g.id} value={g.id}>
                    {workGroupLabel(g)}
                    {g.is_active ? "" : " (nicht mehr aktiv)"}
                  </option>
                ))}
            </select>
          </div>
        )}
        <div className="field">
          <label htmlFor="rf-date">
            Buchungsdatum <span className="field-hint">leer = heute</span>
          </label>
          <input
            id="rf-date"
            type="date"
            value={bookingDate}
            onChange={(e) => setBookingDate(e.target.value)}
          />
        </div>
        {order.lot_managed && (
          <div className="field">
            <label htmlFor="rf-mhd">
              MHD neue Charge{" "}
              <span className="field-hint">leer = Standardhaltbarkeit</span>
            </label>
            <input
              id="rf-mhd"
              type="date"
              value={bestBefore}
              onChange={(e) => setBestBefore(e.target.value)}
            />
          </div>
        )}
        <div className="field field--wide">
          <label htmlFor="rf-note">
            Arbeitsnotiz <span className="field-hint">optional</span>
          </label>
          <input
            id="rf-note"
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      </div>
      {order.lot_managed && (
        <p className="field-hint">
          Die Gutmenge bekommt eine neue Charge; VAMIREO verknüpft sie mit den
          verbrauchten Chargen.
        </p>
      )}
      {roasting && inputKg > 0 && (
        <p
          className={deviates || overCapacity ? "changes" : "roast-result"}
          role="status"
        >
          Einsatz <strong>{fmtNum(round3(inputKg))} kg</strong> · Röstkaffee{" "}
          <strong>
            {Number.isFinite(outKg) ? fmtNum(round3(outKg)) : "–"} kg
          </strong>
          {scrapKg > 0 && <> · Ausschuss {fmtNum(round3(scrapKg))} kg</>} ·
          Einbrand{" "}
          <strong>
            {Number.isFinite(lossPct)
              ? `${fmtNum(round3(lossKg))} kg = ${fmtNum(String(Math.round(lossPct * 10) / 10))} %`
              : "–"}
          </strong>
          {target !== null && (
            <>
              {" "}
              (Richtwert {fmtNum(order.roast_loss_target ?? null)} % ±{" "}
              {fmtNum(String(tolerance))})
            </>
          )}
          {deviates &&
            " – weicht vom Richtwert ab; Sie können trotzdem buchen."}
          {overCapacity &&
            ` – mehr als die Kapazität von ${machine?.name} (${fmtNum(machine?.capacity_kg ?? null)} kg).`}
        </p>
      )}
      {over && (
        <p
          className={order.can_overproduce ? "changes" : "error"}
          role="status"
        >
          Die Gutmenge überschreitet die Sollmenge
          {order.can_overproduce
            ? " (Überproduktion)."
            : " – Überproduktion darf nur die Leitung buchen."}
        </p>
      )}

      <h4>Tatsächlicher Verbrauch</h4>
      <p className="field-hint">
        Vorgeschlagen aus den Reservierungen für die Gutmenge. Tragen Sie die
        tatsächlich verbrauchten Mengen ein (z. B. nach dem Wiegen).
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Material</th>
              <th scope="col">Lagerplatz · Charge</th>
              <th scope="col" className="num">
                Menge
              </th>
            </tr>
          </thead>
          <tbody>
            {order.components
              .filter((c) => c.stock_managed)
              .map((c) => {
                const mine = rows.filter((r) => r.component_id === c.id);
                const sum = mine.reduce(
                  (acc, r) =>
                    acc + (isNum(r.quantity) ? Number(dec(r.quantity)) : 0),
                  0,
                );
                const target = Number.isFinite(qty)
                  ? Number(c.per_unit) * qty
                  : NaN;
                return [
                  ...mine.map((r, i) => (
                    <tr key={r.key}>
                      <td>
                        {i === 0 ? `${c.item_number} ${c.item_name}` : ""}
                      </td>
                      <td>{r.label}</td>
                      <td className="num">
                        <input
                          aria-label={`Verbrauch ${c.item_number} ${r.label}`}
                          className="qty-input"
                          inputMode="decimal"
                          value={r.quantity}
                          onChange={(e) =>
                            setRows((all) =>
                              all.map((x) =>
                                x.key === r.key
                                  ? { ...x, quantity: e.target.value }
                                  : x,
                              ),
                            )
                          }
                        />{" "}
                        {c.unit}
                      </td>
                    </tr>
                  )),
                  <tr key={`${c.id}-sum`} className="batch-row">
                    <td>
                      {mine.length === 0
                        ? `${c.item_number} ${c.item_name}`
                        : ""}
                    </td>
                    <td>
                      <label className="sr-only" htmlFor={`rf-add-${c.id}`}>
                        Weitere Charge oder Platz für {c.item_number}
                      </label>
                      <select
                        id={`rf-add-${c.id}`}
                        value=""
                        onFocus={() => loadPlaces(c.id)}
                        onChange={(e) => addRow(c, e.target.value)}
                      >
                        <option value="">
                          + weitere Charge / weiterer Platz …
                        </option>
                        {(places[c.id] ?? []).map((p) => (
                          <option
                            key={`${p.bin_id}|${p.batch_id ?? ""}`}
                            value={`${p.bin_id}|${p.batch_id ?? ""}`}
                          >
                            {placeLabel(p)} (frei {fmtNum(p.free)})
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="num field-hint">
                      Summe {fmtNum(String(Math.round(sum * 1e6) / 1e6))}
                      {Number.isFinite(target) &&
                        ` · Soll ${fmtNum(String(Math.round(target * 1e6) / 1e6))}`}{" "}
                      {c.unit}
                    </td>
                  </tr>,
                ];
              })}
          </tbody>
        </table>
      </div>
      <label className="checkbox" htmlFor="rf-finish">
        <input
          id="rf-finish"
          type="checkbox"
          checked={finish}
          onChange={(e) => setFinish(e.target.checked)}
        />
        Auftrag mit dieser Rückmeldung abschließen (Restreservierungen werden
        aufgehoben)
      </label>
      {action.feedback}
      <div className="button-row">
        <button type="submit" className="primary" disabled={action.busy}>
          Rückmeldung buchen
        </button>
        <button type="button" onClick={propose}>
          Verbrauch neu vorschlagen
        </button>
        <button type="button" onClick={() => onDone()}>
          Abbrechen
        </button>
      </div>
    </form>
  );
}

function Reports({
  order,
  onChanged,
  onOpen,
}: {
  order: ProductionDetail;
  onChanged: (o: ProductionDetail) => void;
  onOpen: Open;
}) {
  const action = useSubmit();
  if (order.reports.length === 0)
    return <p className="muted">Noch keine Rückmeldungen.</p>;
  const reverse = (reportId: string, doc: string) => {
    if (
      !window.confirm(
        `Rückmeldung ${doc} stornieren? Verbrauch und Fertigware werden zurückgebucht.`,
      )
    )
      return;
    void action.run(async () => {
      onChanged(
        await api<ProductionDetail>(
          `${BASE}/${order.id}/reports/${reportId}/reverse`,
          { method: "POST", body: { version: order.version } },
        ),
      );
    }, "Rückmeldung storniert.");
  };
  return (
    <>
      {action.feedback}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Beleg</th>
              <th scope="col">Datum</th>
              <th scope="col" className="num">
                Gutmenge
              </th>
              <th scope="col">Neue Charge</th>
              <th scope="col">Verbrauch</th>
              <th scope="col">Arbeitsgruppe</th>
              <th scope="col">von</th>
              <th scope="col">Aktion</th>
            </tr>
          </thead>
          <tbody>
            {order.reports.map((r) => (
              <tr key={r.id} className={r.reversed ? "muted" : undefined}>
                <td>
                  {r.doc_number}
                  {r.reversed && (
                    <span className="field-hint block">
                      storniert ({r.reversal_doc})
                    </span>
                  )}
                </td>
                <td>{formatDate(r.booking_date)}</td>
                <td className="num">
                  {fmtNum(r.quantity)} {order.unit}
                  {Number(r.scrap_quantity) > 0 && (
                    <span className="field-hint block">
                      Ausschuss {fmtNum(r.scrap_quantity)}
                    </span>
                  )}
                  {r.roast_loss_percent && (
                    <span className="field-hint block">
                      {r.machine} · {formatDateTime(r.roasted_at ?? null)}
                      <br />
                      Einsatz {fmtNum(r.input_kg ?? null)} kg · Einbrand{" "}
                      {fmtNum(r.roast_loss_kg ?? null)} kg ={" "}
                      <strong>{fmtNum(r.roast_loss_percent)} %</strong>
                    </span>
                  )}
                  {r.roast_warning && (
                    <span className="error block">{r.roast_warning}</span>
                  )}
                </td>
                <td>
                  {r.batch_number ? (
                    <button
                      type="button"
                      className="link"
                      onClick={() => onOpen("batches", r.batch_id ?? undefined)}
                    >
                      {r.batch_number}
                    </button>
                  ) : (
                    "–"
                  )}
                  <span className="field-hint block">{r.bin}</span>
                </td>
                <td>
                  <ul className="plain-list">
                    {r.consumptions.map((c, i) => (
                      <li key={i}>
                        {fmtNum(c.quantity)} {c.unit} {c.item_number}
                        {c.batch_number && ` · ${c.batch_number}`}
                      </li>
                    ))}
                  </ul>
                  {r.note && <span className="field-hint block">{r.note}</span>}
                </td>
                <td>{r.work_group ?? "–"}</td>
                <td>{r.reported_by ?? "–"}</td>
                <td>
                  {r.can_reverse && (
                    <button
                      type="button"
                      className="danger small"
                      disabled={action.busy}
                      onClick={() => reverse(r.id, r.doc_number)}
                    >
                      Stornieren
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="field-hint">
        Rückmeldungen werden hier storniert (nicht unter „Bewegungen“), damit
        Mengen und Chargenbeziehungen stimmen.
      </p>
    </>
  );
}
