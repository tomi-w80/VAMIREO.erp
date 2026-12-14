import { useCallback, useEffect, useState } from "react";
import { api, can, formatDateTime, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import type { ErpPage } from "./ErpHome";
import {
  ERP,
  fmtNum,
  numInput,
  toNum,
  type ItemSummary,
  type Machine,
  type RoastLog,
} from "./types";

type Open = (page: ErpPage, extra?: string) => void;

function pct(value: string | null | undefined): string {
  if (!value) return "–";
  return fmtNum(String(Math.round(Number(value) * 10) / 10));
}

function kg(value: string | null | undefined): string {
  if (!value) return "–";
  return fmtNum(String(Math.round(Number(value) * 1000) / 1000));
}

/** Röstprotokoll (0.33.0, ROAST-004): je Röstvorgang Einsatz, Röstkaffee und Einbrand. */
export function RoastingLog({ onOpen }: { onOpen: Open }) {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [itemId, setItemId] = useState("");
  const [machineId, setMachineId] = useState("");
  const [warningsOnly, setWarningsOnly] = useState(false);
  const [items, setItems] = useState<ItemSummary[]>([]);
  const [machines, setMachines] = useState<Machine[]>([]);
  const [log, setLog] = useState<RoastLog | null>(null);

  useEffect(() => {
    api<Machine[]>(`${ERP}/machines`)
      .then((list) => setMachines(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<{ items: ItemSummary[] }>(`${ERP}/items?limit=500`)
      .then((page) =>
        setItems(
          (page?.items ?? []).filter(
            (i) =>
              i.item_type === "semi_finished" || i.item_type === "manufactured",
          ),
        ),
      )
      .catch(() => {});
  }, []);

  const params = useCallback(() => {
    const p = new URLSearchParams();
    if (dateFrom) p.set("date_from", dateFrom);
    if (dateTo) p.set("date_to", dateTo);
    if (itemId) p.set("item_id", itemId);
    if (machineId) p.set("machine_id", machineId);
    if (warningsOnly) p.set("warnings_only", "true");
    return p.toString();
  }, [dateFrom, dateTo, itemId, machineId, warningsOnly]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      api<RoastLog>(`${ERP}/roasting-log?${params()}`)
        .then(setLog)
        .catch(() => setLog(null));
    }, 200);
    return () => window.clearTimeout(t);
  }, [params]);

  return (
    <Section
      id="erp-roasting-log"
      title="Röstprotokoll"
      actions={
        <span className="button-row">
          <a
            className="button-link"
            href={`/api${ERP}/roasting-log.pdf?${params()}`}
            target="_blank"
            rel="noopener"
          >
            PDF
          </a>
          <a
            className="button-link"
            href={`/api${ERP}/roasting-log.csv?${params()}`}
          >
            CSV
          </a>
        </span>
      }
    >
      <p className="field-hint">
        Je Röstvorgang: Einsatz Rohkaffee, gewogener Röstkaffee und Einbrand
        (Einsatz − Röstkaffee − Ausschuss). Der Durchschnitt ist nach Einsatz
        gewichtet. Stornierte Röstmeldungen zählen nicht.
      </p>
      <form className="report-fields" onSubmit={(e) => e.preventDefault()}>
        <div className="field">
          <label htmlFor="rl-from">Von</label>
          <input
            id="rl-from"
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="rl-to">Bis</label>
          <input
            id="rl-to"
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="rl-item">Sorte</label>
          <select
            id="rl-item"
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
          >
            <option value="">Alle Sorten</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>
                {i.item_number} {i.name1}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="rl-machine">Röster</label>
          <select
            id="rl-machine"
            value={machineId}
            onChange={(e) => setMachineId(e.target.value)}
          >
            <option value="">Alle Röster</option>
            {machines.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        </div>
        <label className="checkbox" htmlFor="rl-warn">
          <input
            id="rl-warn"
            type="checkbox"
            checked={warningsOnly}
            onChange={(e) => setWarningsOnly(e.target.checked)}
          />
          nur Abweichungen
        </label>
      </form>
      {log && (
        <p className="roast-result" role="status">
          {log.count} Röstvorgänge · Einsatz{" "}
          <strong>{kg(log.input_kg)} kg</strong> · Röstkaffee{" "}
          <strong>{kg(log.output_kg)} kg</strong> · Einbrand{" "}
          <strong>{kg(log.loss_kg)} kg</strong> ={" "}
          <strong>{pct(log.loss_percent)} %</strong>
          {log.warnings > 0 &&
            ` · ${log.warnings} ${log.warnings === 1 ? "Abweichung" : "Abweichungen"} vom Richtwert`}
        </p>
      )}
      {log && log.rows.length === 0 && (
        <p className="muted">Keine Röstvorgänge für diese Auswahl.</p>
      )}
      {log && log.rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Röstzeit</th>
                <th scope="col">Auftrag / Sorte</th>
                <th scope="col">Röster</th>
                <th scope="col">Rohkaffee-Chargen</th>
                <th scope="col">Röstcharge</th>
                <th scope="col" className="num">
                  Einsatz kg
                </th>
                <th scope="col" className="num">
                  Röstkaffee kg
                </th>
                <th scope="col" className="num">
                  Einbrand
                </th>
                <th scope="col">Mitarbeiter</th>
              </tr>
            </thead>
            <tbody>
              {log.rows.map((r) => (
                <tr key={r.report_id}>
                  <td>{formatDateTime(r.roasted_at)}</td>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => onOpen("production", r.order_id)}
                    >
                      {r.order_number}
                    </button>
                    <span className="field-hint block">
                      {r.item_number} {r.item_name}
                    </span>
                  </td>
                  <td>{r.machine ?? "–"}</td>
                  <td>{r.raw_batches.join(", ") || "–"}</td>
                  <td>
                    {r.batch_number && r.batch_id ? (
                      <button
                        type="button"
                        className="link"
                        onClick={() =>
                          onOpen("batches", r.batch_id ?? undefined)
                        }
                      >
                        {r.batch_number}
                      </button>
                    ) : (
                      "–"
                    )}
                  </td>
                  <td className="num">{kg(r.input_kg)}</td>
                  <td className="num">{kg(r.output_kg)}</td>
                  <td className="num">
                    <strong className={r.warning ? "error" : undefined}>
                      {pct(r.roast_loss_percent)} %
                    </strong>
                    <span className="field-hint block">
                      {kg(r.roast_loss_kg)} kg
                      {r.target_percent
                        ? ` · Richtwert ${pct(r.target_percent)} %`
                        : ""}
                    </span>
                  </td>
                  <td>{r.reported_by ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

/** Röster (0.33.0, Nr. 58 (2)): Name und Kapazität je Röstvorgang. */
export function Roasters({ me }: { me: Me }) {
  const [rows, setRows] = useState<Machine[]>([]);
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState("");
  const editable = can(me, "erp.catalogs.manage");
  const load = useCallback(() => {
    api<Machine[]>(`${ERP}/machines`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, []);
  const action = useSubmit(load);
  useEffect(load, [load]);
  const save = (m: Machine, patch: Partial<Machine>) =>
    void action.run(
      () =>
        api(`${ERP}/machines/${m.id}`, {
          method: "PUT",
          body: {
            name: m.name,
            capacity_kg: m.capacity_kg,
            is_active: m.is_active,
            ...patch,
          },
        }),
      "Gespeichert.",
    );
  return (
    <Section id="erp-roasters" title="Röster">
      <p className="field-hint">
        Die Kapazität ist die größte Rohkaffee-Menge je Röstvorgang. Eine
        Röstmeldung darüber wird abgewiesen.
      </p>
      {action.feedback}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Röster</th>
              <th scope="col" className="num">
                Kapazität kg
              </th>
              <th scope="col">Status</th>
              {editable && <th scope="col">Aktion</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.id}>
                <td>{m.name}</td>
                <td className="num">
                  {editable ? (
                    <input
                      aria-label={`Kapazität ${m.name}`}
                      className="qty-input"
                      inputMode="decimal"
                      defaultValue={numInput(m.capacity_kg)}
                      onBlur={(e) => {
                        const v = toNum(e.target.value);
                        if (v && v !== m.capacity_kg)
                          save(m, { capacity_kg: v });
                      }}
                    />
                  ) : (
                    fmtNum(m.capacity_kg)
                  )}
                </td>
                <td>{m.is_active ? "aktiv" : "deaktiviert"}</td>
                {editable && (
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() => save(m, { is_active: !m.is_active })}
                    >
                      {m.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <form
          className="filter-bar"
          onSubmit={(e) => {
            e.preventDefault();
            void action
              .run(
                () =>
                  api(`${ERP}/machines`, {
                    method: "POST",
                    body: { name: name.trim(), capacity_kg: toNum(capacity) },
                  }),
                "Röster angelegt.",
              )
              .then((ok) => {
                if (ok) {
                  setName("");
                  setCapacity("");
                }
              });
          }}
        >
          <label htmlFor="ro-name" className="sr-only">
            Name
          </label>
          <input
            id="ro-name"
            placeholder="Name, z. B. Röster 1"
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <label htmlFor="ro-cap" className="sr-only">
            Kapazität kg
          </label>
          <input
            id="ro-cap"
            className="qty-input"
            inputMode="decimal"
            placeholder="kg"
            value={capacity}
            onChange={(e) => setCapacity(e.target.value)}
            required
          />
          <button type="submit" className="primary" disabled={action.busy}>
            Röster anlegen
          </button>
        </form>
      )}
    </Section>
  );
}
