import {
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
  TEXT_KINDS,
  toNum,
  type CompanyData,
  type Partner,
  type PartnerContact,
  type QuoteCalc,
  type QuoteDetail,
  type QuoteLine,
  type QuoteSummary,
  type TaxRate,
  type TextTemplate,
} from "./types";

const STATUS_CLASS: Record<string, string> = {
  draft: "status-badge--draft",
  issued: "status-badge--follow",
  accepted: "status-badge--final",
  rejected: "status-badge--corrected",
  expired: "status-badge--corrected",
};

// =================================================================== Angebote: Liste

/** Angebote (0.28.0): Liste mit Status, Suche und „Neues Angebot“. */
export function Quotes({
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
  const [rows, setRows] = useState<QuoteSummary[] | null>(null);
  const [creating, setCreating] = useState(false);
  const mayEdit = can(me, "erp.sales.quotes");

  const load = useCallback(() => {
    const params = new URLSearchParams({ status: state });
    if (q.trim()) params.set("q", q.trim());
    api<QuoteSummary[]>(`${SALES}/quotes?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <QuoteEditor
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
      id="erp-quotes"
      title="Angebote"
      actions={
        mayEdit ? (
          <button
            type="button"
            className="primary"
            onClick={() => setCreating(!creating)}
            aria-expanded={creating}
          >
            + Neues Angebot
          </button>
        ) : undefined
      }
    >
      {creating && (
        <NewQuote
          onCreated={(id) => setSelected(id)}
          onCancel={() => setCreating(false)}
        />
      )}
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="qu-q" className="sr-only">
          Suche
        </label>
        <input
          id="qu-q"
          type="search"
          placeholder="Angebotsnummer, Kunde, Ihr Zeichen"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="qu-state" className="sr-only">
          Status
        </label>
        <select
          id="qu-state"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="open">Offene (Entwurf und ausgegeben)</option>
          <option value="draft">Entwürfe</option>
          <option value="issued">Ausgegeben</option>
          <option value="accepted">Angenommen</option>
          <option value="rejected">Abgelehnt</option>
          <option value="all">Alle</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Angebote für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Angebot</th>
                <th scope="col">Datum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Gültig bis</th>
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
                      {r.quote_number}
                    </button>
                  </td>
                  <td>{formatDate(r.quote_date)}</td>
                  <td>{r.partner}</td>
                  <td>{formatDate(r.valid_until)}</td>
                  <td>
                    <span
                      className={`status-badge ${STATUS_CLASS[r.status] ?? ""}`}
                    >
                      {r.status_label}
                    </span>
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

function NewQuote({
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
          const quote = await api<QuoteDetail>(`${SALES}/quotes`, {
            method: "POST",
            body: { partner_id: partner },
          });
          onCreated(quote.id);
        }, "Angebot angelegt.");
      }}
    >
      <label htmlFor="nq-partner">Kunde</label>
      <select
        id="nq-partner"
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
      {customers.length === 0 && (
        <p className="muted">
          Noch keine Kunden – unter „Kunden &amp; Lieferanten“ anlegen.
        </p>
      )}
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || !partner}
        >
          Angebot anlegen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

// =================================================================== Angebot bearbeiten

type HeadState = {
  partner_id: string;
  contact_id: string;
  form_id: string;
  quote_date: string;
  valid_until: string;
  price_mode: "net" | "gross";
  customer_reference: string;
  header_text: string;
  footer_text: string;
  discount_percent: string;
  discount_amount: string;
  labor_template_id: string;
  note: string;
};

function toHeadState(q: QuoteDetail): HeadState {
  return {
    partner_id: q.partner_id,
    contact_id: q.contact_id ?? "",
    form_id: q.form_id ?? "",
    quote_date: q.quote_date,
    valid_until: q.valid_until,
    price_mode: q.price_mode,
    customer_reference: q.customer_reference ?? "",
    header_text: q.header_text ?? "",
    footer_text: q.footer_text ?? "",
    discount_percent: numInput(q.discount_percent),
    discount_amount: numInput(q.discount_amount),
    labor_template_id: q.labor_template_id ?? "",
    note: q.note ?? "",
  };
}

function toBody(head: HeadState, lines: LineState[]) {
  const opt = (v: string) => (v.trim() ? v.trim() : null);
  return {
    partner_id: head.partner_id,
    contact_id: head.contact_id || null,
    form_id: head.form_id || null,
    quote_date: head.quote_date,
    valid_until: head.valid_until,
    price_mode: head.price_mode,
    customer_reference: opt(head.customer_reference),
    header_text: opt(head.header_text),
    footer_text: opt(head.footer_text),
    discount_percent: toNum(head.discount_percent),
    discount_amount: toNum(head.discount_amount),
    labor_template_id: head.labor_template_id || null,
    note: opt(head.note),
    lines: linesBody(lines),
  };
}

function QuoteEditor({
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
  const [quote, setQuote] = useState<QuoteDetail | null>(null);
  const [head, setHead] = useState<HeadState | null>(null);
  const [lines, setLines] = useState<LineState[]>([]);
  const [calc, setCalc] = useState<QuoteCalc | null>(null);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contacts, setContacts] = useState<PartnerContact[]>([]);
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [rates, setRates] = useState<TaxRate[]>([]);
  const [texts, setTexts] = useState<TextTemplate[]>([]);
  const action = useSubmit();

  const apply = useCallback((q: QuoteDetail) => {
    setQuote(q);
    setHead(toHeadState(q));
    setLines(q.lines.map(toLineState));
    setCalc(null);
    setDirty(false);
  }, []);

  useEffect(() => {
    api<QuoteDetail>(`${SALES}/quotes/${id}`)
      .then(apply)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Das Angebot konnte nicht geladen werden.",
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

  useEffect(() => {
    if (!head?.partner_id) return;
    api<PartnerContact[]>(`${ERP}/partners/${head.partner_id}/contacts`)
      .then((list) =>
        setContacts(
          Array.isArray(list)
            ? list.filter((c) => c.is_active || c.id === head.contact_id)
            : [],
        ),
      )
      .catch(() => setContacts([]));
  }, [head?.partner_id, head?.contact_id]);

  const editable = !!quote?.can_edit;
  const body = useMemo(
    () => (head ? toBody(head, lines) : null),
    [head, lines],
  );

  // Live-Berechnung (Preise, Rabatte, Steuer) – gleiche Regeln wie beim Speichern
  useEffect(() => {
    if (!editable || !body || !dirty) return;
    const t = window.setTimeout(() => {
      api<QuoteCalc>(`${SALES}/quotes/calculate`, { method: "POST", body })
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
  if (!quote || !head) return <p className="muted">Lade …</p>;

  const shown: QuoteLine[] = calc?.lines ?? quote.lines;
  const totals = calc ?? quote.totals;
  const mode = editable ? head.price_mode : quote.price_mode;
  const setH = (patch: Partial<HeadState>) => {
    setHead({ ...head, ...patch });
    setDirty(true);
  };
  const save = async () => {
    const saved = await api<QuoteDetail>(`${SALES}/quotes/${quote.id}`, {
      method: "PUT",
      body: { ...body, version: quote.version },
    });
    apply(saved);
    return saved;
  };
  const pdfUrl = `/api${SALES}/quotes/${quote.id}/pdf`;
  const templates = (kind: string) => texts.filter((t) => t.kind === kind);

  return (
    <>
      <Section
        id="erp-quote"
        title={`Angebot ${quote.quote_number}`}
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
          <span className={`status-badge ${STATUS_CLASS[quote.status] ?? ""}`}>
            {quote.status_label}
          </span>
          {quote.issued_at && (
            <span className="muted">
              {" "}
              · ausgegeben {formatDateTime(quote.issued_at)} von{" "}
              {quote.issued_by ?? "–"}
            </span>
          )}
          {quote.decided_at && (
            <span className="muted">
              {" "}
              · {quote.status_label.toLowerCase()}{" "}
              {formatDateTime(quote.decided_at)} von {quote.decided_by ?? "–"}
              {quote.decision_note ? ` (${quote.decision_note})` : ""}
            </span>
          )}
          {quote.order_id && quote.order_number && (
            <span className="muted">
              {" "}
              ·{" "}
              {quote.order_cancelled
                ? "zuletzt übernommen in"
                : "übernommen in"}{" "}
              <button
                type="button"
                className="link"
                onClick={() =>
                  quote.order_id && onOpen("sales-orders", quote.order_id)
                }
              >
                Auftrag {quote.order_number}
              </button>
              {quote.order_cancelled ? " (storniert)" : ""}
            </span>
          )}
        </p>
        {editable ? (
          <div className="form-grid form-grid--two">
            <fieldset>
              <legend>Kunde</legend>
              <label htmlFor="qe-partner">Kunde</label>
              <select
                id="qe-partner"
                value={head.partner_id}
                onChange={(e) =>
                  setH({ partner_id: e.target.value, contact_id: "" })
                }
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.partner_number} {c.name}
                  </option>
                ))}
              </select>
              <label htmlFor="qe-contact">
                Ansprechpartner <span className="field-hint">optional</span>
              </label>
              <select
                id="qe-contact"
                value={head.contact_id}
                onChange={(e) => setH({ contact_id: e.target.value })}
              >
                <option value="">– keiner –</option>
                {contacts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name}
                    {c.function ? ` · ${c.function}` : ""}
                  </option>
                ))}
              </select>
              <label htmlFor="qe-ref">
                Ihr Zeichen{" "}
                <span className="field-hint">
                  optional, z. B. Anfrage vom …
                </span>
              </label>
              <input
                id="qe-ref"
                maxLength={100}
                value={head.customer_reference}
                onChange={(e) => setH({ customer_reference: e.target.value })}
              />
              <p className="pre-line muted">{quote.recipient_address}</p>
            </fieldset>
            <fieldset>
              <legend>Angebot</legend>
              <label htmlFor="qe-date">Angebotsdatum</label>
              <input
                id="qe-date"
                type="date"
                value={head.quote_date}
                onChange={(e) => setH({ quote_date: e.target.value })}
              />
              <label htmlFor="qe-valid">Gültig bis</label>
              <input
                id="qe-valid"
                type="date"
                min={head.quote_date}
                value={head.valid_until}
                onChange={(e) => setH({ valid_until: e.target.value })}
              />
              <label htmlFor="qe-mode">Preisausweis</label>
              <select
                id="qe-mode"
                value={head.price_mode}
                onChange={(e) =>
                  setH({ price_mode: e.target.value as "net" | "gross" })
                }
              >
                <option value="net">netto zzgl. USt.</option>
                <option value="gross">brutto inkl. USt.</option>
              </select>
              <FormSelect
                id="qe-form"
                kind="quote"
                value={head.form_id}
                currentName={quote.form_name}
                onChange={(v) => setH({ form_id: v })}
              />
              <LaborSelect
                id="qe-labor"
                value={head.labor_template_id}
                templates={templates("labor")}
                onChange={(v) => setH({ labor_template_id: v })}
              />
              <label htmlFor="qe-note">
                Interne Notiz{" "}
                <span className="field-hint">wird nicht gedruckt</span>
              </label>
              <textarea
                id="qe-note"
                rows={2}
                value={head.note}
                onChange={(e) => setH({ note: e.target.value })}
              />
            </fieldset>
          </div>
        ) : (
          <dl className="facts">
            <dt>Kunde</dt>
            <dd className="pre-line">{quote.recipient_address}</dd>
            <dt>Angebotsdatum</dt>
            <dd>{formatDate(quote.quote_date)}</dd>
            <dt>Gültig bis</dt>
            <dd>{formatDate(quote.valid_until)}</dd>
            <FormInfo name={quote.form_name} />
            <dt>Preisausweis</dt>
            <dd>
              {quote.price_mode === "net"
                ? "netto zzgl. USt."
                : "brutto inkl. USt."}
            </dd>
            {quote.customer_reference && (
              <>
                <dt>Ihr Zeichen</dt>
                <dd>{quote.customer_reference}</dd>
              </>
            )}
            {quote.payment_terms && (
              <>
                <dt>Zahlungsbedingung</dt>
                <dd>{quote.payment_terms}</dd>
              </>
            )}
            {quote.shipping_terms && (
              <>
                <dt>Lieferbedingung</dt>
                <dd>{quote.shipping_terms}</dd>
              </>
            )}
            {quote.note && (
              <>
                <dt>Interne Notiz</dt>
                <dd className="pre-line">{quote.note}</dd>
              </>
            )}
          </dl>
        )}

        <TextField
          id="qe-header"
          label="Kopftext"
          value={editable ? head.header_text : (quote.header_text ?? "")}
          editable={editable}
          templates={templates("header")}
          onChange={(v) => setH({ header_text: v })}
        />

        <h3>Positionen</h3>
        <LinesTable
          editable={editable}
          lines={editable ? lines : quote.lines.map(toLineState)}
          shown={shown}
          rates={rates}
          lineTemplates={templates("line")}
          onChange={(fn) => {
            setLines(fn);
            setDirty(true);
          }}
          onOpen={onOpen}
          partnerId={head?.partner_id}
        />
        <TotalsBlock
          totals={totals}
          mode={mode}
          editable={editable}
          discountPercent={head.discount_percent}
          discountAmount={head.discount_amount}
          onDiscount={setH}
          problemsTitle="Vor dem Ausgeben zu klären:"
        />
        <LaborTotals totals={totals} />
        <TextField
          id="qe-footer"
          label="Schlusstext"
          value={editable ? head.footer_text : (quote.footer_text ?? "")}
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
                    "Angebot ausgeben? Danach sind Positionen, Preise und Anschrift festgeschrieben.",
                  )
                )
                  return;
                void action.run(async () => {
                  if (dirty) await save();
                  apply(
                    await api<QuoteDetail>(
                      `${SALES}/quotes/${quote.id}/issue`,
                      { method: "POST" },
                    ),
                  );
                }, "Angebot ausgegeben.");
              }}
            >
              Ausgeben
            </button>
          )}
          <a
            className="button-link"
            href={pdfUrl}
            target="_blank"
            rel="noopener"
          >
            {quote.status === "draft"
              ? "PDF-Vorschau (Entwurf)"
              : "PDF öffnen und drucken"}
          </a>
          {quote.can_decide && (
            <>
              <button
                type="button"
                onClick={() =>
                  void action.run(
                    async () =>
                      apply(
                        await api<QuoteDetail>(
                          `${SALES}/quotes/${quote.id}/decision`,
                          {
                            method: "POST",
                            body: {
                              decision: "accepted",
                              note:
                                window.prompt("Notiz zur Annahme (optional)") ||
                                null,
                            },
                          },
                        ),
                      ),
                    "Als angenommen markiert.",
                  )
                }
              >
                Angenommen
              </button>
              <button
                type="button"
                onClick={() =>
                  void action.run(
                    async () =>
                      apply(
                        await api<QuoteDetail>(
                          `${SALES}/quotes/${quote.id}/decision`,
                          {
                            method: "POST",
                            body: {
                              decision: "rejected",
                              note:
                                window.prompt(
                                  "Grund der Ablehnung (optional)",
                                ) || null,
                            },
                          },
                        ),
                      ),
                    "Als abgelehnt markiert.",
                  )
                }
              >
                Abgelehnt
              </button>
            </>
          )}
          {quote.can_order && (
            <button
              type="button"
              className="primary"
              onClick={() => {
                if (
                  !window.confirm(
                    quote.status === "issued"
                      ? "Angebot in einen Auftrag übernehmen? Das Angebot gilt damit als angenommen."
                      : "Angebot in einen Auftrag übernehmen?",
                  )
                )
                  return;
                void action.run(async () => {
                  const order = await api<{ id: string }>(
                    `${SALES}/quotes/${quote.id}/order`,
                    { method: "POST" },
                  );
                  onOpen("sales-orders", order.id);
                }, "Auftrag angelegt.");
              }}
            >
              In Auftrag übernehmen
            </button>
          )}
          {can(me, "erp.sales.quotes") && quote.status !== "draft" && (
            <button
              type="button"
              onClick={() =>
                void action.run(async () => {
                  const copy = await api<QuoteDetail>(
                    `${SALES}/quotes/${quote.id}/copy`,
                    { method: "POST" },
                  );
                  onSelect(copy.id);
                  apply(copy);
                }, "Als neues Angebot kopiert.")
              }
            >
              Als neues Angebot kopieren
            </button>
          )}
          {editable && (
            <button
              type="button"
              className="danger"
              onClick={() => {
                if (!window.confirm("Diesen Angebotsentwurf löschen?")) return;
                void action.run(async () => {
                  await api(`${SALES}/quotes/${quote.id}`, {
                    method: "DELETE",
                  });
                  onBack();
                }, "Entwurf gelöscht.");
              }}
            >
              Entwurf löschen
            </button>
          )}
        </div>
        <MailPanel<QuoteDetail>
          key={`mail-${quote.status}`}
          id="qe-mail"
          what="Angebot"
          defaultTo={quote.mail_to}
          mails={quote.mails}
          canSend={!!quote.can_send}
          sendUrl={`${SALES}/quotes/${quote.id}/send`}
          onSent={apply}
        />
      </Section>
    </>
  );
}

// =================================================================== Einstellungen

const COMPANY_FIELDS: [keyof CompanyData, string, number, string?][] = [
  ["name", "Name der Organisation", 200],
  ["name2", "Zusatz, z. B. Betrieb", 200],
  ["street", "Straße und Hausnummer", 200],
  ["postal_code", "PLZ", 10],
  ["city", "Ort", 100],
  ["phone", "Telefon", 50],
  ["email", "E-Mail", 254],
  ["invoice_contact", "Ansprechpartner für Rechnungen", 200, "für die XRechnung (Kunden mit Leitweg-ID) Pflicht – mit Telefon und E-Mail"],
  ["website", "Internet", 200],
  ["bank_name", "Bank", 100],
  ["iban", "IBAN", 40, "z. B. DE02 1203 0000 0000 2020 51"],
  ["bic", "BIC", 11],
  ["vat_id", "USt-IdNr.", 20],
  ["tax_number", "Steuernummer", 30],
  ["register_court", "Registergericht", 100],
  ["register_number", "Registernummer", 50, "z. B. HRB 1234"],
  ["managing_directors", "Geschäftsführung", 300],
  ["footer_note", "Zusatztext unter jedem Beleg", 500],
];

/** Firmendaten für Briefkopf und Fußzeile aller Belege (Pflichtangaben auf Geschäftsbriefen). */
export function CompanySettings({ me }: { me: Me }) {
  const editable = can(me, "erp.company.manage");
  const [data, setData] = useState<CompanyData | null>(null);
  const save = useSubmit();
  useEffect(() => {
    api<CompanyData>(`${SALES}/company`)
      .then(setData)
      .catch(() => setData(null));
  }, []);
  if (!data) return <p className="muted">Lade …</p>;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = Object.fromEntries(
      Object.entries(data).map(([k, v]) => [
        k,
        typeof v === "string" ? v.trim() || null : v,
      ]),
    );
    void save.run(
      async () =>
        setData(
          await api<CompanyData>(`${SALES}/company`, { method: "PUT", body }),
        ),
      "Firmendaten gespeichert.",
    );
  };
  return (
    <Section id="erp-company" title="Firmendaten für Belege">
      <p className="muted">
        Erscheinen im Briefkopf, in der Absenderzeile und in der Fußzeile von
        Angeboten und später Auftragsbestätigungen, Lieferscheinen und
        Rechnungen. Das Logo kommt aus sys → Organisation. Bitte die
        Pflichtangaben für Geschäftsbriefe vollständig pflegen.
      </p>
      <form className="form-grid" onSubmit={submit}>
        <fieldset disabled={!editable}>
          {COMPANY_FIELDS.map(([key, label, max, hint]) => (
            <div key={key} className="form-grid">
              <label htmlFor={`co-${key}`}>
                {label} {hint && <span className="field-hint">{hint}</span>}
              </label>
              <input
                id={`co-${key}`}
                maxLength={max}
                value={(data[key] as string | null) ?? ""}
                onChange={(e) =>
                  setData({
                    ...data,
                    [key]:
                      key === "iban" || key === "bic"
                        ? e.target.value.toUpperCase()
                        : e.target.value,
                  })
                }
              />
            </div>
          ))}
          <label htmlFor="co-days">
            Gültigkeit neuer Angebote in Tagen{" "}
            <span className="field-hint">Vorschlag für „Gültig bis“</span>
          </label>
          <input
            id="co-days"
            type="number"
            min={1}
            max={365}
            value={data.quote_validity_days}
            onChange={(e) =>
              setData({ ...data, quote_validity_days: Number(e.target.value) })
            }
          />
        </fieldset>
        {editable && (
          <div>
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
          </div>
        )}
      </form>
      {save.feedback}
    </Section>
  );
}

/** Textbausteine für Kopftext, Schlusstext und Freitextzeilen. */
export function TextTemplates({ me }: { me: Me }) {
  const editable = can(me, "erp.sales.texts");
  const [rows, setRows] = useState<TextTemplate[]>([]);
  const [form, setForm] = useState<{
    id: string | null;
    kind: string;
    name: string;
    text: string;
    is_active: boolean;
    is_default: boolean;
  } | null>(null);
  const reload = useCallback(() => {
    api<TextTemplate[]>(`${SALES}/texts`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, []);
  useEffect(reload, [reload]);
  const save = useSubmit(reload);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    const body = {
      kind: form.kind,
      name: form.name,
      text: form.text,
      is_active: form.is_active,
      is_default: form.kind === "labor" && form.is_default,
    };
    void save
      .run(
        () =>
          api(form.id ? `${SALES}/texts/${form.id}` : `${SALES}/texts`, {
            method: form.id ? "PUT" : "POST",
            body,
          }),
        "Textbaustein gespeichert.",
      )
      .then((ok) => ok && setForm(null));
  };
  return (
    <Section
      id="erp-texts"
      title="Textbausteine"
      actions={
        editable && !form ? (
          <button
            type="button"
            className="primary"
            onClick={() =>
              setForm({
                id: null,
                kind: "header",
                name: "",
                text: "",
                is_active: true,
                is_default: false,
              })
            }
          >
            + Textbaustein
          </button>
        ) : undefined
      }
    >
      <p className="muted">
        Vorlagen für Kopftext, Schlusstext und Freitextzeilen in Angeboten und
        weiteren Belegen. Der „Hinweis Lohnanteil“ steht auf Rechnungen unter
        den Summen; der Platzhalter {"{lohnanteil}"} wird durch die Summe
        Lohnanteil (netto) ersetzt.
      </p>
      {form && (
        <form className="form-grid" onSubmit={submit}>
          <label htmlFor="tx-kind">Art</label>
          <select
            id="tx-kind"
            value={form.kind}
            disabled={!!form.id}
            onChange={(e) => setForm({ ...form, kind: e.target.value })}
          >
            {Object.entries(TEXT_KINDS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <label htmlFor="tx-name">Name</label>
          <input
            id="tx-name"
            maxLength={100}
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <label htmlFor="tx-text">Text</label>
          <textarea
            id="tx-text"
            rows={4}
            maxLength={5000}
            required
            value={form.text}
            onChange={(e) => setForm({ ...form, text: e.target.value })}
          />
          <label className="checkbox" htmlFor="tx-active">
            <input
              id="tx-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(e) =>
                setForm({ ...form, is_active: e.target.checked })
              }
            />
            Aktiv
          </label>
          {form.kind === "labor" && (
            <>
              <p className="field-hint">
                Der Text muss {"{lohnanteil}"} enthalten, z. B. „… einen Anteil
                für die Arbeitsleistung von {"{lohnanteil}"} (netto) …“. Bitte
                den Wortlaut rechtlich prüfen – Gesetze ändern sich.
              </p>
              <label className="checkbox" htmlFor="tx-default">
                <input
                  id="tx-default"
                  type="checkbox"
                  checked={form.is_default}
                  onChange={(e) =>
                    setForm({ ...form, is_default: e.target.checked })
                  }
                />
                Vorschlag für neue Rechnungen
              </label>
            </>
          )}
          <div className="button-row">
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
            <button type="button" onClick={() => setForm(null)}>
              Abbrechen
            </button>
          </div>
        </form>
      )}
      {save.feedback}
      {rows.length === 0 ? (
        <p className="muted">Noch keine Textbausteine.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Art</th>
                <th scope="col">Name</th>
                <th scope="col">Text</th>
                <th scope="col">Status</th>
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                  <td>{r.kind_label}</td>
                  <td>{r.name}</td>
                  <td className="pre-line">
                    {r.text.length > 160 ? `${r.text.slice(0, 160)} …` : r.text}
                  </td>
                  <td>
                    {r.is_active ? "aktiv" : "inaktiv"}
                    {r.is_default ? " · Vorschlag" : ""}
                  </td>
                  {editable && (
                    <td>
                      <button
                        type="button"
                        className="small"
                        onClick={() =>
                          setForm({
                            id: r.id,
                            kind: r.kind,
                            name: r.name,
                            text: r.text,
                            is_active: r.is_active,
                            is_default: !!r.is_default,
                          })
                        }
                      >
                        Ändern
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}
