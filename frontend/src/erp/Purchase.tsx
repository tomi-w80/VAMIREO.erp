import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import {
  api,
  ApiError,
  can,
  formatBytes,
  formatDate,
  formatDateTime,
  type Me,
} from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { useMailText } from "./MailText";
import { qty, SourceList } from "./Planning";
import {
  NewPurchaseOrder,
  PurchaseDraftEditor,
  PurchaseFormChoice,
} from "./PurchaseDraft";
import {
  fmtMoney,
  fmtNum,
  newKey,
  numInput,
  PURCHASE,
  toNum,
  ERP,
  RECEIPT_DOCUMENT_KINDS,
  type BinStock,
  type GoodsReceipt,
  type OrderDetail,
  type OrderSummary,
  type Proposal,
  type ProposalChange,
  type Warehouse,
} from "./types";

type Open = (page: "items" | "orders" | "receipts", extra?: string) => void;

const today = () => new Date().toISOString().slice(0, 10);

function priceText(
  p: {
    unit_price: string;
    per_quantity: string;
    currency: string;
    tax_mode: string;
  } | null,
  unit: string,
): string {
  if (!p) return "–";
  const per =
    p.per_quantity !== "1" ? ` je ${fmtNum(p.per_quantity)} ${unit}` : "";
  return `${fmtMoney(p.unit_price, p.currency)}${per} ${p.tax_mode === "gross" ? "brutto" : "netto"}`;
}

const STATUS_CLASS: Record<string, string> = {
  draft: "status-badge--draft",
  ordered: "status-badge--follow",
  partial: "status-badge--follow",
  received: "status-badge--final",
  closed: "status-badge--corrected",
};

// =================================================================== Bestellvorschläge

