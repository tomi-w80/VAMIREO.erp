/**
 * Rechnungen (0.37.0, Nr. 60 R1–R4, E3, E5; Nr. 65): Liste, Rechnung aus Lieferscheinen
 * (auch Sammelrechnung) oder ohne Lieferschein, Entwurf bearbeiten, Ausgeben mit Nummer und
 * Archiv-PDF, Gutschrift, Storno per Stornorechnung, Versand per E-Mail.
 */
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
import {
  LinesTable,
  linesBody,
  MailPanel,
  money,
  TextField,
  TotalsBlock,
  toLineState,
  type LineState,
  type Open,
} from "./SalesLines";
import { FormInfo, FormSelect } from "./Forms";
import { InvoiceAttachments, mailNote } from "./InvoiceAttachments";
import {
  ERP,
  numInput,
  SALES,
  toNum,
  type InvoiceDetail,
  type InvoiceLine,
  type InvoiceRef,
  type InvoiceSummary,
  type LaborTemplate,
  type OpenDelivery,
  type Partner,
  type PartnerContact,
  type TaxRate,
  type TextTemplate,
} from "./types";

export const INVOICES = `${SALES}/invoices`;

export const INVOICE_STATUS_CLASS: Record<string, string> = {
  draft: "status-badge--draft",
  issued: "status-badge--final",
  cancelled: "status-badge--corrected",
};

const isId = (value?: string) => !!value && /^[0-9a-f-]{36}$/i.test(value);

/** Bezeichnung eines Belegs: „Rechnung RE-2026-00001“ bzw. „Rechnung (Entwurf)“. */
export const invoiceLabel = (r: InvoiceRef) =>
  `${r.kind_label} ${r.number ?? "(Entwurf)"}`;

// =================================================================== Liste

