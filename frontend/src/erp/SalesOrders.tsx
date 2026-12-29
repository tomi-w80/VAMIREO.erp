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
import { invoiceLabel } from "./Invoices";
import {
  LinesTable,
  linesBody,
  MailPanel,
  money,
  TextField,
  toLineState,
  LaborSelect,
  LaborTotals,
  TotalsBlock,
  type LineState,
  type Open,
} from "./SalesLines";
import { FormInfo, FormSelect } from "./Forms";
import {
  ERP,
  numInput,
  SALES,
  toNum,
  type Partner,
  type PartnerAddress,
  type PartnerContact,
  type QuoteCalc,
  type QuoteLine,
  type DeliveryDetail,
  type SalesOrderDetail,
  type SalesOrderSummary,
  type TaxRate,
  type TextTemplate,
} from "./types";

const STATUS_CLASS: Record<string, string> = {
  draft: "status-badge--draft",
  changing: "status-badge--follow",
  confirmed: "status-badge--final",
  partial: "status-badge--follow",
  delivered: "status-badge--final",
  cancelled: "status-badge--corrected",
};

// =================================================================== Liste

/** Kundenaufträge (0.29.0): Liste mit Status, Suche und „Neuer Auftrag“. */
export function SalesOrders({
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
  const [state, setState] = useState("open");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<SalesOrderSummary[] | null>(null);
  const [creating, setCreating] = useState(false);
  const mayEdit = can(me, "erp.sales.orders");

  const load = useCallback(() => {
    const params = new URLSearchParams({ status: state });
    if (q.trim()) params.set("q", q.trim());
    api<SalesOrderSummary[]>(`${SALES}/orders?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <OrderEditor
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
    <Section
      id="erp-sales-orders"
      title="Aufträge"
      actions={
        mayEdit ? (
          <button
            type="button"
            className="primary"
            onClick={() => setCreating(!creating)}
            aria-expanded={creating}
          >
            + Neuer Auftrag
          </button>
        ) : undefined
      }
    >
      {creating && (
        <NewOrder
          onCreated={(id) => setSelected(id)}
          onCancel={() => setCreating(false)}
        />
      )}
      <p className="muted">
        Aufträge aus einem Angebot übernehmen Sie im Angebot mit „In Auftrag
        übernehmen“.
      </p>
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="so-q" className="sr-only">
          Suche
        </label>
        <input
          id="so-q"
          type="search"
          placeholder="Auftrag, Kunde, Ihre Bestellung, Angebot"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="so-state" className="sr-only">
          Status
        </label>
        <select
          id="so-state"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="open">Offene (Entwurf und bestätigt)</option>
          <option value="draft">Entwürfe und in Änderung</option>
          <option value="confirmed">Bestätigt</option>
          <option value="cancelled">Storniert</option>
          <option value="all">Alle</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Aufträge für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Auftrag</th>
                <th scope="col">Datum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Ihre Bestellung</th>
                <th scope="col">Liefertermin</th>
                <th scope="col">Status</th>
                <th scope="col" className="num">
                  Netto
                </th>
                <th scope="col" className="num">
                  Brutto
                </th>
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
                      {r.order_number}
                    </button>
                    {r.quote_number && (
                      <span className="field-hint block">
                        aus {r.quote_number}
                      </span>
                    )}
                  </td>
                  <td>{formatDate(r.order_date)}</td>
                  <td>{r.partner}</td>
                  <td>{r.customer_order_ref ?? "–"}</td>
                  <td>{formatDate(r.requested_date)}</td>
                  <td>
                    <span
                      className={`status-badge ${STATUS_CLASS[r.status] ?? ""}`}
                    >
                      {r.status_label}
                    </span>
                    {r.revision > 1 && (
                      <span className="field-hint block">
                        {r.revision}. Fassung
                      </span>
                    )}
                  </td>
                  <td className="num">{money(r.net_total)}</td>
                  <td className="num">{money(r.gross_total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function NewOrder({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [partner, setPartner] = useState("");
  const create = useSubmit();
  useEffect(() => {
    api<Partner[]>(`${ERP}/partners?kind=customer`)
      .then((list) => setCustomers(Array.isArray(list) ? list : []))
      .catch(() => setCustomers([]));
  }, []);
  return (
    <form
      className="form-grid new-quote"
      onSubmit={(e) => {
        e.preventDefault();
        void create.run(async () => {
          const order = await api<SalesOrderDetail>(`${SALES}/orders`, {
            method: "POST",
            body: { partner_id: partner },
          });
          onCreated(order.id);
        }, "Auftrag angelegt.");
      }}
    >
      <label htmlFor="no-partner">Kunde</label>
      <select
        id="no-partner"
        required
        value={partner}
        onChange={(e) => setPartner(e.target.value)}
      >
        <option value="">– bitte wählen –</option>
        {customers.map((c) => (
          <option key={c.id} value={c.id}>
            {c.partner_number} {c.name}
            {c.city ? ` · ${c.city}` : ""}
          </option>
        ))}
      </select>
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || !partner}
        >
          Auftrag ohne Angebot anlegen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

// =================================================================== Editor

type HeadState = {
  partner_id: string;
  contact_id: string;
  form_id: string;
  order_date: string;
  requested_date: string;
  customer_order_ref: string;
  delivery_address_id: string;
  price_mode: "net" | "gross";
  header_text: string;
  footer_text: string;
  discount_percent: string;
  discount_amount: string;
  labor_template_id: string;
  note: string;
};

function toHeadState(o: SalesOrderDetail): HeadState {
  return {
    partner_id: o.partner_id,
    contact_id: o.contact_id ?? "",
    form_id: o.form_id ?? "",
    order_date: o.order_date,
    requested_date: o.requested_date ?? "",
    customer_order_ref: o.customer_order_ref ?? "",
    delivery_address_id: o.delivery_address_id ?? "",
    price_mode: o.price_mode,
    header_text: o.header_text ?? "",
    footer_text: o.footer_text ?? "",
    discount_percent: numInput(o.discount_percent),
    discount_amount: numInput(o.discount_amount),
    labor_template_id: o.labor_template_id ?? "",
    note: o.note ?? "",
  };
}

function toBody(head: HeadState, lines: LineState[]) {
  const opt = (v: string) => (v.trim() ? v.trim() : null);
  return {
    partner_id: head.partner_id,
    contact_id: head.contact_id || null,
    form_id: head.form_id || null,
    order_date: head.order_date,
    requested_date: head.requested_date || null,
    customer_order_ref: opt(head.customer_order_ref),
    delivery_address_id: head.delivery_address_id || null,
    price_mode: head.price_mode,
    header_text: opt(head.header_text),
    footer_text: opt(head.footer_text),
    discount_percent: toNum(head.discount_percent),
    discount_amount: toNum(head.discount_amount),
    labor_template_id: head.labor_template_id || null,
    note: opt(head.note),
    lines: linesBody(lines, true),
  };
}

function OrderEditor({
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
  const [order, setOrder] = useState<SalesOrderDetail | null>(null);
  const [head, setHead] = useState<HeadState | null>(null);
  const [lines, setLines] = useState<LineState[]>([]);
  const [calc, setCalc] = useState<QuoteCalc | null>(null);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contacts, setContacts] = useState<PartnerContact[]>([]);
  const [addresses, setAddresses] = useState<PartnerAddress[]>([]);
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [rates, setRates] = useState<TaxRate[]>([]);
  const [texts, setTexts] = useState<TextTemplate[]>([]);
  const action = useSubmit();

  const apply = useCallback((o: SalesOrderDetail) => {
    setOrder(o);
    setHead(toHeadState(o));
    setLines(o.lines.map(toLineState));
    setCalc(null);
    setDirty(false);
  }, []);

  useEffect(() => {
    api<SalesOrderDetail>(`${SALES}/orders/${id}`)
      .then(apply)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Der Auftrag konnte nicht geladen werden.",
        ),
      );
    api<TaxRate[]>(`${ERP}/tax-rates`)
      .then((list) => setRates(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<TextTemplate[]>(`${SALES}/texts`)
      .then((list) =>
        setTexts(Array.isArray(list) ? list.filter((t) => t.is_active) : []),
      )
      .catch(() => {});
    api<Partner[]>(`${ERP}/partners?kind=customer`)
      .then((list) => setCustomers(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, [id, apply]);

  const partnerId = head?.partner_id;
  const editable = !!order?.can_edit;
  useEffect(() => {
    if (!partnerId || !editable) return;
    api<PartnerContact[]>(`${ERP}/partners/${partnerId}/contacts`)
      .then((list) => setContacts(Array.isArray(list) ? list : []))
      .catch(() => setContacts([]));
    api<PartnerAddress[]>(`${ERP}/partners/${partnerId}/addresses`)
      .then((list) => setAddresses(Array.isArray(list) ? list : []))
      .catch(() => setAddresses([]));
  }, [partnerId, editable]);

  const body = useMemo(
    () => (head ? toBody(head, lines) : null),
    [head, lines],
  );

  // Live-Berechnung (Preise, Rabatte, Steuer, Bestand) – gleiche Regeln wie beim Speichern
  useEffect(() => {
    if (!editable || !body || !dirty) return;
    const t = window.setTimeout(() => {
      api<QuoteCalc>(`${SALES}/orders/calculate`, { method: "POST", body })
        .then((result) =>
          setCalc(
            Array.isArray(result?.lines) && Array.isArray(result?.taxes)
              ? result
              : null,
          ),
        )
        .catch(() => {});
    }, 350);
    return () => window.clearTimeout(t);
  }, [body, editable, dirty]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!order || !head) return <p className="muted">Lade …</p>;

  const shown: QuoteLine[] = calc?.lines ?? order.lines;
  const totals = calc ?? order.totals;
  const mode = editable ? head.price_mode : order.price_mode;
  const setH = (patch: Partial<HeadState>) => {
    setHead({ ...head, ...patch });
    setDirty(true);
  };
  const post = (path: string, payload?: unknown) =>
    api<SalesOrderDetail>(`${SALES}/orders/${order.id}/${path}`, {
      method: "POST",
      body: payload,
    });
  const save = async () => {
    const saved = await api<SalesOrderDetail>(`${SALES}/orders/${order.id}`, {
      method: "PUT",
      body: { ...body, version: order.version },
    });
    apply(saved);
    return saved;
  };
  const pdfBase = `/api${SALES}/orders/${order.id}/pdf`;
  const templates = (kind: string) => texts.filter((t) => t.kind === kind);
  const visibleContacts = contacts.filter(
    (c) => c.is_active || c.id === head.contact_id,
  );
  const visibleAddresses = addresses.filter(
    (a) => a.is_active || a.id === head.delivery_address_id,
  );
  const nextRevision = order.revision + 1;

  return (
    <Section
      id="erp-sales-order"
      title={`Auftrag ${order.order_number}`}
      actions={
        <button
          type="button"
          className="link"
          onClick={() => {
            if (
              dirty &&
              !window.confirm("Ungespeicherte Änderungen verwerfen?")
            )
              return;
            onBack();
          }}
        >
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <span className={`status-badge ${STATUS_CLASS[order.status] ?? ""}`}>
          {order.status_label}
        </span>
        {order.revision > 0 && (
          <span className="muted">
            {" "}
            · gültige Auftragsbestätigung: {order.revision}. Fassung
            {order.confirmed_at &&
              ` vom ${formatDateTime(order.confirmed_at)} (${order.confirmed_by ?? "–"})`}
          </span>
        )}
        {order.quote_number && order.quote_id && (
          <span className="muted">
            {" "}
            · aus Angebot{" "}
            <button
              type="button"
              className="link"
              onClick={() => onOpen("quotes", order.quote_id ?? undefined)}
            >
              {order.quote_number}
            </button>
          </span>
        )}
      </p>
      {order.status === "changing" && (
        <p className="changes" role="status">
          Der Auftrag ist zum Ändern geöffnet. Gültig bleibt die{" "}
          {order.revision}. Fassung, bis Sie die Änderung als {nextRevision}.
          Fassung bestätigen oder verwerfen.
        </p>
      )}
      {order.delivered_on && (
        <p className="success" role="status">
          Als geliefert gekennzeichnet am {formatDate(order.delivered_on)} von{" "}
          {order.delivered_by ?? "–"}
          {order.delivered_reason ? ` (${order.delivered_reason})` : ""} – der
          Auftrag zählt nicht mehr als Bedarf.
        </p>
      )}
      {order.status === "cancelled" && (
        <p className="error" role="status">
          Storniert {formatDateTime(order.cancelled_at)} von{" "}
          {order.cancelled_by ?? "–"}: {order.cancel_reason}
        </p>
      )}

      {editable ? (
        <div className="form-grid form-grid--two">
          <fieldset>
            <legend>Kunde und Lieferung</legend>
            <label htmlFor="oe-partner">Kunde</label>
            <select
              id="oe-partner"
              value={head.partner_id}
              disabled={!!order.quote_id}
              onChange={(e) =>
                setH({
                  partner_id: e.target.value,
                  contact_id: "",
                  delivery_address_id: "",
                })
              }
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.partner_number} {c.name}
                </option>
              ))}
            </select>
            {order.quote_id && (
              <span className="field-hint">
                aus dem Angebot übernommen – der Kunde bleibt fest
              </span>
            )}
            <label htmlFor="oe-contact">
              Ansprechpartner <span className="field-hint">optional</span>
            </label>
            <select
              id="oe-contact"
              value={head.contact_id}
              onChange={(e) => setH({ contact_id: e.target.value })}
            >
              <option value="">– keiner –</option>
              {visibleContacts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.full_name}
                  {c.function ? ` · ${c.function}` : ""}
                </option>
              ))}
            </select>
            <label htmlFor="oe-delivery">Lieferanschrift</label>
            <select
              id="oe-delivery"
              value={head.delivery_address_id}
              onChange={(e) => setH({ delivery_address_id: e.target.value })}
            >
              <option value="">– Anschrift des Kunden –</option>
              {visibleAddresses.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label} · {a.name}, {a.city}
                </option>
              ))}
            </select>
            <label htmlFor="oe-ref">
              Ihre Bestellung{" "}
              <span className="field-hint">
                optional, Bestellnummer oder -zeichen des Kunden
              </span>
            </label>
            <input
              id="oe-ref"
              maxLength={100}
              value={head.customer_order_ref}
              onChange={(e) => setH({ customer_order_ref: e.target.value })}
            />
            <p className="pre-line muted">{order.recipient_address}</p>
          </fieldset>
          <fieldset>
            <legend>Auftrag</legend>
            <label htmlFor="oe-date">Auftragsdatum</label>
            <input
              id="oe-date"
              type="date"
              value={head.order_date}
              onChange={(e) => setH({ order_date: e.target.value })}
            />
            <label htmlFor="oe-requested">
              Liefertermin <span className="field-hint">optional</span>
            </label>
            <input
              id="oe-requested"
              type="date"
              min={head.order_date}
              value={head.requested_date}
              onChange={(e) => setH({ requested_date: e.target.value })}
            />
            <label htmlFor="oe-mode">Preisausweis</label>
            <select
              id="oe-mode"
              value={head.price_mode}
              onChange={(e) =>
                setH({ price_mode: e.target.value as "net" | "gross" })
              }
            >
              <option value="net">netto zzgl. USt.</option>
              <option value="gross">brutto inkl. USt.</option>
            </select>
            <FormSelect
              id="oe-form"
              kind="order"
              value={head.form_id}
              currentName={order.form_name}
              onChange={(v) => setH({ form_id: v })}
            />
            <LaborSelect
              id="oe-labor"
              value={head.labor_template_id}
              templates={templates("labor")}
              onChange={(v) => setH({ labor_template_id: v })}
            />
            <label htmlFor="oe-note">
              Interne Notiz{" "}
              <span className="field-hint">wird nicht gedruckt</span>
            </label>
            <textarea
              id="oe-note"
              rows={2}
              value={head.note}
              onChange={(e) => setH({ note: e.target.value })}
            />
          </fieldset>
        </div>
      ) : (
        <dl className="facts">
          <dt>Kunde</dt>
          <dd className="pre-line">{order.recipient_address}</dd>
          <dt>Lieferanschrift</dt>
          <dd className="pre-line">
            {order.delivery_address ?? "Anschrift des Kunden"}
          </dd>
          <dt>Auftragsdatum</dt>
          <dd>{formatDate(order.order_date)}</dd>
          <FormInfo name={order.form_name} />
          {order.requested_date && (
            <>
              <dt>Liefertermin</dt>
              <dd>{formatDate(order.requested_date)}</dd>
            </>
          )}
          {order.customer_order_ref && (
            <>
              <dt>Ihre Bestellung</dt>
              <dd>{order.customer_order_ref}</dd>
            </>
          )}
          <dt>Preisausweis</dt>
          <dd>
            {order.price_mode === "net"
              ? "netto zzgl. USt."
              : "brutto inkl. USt."}
          </dd>
          {order.payment_terms && (
            <>
              <dt>Zahlungsbedingung</dt>
              <dd>{order.payment_terms}</dd>
            </>
          )}
          {order.shipping_terms && (
            <>
              <dt>Lieferbedingung</dt>
              <dd>{order.shipping_terms}</dd>
            </>
          )}
          {order.note && (
            <>
              <dt>Interne Notiz</dt>
              <dd className="pre-line">{order.note}</dd>
            </>
          )}
        </dl>
      )}

      <TextField
        id="qe-header"
        label="Kopftext"
        value={editable ? head.header_text : (order.header_text ?? "")}
        editable={editable}
        templates={templates("header")}
        onChange={(v) => setH({ header_text: v })}
      />

      <h3>Positionen</h3>
      <p className="field-hint">
        Der Bestand wird nur angezeigt (frei verfügbar: ohne Sperrlager, Ware in
        Quarantäne und Reservierungen) – es wird nichts reserviert. Ein
        bestätigter Auftrag zählt mit seinen offenen Mengen als Bedarf für
        Fertigungs- und Bestellvorschläge – bis sie geliefert oder gestrichen
        sind.
      </p>
      <LinesTable
        editable={editable}
        lines={editable ? lines : order.lines.map(toLineState)}
        shown={shown}
        rates={rates}
        lineTemplates={templates("line")}
        onChange={(fn) => {
          setLines(fn);
          setDirty(true);
        }}
        onOpen={onOpen}
        partnerId={head.partner_id}
        withDelivery
        minDate={head.order_date}
      />
      <TotalsBlock
        totals={totals}
        mode={mode}
        editable={editable}
        discountPercent={head.discount_percent}
        discountAmount={head.discount_amount}
        onDiscount={setH}
        problemsTitle="Vor dem Bestätigen zu klären:"
      />
      <LaborTotals totals={totals} />

      <TextField
        id="qe-footer"
        label="Schlusstext"
        value={editable ? head.footer_text : (order.footer_text ?? "")}
        editable={editable}
        templates={templates("footer")}
        onChange={(v) => setH({ footer_text: v })}
      />

      {action.feedback}
      <div className="button-row">
        {editable && (
          <button
            type="button"
            className="primary"
            disabled={action.busy || !dirty}
            onClick={() => void action.run(save, "Gespeichert.")}
          >
            Speichern
          </button>
        )}
        {editable && (
          <button
            type="button"
            disabled={
              action.busy ||
              totals.problems.length > 0 ||
              !lines.some((l) => l.kind === "item")
            }
            title={
              totals.problems.length ? "Erst die Hinweise klären" : undefined
            }
            onClick={() => {
              if (
                !window.confirm(
                  order.revision > 0
                    ? `Änderung als ${nextRevision}. Fassung der Auftragsbestätigung bestätigen? Die ${order.revision}. Fassung bleibt zur Nachvollziehbarkeit erhalten.`
                    : "Auftrag bestätigen? Positionen, Preise und Anschriften werden als 1. Fassung der Auftragsbestätigung festgeschrieben.",
                )
              )
                return;
              void action.run(async () => {
                if (dirty) await save();
                apply(await post("confirm"));
              }, "Auftrag bestätigt.");
            }}
          >
            {order.revision > 0
              ? `Als ${nextRevision}. Fassung bestätigen`
              : "Bestätigen"}
          </button>
        )}
        <a
          className="button-link"
          href={pdfBase}
          target="_blank"
          rel="noopener"
        >
          {order.status === "draft" || order.status === "changing"
            ? "PDF-Vorschau (Entwurf)"
            : "Auftragsbestätigung (PDF)"}
        </a>
        {order.can_reopen && (
          <button
            type="button"
            onClick={() => {
              if (
                !window.confirm(
                  `Auftrag zum Ändern öffnen? Die ${order.revision}. Fassung bleibt gültig, bis Sie eine neue bestätigen.`,
                )
              )
                return;
              void action.run(
                async () => apply(await post("reopen")),
                "Zum Ändern geöffnet.",
              );
            }}
          >
            Ändern
          </button>
        )}
        {order.can_discard && (
          <button
            type="button"
            onClick={() => {
              if (
                !window.confirm(
                  `Alle Änderungen verwerfen und die ${order.revision}. Fassung wiederherstellen?`,
                )
              )
                return;
              void action.run(
                async () => apply(await post("discard")),
                "Änderung verworfen.",
              );
            }}
          >
            Änderung verwerfen
          </button>
        )}
        {order.can_create_delivery && (
          <button
            type="button"
            className="primary"
            onClick={() =>
              void action.run(async () => {
                const note = await api<DeliveryDetail>(
                  `${SALES}/orders/${order.id}/delivery`,
                  { method: "POST" },
                );
                onOpen("deliveries", note.id);
              }, "Lieferschein angelegt.")
            }
          >
            Lieferschein erstellen
          </button>
        )}
        {order.can_deliver && (
          <button
            type="button"
            onClick={() => {
              const reason = window.prompt(
                "Nur für Sonderfälle: Auftrag ohne Lieferschein als geliefert kennzeichnen? Er zählt dann nicht mehr als Bedarf und lässt sich nicht mehr beliefern. Bitte eine Begründung angeben:",
              );
              if (!reason?.trim()) return;
              void action.run(
                async () => apply(await post("delivered", { reason })),
                "Als geliefert gekennzeichnet.",
              );
            }}
          >
            Als geliefert kennzeichnen (Sonderfall)
          </button>
        )}
        {order.can_undeliver && (
          <button
            type="button"
            onClick={() =>
              void action.run(
                async () => apply(await post("undeliver")),
                "Kennzeichnung „geliefert“ zurückgenommen.",
              )
            }
          >
            „Geliefert“ zurücknehmen
          </button>
        )}
        {order.can_cancel && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              const reason = window.prompt(
                "Auftrag stornieren – bitte einen Grund angeben:",
              );
              if (!reason?.trim()) return;
              void action.run(
                async () => apply(await post("cancel", { reason })),
                "Auftrag storniert.",
              );
            }}
          >
            Stornieren
          </button>
        )}
        {order.can_delete && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              if (!window.confirm("Diesen Auftragsentwurf löschen?")) return;
              void action.run(async () => {
                await api(`${SALES}/orders/${order.id}`, { method: "DELETE" });
                onBack();
              }, "Entwurf gelöscht.");
            }}
          >
            Entwurf löschen
          </button>
        )}
      </div>

      {order.revision > 0 && order.status !== "cancelled" && (
        <DeliveryState
          order={order}
          busy={action.busy}
          onOpen={onOpen}
          onClose={(lineKey, reason) =>
            void action.run(
              async () =>
                apply(await post(`lines/${lineKey}/close`, { reason })),
              "Rest gestrichen.",
            )
          }
          onReopen={(lineKey) =>
            void action.run(
              async () =>
                apply(
                  await api<SalesOrderDetail>(
                    `${SALES}/orders/${order.id}/lines/${lineKey}/close`,
                    { method: "DELETE" },
                  ),
                ),
              "Rest wieder geöffnet.",
            )
          }
        />
      )}

      {order.revisions.length > 0 && (
        <section aria-labelledby="oe-revisions">
          <h3 id="oe-revisions">Fassungen der Auftragsbestätigung</h3>
          <ul className="plain-list">
            {order.revisions
              .slice()
              .reverse()
              .map((r) => (
                <li key={r.revision}>
                  <a
                    href={`${pdfBase}?revision=${r.revision}`}
                    target="_blank"
                    rel="noopener"
                  >
                    {r.revision}. Fassung (PDF)
                  </a>{" "}
                  <span className="muted">
                    bestätigt {formatDateTime(r.confirmed_at)} von{" "}
                    {r.confirmed_by ?? "–"}
                    {r.revision === order.revision &&
                    order.status !== "cancelled"
                      ? " · gültig"
                      : ""}
                  </span>
                </li>
              ))}
          </ul>
        </section>
      )}
      <MailPanel<SalesOrderDetail>
        key={`mail-${order.status}-${order.revision}`}
        id="oe-mail"
        what="Auftragsbestätigung"
        defaultTo={order.mail_to}
        mails={order.mails}
        canSend={!!order.can_send}
        sendUrl={`${SALES}/orders/${order.id}/send`}
        onSent={apply}
        note={`Gesendet wird die gültige ${order.revision}. Fassung als PDF.`}
      />
      {!can(me, "erp.sales.orders") && (
        <p className="muted">Sie haben Leserechte für Aufträge.</p>
      )}
    </Section>
  );
}

/** Lieferstand je Position (0.35.0): bestellt, geliefert, gestrichen, offen; Lieferscheine. */
function DeliveryState({
  order,
  busy,
  onOpen,
  onClose,
  onReopen,
}: {
  order: SalesOrderDetail;
  busy: boolean;
  onOpen: Open;
  onClose: (lineKey: string, reason: string) => void;
  onReopen: (lineKey: string) => void;
}) {
  const items = order.lines.filter((l) => l.kind === "item" && l.line_key);
  const notes = order.deliveries ?? [];
  const returns = order.returns ?? [];
  const invoices = order.invoices ?? [];
  // Retouren (0.36.1): Spalte nur, wenn etwas zurückkam
  const anyReturned = items.some((l) => Number(l.returned ?? 0) > 0);
  return (
    <section aria-labelledby="oe-delivery">
      <h3 id="oe-delivery">Lieferstand</h3>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col">Artikel</th>
              <th scope="col" className="num">
                Bestellt
              </th>
              <th scope="col" className="num">
                Geliefert
              </th>
              {anyReturned && (
                <th scope="col" className="num">
                  Zurück
                </th>
              )}
              <th scope="col" className="num">
                Gestrichen
              </th>
              <th scope="col" className="num">
                Offen
              </th>
              {order.can_close_rest && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {items.map((l) => (
              <tr key={l.line_key}>
                <td>{l.position}</td>
                <td>
                  {l.item_number} {l.description}
                  {l.closed_reason && (
                    <span className="field-hint block">
                      Rest gestrichen: {l.closed_reason}
                    </span>
                  )}
                </td>
                <td className="num">
                  {l.quantity} {l.unit_code ?? ""}
                </td>
                <td className="num">{l.delivered ?? "0"}</td>
                {anyReturned && (
                  <td className="num">
                    {l.returned ?? "0"}
                    {Number(l.replaced ?? 0) > 0 && (
                      <span className="field-hint block">
                        davon Ersatz: {l.replaced}
                      </span>
                    )}
                  </td>
                )}
                <td className="num">{l.closed ?? "0"}</td>
                <td className="num">{l.open_quantity ?? "–"}</td>
                {order.can_close_rest && (
                  <td>
                    {l.closed_reason ? (
                      <button
                        type="button"
                        className="link"
                        disabled={busy}
                        onClick={() => onReopen(l.line_key as string)}
                      >
                        Rest wieder öffnen
                      </button>
                    ) : (
                      Number(l.open_quantity ?? 0) > 0 && (
                        <button
                          type="button"
                          className="link"
                          disabled={busy}
                          onClick={() => {
                            const reason = window.prompt(
                              `Offene Menge ${l.open_quantity} ${l.unit_code ?? ""} von Position ${l.position} streichen? Sie zählt dann nicht mehr als Bedarf und wird nicht mehr geliefert. Bitte eine Begründung angeben:`,
                            );
                            if (reason?.trim())
                              onClose(l.line_key as string, reason);
                          }}
                        >
                          Rest streichen
                        </button>
                      )
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {notes.length > 0 ? (
        <ul className="plain-list">
          {notes.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                className="link"
                onClick={() => onOpen("deliveries", n.id)}
              >
                {n.delivery_number}
              </button>{" "}
              <span className="muted">
                {formatDate(n.delivery_date)} · {n.status_label}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">Noch keine Lieferscheine zu diesem Auftrag.</p>
      )}
      {returns.length > 0 && (
        <>
          <h4>Retouren</h4>
          <ul className="plain-list">
            {returns.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("returns", r.id)}
                >
                  {r.return_number}
                </button>{" "}
                <span className="muted">
                  {formatDate(r.return_date)} · zu {r.delivery_number} ·{" "}
                  {r.status_label}
                  {r.replacement ? " · Ersatz liefern" : ""}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {invoices.length > 0 && (
        <>
          <h4>Rechnungen</h4>
          <ul className="plain-list">
            {invoices.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("invoices", r.id)}
                >
                  {invoiceLabel(r)}
                </button>{" "}
                <span className="muted">
                  {formatDate(r.date)} · {r.status_label}
                  {r.gross_total ? ` · ${money(r.gross_total)}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
