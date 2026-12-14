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
import { INVOICES, invoiceLabel } from "./Invoices";
import { type Open } from "./SalesLines";
import {
  ERP,
  fmtNum,
  numInput,
  toNum,
  type ReturnBin,
  type ReturnDetail,
  type ReturnLine,
  type ReturnOptions,
  type ReturnSummary,
} from "./types";

export const RETURNS = `${ERP}/returns`;

export const RETURN_STATUS_CLASS: Record<string, string> = {
  open: "status-badge--draft",
  checked: "status-badge--final",
  cancelled: "status-badge--corrected",
};

const today = () => {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

const binLabel = (b: ReturnBin) => `${b.warehouse} · ${b.bin}`;

// =================================================================== Liste

/** Retouren (0.36.1, Nr. 60 L6): Liste mit Status und Suche, Prüfen im Detail. */
export function Returns({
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
  const [state, setState] = useState("all");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<ReturnSummary[] | null>(null);

  const load = useCallback(() => {
    const params = new URLSearchParams({ status: state });
    if (q.trim()) params.set("q", q.trim());
    api<ReturnSummary[]>(`${RETURNS}?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <ReturnEditor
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
    <Section id="erp-returns" title="Retouren">
      <p className="muted">
        Eine Retoure erfassen Sie im gebuchten Lieferschein mit „Retoure
        erfassen“. Die Ware liegt danach im Sperrlager, bis sie geprüft ist.
      </p>
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="rt-q" className="sr-only">
          Suche
        </label>
        <input
          id="rt-q"
          type="search"
          placeholder="Retoure, Kunde, Lieferschein"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="rt-state" className="sr-only">
          Status
        </label>
        <select
          id="rt-state"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="all">Alle</option>
          <option value="open">In Prüfung</option>
          <option value="checked">Geprüft</option>
          <option value="cancelled">Storniert</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Retouren für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Retoure</th>
                <th scope="col">Datum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Lieferschein</th>
                <th scope="col">Auftrag</th>
                <th scope="col">Ersatz</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => setSelected(r.id)}
                    >
                      {r.return_number}
                    </button>
                  </td>
                  <td>{formatDate(r.return_date)}</td>
                  <td>{r.partner}</td>
                  <td>{r.delivery_number}</td>
                  <td>{r.order_number ?? "ohne Auftrag"}</td>
                  <td>{r.replacement ? "ja" : "nein"}</td>
                  <td>
                    <span
                      className={`status-badge ${RETURN_STATUS_CLASS[r.status] ?? ""}`}
                    >
                      {r.status_label}
                    </span>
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

// =================================================================== Detail

function ReturnEditor({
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
  const [ret, setRet] = useState<ReturnDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const action = useSubmit();

  useEffect(() => {
    api<ReturnDetail>(`${RETURNS}/${id}`)
      .then(setRet)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Retoure konnte nicht geladen werden.",
        ),
      );
  }, [id]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!ret) return <p className="muted">Lade …</p>;

  const post = (path: string, body: unknown) =>
    api<ReturnDetail>(`${RETURNS}/${ret.id}/${path}`, {
      method: "POST",
      body,
    });

  return (
    <Section
      id="erp-return"
      title={`Retoure ${ret.return_number}`}
      actions={
        <button type="button" onClick={onBack}>
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <span
          className={`status-badge ${RETURN_STATUS_CLASS[ret.status] ?? ""}`}
        >
          {ret.status_label}
        </span>{" "}
        <span className="muted">
          vom {formatDate(ret.return_date)} · {ret.partner} · zum Lieferschein{" "}
          {can(me, "erp.delivery.read") ? (
            <button
              type="button"
              className="link"
              onClick={() => onOpen("deliveries", ret.delivery_id)}
            >
              {ret.delivery_number}
            </button>
          ) : (
            ret.delivery_number
          )}
          {ret.order_number && ret.sales_order_id ? (
            <>
              {" "}
              · Auftrag{" "}
              {can(me, "erp.sales.read") ? (
                <button
                  type="button"
                  className="link"
                  onClick={() =>
                    onOpen("sales-orders", ret.sales_order_id ?? undefined)
                  }
                >
                  {ret.order_number}
                </button>
              ) : (
                ret.order_number
              )}
            </>
          ) : null}
        </span>
      </p>
      <dl className="facts">
        <dt>Grund</dt>
        <dd>{ret.reason}</dd>
        <dt>Ersatz liefern</dt>
        <dd>
          {ret.replacement
            ? "ja – die Menge ist im Auftrag wieder offen"
            : "nein – die Menge bleibt geliefert"}
        </dd>
        <dt>Sperrlager</dt>
        <dd>
          {ret.warehouse} · {ret.bin} (Buchung {ret.movement_doc ?? "–"})
        </dd>
        <dt>Erfasst</dt>
        <dd>
          {formatDateTime(ret.created_at)} von {ret.created_by ?? "–"}
        </dd>
        {ret.note && (
          <>
            <dt>Notiz</dt>
            <dd className="pre-line">{ret.note}</dd>
          </>
        )}
      </dl>
      {ret.status === "cancelled" && (
        <p className="error" role="status">
          Storniert {formatDateTime(ret.cancelled_at)} von{" "}
          {ret.cancelled_by ?? "–"}: {ret.cancel_reason} – zurückgebucht mit{" "}
          {ret.reversal_doc}.
        </p>
      )}

      <div className="table-wrap">
        <table>
          <caption className="sr-only">Positionen der Retoure</caption>
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col">Artikel</th>
              <th scope="col">Charge</th>
              <th scope="col">Entnommen aus</th>
              <th scope="col" className="num">
                Menge
              </th>
              <th scope="col" className="num">
                Geprüft
              </th>
              <th scope="col">Prüfung</th>
            </tr>
          </thead>
          <tbody>
            {ret.lines.map((l) => (
              <tr key={l.id}>
                <td>{l.position}</td>
                <td>
                  {l.item_number ? `${l.item_number} · ` : ""}
                  {l.description}
                </td>
                <td>{l.batch_number ?? "–"}</td>
                <td>{l.source ?? "–"}</td>
                <td className="num">
                  {fmtNum(l.quantity)} {l.unit_code ?? ""}
                </td>
                <td className="num">{fmtNum(l.checked)}</td>
                <td>
                  {l.checks.length === 0 && ret.status !== "open" && "–"}
                  {l.checks.map((c) => (
                    <div key={c.id}>
                      {fmtNum(c.quantity)} {c.decision_label} → {c.warehouse} ·{" "}
                      {c.bin}{" "}
                      <span className="muted">
                        ({c.movement_doc}, {formatDateTime(c.checked_at)},{" "}
                        {c.checked_by ?? "–"})
                      </span>
                    </div>
                  ))}
                  {ret.can_check && Number(l.open_quantity) > 0 && (
                    <CheckForm
                      key={`${l.id}-${ret.version}`}
                      line={l}
                      release={ret.release_bins}
                      scrap={ret.scrap_bins}
                      busy={action.busy}
                      onCheck={(body) =>
                        void action.run(
                          async () =>
                            setRet(
                              await post("checks", {
                                ...body,
                                version: ret.version,
                                line_id: l.id,
                              }),
                            ),
                          "Prüfung gebucht.",
                        )
                      }
                    />
                  )}
                  {!ret.can_check &&
                    ret.status === "open" &&
                    Number(l.open_quantity) > 0 && (
                      <span className="muted">
                        offen: {fmtNum(l.open_quantity)}
                      </span>
                    )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ret.can_check &&
        ret.release_bins.length === 0 &&
        ret.scrap_bins.length === 0 && (
          <p className="error" role="alert">
            Es gibt keinen Lagerplatz, auf den Sie freigeben oder als Ausschuss
            buchen können.
          </p>
        )}

      {(ret.invoice || ret.credit) && (
        <p>
          {ret.invoice && (
            <>
              Lieferschein berechnet mit{" "}
              <button
                type="button"
                className="link"
                onClick={() =>
                  ret.invoice && onOpen("invoices", ret.invoice.id)
                }
              >
                {invoiceLabel(ret.invoice)}
              </button>
            </>
          )}
          {ret.credit && (
            <>
              {ret.invoice ? " · " : ""}
              Gutschrift:{" "}
              <button
                type="button"
                className="link"
                onClick={() => ret.credit && onOpen("invoices", ret.credit.id)}
              >
                {invoiceLabel(ret.credit)}
              </button>{" "}
              ({ret.credit.status_label})
            </>
          )}
        </p>
      )}

      {action.feedback}
      <div className="button-row">
        {ret.can_credit && (
          <button
            type="button"
            onClick={() =>
              void action.run(async () => {
                const credit = await api<{ id: string }>(
                  `${INVOICES}/from-return`,
                  { method: "POST", body: { return_id: ret.id } },
                );
                onOpen("invoices", credit.id);
              }, "Gutschrift-Entwurf angelegt.")
            }
          >
            Gutschrift erstellen
          </button>
        )}
        {ret.can_cancel && (
          <button
            type="button"
            className="danger"
            disabled={action.busy}
            onClick={() => {
              const reason = window.prompt(
                "Retoure stornieren – die Ware wird aus dem Sperrlager zurückgebucht. Bitte einen Grund angeben:",
              );
              if (!reason?.trim()) return;
              void action.run(
                async () =>
                  setRet(
                    await post("cancel", { version: ret.version, reason }),
                  ),
                "Retoure storniert.",
              );
            }}
          >
            Stornieren
          </button>
        )}
      </div>
    </Section>
  );
}

type CheckBody = {
  decision: "release" | "scrap";
  quantity: string;
  bin_id: string;
};

/** Prüfung einer Position: Freigabe auf einen Lagerplatz oder Ausschuss (Teilmengen möglich). */
function CheckForm({
  line,
  release,
  scrap,
  busy,
  onCheck,
}: {
  line: ReturnLine;
  release: ReturnBin[];
  scrap: ReturnBin[];
  busy: boolean;
  onCheck: (body: CheckBody) => void;
}) {
  const initialDecision =
    release.length > 0 || scrap.length === 0 ? "release" : "scrap";
  const suggest = (d: "release" | "scrap") =>
    d === "release"
      ? (line.suggested_bin_id ?? release[0]?.bin_id ?? "")
      : (scrap[0]?.bin_id ?? "");
  const [decision, setDecision] = useState<"release" | "scrap">(
    initialDecision,
  );
  const [quantity, setQuantity] = useState(numInput(line.open_quantity));
  const [bin, setBin] = useState(suggest(initialDecision));
  const bins = decision === "release" ? release : scrap;
  const p = `rc-${line.position}`;
  const qty = toNum(quantity);

  return (
    <form
      className="inline-form"
      aria-label={`Prüfung Position ${line.position}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (!qty || !bin) return;
        onCheck({ decision, quantity: qty, bin_id: bin });
      }}
    >
      <label htmlFor={`${p}-decision`} className="sr-only">
        Entscheidung Position {line.position}
      </label>
      <select
        id={`${p}-decision`}
        value={decision}
        onChange={(e) => {
          const d = e.target.value as "release" | "scrap";
          setDecision(d);
          setBin(suggest(d));
        }}
      >
        <option value="release">Freigabe</option>
        <option value="scrap">Ausschuss</option>
      </select>
      <label htmlFor={`${p}-qty`} className="sr-only">
        Menge Position {line.position}
      </label>
      <input
        id={`${p}-qty`}
        inputMode="decimal"
        size={6}
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
      />
      <label htmlFor={`${p}-bin`} className="sr-only">
        Lagerplatz Position {line.position}
      </label>
      <select
        id={`${p}-bin`}
        value={bin}
        onChange={(e) => setBin(e.target.value)}
      >
        {bins.length === 0 && <option value="">– kein Lagerplatz –</option>}
        {bins.map((b) => (
          <option key={b.bin_id} value={b.bin_id}>
            {binLabel(b)}
          </option>
        ))}
      </select>
      <button type="submit" disabled={busy || !qty || !bin}>
        Buchen
      </button>
    </form>
  );
}

// =================================================================== Erfassen

/** Retoure zu einem gebuchten Lieferschein erfassen – Menge je Entnahme (Platz, Charge). */
export function ReturnForm({
  deliveryId,
  onCreated,
  onCancel,
}: {
  deliveryId: string;
  onCreated: (ret: ReturnDetail) => void;
  onCancel: () => void;
}) {
  const [options, setOptions] = useState<ReturnOptions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [date, setDate] = useState(today());
  const [reason, setReason] = useState("");
  const [replacement, setReplacement] = useState(false);
  const [bin, setBin] = useState("");
  const [note, setNote] = useState("");
  const create = useSubmit();

  useEffect(() => {
    api<ReturnOptions>(`${ERP}/deliveries/${deliveryId}/return-options`)
      .then((o) => {
        setOptions(o);
        setBin(o.bins[0]?.bin_id ?? "");
      })
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Positionen konnten nicht geladen werden.",
        ),
      );
  }, [deliveryId]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!options) return <p className="muted">Lade …</p>;

  const open = options.options.filter((o) => Number(o.returnable) > 0);
  const lines = open
    .map((o) => ({
      pick_id: o.pick_id,
      quantity: toNum(quantities[o.pick_id] ?? ""),
    }))
    .filter((l): l is { pick_id: string; quantity: string } => !!l.quantity);
  const ready = lines.length > 0 && reason.trim().length >= 3 && !!bin;

  return (
    <form
      className="panel"
      aria-labelledby="rt-new-title"
      onSubmit={(e) => {
        e.preventDefault();
        if (!ready) return;
        void create.run(async () => {
          const ret = await api<ReturnDetail>(
            `${ERP}/deliveries/${deliveryId}/returns`,
            {
              method: "POST",
              body: {
                version: options.version,
                return_date: date,
                reason: reason.trim(),
                replacement,
                bin_id: bin,
                note: note.trim() || null,
                lines,
              },
            },
          );
          onCreated(ret);
        }, "Retoure gebucht.");
      }}
    >
      <h3 id="rt-new-title">Retoure erfassen</h3>
      <p className="muted">
        Tragen Sie je Entnahme die zurückgegebene Menge ein. Die Ware wird ins
        Sperrlager gebucht und dort geprüft.
      </p>
      {open.length === 0 ? (
        <p className="muted">
          Zu diesem Lieferschein ist bereits alles zurückgegeben.
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Gelieferte Entnahmen</caption>
            <thead>
              <tr>
                <th scope="col">Pos.</th>
                <th scope="col">Artikel</th>
                <th scope="col">Entnommen aus</th>
                <th scope="col">Charge</th>
                <th scope="col" className="num">
                  Geliefert
                </th>
                <th scope="col" className="num">
                  Schon zurück
                </th>
                <th scope="col" className="num">
                  Retoure
                </th>
              </tr>
            </thead>
            <tbody>
              {open.map((o) => (
                <tr key={o.pick_id}>
                  <td>{o.position}</td>
                  <td>
                    {o.item_number ? `${o.item_number} · ` : ""}
                    {o.description}
                  </td>
                  <td>
                    {o.warehouse} · {o.bin}
                  </td>
                  <td>
                    {o.batch_number ?? "–"}
                    {o.best_before ? ` (MHD ${formatDate(o.best_before)})` : ""}
                  </td>
                  <td className="num">
                    {fmtNum(o.delivered)} {o.unit_code ?? ""}
                  </td>
                  <td className="num">{fmtNum(o.returned)}</td>
                  <td className="num">
                    <input
                      aria-label={`Retourenmenge Position ${o.position} ${o.bin}${o.batch_number ? ` Charge ${o.batch_number}` : ""}`}
                      inputMode="decimal"
                      size={6}
                      placeholder={`max. ${numInput(o.returnable)}`}
                      value={quantities[o.pick_id] ?? ""}
                      onChange={(e) =>
                        setQuantities({
                          ...quantities,
                          [o.pick_id]: e.target.value,
                        })
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="form-grid form-grid--two">
        <div>
          <label htmlFor="rt-date">Rückgabedatum</label>
          <input
            id="rt-date"
            type="date"
            value={date}
            max={today()}
            onChange={(e) => setDate(e.target.value)}
          />
          <label htmlFor="rt-bin">Sperrlager</label>
          <select
            id="rt-bin"
            value={bin}
            onChange={(e) => setBin(e.target.value)}
          >
            {options.bins.length === 0 && (
              <option value="">– kein Sperrlagerplatz sichtbar –</option>
            )}
            {options.bins.map((b) => (
              <option key={b.bin_id} value={b.bin_id}>
                {binLabel(b)}
              </option>
            ))}
          </select>
          <label className="checkbox" htmlFor="rt-replacement">
            <input
              id="rt-replacement"
              type="checkbox"
              checked={replacement}
              disabled={!options.can_replace}
              onChange={(e) => setReplacement(e.target.checked)}
            />{" "}
            Ersatz liefern
          </label>
          <p className="field-hint">
            {options.can_replace
              ? "Mit Ersatz ist die Menge im Auftrag wieder offen und zählt als Bedarf; ohne bleibt sie geliefert."
              : "Nur bei Lieferscheinen zu einem Auftrag möglich."}
          </p>
        </div>
        <div>
          <label htmlFor="rt-reason">Grund</label>
          <input
            id="rt-reason"
            maxLength={300}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <label htmlFor="rt-note">
            Notiz <span className="field-hint">optional</span>
          </label>
          <textarea
            id="rt-note"
            rows={3}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      </div>
      {create.feedback}
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={!ready || create.busy}
        >
          Retoure buchen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
    </form>
  );
}