export function Invoices({
  me,
  initial,
  onOpen,
}: {
  me: Me;
  initial?: string;
  onOpen: Open;
}) {
  const [selected, setSelected] = useState<string | null>(
    isId(initial) ? (initial ?? null) : null,
  );
  const [creating, setCreating] = useState<"free" | "deliveries" | null>(
    initial === "new:deliveries" ? "deliveries" : null,
  );
  const [state, setState] = useState("all");
  const [kind, setKind] = useState("all");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<InvoiceSummary[] | null>(null);
  const edit = can(me, "erp.invoices.edit");

  const load = useCallback(() => {
    const params = new URLSearchParams({ status: state, kind });
    if (q.trim()) params.set("q", q.trim());
    api<InvoiceSummary[]>(`${INVOICES}?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, kind, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <InvoiceEditor
        key={selected}
        me={me}
        id={selected}
        onOpen={onOpen}
        onSelect={setSelected}
        onBack={() => {
          setSelected(null);
          load();
        }}
      />
    );
  }
  return (
    <Section
      id="erp-invoices"
      title="Rechnungen"
      actions={
        edit && !creating ? (
          <div className="button-row">
            <button
              type="button"
              className="primary"
              onClick={() => setCreating("deliveries")}
            >
              + Rechnung aus Lieferscheinen
            </button>
            <button type="button" onClick={() => setCreating("free")}>
              + Rechnung ohne Lieferschein
            </button>
          </div>
        ) : undefined
      }
    >
      {creating === "free" && (
        <NewInvoice
          onCancel={() => setCreating(null)}
          onCreated={(id) => {
            setCreating(null);
            setSelected(id);
          }}
        />
      )}
      {creating === "deliveries" && (
        <FromDeliveries
          onCancel={() => setCreating(null)}
          onCreated={(id) => {
            setCreating(null);
            setSelected(id);
          }}
        />
      )}
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="re-q" className="sr-only">
          Suche
        </label>
        <input
          id="re-q"
          type="search"
          placeholder="Nummer, Kunde, Bestellung"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="re-kind" className="sr-only">
          Belegart
        </label>
        <select
          id="re-kind"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          <option value="all">Alle Belegarten</option>
          <option value="invoice">Rechnungen</option>
          <option value="credit">Gutschriften</option>
          <option value="cancellation">Stornorechnungen</option>
        </select>
        <label htmlFor="re-state" className="sr-only">
          Status
        </label>
        <select
          id="re-state"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="all">Alle</option>
          <option value="draft">Entwürfe</option>
          <option value="issued">Ausgegeben</option>
          <option value="cancelled">Storniert</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Belege für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Beleg</th>
                <th scope="col">Datum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Lieferscheine / Bezug</th>
                <th scope="col" className="num">
                  Betrag
                </th>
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
                      {r.kind_label} {r.invoice_number ?? "(Entwurf)"}
                    </button>
                  </td>
                  <td>{formatDate(r.invoice_date)}</td>
                  <td>{r.partner}</td>
                  <td>
                    {r.original_number
                      ? `zu ${r.original_number}`
                      : r.deliveries.join(", ") || "ohne Lieferschein"}
                  </td>
                  <td className="num">{money(r.gross_total)}</td>
                  <td>
                    <span
                      className={`status-badge ${INVOICE_STATUS_CLASS[r.status] ?? ""}`}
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

function NewInvoice({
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
          const inv = await api<InvoiceDetail>(INVOICES, {
            method: "POST",
            body: { partner_id: partner },
          });
          onCreated(inv.id);
        }, "Rechnungsentwurf angelegt.");
      }}
    >
      <p className="field-hint">
        Für Leistungen ohne Lieferschein (z. B. Dienstleistungen) – es wird
        nichts vom Lager gebucht.
      </p>
      <label htmlFor="ni-partner">Kunde</label>
      <select
        id="ni-partner"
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
          Rechnung ohne Lieferschein anlegen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

/** Gebuchte, noch nicht berechnete Lieferscheine eines Kunden wählen (Sammelrechnung). */
function FromDeliveries({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const [open, setOpen] = useState<OpenDelivery[] | null>(null);
  const [partner, setPartner] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const create = useSubmit();
  useEffect(() => {
    api<OpenDelivery[]>(`${INVOICES}/open-deliveries`)
      .then((list) => setOpen(Array.isArray(list) ? list : []))
      .catch(() => setOpen([]));
  }, []);
  const partners = useMemo(() => {
    const seen = new Map<string, string>();
    for (const d of open ?? []) seen.set(d.partner_id, d.partner);
    return [...seen.entries()];
  }, [open]);
  const shown = (open ?? []).filter((d) => d.partner_id === partner);
  const toggle = (id: string, on: boolean) =>
    setChosen((list) => (on ? [...list, id] : list.filter((x) => x !== id)));

  if (open === null) return <p className="muted">Lade …</p>;
  return (
    <form
      className="form-grid new-quote"
      onSubmit={(e) => {
        e.preventDefault();
        void create.run(async () => {
          const inv = await api<InvoiceDetail>(`${INVOICES}/from-deliveries`, {
            method: "POST",
            body: { delivery_ids: chosen },
          });
          onCreated(inv.id);
        }, "Rechnungsentwurf angelegt.");
      }}
    >
      {open.length === 0 ? (
        <p className="muted">
          Es gibt keine gebuchten Lieferscheine, die noch nicht berechnet sind.
        </p>
      ) : (
        <>
          <label htmlFor="fd-partner">Kunde</label>
          <select
            id="fd-partner"
            value={partner}
            onChange={(e) => {
              setPartner(e.target.value);
              setChosen(
                (open ?? [])
                  .filter((d) => d.partner_id === e.target.value)
                  .map((d) => d.id),
              );
            }}
          >
            <option value="">– bitte wählen –</option>
            {partners.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          {shown.length > 0 && (
            <fieldset>
              <legend>
                Lieferscheine (mehrere = Sammelrechnung; zurückgegebene Mengen
                werden abgezogen)
              </legend>
              {shown.map((d) => (
                <label key={d.id} className="checkbox" htmlFor={`fd-${d.id}`}>
                  <input
                    type="checkbox"
                    id={`fd-${d.id}`}
                    checked={chosen.includes(d.id)}
                    onChange={(e) => toggle(d.id, e.target.checked)}
                  />
                  {d.delivery_number} vom {formatDate(d.delivery_date)}
                  {d.order_number ? ` · Auftrag ${d.order_number}` : ""}
                  {d.customer_order_ref
                    ? ` · Bestellung ${d.customer_order_ref}`
                    : ""}
                </label>
              ))}
            </fieldset>
          )}
        </>
      )}
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || chosen.length === 0}
        >
          {chosen.length > 1
            ? "Sammelrechnung erstellen"
            : "Rechnung erstellen"}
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

type Head = {
  invoice_date: string;
  service_date: string;
  contact_id: string;
  form_id: string;
  customer_order_ref: string;
  price_mode: "net" | "gross";
  header_text: string;
  footer_text: string;
  note: string;
  discount_percent: string;
  discount_amount: string;
  labor_template_id: string;
};

const toHead = (inv: InvoiceDetail): Head => ({
  invoice_date: inv.invoice_date,
  service_date: inv.service_date ?? "",
  contact_id: inv.contact_id ?? "",
  form_id: inv.form_id ?? "",
  customer_order_ref: inv.customer_order_ref ?? "",
  price_mode: inv.price_mode,
  header_text: inv.header_text ?? "",
  footer_text: inv.footer_text ?? "",
  note: inv.note ?? "",
  discount_percent: numInput(inv.discount_percent),
  discount_amount: numInput(inv.discount_amount),
  labor_template_id: inv.labor_template_id ?? "",
});

/** Rechnungsposition → Eingabezeile; die Zeilen-ID steckt im Positionsschlüssel. */
function toInvoiceLine(l: InvoiceLine): LineState {
  return {
    ...toLineState(l),
    unit_price: l.price_fixed ? numInput(l.unit_price) : "",
    per_quantity: l.price_fixed ? numInput(l.per_quantity) : "",
    line_key: l.id,
  };
}

function toBody(head: Head, lines: LineState[], version: number) {
  const body = linesBody(lines, false, true);
  return {
    version,
    invoice_date: head.invoice_date,
    service_date: head.service_date || null,
    contact_id: head.contact_id || null,
    form_id: head.form_id || null,
    customer_order_ref: head.customer_order_ref.trim() || null,
    price_mode: head.price_mode,
    header_text: head.header_text.trim() || null,
    footer_text: head.footer_text.trim() || null,
    note: head.note.trim() || null,
    discount_percent: toNum(head.discount_percent),
    discount_amount: toNum(head.discount_amount),
    labor_template_id: head.labor_template_id || null,
    lines: body.map((b, i) => ({ ...b, id: lines[i].line_key })),
  };
}

function InvoiceEditor({
  me,
  id,
  onBack,
  onOpen,
  onSelect,
}: {
  me: Me;
  id: string;
  onBack: () => void;
  onOpen: Open;
  onSelect: (id: string) => void;
}) {
  const [inv, setInv] = useState<InvoiceDetail | null>(null);
  const [head, setHead] = useState<Head | null>(null);
  const [lines, setLines] = useState<LineState[]>([]);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contacts, setContacts] = useState<PartnerContact[]>([]);
  const [rates, setRates] = useState<TaxRate[]>([]);
  const [texts, setTexts] = useState<TextTemplate[]>([]);
  const [labor, setLabor] = useState<LaborTemplate[]>([]);
  /** Live-Berechnung des Entwurfs (0.5.1): Preis, Steuersatz, Lohnanteil, Gegenkonto, Kostenstelle */
  const [calc, setCalc] = useState<InvoiceDetail | null>(null);
  const action = useSubmit();

  const apply = useCallback((i: InvoiceDetail) => {
    setInv(i);
    setHead(toHead(i));
    setLines(i.lines.map(toInvoiceLine));
    setDirty(false);
    setCalc(null);
  }, []);

  useEffect(() => {
    api<InvoiceDetail>(`${INVOICES}/${id}`)
      .then(apply)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Der Beleg konnte nicht geladen werden.",
        ),
      );
  }, [id, apply]);

  const editable = !!inv?.can_edit;
  const partnerId = inv?.partner_id;
  useEffect(() => {
    if (!editable || !partnerId) return;
    api<TaxRate[]>(`${ERP}/tax-rates`)
      .then((list) => setRates(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<TextTemplate[]>(`${SALES}/texts`)
      .then((list) =>
        setTexts(Array.isArray(list) ? list.filter((t) => t.is_active) : []),
      )
      .catch(() => {});
    api<LaborTemplate[]>(`${INVOICES}/labor-templates`)
      .then((list) => setLabor(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<PartnerContact[]>(`${ERP}/partners/${partnerId}/contacts`)
      .then((list) => setContacts(Array.isArray(list) ? list : []))
      .catch(() => setContacts([]));
  }, [editable, partnerId]);

  const invId = inv?.id;
  const version = inv?.version;
  const body = useMemo(
    () => (head && version !== undefined ? toBody(head, lines, version) : null),
    [head, lines, version],
  );
  // gleiche Regeln wie beim Speichern, aber ohne zu speichern – kurz nach der letzten Eingabe
  useEffect(() => {
    if (!editable || !dirty || !body || !invId) return;
    let current = true;
    const t = window.setTimeout(() => {
      api<InvoiceDetail>(`${INVOICES}/${invId}/calculate`, { method: "POST", body })
        .then((result) => {
          if (current && Array.isArray(result?.lines)) setCalc(result);
        })
        .catch(() => {});
    }, 350);
    return () => {
      current = false;
      window.clearTimeout(t);
    };
  }, [body, editable, dirty, invId]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!inv || !head) return <p className="muted">Lade …</p>;

  const draft = inv.status === "draft";
  const setH = (patch: Partial<Head>) => {
    setHead({ ...head, ...patch });
    setDirty(true);
  };
  const save = async () => {
    const saved = await api<InvoiceDetail>(`${INVOICES}/${inv.id}`, {
      method: "PUT",
      body: toBody(head, lines, inv.version),
    });
    apply(saved);
    return saved;
  };
  const post = <T,>(path: string, body?: unknown) =>
    api<T>(`${INVOICES}/${inv.id}/${path}`, { method: "POST", body });
  const templates = (k: string) => texts.filter((t) => t.kind === k);
  const pdf = `/api${INVOICES}/${inv.id}/pdf`;
  const title = `${inv.kind_label} ${inv.invoice_number ?? ""}`.trim();
  const visibleContacts = contacts.filter(
    (c) => c.is_active || c.id === head.contact_id,
  );
  const refButton = (r: InvoiceRef) => (
    <button type="button" className="link" onClick={() => onSelect(r.id)}>
      {invoiceLabel(r)}
    </button>
  );

  return (
    <Section
      id="erp-invoice"
      title={draft ? `${title} (Entwurf)` : title}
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
        <span
          className={`status-badge ${INVOICE_STATUS_CLASS[inv.status] ?? ""}`}
        >
          {inv.status_label}
        </span>{" "}
        <span className="muted">
          {inv.partner}
          {inv.order_number && inv.sales_order_id ? (
            <>
              {" "}
              · Auftrag{" "}
              <button
                type="button"
                className="link"
                onClick={() =>
                  onOpen("sales-orders", inv.sales_order_id ?? undefined)
                }
              >
                {inv.order_number}
              </button>
            </>
          ) : null}
        </span>
      </p>
      {inv.delivery_refs.length > 0 && (
        <p>
          Lieferscheine:{" "}
          {inv.delivery_refs.map((d, i) => (
            <span key={d.id}>
              {i > 0 && ", "}
              {can(me, "erp.delivery.read") ? (
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("deliveries", d.id)}
                >
                  {d.number}
                </button>
              ) : (
                d.number
              )}{" "}
              vom {formatDate(d.date)}
            </span>
          ))}
        </p>
      )}
      {inv.original && (
        <p>
          {inv.kind === "cancellation" ? "Storniert" : "Berichtigt"}:{" "}
          {refButton(inv.original)} vom {formatDate(inv.original.date)}
          {inv.return_ref && (
            <>
              {" "}
              · aus Retoure{" "}
              <button
                type="button"
                className="link"
                onClick={() =>
                  inv.return_ref && onOpen("returns", inv.return_ref.id)
                }
              >
                {inv.return_ref.number}
              </button>
            </>
          )}
        </p>
      )}
      {inv.status === "cancelled" && (
        <p className="error" role="status">
          Storniert {formatDateTime(inv.cancelled_at)} von{" "}
          {inv.cancelled_by ?? "–"}: {inv.cancel_reason}
        </p>
      )}

      {editable ? (
        <div className="form-grid two-col">
          <label htmlFor="ie-date">Rechnungsdatum</label>
          <input
            id="ie-date"
            type="date"
            required
            value={head.invoice_date}
            onChange={(e) => setH({ invoice_date: e.target.value })}
          />
          <label htmlFor="ie-service">
            {inv.delivery_refs.length ? "Lieferdatum" : "Leistungsdatum"}
          </label>
          <input
            id="ie-service"
            type="date"
            value={head.service_date}
            onChange={(e) => setH({ service_date: e.target.value })}
          />
          <label htmlFor="ie-contact">Ansprechpartner</label>
          <select
            id="ie-contact"
            value={head.contact_id}
            onChange={(e) => setH({ contact_id: e.target.value })}
          >
            <option value="">– keiner –</option>
            {visibleContacts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
          </select>
          <FormSelect
            id="ie-form"
            kind={inv.kind}
            value={head.form_id}
            currentName={inv.form_name}
            onChange={(v) => setH({ form_id: v })}
          />
          <label htmlFor="ie-ref">Ihre Bestellung</label>
          <input
            id="ie-ref"
            maxLength={100}
            value={head.customer_order_ref}
            onChange={(e) => setH({ customer_order_ref: e.target.value })}
          />
          {inv.kind === "invoice" && (
            <>
              <label htmlFor="ie-mode">Preisausweis</label>
              <select
                id="ie-mode"
                value={head.price_mode}
                onChange={(e) =>
                  setH({ price_mode: e.target.value as "net" | "gross" })
                }
              >
                <option value="net">netto zzgl. USt.</option>
                <option value="gross">brutto inkl. USt.</option>
              </select>
            </>
          )}
          <label htmlFor="ie-labor">
            Hinweis Lohnanteil{" "}
            <span className="field-hint">
              Textvorlage, Summe wird eingesetzt
            </span>
          </label>
          <select
            id="ie-labor"
            value={head.labor_template_id}
            onChange={(e) => setH({ labor_template_id: e.target.value })}
          >
            <option value="">– ohne Hinweistext –</option>
            {labor.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
                {t.is_default ? " (Vorschlag)" : ""}
              </option>
            ))}
          </select>
        </div>
      ) : (
        <dl className="facts">
          <dt>Datum</dt>
          <dd>{formatDate(inv.invoice_date)}</dd>
          {inv.service_date && (
            <>
              <dt>
                {inv.delivery_refs.length ? "Lieferdatum" : "Leistungsdatum"}
              </dt>
              <dd>{formatDate(inv.service_date)}</dd>
            </>
          )}
          <dt>Anschrift</dt>
          <dd className="pre-line">{inv.recipient_address}</dd>
          <FormInfo name={inv.form_name} />
          {inv.customer_order_ref && (
            <>
              <dt>Ihre Bestellung</dt>
              <dd>{inv.customer_order_ref}</dd>
            </>
          )}
          {inv.payment_terms && (
            <>
              <dt>Zahlungsbedingung</dt>
              <dd>{inv.payment_terms}</dd>
            </>
          )}
          {inv.issued_at && (
            <>
              <dt>Ausgegeben</dt>
              <dd>
                {formatDateTime(inv.issued_at)} von {inv.issued_by ?? "–"}
              </dd>
            </>
          )}
          {inv.archive_sha256 && (
            <>
              <dt>Archiv</dt>
              <dd>
                PDF unveränderlich gespeichert · Prüfsumme (SHA-256){" "}
                <code>{inv.archive_sha256.slice(0, 16)}…</code>
              </dd>
            </>
          )}
          {inv.documents.some((d) => d.kind !== "pdf") && (
            <>
              <dt>E-Rechnung</dt>
              <dd>
                ZUGFeRD (EN 16931) im PDF eingebettet
                <ul className="plain-list">
                  {inv.documents
                    .filter((d) => d.kind !== "pdf")
                    .map((d) => (
                      <li key={d.kind}>
                        <a href={`/api${INVOICES}/${inv.id}/xml?kind=${d.kind}`} download>
                          {d.kind === "xrechnung" ? "XRechnung (XML)" : "ZUGFeRD-Daten (XML)"}
                        </a>{" "}
                        <span className="muted">· {d.filename}</span>
                      </li>
                    ))}
                </ul>
              </dd>
            </>
          )}
        </dl>
      )}

      <TextField
        id="ie-header"
        label="Kopftext"
        value={head.header_text}
        editable={editable}
        templates={templates("header")}
        onChange={(v) => setH({ header_text: v })}
      />
      <LinesTable
        editable={editable}
        withFibu
        lines={lines}
        shown={(calc ?? inv).lines}
        rates={rates}
        lineTemplates={templates("line")}
        onChange={(fn) => {
          setLines(fn);
          setDirty(true);
        }}
        onOpen={onOpen}
        partnerId={inv.partner_id}
      />
      {dirty && (
        <p className="field-hint" role="status">
          {calc
            ? "Vorschau – Preise und Summen sind berechnet, aber noch nicht gespeichert."
            : "Beträge und Lohnanteil werden berechnet …"}
        </p>
      )}
      <TotalsBlock
        totals={{ ...(calc ?? inv).totals, problems: (calc ?? inv).problems }}
        mode={editable ? head.price_mode : inv.price_mode}
        editable={editable}
        discountPercent={head.discount_percent}
        discountAmount={head.discount_amount}
        onDiscount={(patch) => setH(patch)}
        problemsTitle="Vor dem Ausgeben klären"
      />
      {(calc ?? inv).totals.labor_total !== "0" && (
        <dl className="totals labor-total">
          <dt>darin Arbeitsleistung (netto)</dt>
          <dd>{money((calc ?? inv).totals.labor_total)}</dd>
        </dl>
      )}
      {(calc ?? inv).labor_text && (
        <p className="pre-line labor-text">{(calc ?? inv).labor_text}</p>
      )}
      {draft && inv.hints.length > 0 && (
        <div className="changes" role="status">
          <strong>Hinweise</strong>
          <ul>
            {inv.hints.map((h) => (
              <li key={h}>{h}</li>
            ))}
          </ul>
        </div>
      )}
      <TextField
        id="ie-footer"
        label="Schlusstext"
        value={head.footer_text}
        editable={editable}
        templates={templates("footer")}
        onChange={(v) => setH({ footer_text: v })}
      />
      {editable && (
        <div className="form-grid text-block">
          <label htmlFor="ie-note">
            Interne Notiz{" "}
            <span className="field-hint">wird nicht gedruckt</span>
          </label>
          <textarea
            id="ie-note"
            rows={2}
            maxLength={5000}
            value={head.note}
            onChange={(e) => setH({ note: e.target.value })}
          />
        </div>
      )}

      {action.feedback}
      <div className="button-row">
        {editable && (
          <button
            type="button"
            disabled={action.busy || !dirty}
            onClick={() => void action.run(save, "Entwurf gespeichert.")}
          >
            Speichern
          </button>
        )}
        {editable && (
          <button
            type="button"
            className="primary"
            disabled={action.busy || dirty || !inv.can_issue}
            title={
              dirty
                ? "Bitte zuerst speichern"
                : inv.problems.length
                  ? "Erst die Hinweise klären"
                  : undefined
            }
            onClick={() => {
              if (
                !window.confirm(
                  `${inv.kind_label} ausgeben? Sie erhält ihre Nummer, wird unveränderlich und als PDF archiviert. Korrekturen sind danach nur per Gutschrift oder Storno möglich.`,
                )
              )
                return;
              void action.run(
                async () =>
                  apply(
                    await post<InvoiceDetail>("issue", {
                      version: inv.version,
                    }),
                  ),
                `${inv.kind_label} ausgegeben.`,
              );
            }}
          >
            Ausgeben
          </button>
        )}
        <a className="button-link" href={pdf} target="_blank" rel="noopener">
          {draft ? "PDF-Vorschau (Entwurf)" : `${inv.kind_label} (PDF)`}
        </a>
        {inv.can_credit && (
          <button
            type="button"
            onClick={() =>
              void action.run(async () => {
                const credit = await post<InvoiceDetail>("credit");
                onSelect(credit.id);
              }, "Gutschrift-Entwurf angelegt – Mengen und Preise bitte anpassen.")
            }
          >
            Gutschrift erstellen
          </button>
        )}
        {inv.can_cancel && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              const reason = window.prompt(
                `${inv.kind_label} stornieren – es wird eine Stornorechnung über den vollen Betrag ausgegeben. Bitte einen Grund angeben:`,
              );
              if (!reason?.trim()) return;
              void action.run(async () => {
                const storno = await post<InvoiceDetail>("cancel", { reason });
                onSelect(storno.id);
              }, "Storniert – Stornorechnung ausgegeben.");
            }}
          >
            Stornieren
          </button>
        )}
        {inv.can_delete && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              if (!window.confirm("Diesen Entwurf löschen?")) return;
              void action.run(async () => {
                await api(`${INVOICES}/${inv.id}`, { method: "DELETE" });
                onBack();
              }, "Entwurf gelöscht.");
            }}
          >
            Entwurf löschen
          </button>
        )}
      </div>

      <InvoiceAttachments
        inv={inv}
        onChange={(next) =>
          // nur die Begleitpapiere übernehmen – ungespeicherte Eingaben im Formular bleiben
          setInv({
            ...inv,
            attachments: next.attachments,
            attachment_limits: next.attachment_limits,
            can_attach: next.can_attach,
          })
        }
      />
      {inv.corrections.length > 0 && (
        <section aria-labelledby="ie-corrections">
          <h3 id="ie-corrections">Gutschriften und Storno</h3>
          <ul>
            {inv.corrections.map((c) => (
              <li key={c.id}>
                {refButton(c)} vom {formatDate(c.date)}{" "}
                <span
                  className={`status-badge ${INVOICE_STATUS_CLASS[c.status] ?? ""}`}
                >
                  {c.status_label}
                </span>{" "}
                {c.gross_total ? money(c.gross_total) : ""}
              </li>
            ))}
          </ul>
        </section>
      )}
      <MailPanel<InvoiceDetail>
        id="ie-mail"
        what={inv.kind_label}
        defaultTo={inv.mail_to}
        mails={inv.mails}
        canSend={inv.can_send}
        sendUrl={`${INVOICES}/${inv.id}/send`}
        onSent={apply}
        note={mailNote(inv)}
      />
    </Section>
  );
}