/** Bestellvorschläge (EK-004/EK-005): Bestandswerte, Menge, Lieferant, Preis, Klärungsbedarf, Freigabe. */
export function Proposals({ me, onOpen }: { me: Me; onOpen: Open }) {
  const approve = can(me, "erp.purchase.approve");
  const [state, setState] = useState<"open" | "closed">("open");
  const [rows, setRows] = useState<Proposal[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [changes, setChanges] = useState<Record<string, ProposalChange[]>>({});
  const [created, setCreated] = useState<{ id: string; number: string } | null>(
    null,
  );
  const action = useSubmit();

  const load = useCallback(() => {
    api<Proposal[]>(`${PURCHASE}/proposals?state=${state}`)
      .then((list) => {
        setRows(Array.isArray(list) ? list : []);
        setError(null);
      })
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Vorschläge konnten nicht geladen werden.",
        ),
      );
  }, [state]);
  useEffect(load, [load]);

  const check = () =>
    void action.run(async () => {
      const r = await api<{
        checked: number;
        open: number;
        created: number;
        closed: number;
      }>(`${PURCHASE}/proposals/check`, { method: "POST" });
      load();
      return r;
    }, "Bedarf geprüft.");

  const release = async (p: Proposal) => {
    setCreated(null);
    const ok = await action.run(async () => {
      try {
        const order = await api<OrderDetail>(
          `${PURCHASE}/proposals/${p.id}/release`,
          { method: "POST", body: { seen: p.snapshot } },
        );
        setCreated({ id: order.id, number: order.order_number });
        setChanges((c) => ({ ...c, [p.id]: [] }));
      } catch (e) {
        const detail =
          e instanceof ApiError
            ? (e.detail as { changes?: ProposalChange[] } | undefined)
            : undefined;
        if (
          detail &&
          Array.isArray(detail.changes) &&
          detail.changes.length > 0
        ) {
          setChanges((c) => ({ ...c, [p.id]: detail.changes ?? [] }));
        }
        throw e;
      } finally {
        load();
      }
    }, "Bestellung erstellt. Sie wird erst über „Bestellungen“ versendet.");
    return ok;
  };

  const setQuantity = (p: Proposal, value: string | null) =>
    void action.run(
      async () => {
        await api(`${PURCHASE}/proposals/${p.id}/quantity`, {
          method: "PUT",
          body: { quantity: value },
        });
        load();
      },
      value === null
        ? "Wieder die berechnete Menge."
        : "Bestellmenge geändert.",
    );

  const chooseSupplier = (p: Proposal, partnerId: string) =>
    void action.run(
      async () => {
        await api(`${PURCHASE}/proposals/${p.id}/supplier`, {
          method: "PUT",
          body: { partner_id: partnerId || null },
        });
        load();
      },
      partnerId
        ? "Lieferant gewählt."
        : "Lieferant wird wieder automatisch bestimmt.",
    );

  return (
    <Section
      id="erp-proposals"
      title="Bestellvorschläge"
      actions={
        approve ? (
          <button type="button" onClick={check} disabled={action.busy}>
            Bedarf prüfen
          </button>
        ) : undefined
      }
    >
      <p className="muted">
        Nach jeder Buchung und Auftragsänderung prüft VAMIREO den Bedarf der
        Einkaufsteile und des Verbrauchsmaterials: ermittelt = Lagerbestand
        (ohne Sperr- und Ausschusslager) + offen bestellt − Bedarf aus
        Kundenaufträgen, Fertigungsaufträgen und Stücklisten. Liegt er unter dem
        Mindestbestand oder unter 0, entsteht ein Vorschlag bis zum Sollbestand
        – mit Mindestlos und Rundung. Die Freigabe erzeugt die Bestellung –
        versendet wird sie erst unter „Bestellungen“.
      </p>
      <div className="akte-tabs" role="tablist" aria-label="Vorschläge">
        {(
          [
            ["open", "Offen"],
            ["closed", "Erledigt und freigegeben"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={state === key}
            className="akte-tab"
            onClick={() => setState(key)}
          >
            {label}
          </button>
        ))}
      </div>
      {action.feedback}
      {created && (
        <p className="success" role="status">
          Bestellung <strong>{created.number}</strong> angelegt.{" "}
          <button
            type="button"
            className="link"
            onClick={() => onOpen("orders", created.id)}
          >
            Bestellung öffnen
          </button>
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {rows && rows.length === 0 && (
        <p className="muted">
          {state === "open"
            ? "Keine offenen Bestellvorschläge – alle Einkaufsteile sind ausreichend vorhanden oder bestellt."
            : "Noch keine erledigten Vorschläge."}
        </p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table className="proposal-table">
            <thead>
              <tr>
                <th scope="col">Artikel</th>
                <th scope="col" className="num">
                  Lager&shy;bestand
                </th>
                <th scope="col" className="num">
                  offen bestellt
                </th>
                <th scope="col" className="num">
                  Bedarf
                </th>
                <th scope="col" className="num">
                  ermittelt
                </th>
                <th scope="col" className="num">
                  Mindest / Soll
                </th>
                <th scope="col" className="num">
                  Vorschlag
                </th>
                <th scope="col">Lieferant</th>
                <th scope="col">Preis</th>
                <th scope="col">Liefertermin</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => {
                const unit = p.item.unit;
                const changed = changes[p.id] ?? [];
                return (
                  <Fragment key={p.id}>
                    <tr className="proposal-main">
                      <td>
                        <button
                          type="button"
                          className="link"
                          onClick={() => onOpen("items", p.item.id)}
                        >
                          {p.item.item_number}
                        </button>{" "}
                        {p.item.name1}
                      </td>
                      <td className="num">{qty(p.stock)}</td>
                      <td className="num">{qty(p.on_order)}</td>
                      <td className="num">{qty(p.demand ?? "0")}</td>
                      <td className="num">
                        <strong>{qty(p.effective)}</strong>
                      </td>
                      <td className="num">
                        {fmtNum(p.min_stock)} / {fmtNum(p.target_stock)}
                      </td>
                      <td className="num">
                        {p.status === "open" && approve ? (
                          <QuantityCell
                            proposal={p}
                            busy={action.busy}
                            onSave={(value) => setQuantity(p, value)}
                          />
                        ) : (
                          <strong>
                            {fmtNum(p.quantity)} {p.quantity ? unit : ""}
                          </strong>
                        )}
                      </td>
                      <td>
                        {p.status === "open" &&
                        approve &&
                        p.candidates.length > 1 ? (
                          <select
                            aria-label={`Lieferant für ${p.item.item_number}`}
                            value={p.manual_partner_id ?? ""}
                            disabled={action.busy}
                            onChange={(e) => chooseSupplier(p, e.target.value)}
                          >
                            <option value="">
                              automatisch
                              {p.partner && !p.manual_partner_id
                                ? `: ${p.partner}`
                                : ""}
                            </option>
                            {p.candidates.map((c) => (
                              <option key={c.partner_id} value={c.partner_id}>
                                {c.partner}
                                {c.preferred ? " (bevorzugt)" : ""}
                              </option>
                            ))}
                          </select>
                        ) : (
                          (p.partner ?? "–")
                        )}
                      </td>
                      <td>{priceText(p.price, unit)}</td>
                      <td>
                        {p.expected_date ? formatDate(p.expected_date) : "–"}
                      </td>
                    </tr>
                    <tr className="proposal-sub">
                      <td colSpan={10}>
                        <SourceList sources={p.sources} unit={unit} />
                        {(p.min_lot || p.lot_rounding) && (
                          <span className="field-hint block">
                            {[
                              p.min_lot && `Mindestlos ${fmtNum(p.min_lot)}`,
                              p.lot_rounding &&
                                `Rundung ${fmtNum(p.lot_rounding)}`,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </span>
                        )}
                        {p.status === "open" ? (
                          <>
                            {p.issues.length === 0 && changed.length === 0 && (
                              <span className="muted">
                                Kein Klärungsbedarf.{" "}
                              </span>
                            )}
                            {p.issues.length > 0 && (
                              <ul
                                className="issue-list"
                                aria-label={`Klärungsbedarf ${p.item.item_number}`}
                              >
                                {p.issues.map((i) => (
                                  <li key={i.code} className="error">
                                    {i.text}
                                  </li>
                                ))}
                              </ul>
                            )}
                            {changed.length > 0 && (
                              <div className="changes" role="alert">
                                <p>
                                  <strong>Seit der Anzeige geändert:</strong>
                                </p>
                                <ul>
                                  {changed.map((c) => (
                                    <li key={c.field}>
                                      {c.label}:{" "}
                                      {c.field === "partner_id"
                                        ? "anderer Lieferant"
                                        : `${fmtNum(c.before)} → ${fmtNum(c.after)}`}
                                    </li>
                                  ))}
                                </ul>
                                <p className="muted">
                                  Die Tabelle zeigt die neuen Werte. Bitte
                                  prüfen und erneut freigeben.
                                </p>
                              </div>
                            )}
                            {approve && (
                              <button
                                type="button"
                                className="primary small"
                                disabled={!p.can_release || action.busy}
                                title={
                                  p.can_release
                                    ? undefined
                                    : "Freigabe gesperrt, bis der Klärungsbedarf behoben ist"
                                }
                                onClick={() => void release(p)}
                              >
                                {changed.length > 0
                                  ? "Mit neuen Werten freigeben"
                                  : "Freigeben"}
                              </button>
                            )}
                          </>
                        ) : p.status === "released" ? (
                          <>
                            Freigegeben {formatDateTime(p.released_at)}
                            {p.order_id && (
                              <>
                                {" · "}
                                <button
                                  type="button"
                                  className="link"
                                  onClick={() =>
                                    onOpen("orders", p.order_id ?? undefined)
                                  }
                                >
                                  {p.order_number}
                                </button>
                              </>
                            )}
                          </>
                        ) : (
                          <>
                            Erledigt {formatDateTime(p.closed_at)} – kein Bedarf
                            mehr
                          </>
                        )}
                      </td>
                    </tr>
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

/** Bestellmenge im offenen Vorschlag: leer = berechnet, sonst von Hand (0.29.1). */
function QuantityCell({
  proposal,
  busy,
  onSave,
}: {
  proposal: Proposal;
  busy: boolean;
  onSave: (value: string | null) => void;
}) {
  const manual = proposal.manual_quantity ?? null;
  const [value, setValue] = useState(numInput(manual));
  // Nur nachziehen, wenn sich die gespeicherte Menge ändert – ein Effekt beim
  // ersten Anzeigen konnte eine schnelle Eingabe wieder überschreiben.
  const [synced, setSynced] = useState(manual);
  if (manual !== synced) {
    setSynced(manual);
    setValue(numInput(manual));
  }
  const commit = () => {
    const next = toNum(value);
    if ((next ?? null) === (manual ?? null)) return;
    onSave(next);
  };
  return (
    <span className="qty-cell">
      <input
        className="qty-input"
        inputMode="decimal"
        aria-label={`Bestellmenge ${proposal.item.item_number}`}
        placeholder={fmtNum(proposal.calculated_quantity ?? null)}
        value={value}
        disabled={busy}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit();
          }
        }}
      />{" "}
      {proposal.item.unit}
      <span className="field-hint block">
        {manual !== null ? (
          <>
            von Hand · berechnet {fmtNum(proposal.calculated_quantity ?? null)}{" "}
            <button
              type="button"
              className="link"
              disabled={busy}
              onClick={() => onSave(null)}
            >
              zurücksetzen
            </button>
          </>
        ) : (
          "berechnet"
        )}
      </span>
    </span>
  );
}

// =================================================================== Bestellungen

/** Bestellungen (EK-008/EK-007/EK-010): Übersicht, Ausgabe als PDF, E-Mail-Versand mit Protokoll. */
export function Orders({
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
  const [state, setState] = useState<"open" | "draft" | "all">("open");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<OrderSummary[] | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    const params = new URLSearchParams({ state });
    if (q.trim()) params.set("q", q.trim());
    api<OrderSummary[]>(`${PURCHASE}/orders?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <OrderView
        me={me}
        id={selected}
        onBack={() => {
          setSelected(null);
          load();
        }}
        onOpen={onOpen}
      />
    );
  }
  return (
    <Section
      id="erp-orders"
      title="Bestellungen"
      actions={
        can(me, "erp.purchase.approve") ? (
          <button
            type="button"
            className="primary"
            aria-expanded={creating}
            onClick={() => setCreating(!creating)}
          >
            + Neue Bestellung
          </button>
        ) : undefined
      }
    >
      {creating && (
        <NewPurchaseOrder
          onCreated={(id) => setSelected(id)}
          onCancel={() => setCreating(false)}
        />
      )}
      <form
        className="filter-grid"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          load();
        }}
      >
        <div>
          <label htmlFor="ord-q">Suche</label>
          <input
            id="ord-q"
            value={q}
            placeholder="Bestellnummer, Lieferant, Artikel"
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="ord-state">Anzeigen</label>
          <select
            id="ord-state"
            value={state}
            onChange={(e) =>
              setState(e.target.value as "open" | "draft" | "all")
            }
          >
            <option value="open">offene Bestellungen und Entwürfe</option>
            <option value="draft">nur Entwürfe</option>
            <option value="all">alle Bestellungen</option>
          </select>
        </div>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Bestellungen für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Bestellung</th>
                <th scope="col">Datum</th>
                <th scope="col">Lieferant</th>
                <th scope="col">Artikel</th>
                <th scope="col">Status</th>
                <th scope="col">Versand</th>
                <th scope="col">nächster Liefertermin</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => (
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
                  <td>{formatDate(o.order_date)}</td>
                  <td>{o.partner}</td>
                  <td>{o.items}</td>
                  <td>
                    <span
                      className={`status-badge ${STATUS_CLASS[o.status] ?? ""}`}
                    >
                      {o.status_label}
                    </span>
                  </td>
                  <td>
                    <MailState order={o} />
                  </td>
                  <td>{o.next_expected ? formatDate(o.next_expected) : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function MailState({ order }: { order: OrderSummary }) {
  if (order.status === "draft")
    return <span className="muted">noch nicht freigegeben</span>;
  if (order.mail_status === "sent")
    return (
      <span className="badge badge--ok">
        per E-Mail versendet {formatDateTime(order.mail_at)}
      </span>
    );
  if (order.mail_status === "error")
    return (
      <span className="badge badge--warn">
        Versandfehler {formatDateTime(order.mail_at)}
      </span>
    );
  return (
    <span className="muted">
      nicht versendet
      {order.pdf_count > 0 ? ` · PDF ${order.pdf_count}× ausgegeben` : ""}
    </span>
  );
}

function OrderView({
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
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [released, setReleased] = useState(false);
  const [to, setTo] = useState("");
  const [dates, setDates] = useState<Record<string, string>>({});
  const send = useSubmit();
  const other = useSubmit();
  const mailText = useMailText("ord-mail", `${PURCHASE}/orders/${id}/mail-draft`);

  const load = useCallback(() => {
    api<OrderDetail>(`${PURCHASE}/orders/${id}`)
      .then((o) => {
        setOrder(o);
        setTo(
          (current) => current || o.current_email || o.supplier_email || "",
        );
        setDates(
          Object.fromEntries(o.lines.map((l) => [l.id, l.expected_date ?? ""])),
        );
      })
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Bestellung konnte nicht geladen werden.",
        ),
      );
  }, [id]);
  useEffect(load, [load]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!order) return <p className="muted">Lade …</p>;

  if (order.status === "draft")
    return (
      <PurchaseDraftEditor
        me={me}
        order={order}
        onChange={(o) => {
          setOrder(o);
          if (o.status !== "draft") {
            setReleased(true);
            setTo(o.current_email || o.supplier_email || "");
            setDates(
              Object.fromEntries(
                o.lines.map((l) => [l.id, l.expected_date ?? ""]),
              ),
            );
          }
        }}
        onBack={onBack}
        onOpen={onOpen}
      />
    );

  const pdfUrl = `/api${PURCHASE}/orders/${order.id}/pdf`;
  const recipient = to.trim();
  const otherAddress = recipient && recipient !== (order.current_email ?? "");

  return (
    <>
      <Section
        id="erp-order"
        title={`Bestellung ${order.order_number}`}
        actions={
          <button type="button" className="link" onClick={onBack}>
            Zurück zur Liste
          </button>
        }
      >
        {released && (
          <p className="success" role="status">
            Bestellung freigegeben. Jetzt drucken oder per E-Mail senden.
          </p>
        )}
        <dl className="facts">
          <dt>Bestelldatum</dt>
          <dd>{formatDate(order.order_date)}</dd>
          <dt>Status</dt>
          <dd>
            <span
              className={`status-badge ${STATUS_CLASS[order.status] ?? ""}`}
            >
              {order.status_label}
            </span>
          </dd>
          <dt>Versand</dt>
          <dd>
            <MailState order={order} />
          </dd>
          <dt>Lieferant</dt>
          <dd className="pre-line">{order.supplier_address}</dd>
          <dt>Lieferadresse</dt>
          <dd className="pre-line">
            {order.delivery_address ??
              "– (unter Einstellungen → Einkauf hinterlegen)"}
          </dd>
          <dt>Zahlungsbedingung</dt>
          <dd>
            {order.payment_terms ?? "– (am Lieferanten nicht hinterlegt)"}
          </dd>
          <dt>Lieferbedingung</dt>
          <dd>
            {order.shipping_terms ?? "– (am Lieferanten nicht hinterlegt)"}
          </dd>
          {order.payment_method && (
            <>
              <dt>Zahlungsart</dt>
              <dd>{order.payment_method}</dd>
            </>
          )}
        </dl>
        <PurchaseFormChoice order={order} onChange={setOrder} />
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Pos.</th>
                <th scope="col">Artikel</th>
                <th scope="col" className="num">
                  bestellt
                </th>
                <th scope="col" className="num">
                  geliefert
                </th>
                <th scope="col" className="num">
                  offen
                </th>
                <th scope="col">Preis</th>
                <th scope="col" className="num">
                  USt.
                </th>
                <th scope="col">erwarteter Liefertermin</th>
              </tr>
            </thead>
            <tbody>
              {order.lines.map((l) => (
                <tr key={l.id}>
                  <td>{l.position}</td>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => onOpen("items", l.item.id)}
                    >
                      {l.item.item_number}
                    </button>{" "}
                    {l.item.name1}
                    {l.supplier_item_number && (
                      <span className="muted">
                        {" "}
                        · Lief.-Art.-Nr. {l.supplier_item_number}
                      </span>
                    )}
                  </td>
                  <td className="num">
                    {fmtNum(l.quantity)} {l.unit}
                  </td>
                  <td className="num">{fmtNum(l.received)}</td>
                  <td className="num">
                    <strong>{fmtNum(l.open)}</strong>
                    {l.cancelled !== "0" && (
                      <span className="muted">
                        {" "}
                        (storniert {fmtNum(l.cancelled)})
                      </span>
                    )}
                  </td>
                  <td>
                    {l.unit_price !== null && l.currency && l.per_quantity
                      ? priceText(
                          {
                            unit_price: l.unit_price,
                            per_quantity: l.per_quantity,
                            currency: l.currency,
                            tax_mode: l.tax_mode ?? "net",
                          },
                          l.unit,
                        )
                      : "–"}
                  </td>
                  <td className="num">{fmtNum(l.tax_rate)} %</td>
                  <td>
                    {order.can_edit_dates && l.open !== "0" ? (
                      <span className="inline-edit">
                        <input
                          type="date"
                          aria-label={`Liefertermin Position ${l.position}`}
                          min={order.order_date}
                          value={dates[l.id] ?? l.expected_date}
                          onChange={(e) =>
                            setDates({ ...dates, [l.id]: e.target.value })
                          }
                        />
                        {dates[l.id] && dates[l.id] !== l.expected_date && (
                          <button
                            type="button"
                            className="small"
                            disabled={other.busy}
                            onClick={() =>
                              void other.run(async () => {
                                setOrder(
                                  await api<OrderDetail>(
                                    `${PURCHASE}/order-lines/${l.id}`,
                                    {
                                      method: "PATCH",
                                      body: { expected_date: dates[l.id] },
                                    },
                                  ),
                                );
                              }, "Liefertermin geändert.")
                            }
                          >
                            Übernehmen
                          </button>
                        )}
                      </span>
                    ) : (
                      formatDate(l.expected_date)
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {other.feedback}
        <div className="button-row">
          {order.can_receive && can(me, "erp.purchase.receive") && (
            <button
              type="button"
              className="primary"
              onClick={() => onOpen("receipts", order.id)}
            >
              Wareneingang erfassen
            </button>
          )}
          {order.can_cancel && (
            <button
              type="button"
              className="danger"
              disabled={other.busy}
              onClick={() => {
                if (
                  !window.confirm(
                    "Die offene Restmenge stornieren? Sie zählt danach nicht mehr als bestellt.",
                  )
                )
                  return;
                void other.run(
                  async () =>
                    setOrder(
                      await api<OrderDetail>(
                        `${PURCHASE}/orders/${order.id}/cancel-remainder`,
                        { method: "POST" },
                      ),
                    ),
                  "Restmenge storniert.",
                );
              }}
            >
              Restmenge stornieren
            </button>
          )}
        </div>
      </Section>

      {order.can_send && (
        <Section id="erp-order-output" title="Ausgabe an den Lieferanten">
          <p className="muted">
            PDF-Ausgabe und E-Mail-Versand werden getrennt protokolliert. Eine
            PDF-Ausgabe gilt nicht als Versand.
          </p>
          <div className="button-row">
            <a
              className="button-link"
              href={pdfUrl}
              target="_blank"
              rel="noopener"
              onClick={() => window.setTimeout(load, 1500)}
            >
              PDF öffnen und drucken
            </a>
          </div>
          <form
            className="form-grid"
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void send.run(async () => {
                try {
                  setOrder(
                    await api<OrderDetail>(
                      `${PURCHASE}/orders/${order.id}/send`,
                      {
                        method: "POST",
                        body: {
                          to: otherAddress ? recipient : null,
                          ...mailText.payload(),
                        },
                      },
                    ),
                  );
                  mailText.reset();
                } finally {
                  load();
                }
              }, "Bestellung per E-Mail versendet.");
            }}
          >
            <label htmlFor="ord-to">
              Empfänger{" "}
              <span className="field-hint">
                aus dem Lieferanten; abweichende Adresse möglich
              </span>
            </label>
            <input
              id="ord-to"
              type="email"
              value={to}
              maxLength={254}
              onChange={(e) => setTo(e.target.value)}
            />
            {mailText.fields}
            <div>
              <button
                type="submit"
                className="primary"
                disabled={send.busy || !recipient || mailText.invalid}
              >
                {order.mail_status === "error"
                  ? "Versand erneut versuchen"
                  : order.mail_status === "sent"
                    ? "Erneut per E-Mail senden"
                    : "Per E-Mail senden"}
              </button>
            </div>
          </form>
          {send.feedback}
        </Section>
      )}

      <Section id="erp-order-log" title="Protokoll der Ausgabe">
        {order.events.length === 0 ? (
          <p className="muted">Noch nicht ausgegeben oder versendet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Zeitpunkt</th>
                  <th scope="col">Art</th>
                  <th scope="col">Ergebnis</th>
                  <th scope="col">Empfänger</th>
                  <th scope="col">von</th>
                </tr>
              </thead>
              <tbody>
                {order.events.map((e, i) => (
                  <tr key={i}>
                    <td>{formatDateTime(e.created_at)}</td>
                    <td>{e.kind === "pdf" ? "PDF-Ausgabe" : "E-Mail"}</td>
                    <td>
                      {e.status === "ok" ? (
                        <span className="badge badge--ok">
                          {e.kind === "pdf" ? "erstellt" : "versendet"}
                        </span>
                      ) : (
                        <span className="badge badge--warn">
                          Fehler: {e.error}
                        </span>
                      )}
                    </td>
                    <td>{e.recipient ?? "–"}</td>
                    <td>{e.created_by ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <ReceiptList me={me} receipts={order.receipts} onChange={load} />
    </>
  );
}

// =================================================================== Wareneingang

const ACCEPT =
  ".pdf,.docx,.xlsx,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png," +
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document," +
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

type PendingPaper = { key: string; file: File; kind: string };

/** Belegart aus dem Dateinamen vorschlagen; änderbar. */
function guessKind(name: string, first: boolean): string {
  const n = name.toLowerCase();
  if (/zoll|customs|atlas|eur\.?1/.test(n)) return "customs";
  if (/rechnung|invoice/.test(n)) return "invoice";
  if (/zertifikat|zeugnis|certificate|analys/.test(n)) return "certificate";
  if (/liefers|lieferschein|delivery|ls[-_ ]/.test(n)) return "delivery_note";
  return first ? "delivery_note" : "other";
}

/** Papiere nacheinander hochladen; gibt die Fehlermeldungen je Datei zurück. */
async function uploadPapers(
  receiptId: string,
  papers: PendingPaper[],
): Promise<string[]> {
  const errors: string[] = [];
  for (const paper of papers) {
    const form = new FormData();
    form.append("file", paper.file);
    form.append("kind", paper.kind);
    try {
      await api(`${PURCHASE}/receipts/${receiptId}/documents`, {
        method: "POST",
        form,
      });
    } catch (e) {
      errors.push(
        `„${paper.file.name}“: ${e instanceof ApiError ? e.message : "nicht hochgeladen"}`,
      );
    }
  }
  return errors;
}

/**
 * Mehrere Lieferpapiere auswählen (Lieferschein, Zollpapier, Zeugnis …) – je Datei mit Belegart.
 * Wie die Anhänge im Doku-Modul: PDF, DOCX, XLSX, JPG oder PNG, geprüft im Server.
 */
function PaperPicker({
  id,
  papers,
  onChange,
  disabled,
}: {
  id: string;
  papers: PendingPaper[];
  onChange: (papers: PendingPaper[]) => void;
  disabled?: boolean;
}) {
  const add = (files: FileList | null) => {
    if (!files) return;
    const added = Array.from(files).map((file, i) => ({
      key: `${Date.now()}-${i}-${file.name}`,
      file,
      kind: guessKind(file.name, papers.length === 0 && i === 0),
    }));
    onChange([...papers, ...added]);
  };
  return (
    <fieldset className="paper-picker" disabled={disabled}>
      <legend>Lieferpapiere</legend>
      {papers.length > 0 && (
        <ul className="paper-list">
          {papers.map((p) => (
            <li key={p.key}>
              <span className="paper-name">
                {p.file.name}{" "}
                <span className="muted">· {formatBytes(p.file.size)}</span>
              </span>
              <select
                aria-label={`Belegart für ${p.file.name}`}
                value={p.kind}
                onChange={(e) =>
                  onChange(
                    papers.map((x) =>
                      x.key === p.key ? { ...x, kind: e.target.value } : x,
                    ),
                  )
                }
              >
                {Object.entries(RECEIPT_DOCUMENT_KINDS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="small"
                aria-label={`${p.file.name} entfernen`}
                onClick={() => onChange(papers.filter((x) => x.key !== p.key))}
              >
                Entfernen
              </button>
            </li>
          ))}
        </ul>
      )}
      <label htmlFor={id}>
        Dateien hinzufügen{" "}
        <span className="field-hint">
          mehrere möglich – PDF, Word (DOCX), Excel (XLSX), JPG oder PNG
        </span>
      </label>
      <input
        id={id}
        type="file"
        multiple
        accept={ACCEPT}
        onChange={(e) => {
          add(e.target.files);
          e.target.value = "";
        }}
      />
    </fieldset>
  );
}

function ReceiptList({
  me,
  receipts,
  onChange,
}: {
  me: Me;
  receipts: GoodsReceipt[];
  onChange: () => void;
}) {
  const upload = useSubmit();
  const reverse = useSubmit();
  const mayUpload = can(me, "erp.purchase.receive");
  const [pending, setPending] = useState<Record<string, PendingPaper[]>>({});
  if (receipts.length === 0) {
    return (
      <Section id="erp-receipts" title="Wareneingänge">
        <p className="muted">Noch kein Wareneingang zu dieser Bestellung.</p>
      </Section>
    );
  }
  const send = (receipt: GoodsReceipt) => {
    const papers = pending[receipt.id] ?? [];
    if (papers.length === 0) return;
    void upload.run(
      async () => {
        const errors = await uploadPapers(receipt.id, papers);
        setPending((p) => ({ ...p, [receipt.id]: [] }));
        onChange();
        if (errors.length)
          throw new ApiError(422, `Nicht abgelegt: ${errors.join(" · ")}`);
      },
      papers.length === 1
        ? "Beleg abgelegt."
        : `${papers.length} Belege abgelegt.`,
    );
  };
  return (
    <Section id="erp-receipts" title="Wareneingänge">
      {upload.feedback}
      {reverse.feedback}
      {receipts.map((r) => (
        <article
          key={r.id}
          className={`receipt-card${r.reversed_at ? " row-muted" : ""}`}
          aria-labelledby={`rc-${r.id}`}
        >
          <h3 id={`rc-${r.id}`}>
            {r.receipt_number} · Lieferschein {r.delivery_note}
            {r.reversed_at && (
              <span className="badge badge--warn">
                {" "}
                storniert {formatDateTime(r.reversed_at)}
              </span>
            )}
          </h3>
          <p className="muted">
            Lieferdatum {formatDate(r.delivery_date)} · gebucht{" "}
            {formatDateTime(r.posted_at)} von {r.posted_by ?? "–"} · Lagerbeleg{" "}
            {r.movement_number}
          </p>
          <ul className="plain-list">
            {r.lines.map((l, i) => (
              <li key={i}>
                Pos. {l.position} {l.item_number}: {fmtNum(l.quantity)} {l.unit}{" "}
                → {l.warehouse} / {l.bin}
              </li>
            ))}
          </ul>
          <h4>Lieferpapiere</h4>
          {r.documents.length === 0 ? (
            <p className="muted">Noch keine Lieferpapiere abgelegt.</p>
          ) : (
            <ul className="plain-list">
              {r.documents.map((d) => (
                <li key={d.id}>
                  <strong>{d.kind_label}:</strong>{" "}
                  <a
                    href={`/api${PURCHASE}/receipts/${r.id}/documents/${d.id}`}
                  >
                    {d.filename}
                  </a>{" "}
                  <span className="muted">
                    · {formatBytes(d.size_bytes)} ·{" "}
                    {formatDateTime(d.uploaded_at)}{" "}
                    {d.uploaded_by ? `von ${d.uploaded_by}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="button-row">
            {mayUpload && !r.reversed_at && (
              <div className="paper-upload">
                <PaperPicker
                  id={`rc-file-${r.id}`}
                  papers={pending[r.id] ?? []}
                  disabled={upload.busy}
                  onChange={(papers) =>
                    setPending((p) => ({ ...p, [r.id]: papers }))
                  }
                />
                {(pending[r.id]?.length ?? 0) > 0 && (
                  <button
                    type="button"
                    className="primary"
                    disabled={upload.busy}
                    onClick={() => send(r)}
                  >
                    {pending[r.id].length === 1
                      ? "Papier hochladen"
                      : `${pending[r.id].length} Papiere hochladen`}
                  </button>
                )}
              </div>
            )}
            {r.can_reverse && (
              <button
                type="button"
                className="danger"
                disabled={reverse.busy}
                onClick={() => {
                  if (
                    !window.confirm(
                      `Wareneingang ${r.receipt_number} stornieren? Der Bestand wird zurückgebucht, die Menge ist wieder offen.`,
                    )
                  )
                    return;
                  void reverse.run(async () => {
                    await api(`${PURCHASE}/receipts/${r.id}/reverse`, {
                      method: "POST",
                    });
                    onChange();
                  }, "Wareneingang storniert.");
                }}
              >
                Wareneingang stornieren
              </button>
            )}
          </div>
        </article>
      ))}
    </Section>
  );
}

type BatchInput = {
  key: string;
  supplier: string;
  packages: string;
  perPackage: string;
  quantity: string;
  origin: string;
  bestBefore: string;
  number: string;
};
type LineInput = { quantity: string; bin_id: string; batches?: BatchInput[] };

let batchSeq = 0;
const blankBatch = (perPackage = ""): BatchInput => ({
  key: `b${++batchSeq}`,
  supplier: "",
  packages: "",
  perPackage,
  quantity: "",
  origin: "",
  bestBefore: "",
  number: "",
});
/** Menge einer Charge: Gebinde × Menge je Gebinde oder direkt eingegeben (CH-WE-003) */
function batchQty(b: BatchInput): number {
  const packages = Number(toNum(b.packages) ?? NaN);
  const per = Number(toNum(b.perPackage) ?? NaN);
  if (b.packages.trim() && b.perPackage.trim()) return packages * per;
  return Number(toNum(b.quantity) ?? NaN);
}
const round6 = (value: number) => Math.round(value * 1e6) / 1e6;

/**
 * Wareneingang (EK-008/EK-009): offene Bestellung wählen, je Position bestellt / gebucht / offen sehen,
 * Lieferdatum, Lieferscheinnummer und eingegangene Menge erfassen. Teillieferungen möglich,
 * Mehrmengen werden abgewiesen. Danach Lieferschein und Begleitpapiere ablegen.
 */
export function Receipts({
  me,
  initial,
  onOpen,
}: {
  me: Me;
  initial?: string;
  onOpen: Open;
}) {
  const [orders, setOrders] = useState<OrderSummary[] | null>(null);
  const [orderId, setOrderId] = useState<string>(
    initial && /^[0-9a-f-]{36}$/i.test(initial) ? initial : "",
  );
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [deliveryDate, setDeliveryDate] = useState(today());
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Record<string, LineInput>>({});
  const [key, setKey] = useState(newKey);
  const [done, setDone] = useState<GoodsReceipt | null>(null);
  const [papers, setPapers] = useState<PendingPaper[]>([]);
  const [paperErrors, setPaperErrors] = useState<string[]>([]);
  const [paperCount, setPaperCount] = useState(0);
  const post = useSubmit();

  useEffect(() => {
    api<OrderSummary[]>(`${PURCHASE}/orders?state=open`)
      .then((list) =>
        setOrders(
          Array.isArray(list) ? list.filter((o) => o.status !== "draft") : [],
        ),
      )
      .catch(() => setOrders([]));
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) =>
        setWarehouses(
          Array.isArray(list) ? list.filter((w) => w.is_active) : [],
        ),
      )
      .catch(() => {});
  }, []);

  const bins = useMemo(
    () =>
      warehouses.flatMap((w) =>
        w.bins
          .filter((b) => b.is_active)
          .map((b) => ({
            id: b.id,
            label: `${w.code} ${w.name} / ${b.code}`,
            kind: w.kind,
            isDefault: b.is_default,
          })),
      ),
    [warehouses],
  );
  const defaultBin = useMemo(() => {
    const receiving =
      bins.find((b) => b.kind === "receiving" && b.isDefault) ??
      bins.find((b) => b.kind === "normal" && b.isDefault);
    return (receiving ?? bins[0])?.id ?? "";
  }, [bins]);

  const loadOrder = useCallback(
    (id: string) => {
      if (!id) {
        setOrder(null);
        return;
      }
      api<OrderDetail>(`${PURCHASE}/orders/${id}`)
        .then(async (o) => {
          setOrder(o);
          // Vorschlag je Position: der sichtbare Lagerplatz mit dem meisten verfügbaren Bestand
          const suggested: Record<string, string> = {};
          await Promise.all(
            o.lines.map(async (l) => {
              const rows = await api<BinStock[]>(
                `${ERP}/stock/items/${l.item.id}`,
              ).catch(() => [] as BinStock[]);
              const usable = (Array.isArray(rows) ? rows : [])
                .filter(
                  (r) =>
                    r.kind !== "quarantine" &&
                    r.kind !== "scrap" &&
                    bins.some((b) => b.id === r.bin_id),
                )
                .sort((a, b) => Number(b.quantity) - Number(a.quantity));
              if (usable[0]) suggested[l.id] = usable[0].bin_id;
            }),
          );
          setLines((current) =>
            Object.fromEntries(
              o.lines.map((l) => [
                l.id,
                {
                  quantity: current[l.id]?.quantity ?? "",
                  bin_id:
                    current[l.id]?.bin_id || suggested[l.id] || defaultBin,
                  batches: l.item.lot_managed
                    ? (current[l.id]?.batches ?? [
                        blankBatch(numInput(l.item.pack_quantity ?? null)),
                      ])
                    : undefined,
                },
              ]),
            ),
          );
        })
        .catch(() => setOrder(null));
    },
    [defaultBin, bins],
  );
  useEffect(() => loadOrder(orderId), [orderId, loadOrder]);

  /** Menge je Position: bei Chargen die Summe der Chargen */
  const lineQty = (id: string): string => {
    const input = lines[id];
    if (!input?.batches) return input?.quantity ?? "";
    const used = input.batches.filter(
      (b) => b.packages.trim() || b.quantity.trim(),
    );
    if (used.length === 0) return "";
    const sum = used.reduce((total, b) => total + batchQty(b), 0);
    return Number.isFinite(sum) ? String(round6(sum)) : "x";
  };
  const problems: Record<string, string> = {};
  for (const l of order?.lines ?? []) {
    const raw = lineQty(l.id);
    if (!raw.trim()) continue;
    const batchesHere =
      lines[l.id]?.batches?.filter(
        (b) => b.packages.trim() || b.quantity.trim(),
      ) ?? [];
    if (
      l.item.lot_managed &&
      batchesHere.some((b) => !Number.isFinite(batchQty(b)) || batchQty(b) <= 0)
    ) {
      problems[l.id] =
        "Je Charge Menge oder Gebinde × Menge je Gebinde angeben.";
      continue;
    }
    if (
      l.item.lot_managed &&
      l.item.batch_numbering === "manual" &&
      batchesHere.some((b) => !b.number.trim())
    ) {
      problems[l.id] =
        "Bitte je Charge die Chargennummer eintragen (Vergabe von Hand).";
      continue;
    }
    const value = Number(toNum(raw));
    if (!Number.isFinite(value) || value <= 0)
      problems[l.id] = "Bitte eine Menge größer als 0 eingeben.";
    else if (value > Number(l.open))
      problems[l.id] =
        `Mehrmenge: offen sind nur ${fmtNum(l.open)} ${l.unit}. Mehrmengen können in dieser Version nicht gebucht werden.`;
    else if (!lines[l.id]?.bin_id)
      problems[l.id] = "Bitte einen Lagerplatz wählen.";
  }
  const entered = (order?.lines ?? []).filter(
    (l) => lineQty(l.id).trim() !== "",
  );
  const invalid =
    entered.length === 0 || Object.keys(problems).length > 0 || !note.trim();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!order || invalid) return;
    void post.run(async () => {
      const receipt = await api<GoodsReceipt>(
        `${PURCHASE}/orders/${order.id}/receipts`,
        {
          method: "POST",
          body: {
            delivery_date: deliveryDate,
            delivery_note: note.trim(),
            idempotency_key: key,
            lines: entered.map((l) =>
              l.item.lot_managed
                ? {
                    order_line_id: l.id,
                    bin_id: lines[l.id].bin_id,
                    batches: (lines[l.id].batches ?? [])
                      .filter((b) => b.packages.trim() || b.quantity.trim())
                      .map((b) => {
                        const packs = b.packages.trim() && b.perPackage.trim();
                        return {
                          supplier_batch_number: b.supplier.trim() || null,
                          batch_number: b.number.trim() || null,
                          origin_country: b.origin.trim() || null,
                          best_before: b.bestBefore || null,
                          packages: packs ? Number(b.packages) : null,
                          per_package: packs ? toNum(b.perPackage) : null,
                          quantity: packs ? null : toNum(b.quantity),
                        };
                      }),
                  }
                : {
                    order_line_id: l.id,
                    quantity: toNum(lines[l.id].quantity),
                    bin_id: lines[l.id].bin_id,
                  },
            ),
          },
        },
      );
      setDone(receipt);
      setKey(newKey());
      setNote("");
      setLines({});
      // Lieferpapiere direkt an diesen Wareneingang hängen
      const failed = papers.length
        ? await uploadPapers(receipt.id, papers)
        : [];
      setPaperErrors(failed);
      setPaperCount(papers.length - failed.length);
      setPapers([]);
      loadOrder(order.id);
      api<OrderSummary[]>(`${PURCHASE}/orders?state=open`)
        .then((list) =>
          setOrders(
            Array.isArray(list) ? list.filter((o) => o.status !== "draft") : [],
          ),
        )
        .catch(() => {});
    }, "Wareneingang gebucht.");
  };

  return (
    <>
      <Section id="erp-receipt" title="Wareneingang zu einer Bestellung">
        <form className="form-grid" onSubmit={submit}>
          <label htmlFor="we-order">Offene Bestellung</label>
          <select
            id="we-order"
            value={orderId}
            onChange={(e) => {
              setDone(null);
              setLines({});
              setOrderId(e.target.value);
            }}
          >
            <option value="">– bitte wählen –</option>
            {orderId && order && !orders?.some((o) => o.id === orderId) && (
              <option value={orderId}>
                {order.order_number} (nicht mehr offen)
              </option>
            )}
            {orders?.map((o) => (
              <option key={o.id} value={o.id}>
                {o.order_number} · {o.partner} · {o.items}
              </option>
            ))}
          </select>
          {orders && orders.length === 0 && (
            <p className="muted">Zurzeit gibt es keine offenen Bestellungen.</p>
          )}
          {order && (
            <>
              <p className="muted">
                <span
                  className={`status-badge ${STATUS_CLASS[order.status] ?? ""}`}
                >
                  {order.status_label}
                </span>{" "}
                · bestellt am {formatDate(order.order_date)} bei {order.partner}{" "}
                ·{" "}
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("orders", order.id)}
                >
                  Bestellung öffnen
                </button>
              </p>
              <label htmlFor="we-date">Lieferdatum</label>
              <input
                id="we-date"
                type="date"
                required
                max={today()}
                value={deliveryDate}
                onChange={(e) => setDeliveryDate(e.target.value)}
              />
              <label htmlFor="we-note">Lieferscheinnummer</label>
              <input
                id="we-note"
                required
                maxLength={50}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <div className="table-wrap form-grid-wide">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Pos.</th>
                      <th scope="col">Artikel</th>
                      <th scope="col" className="num">
                        bestellt
                      </th>
                      <th scope="col" className="num">
                        bereits gebucht
                      </th>
                      <th scope="col" className="num">
                        offen
                      </th>
                      <th scope="col">eingegangen</th>
                      <th scope="col">Lagerplatz</th>
                    </tr>
                  </thead>
                  <tbody>
                    {order.lines.map((l) => {
                      const input = lines[l.id] ?? {
                        quantity: "",
                        bin_id: defaultBin,
                      };
                      const closed = l.open === "0";
                      return (
                        <Fragment key={l.id}>
                          <tr className={closed ? "row-muted" : ""}>
                            <td>{l.position}</td>
                            <td>
                              {l.item.item_number} {l.item.name1}
                            </td>
                            <td className="num">
                              {fmtNum(l.quantity)} {l.unit}
                            </td>
                            <td className="num">{fmtNum(l.received)}</td>
                            <td className="num">
                              <strong>{fmtNum(l.open)}</strong>
                            </td>
                            <td className="qty-cell">
                              <input
                                className="qty-input"
                                aria-label={`Eingegangene Menge Position ${l.position}`}
                                inputMode="decimal"
                                disabled={closed || !order.can_receive}
                                readOnly={!!input.batches}
                                title={
                                  input.batches
                                    ? "Summe der Chargen"
                                    : undefined
                                }
                                value={
                                  input.batches ? lineQty(l.id) : input.quantity
                                }
                                aria-invalid={!!problems[l.id]}
                                aria-describedby={
                                  problems[l.id] ? `we-err-${l.id}` : undefined
                                }
                                onChange={(e) =>
                                  setLines({
                                    ...lines,
                                    [l.id]: {
                                      ...input,
                                      quantity: e.target.value,
                                    },
                                  })
                                }
                              />{" "}
                              {l.unit}
                              {problems[l.id] && (
                                <p
                                  id={`we-err-${l.id}`}
                                  className="error"
                                  role="alert"
                                >
                                  {problems[l.id]}
                                </p>
                              )}
                            </td>
                            <td>
                              <select
                                aria-label={`Lagerplatz Position ${l.position}`}
                                disabled={closed || !order.can_receive}
                                value={input.bin_id}
                                onChange={(e) =>
                                  setLines({
                                    ...lines,
                                    [l.id]: {
                                      ...input,
                                      bin_id: e.target.value,
                                    },
                                  })
                                }
                              >
                                <option value="">– wählen –</option>
                                {bins.map((b) => (
                                  <option key={b.id} value={b.id}>
                                    {b.label}
                                  </option>
                                ))}
                              </select>
                            </td>
                          </tr>
                          {input.batches && !closed && order.can_receive && (
                            <tr className="batch-row">
                              <td />
                              <td colSpan={6}>
                                <BatchEntries
                                  position={l.position}
                                  unit={l.unit}
                                  manualNumber={
                                    l.item.batch_numbering === "manual"
                                  }
                                  bestBeforeRequired={
                                    !!l.item.best_before_required
                                  }
                                  rows={input.batches}
                                  onChange={(rows) =>
                                    setLines({
                                      ...lines,
                                      [l.id]: { ...input, batches: rows },
                                    })
                                  }
                                  onAdd={() =>
                                    setLines({
                                      ...lines,
                                      [l.id]: {
                                        ...input,
                                        batches: [
                                          ...(input.batches ?? []),
                                          blankBatch(
                                            numInput(
                                              l.item.pack_quantity ?? null,
                                            ),
                                          ),
                                        ],
                                      },
                                    })
                                  }
                                />
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {order.can_receive && (
                <PaperPicker
                  id="we-papers"
                  papers={papers}
                  onChange={setPapers}
                  disabled={post.busy}
                />
              )}
              {order.can_receive ? (
                <div>
                  <button
                    type="submit"
                    className="primary"
                    disabled={post.busy || invalid}
                  >
                    Wareneingang buchen
                  </button>
                </div>
              ) : (
                <p className="muted">
                  Diese Bestellung ist vollständig geliefert oder abgeschlossen.
                </p>
              )}
            </>
          )}
        </form>
        {post.feedback}
        {done &&
          Array.isArray(done.lines) &&
          done.lines.some((x) => x.batch_id) && (
            <ReceiptBatches me={me} receipt={done} />
          )}
        {done && (
          <p className="success" role="status">
            Gebucht: <strong>{done.receipt_number}</strong> (Lagerbeleg{" "}
            {done.movement_number}).
            {paperCount > 0
              ? ` ${paperCount === 1 ? "1 Lieferpapier" : `${paperCount} Lieferpapiere`} abgelegt.`
              : paperErrors.length === 0 &&
                " Lieferpapiere können Sie unten am Wareneingang ergänzen."}
          </p>
        )}
        {paperErrors.length > 0 && (
          <div className="error" role="alert">
            <p>
              Der Wareneingang ist gebucht, aber nicht alle Lieferpapiere wurden
              abgelegt – bitte unten am Wareneingang erneut hochladen:
            </p>
            <ul>
              {paperErrors.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </div>
        )}
      </Section>
      {order && (
        <ReceiptList
          me={me}
          receipts={[...order.receipts].reverse()}
          onChange={() => loadOrder(order.id)}
        />
      )}
    </>
  );
}

// =================================================================== Einstellungen

/** Einstellungen Einkauf: Lieferadresse auf Bestellungen. */
export function PurchaseSettings() {
  const [address, setAddress] = useState<string | null>(null);
  const [targetBin, setTargetBin] = useState("");
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const save = useSubmit();
  type Settings = {
    delivery_address: string | null;
    release_target_bin_id: string | null;
  };
  useEffect(() => {
    api<Settings>(`${PURCHASE}/settings`)
      .then((s) => {
        setAddress(s.delivery_address ?? "");
        setTargetBin(s.release_target_bin_id ?? "");
      })
      .catch(() => setAddress(""));
    api<Warehouse[]>(`${ERP}/warehouses`)
      .then((list) => setWarehouses(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  return (
    <Section id="erp-purchase-settings" title="Einkauf">
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void save.run(async () => {
            const s = await api<Settings>(`${PURCHASE}/settings`, {
              method: "PUT",
              body: {
                delivery_address: address,
                release_target_bin_id: targetBin || null,
              },
            });
            setAddress(s.delivery_address ?? "");
            setTargetBin(s.release_target_bin_id ?? "");
          }, "Gespeichert.");
        }}
      >
        <label htmlFor="ps-address">
          Lieferadresse{" "}
          <span className="field-hint">
            erscheint auf jeder neuen Bestellung; bestehende Bestellungen
            bleiben unverändert
          </span>
        </label>
        <textarea
          id="ps-address"
          rows={5}
          maxLength={500}
          value={address ?? ""}
          onChange={(e) => setAddress(e.target.value)}
        />
        <label htmlFor="ps-target">
          Nach der Prüfung umbuchen nach{" "}
          <span className="field-hint">
            Gibt jemand geprüfte Chargen frei, bucht VAMIREO ihren Bestand aus
            Wareneingangslagern hierher (z. B. Rohmateriallager). Leer = keine
            Umbuchung.
          </span>
        </label>
        <select
          id="ps-target"
          value={targetBin}
          onChange={(e) => setTargetBin(e.target.value)}
        >
          <option value="">– keine Umbuchung –</option>
          {warehouses
            .filter(
              (w) =>
                w.is_active &&
                !["receiving", "quarantine", "scrap"].includes(w.kind),
            )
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
        <div>
          <button
            type="submit"
            className="primary"
            disabled={save.busy || address === null}
          >
            Speichern
          </button>
        </div>
      </form>
      {save.feedback}
    </Section>
  );
}

/** Chargen einer Wareneingangsposition (CH-WE-001 … 004): mehrere Chargen, Gebinde × Menge. */
function BatchEntries({
  position,
  unit,
  manualNumber,
  bestBeforeRequired,
  rows,
  onChange,
  onAdd,
}: {
  position: number;
  unit: string;
  manualNumber: boolean;
  bestBeforeRequired: boolean;
  rows: BatchInput[];
  onChange: (rows: BatchInput[]) => void;
  onAdd: () => void;
}) {
  const set = (key: string, patch: Partial<BatchInput>) =>
    onChange(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  return (
    <div className="batch-entries">
      <p className="field-hint">
        Chargenpflichtig: je Charge eine Zeile – die Menge ergibt sich aus
        Gebinde × Menge je Gebinde oder wird direkt eingetragen. Die interne
        Chargennummer{" "}
        {manualNumber ? "tragen Sie selbst ein." : "vergibt VAMIREO."}
      </p>
      {rows.map((r, i) => {
        const label = `Pos. ${position} Charge ${i + 1}`;
        const packs = r.packages.trim() && r.perPackage.trim();
        const qty = batchQty(r);
        return (
          <fieldset key={r.key} className="batch-entry">
            <legend>Charge {i + 1}</legend>
            {manualNumber && (
              <label>
                Chargennummer
                <input
                  aria-label={`Chargennummer ${label}`}
                  maxLength={40}
                  value={r.number}
                  onChange={(e) => set(r.key, { number: e.target.value })}
                />
              </label>
            )}
            <label>
              Lieferantencharge
              <input
                aria-label={`Lieferantencharge ${label}`}
                maxLength={60}
                value={r.supplier}
                onChange={(e) => set(r.key, { supplier: e.target.value })}
              />
            </label>
            <label>
              Gebinde
              <input
                aria-label={`Anzahl Gebinde ${label}`}
                className="qty-input"
                inputMode="numeric"
                value={r.packages}
                onChange={(e) =>
                  set(r.key, {
                    packages: e.target.value.replace(/[^0-9]/g, ""),
                  })
                }
              />
            </label>
            <label>
              je Gebinde ({unit})
              <input
                aria-label={`Menge je Gebinde ${label}`}
                className="qty-input"
                inputMode="decimal"
                value={r.perPackage}
                onChange={(e) => set(r.key, { perPackage: e.target.value })}
              />
            </label>
            <label>
              Menge ({unit})
              <input
                aria-label={`Menge ${label}`}
                className="qty-input"
                inputMode="decimal"
                readOnly={!!packs}
                value={
                  packs
                    ? Number.isFinite(qty)
                      ? numInput(String(round6(qty)))
                      : ""
                    : r.quantity
                }
                onChange={(e) => set(r.key, { quantity: e.target.value })}
              />
            </label>
            <label>
              Ursprungsland
              <input
                aria-label={`Ursprungsland ${label}`}
                maxLength={60}
                value={r.origin}
                onChange={(e) => set(r.key, { origin: e.target.value })}
              />
            </label>
            <label>
              MHD{bestBeforeRequired ? " (Pflicht)" : ""}
              <input
                aria-label={`MHD ${label}`}
                type="date"
                value={r.bestBefore}
                onChange={(e) => set(r.key, { bestBefore: e.target.value })}
              />
            </label>
            {rows.length > 1 && (
              <button
                type="button"
                className="small"
                aria-label={`${label} entfernen`}
                onClick={() => onChange(rows.filter((x) => x.key !== r.key))}
              >
                ✕
              </button>
            )}
          </fieldset>
        );
      })}
      <button type="button" className="small" onClick={onAdd}>
        + weitere Charge
      </button>
    </div>
  );
}

/** Nach dem Wareneingang: vergebene Chargen, Prüfung/Freigabe und Etiketten (Nr. 55, CH-ETI-002). */
function ReceiptBatches({ me, receipt }: { me: Me; receipt: GoodsReceipt }) {
  const rows = receipt.lines.filter((x) => x.batch_id);
  const [released, setReleased] = useState<string[]>([]);
  const [moved, setMoved] = useState<string[]>([]);
  const release = useSubmit();
  const waiting = rows.filter(
    (x) =>
      x.quality_status === "quarantine" &&
      !released.includes(x.batch_number ?? ""),
  );
  const labelHref = `/api${ERP}/labels/batches.pdf?${rows.map((x) => `batches=${x.batch_id}:1`).join("&")}`;
  return (
    <div className="receipt-batches" role="status">
      <h3>Vergebene Chargen</h3>
      <ul className="plain-list">
        {rows.map((x) => (
          <li key={x.batch_id ?? ""}>
            Pos. {x.position} {x.item_number}: <strong>{x.batch_number}</strong>
            {x.supplier_batch_number &&
              ` (Lieferant ${x.supplier_batch_number})`}{" "}
            – {fmtNum(x.quantity)} {x.unit}
            {" · "}
            {released.includes(x.batch_number ?? "") ||
            x.quality_status === "released"
              ? "freigegeben"
              : "in Quarantäne bis zur Prüfung"}
          </li>
        ))}
      </ul>
      {release.feedback}
      {moved.length > 0 && (
        <p className="field-hint">
          Ins Rohmateriallager umgebucht: {moved.join(", ")}
        </p>
      )}
      <div className="button-row">
        {waiting.length > 0 && can(me, "erp.batches.release") && (
          <button
            type="button"
            className="primary"
            disabled={release.busy}
            onClick={() =>
              void release.run(async () => {
                const out = await api<{ released: string[]; moved?: string[] }>(
                  `${ERP}/batches/release`,
                  {
                    method: "POST",
                    body: { batch_ids: waiting.map((x) => x.batch_id) },
                  },
                );
                setReleased(out.released);
                setMoved(out.moved ?? []);
              }, "Wareneingang geprüft – Chargen freigegeben.")
            }
          >
            Geprüft – Chargen freigeben
          </button>
        )}
        <a
          className="button-link"
          href={labelHref}
          target="_blank"
          rel="noopener"
        >
          Chargenetiketten (PDF)
        </a>
      </div>
    </div>
  );
}
