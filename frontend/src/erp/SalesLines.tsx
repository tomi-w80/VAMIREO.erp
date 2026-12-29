/**
 * Gemeinsame Bausteine der Belege in der Auftragsbearbeitung (Angebot, Auftrag):
 * Positionstabelle mit Live-Werten, Summenblock mit Gesamtrabatt, Kopf-/Schlusstext.
 */
import { useState } from "react";
import { api, formatDate, formatDateTime } from "../api";
import { useSubmit } from "../components/admin/common";
import { ItemPicker } from "./Boms";
import { FibuSelect, useFibuLists } from "./FibuSelect";
import { ItemThumb, useMainPhotos } from "./ItemPhotos";
import { useMailText } from "./MailText";
import {
  fmtMoney,
  fmtNum,
  numInput,
  toNum,
  type ItemSummary,
  type QuoteLine,
  type QuoteTotals,
  type SalesMail,
  type TaxRate,
  type TextTemplate,
} from "./types";

export type Open = (
  page:
    | "items"
    | "quotes"
    | "sales-orders"
    | "deliveries"
    | "returns"
    | "invoices",
  extra?: string,
) => void;

export const money = (value: string | null | undefined) =>
  value === null || value === undefined ? "–" : fmtMoney(value);

export type LineState = {
  key: string;
  kind: "item" | "text";
  item_id: string | null;
  item_number: string | null;
  unit: string | null;
  description: string;
  quantity: string;
  /** leer = Preis aus der Preistabelle */
  unit_price: string;
  per_quantity: string;
  discount_percent: string;
  discount_amount: string;
  tax_rate_id: string;
  /** nur Aufträge */
  delivery_date: string;
  /** nur Aufträge (0.35.0): fester Positionsschlüssel – Lieferscheine verweisen darauf */
  line_key: string | null;
  /** nur Rechnungen (0.3.2, Nr. 84): Gegenkonto und Kostenstelle; leer = aus dem Verkaufspreis */
  contra_account: string;
  cost_center: string;
};

/** Gegenkonto und Kostenstelle einer berechneten Rechnungsposition (0.3.2, Nr. 84) */
const fibuOf = (l: QuoteLine | undefined) =>
  (l ?? {}) as { contra_account?: string | null; cost_center?: string | null };

let lineSeq = 0;
export const lineKey = () => `l${++lineSeq}`;

export function toLineState(l: QuoteLine): LineState {
  const manual = l.price_source === "manuell";
  const fibu = l as { contra_account?: string | null; cost_center?: string | null };
  return {
    key: lineKey(),
    kind: l.kind,
    item_id: l.item_id,
    item_number: l.item_number,
    unit: l.unit_code,
    description: l.description,
    quantity: numInput(l.quantity),
    unit_price: manual ? numInput(l.unit_price) : "",
    per_quantity: manual ? numInput(l.per_quantity) : "",
    discount_percent: numInput(l.discount_percent),
    discount_amount: numInput(l.discount_amount),
    tax_rate_id: l.tax_rate_id ?? "",
    delivery_date: l.delivery_date ?? "",
    line_key: l.line_key ?? null,
    contra_account: fibu.contra_account ?? "",
    cost_center: fibu.cost_center ?? "",
  };
}

function emptyLine(kind: "item" | "text"): LineState {
  return {
    key: lineKey(),
    kind,
    item_id: null,
    item_number: null,
    unit: null,
    description: "",
    quantity: kind === "item" ? "1" : "",
    unit_price: "",
    per_quantity: "",
    discount_percent: "",
    discount_amount: "",
    tax_rate_id: "",
    delivery_date: "",
    line_key: null,
    contra_account: "",
    cost_center: "",
  };
}

/** Positionen für die Schnittstelle (Angebot, Auftrag, Rechnung mit Fibu-Angaben). */
export function linesBody(lines: LineState[], withDelivery = false, withFibu = false) {
  return lines.map((l) => ({
    kind: l.kind,
    description: l.description,
    item_id: l.item_id,
    quantity: l.kind === "item" ? toNum(l.quantity) : null,
    unit_price: l.kind === "item" ? toNum(l.unit_price) : null,
    per_quantity:
      l.kind === "item" && l.unit_price.trim()
        ? (toNum(l.per_quantity) ?? "1")
        : null,
    discount_percent: l.kind === "item" ? toNum(l.discount_percent) : null,
    discount_amount: l.kind === "item" ? toNum(l.discount_amount) : null,
    tax_rate_id: l.kind === "item" && l.tax_rate_id ? l.tax_rate_id : null,
    ...(withDelivery
      ? {
          delivery_date:
            l.kind === "item" && l.delivery_date ? l.delivery_date : null,
          line_key: l.line_key,
        }
      : {}),
    ...(withFibu && l.kind === "item"
      ? {
          contra_account: l.contra_account.trim() || null,
          cost_center: l.cost_center.trim() || null,
        }
      : {}),
  }));
}

type Update = (fn: (lines: LineState[]) => LineState[]) => void;

/** Positionstabelle: bearbeitbar (Entwurf) oder festgeschrieben. */
/** Leere Auswahl einer Rechnungsposition: Wert aus dem Verkaufspreis (Nr. 84, 89). */
const fromPrice = (v: string | null | undefined) => (v ? `– aus dem Preis (${v}) –` : "– aus dem Preis –");

export function LinesTable({
  editable,
  lines,
  shown,
  rates,
  lineTemplates,
  onChange,
  onOpen,
  withDelivery = false,
  withFibu = false,
  minDate,
  partnerId,
}: {
  editable: boolean;
  /** Eingaben (Entwurf) bzw. aus den gespeicherten Positionen erzeugt */
  lines: LineState[];
  /** berechnete Werte je Zeile (gleiche Reihenfolge) */
  shown: QuoteLine[];
  rates: TaxRate[];
  lineTemplates: TextTemplate[];
  onChange: Update;
  onOpen: Open;
  /** Aufträge: Liefertermin je Position und Bestandsanzeige */
  withDelivery?: boolean;
  /** Rechnungen (0.3.2, Nr. 84): Gegenkonto und Kostenstelle je Position */
  withFibu?: boolean;
  minDate?: string;
  /** Kunde: Artikelsuche auch über die Kundenartikelnummer (0.7.0) */
  partnerId?: string | null;
}) {
  const fibuLists = useFibuLists(withFibu && editable);
  const photos = useMainPhotos(lines.map((l) => l.item_id));
  const setL = (key: string, patch: Partial<LineState>) =>
    onChange((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const move = (index: number, delta: number) =>
    onChange((ls) => {
      const next = [...ls];
      const [row] = next.splice(index, 1);
      next.splice(index + delta, 0, row);
      return next;
    });
  const remove = (key: string) =>
    onChange((ls) => ls.filter((x) => x.key !== key));
  const addItem = (item: ItemSummary) =>
    onChange((ls) => [
      ...ls,
      {
        ...emptyLine("item"),
        item_id: item.id,
        item_number: item.item_number,
        unit: item.unit,
      },
    ]);
  const addText = (text = "") =>
    onChange((ls) => [...ls, { ...emptyLine("text"), description: text }]);
  const columns = (withDelivery ? 9 : 8) + (editable ? 1 : 0);

  return (
    <>
      <div className="table-wrap">
        <table className={`quote-lines${withDelivery ? " with-delivery" : ""}`}>
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col">Artikel</th>
              <th scope="col" className="num">
                Menge
              </th>
              <th scope="col" className="num">
                Einzelpreis
              </th>
              <th scope="col" className="num">
                Rabatt %
              </th>
              <th scope="col" className="num">
                Rabatt €
              </th>
              <th scope="col">USt.</th>
              {withDelivery && <th scope="col">Liefertermin</th>}
              <th scope="col" className="num">
                Betrag
              </th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          {lines.map((l, index, all) => {
              const c = shown[index];
              const itemNo = all
                .slice(0, index + 1)
                .filter((x) => x.kind === "item").length;
              const label = l.item_number ?? itemNo.toString();
              if (l.kind === "text") {
                return (
                  <tbody key={l.key} className="line-group">
                  <tr className="text-line">
                    <td>–</td>
                    <td colSpan={columns - 1 - (editable ? 1 : 0)}>
                      {editable ? (
                        <textarea
                          aria-label={`Freitext Zeile ${index + 1}`}
                          rows={2}
                          value={l.description}
                          onChange={(e) =>
                            setL(l.key, { description: e.target.value })
                          }
                        />
                      ) : (
                        <span className="pre-line">{l.description}</span>
                      )}
                    </td>
                    {editable && (
                      <LineActions
                        index={index}
                        count={lines.length}
                        onMove={move}
                        onRemove={() => remove(l.key)}
                      />
                    )}
                  </tr>
                  </tbody>
                );
              }
              return (
                <tbody key={l.key} className="line-group">
                <tr className="line-main">
                  <td rowSpan={2}>{itemNo}</td>
                  <td className="line-item">
                    {l.item_id && (
                      <ItemThumb
                        item={{ id: l.item_id, item_number: l.item_number ?? "", photo_id: photos[l.item_id] }}
                      />
                    )}
                    <button
                      type="button"
                      className="link"
                      onClick={() => l.item_id && onOpen("items", l.item_id)}
                    >
                      {l.item_number}
                    </button>
                    {c?.customer_item_number && (
                      <span className="muted"> · Ihre Art.-Nr. {c.customer_item_number}</span>
                    )}
                  </td>
                  <td className="num">
                    {editable ? (
                      <input
                        className="qty-input"
                        inputMode="decimal"
                        aria-label={`Menge ${label}`}
                        value={l.quantity}
                        onChange={(e) =>
                          setL(l.key, { quantity: e.target.value })
                        }
                      />
                    ) : (
                      fmtNum(l.quantity || null)
                    )}{" "}
                    {l.unit ?? c?.unit_code}
                    {withDelivery &&
                      c?.stock !== null &&
                      c?.stock !== undefined && (
                        <span
                          className={`field-hint block${c.shortage ? " shortage" : ""}`}
                        >
                          {c.shortage ? "⚠ " : ""}Bestand {fmtNum(c.stock)}
                          {c.shortage ? " – Fehlmenge" : ""}
                        </span>
                      )}
                  </td>
                  <td className="num">
                    {editable ? (
                      <>
                        <input
                          className="qty-input"
                          inputMode="decimal"
                          aria-label={`Einzelpreis ${label}`}
                          placeholder={
                            c?.unit_price
                              ? fmtMoney(c.unit_price).replace(/\s€$/, "")
                              : "Preis"
                          }
                          value={l.unit_price}
                          onChange={(e) =>
                            setL(l.key, { unit_price: e.target.value })
                          }
                        />
                        {c?.price_source && (
                          <span className="field-hint block">
                            {c.price_source === "manuell"
                              ? "fest"
                              : c.price_source}
                          </span>
                        )}
                      </>
                    ) : (
                      money(c?.unit_price)
                    )}
                    {c?.per_quantity && c.per_quantity !== "1" && (
                      <span className="field-hint block">
                        je {fmtNum(c.per_quantity)}
                      </span>
                    )}
                  </td>
                  <td className="num">
                    {editable ? (
                      <input
                        className="qty-input narrow"
                        inputMode="decimal"
                        aria-label={`Rabatt in Prozent ${label}`}
                        value={l.discount_percent}
                        onChange={(e) =>
                          setL(l.key, { discount_percent: e.target.value })
                        }
                      />
                    ) : (
                      l.discount_percent && `${l.discount_percent} %`
                    )}
                  </td>
                  <td className="num">
                    {editable ? (
                      <input
                        className="qty-input narrow"
                        inputMode="decimal"
                        aria-label={`Rabatt in Euro ${label}`}
                        value={l.discount_amount}
                        onChange={(e) =>
                          setL(l.key, { discount_amount: e.target.value })
                        }
                      />
                    ) : (
                      l.discount_amount && money(toNum(l.discount_amount))
                    )}
                  </td>
                  <td>
                    {editable ? (
                      <select
                        aria-label={`Steuersatz ${label}`}
                        value={l.tax_rate_id || c?.tax_rate_id || ""}
                        onChange={(e) =>
                          setL(l.key, { tax_rate_id: e.target.value })
                        }
                      >
                        <option value="">– wählen –</option>
                        {rates
                          .filter(
                            (r) =>
                              r.is_active ||
                              r.id === (l.tax_rate_id || c?.tax_rate_id),
                          )
                          .map((r) => (
                            <option key={r.id} value={r.id}>
                              {fmtNum(r.rate)} %
                            </option>
                          ))}
                      </select>
                    ) : c?.tax_rate !== null && c?.tax_rate !== undefined ? (
                      `${fmtNum(c.tax_rate)} %`
                    ) : (
                      "–"
                    )}
                  </td>
                  {withDelivery && (
                    <td>
                      {editable ? (
                        <input
                          type="date"
                          className="date-input"
                          aria-label={`Liefertermin ${label}`}
                          min={minDate}
                          value={l.delivery_date}
                          onChange={(e) =>
                            setL(l.key, { delivery_date: e.target.value })
                          }
                        />
                      ) : (
                        formatDate(l.delivery_date || null)
                      )}
                    </td>
                  )}
                  <td className="num">
                    <strong>{money(c?.line_total)}</strong>
                  </td>
                  {editable && (
                    <LineActions
                      index={index}
                      count={lines.length}
                      rowSpan={2}
                      onMove={move}
                      onRemove={() => remove(l.key)}
                    />
                  )}
                </tr>
                <tr className="line-desc">
                  <td colSpan={columns - 1 - (editable ? 1 : 0)}>
                    {editable ? (
                      <textarea
                        aria-label={`Beschreibung ${label}`}
                        rows={2}
                        placeholder={
                          c?.description ?? "Bezeichnung aus dem Artikel"
                        }
                        value={l.description}
                        onChange={(e) =>
                          setL(l.key, { description: e.target.value })
                        }
                      />
                    ) : (
                      <span className="pre-line"> {l.description}</span>
                    )}
                    {withFibu && editable && (
                      <span className="fibu-fields">
                        <label>
                          <span aria-hidden="true">Gegenkonto</span>
                          <FibuSelect
                            kind="contra"
                            ariaLabel={`Gegenkonto ${label}`}
                            lists={fibuLists}
                            emptyLabel={fromPrice(fibuOf(c).contra_account)}
                            value={l.contra_account}
                            onChange={(v) => setL(l.key, { contra_account: v })}
                          />
                        </label>
                        <label>
                          <span aria-hidden="true">Kostenstelle</span>
                          <FibuSelect
                            kind="cost"
                            ariaLabel={`Kostenstelle ${label}`}
                            lists={fibuLists}
                            emptyLabel={fromPrice(fibuOf(c).cost_center)}
                            value={l.cost_center}
                            onChange={(v) => setL(l.key, { cost_center: v })}
                          />
                        </label>
                        <span className="field-hint">„aus dem Preis“ = Wert des Verkaufspreises</span>
                      </span>
                    )}
                    {withFibu && !editable && (l.contra_account || l.cost_center) && (
                      <span className="field-hint block">
                        {[l.contra_account && `Gegenkonto ${l.contra_account}`, l.cost_center && `Kostenstelle ${l.cost_center}`]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    )}
                    {c?.problems?.map((p) => (
                      <span key={p} className="error block">
                        {p}
                      </span>
                    ))}
                  </td>
                </tr>
                </tbody>
              );
            })}
        </table>
      </div>
      {editable && (
        <div className="add-lines">
          <ItemPicker id="qe-add" label="Artikel hinzufügen" onPick={addItem} partnerId={partnerId} />
          <div className="button-row">
            <button type="button" onClick={() => addText()}>
              + Freitextzeile
            </button>
            {lineTemplates.length > 0 && (
              <select
                aria-label="Freitextzeile aus Textbaustein"
                value=""
                onChange={(e) =>
                  e.target.value &&
                  addText(
                    lineTemplates.find((t) => t.id === e.target.value)?.text,
                  )
                }
              >
                <option value="">Textbaustein einfügen …</option>
                {lineTemplates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      )}
    </>
  );
}

/** Summen mit Gesamtrabatt und Steuerausweis; im Entwurf mit Rabattfeldern und Hinweisen. */
export function TotalsBlock({
  totals,
  mode,
  editable,
  discountPercent,
  discountAmount,
  onDiscount,
  problemsTitle,
}: {
  totals: QuoteTotals;
  mode: "net" | "gross";
  editable: boolean;
  discountPercent: string;
  discountAmount: string;
  onDiscount: (patch: {
    discount_percent?: string;
    discount_amount?: string;
  }) => void;
  problemsTitle: string;
}) {
  return (
    <>
      <div className="quote-totals">
        {editable && (
          <fieldset className="quote-discount">
            <legend>Gesamtrabatt</legend>
            <label htmlFor="qe-dp">in %</label>
            <input
              id="qe-dp"
              className="qty-input"
              inputMode="decimal"
              value={discountPercent}
              onChange={(e) => onDiscount({ discount_percent: e.target.value })}
            />
            <label htmlFor="qe-da">als Betrag (€)</label>
            <input
              id="qe-da"
              className="qty-input"
              inputMode="decimal"
              value={discountAmount}
              onChange={(e) => onDiscount({ discount_amount: e.target.value })}
            />
          </fieldset>
        )}
        <dl className="totals">
          {totals.discount_total !== "0" && (
            <>
              <dt>Summe Positionen</dt>
              <dd>{money(totals.subtotal)}</dd>
              <dt>abzgl. Rabatt</dt>
              <dd>−{money(totals.discount_total)}</dd>
            </>
          )}
          {mode === "gross" ? (
            <>
              <dt className="strong">Gesamtbetrag (inkl. USt.)</dt>
              <dd className="strong">{money(totals.gross_total)}</dd>
              {totals.taxes.map((t) => (
                <FragmentRow
                  key={t.rate}
                  label={`darin USt. ${fmtNum(t.rate)} % auf ${money(t.net)}`}
                  value={money(t.tax)}
                />
              ))}
              <dt>Nettobetrag</dt>
              <dd>{money(totals.net_total)}</dd>
            </>
          ) : (
            <>
              <dt className="strong">Summe netto</dt>
              <dd className="strong">{money(totals.net_total)}</dd>
              {totals.taxes.map((t) => (
                <FragmentRow
                  key={t.rate}
                  label={`zzgl. USt. ${fmtNum(t.rate)} % auf ${money(t.net)}`}
                  value={money(t.tax)}
                />
              ))}
              <dt className="strong">Gesamtbetrag</dt>
              <dd className="strong">{money(totals.gross_total)}</dd>
            </>
          )}
        </dl>
      </div>
      {editable && totals.problems.length > 0 && (
        <div className="changes" role="status">
          <strong>{problemsTitle}</strong>
          <ul>
            {totals.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function FragmentRow({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </>
  );
}

function LineActions({
  index,
  count,
  rowSpan,
  onMove,
  onRemove,
}: {
  index: number;
  count: number;
  rowSpan?: number;
  onMove: (i: number, d: number) => void;
  onRemove: () => void;
}) {
  return (
    <td className="line-actions" rowSpan={rowSpan}>
      <button
        type="button"
        className="small"
        aria-label={`Zeile ${index + 1} nach oben`}
        disabled={index === 0}
        onClick={() => onMove(index, -1)}
      >
        ↑
      </button>
      <button
        type="button"
        className="small"
        aria-label={`Zeile ${index + 1} nach unten`}
        disabled={index === count - 1}
        onClick={() => onMove(index, 1)}
      >
        ↓
      </button>
      <button
        type="button"
        className="small"
        aria-label={`Zeile ${index + 1} entfernen`}
        onClick={onRemove}
      >
        ✕
      </button>
    </td>
  );
}

/** Auswahl „Hinweis Lohnanteil“ im Belegkopf (Angebot und Auftrag, 1.1.0, Nr. 91). */
export function LaborSelect({
  id,
  value,
  templates,
  onChange,
}: {
  id: string;
  value: string;
  templates: TextTemplate[];
  onChange: (value: string) => void;
}) {
  return (
    <>
      <label htmlFor={id}>
        Hinweis Lohnanteil{" "}
        <span className="field-hint">Textvorlage, Summe wird eingesetzt</span>
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">– ohne Hinweistext –</option>
        {templates.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
            {t.is_default ? " (Vorschlag)" : ""}
          </option>
        ))}
      </select>
    </>
  );
}

/** Summe Lohnanteil netto und Hinweistext unter den Summen (wie auf dem PDF). */
export function LaborTotals({ totals }: { totals: QuoteTotals }) {
  return (
    <>
      {totals.labor_total && totals.labor_total !== "0" && (
        <dl className="totals labor-total">
          <dt>darin Arbeitsleistung (netto)</dt>
          <dd>{money(totals.labor_total)}</dd>
        </dl>
      )}
      {totals.labor_text && (
        <p className="pre-line labor-text">{totals.labor_text}</p>
      )}
    </>
  );
}

export function TextField({
  id,
  label,
  value,
  editable,
  templates,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  editable: boolean;
  templates: TextTemplate[];
  onChange: (value: string) => void;
}) {
  if (!editable) {
    return value ? (
      <div className="text-block">
        <h3>{label}</h3>
        <p className="pre-line">{value}</p>
      </div>
    ) : null;
  }
  return (
    <div className="form-grid text-block">
      <label htmlFor={id}>
        {label} <span className="field-hint">optional, wird gedruckt</span>
      </label>
      {templates.length > 0 && (
        <select
          aria-label={`${label} aus Textbaustein`}
          value=""
          onChange={(e) =>
            e.target.value &&
            onChange(
              templates.find((t) => t.id === e.target.value)?.text ?? value,
            )
          }
        >
          <option value="">Textbaustein übernehmen …</option>
          {templates.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      )}
      <textarea
        id={id}
        rows={3}
        maxLength={5000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

/** Versand per E-Mail mit Protokoll (Angebot, Auftragsbestätigung). */
export function MailPanel<T>({
  id,
  what,
  defaultTo,
  mails,
  canSend,
  sendUrl,
  onSent,
  note,
  draftUrl,
}: {
  id: string;
  /** z. B. „Angebot“ */
  what: string;
  defaultTo: string | null | undefined;
  mails: SalesMail[] | undefined;
  canSend: boolean;
  sendUrl: string;
  onSent: (result: T) => void;
  note?: string;
  /** Vorbelegung von Betreff und Text (Vorgabe: …/mail-draft statt …/send) */
  draftUrl?: string;
}) {
  const [to, setTo] = useState(defaultTo ?? "");
  const send = useSubmit();
  const text = useMailText(id, draftUrl ?? sendUrl.replace(/\/send$/, "/mail-draft"));
  const log = mails ?? [];
  if (!canSend && log.length === 0) return null;
  return (
    <section aria-labelledby={`${id}-title`} className="mail-panel">
      <h3 id={`${id}-title`}>Per E-Mail senden</h3>
      {canSend && (
        <form
          className="form-grid"
          onSubmit={(e) => {
            e.preventDefault();
            void send.run(async () => {
              const trimmed = to.trim();
              onSent(
                await api<T>(sendUrl, {
                  method: "POST",
                  body: {
                    to:
                      trimmed && trimmed !== (defaultTo ?? "") ? trimmed : null,
                    ...text.payload(),
                  },
                }),
              );
              text.reset();
            }, `${what} per E-Mail versendet.`);
          }}
        >
          <label htmlFor={`${id}-to`}>
            Empfänger{" "}
            <span className="field-hint">
              Ansprechpartner, sonst Kunde; abweichende Adresse möglich
            </span>
          </label>
          <input
            id={`${id}-to`}
            type="email"
            maxLength={254}
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
          {note && <p className="field-hint">{note}</p>}
          {text.fields}
          <div>
            <button type="submit" disabled={send.busy || !to.trim() || text.invalid}>
              {log.some((m) => m.status === "ok")
                ? "Erneut per E-Mail senden"
                : "Per E-Mail senden"}
            </button>
          </div>
        </form>
      )}
      {send.feedback}
      {log.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Zeitpunkt</th>
                <th scope="col">Ergebnis</th>
                <th scope="col">Empfänger</th>
                {log.some((m) => m.revision) && <th scope="col">Fassung</th>}
                <th scope="col">von</th>
              </tr>
            </thead>
            <tbody>
              {log.map((m, i) => (
                <tr key={i}>
                  <td>{formatDateTime(m.sent_at)}</td>
                  <td>
                    {m.status === "ok" ? (
                      <span className="badge badge--ok">versendet</span>
                    ) : (
                      <span className="badge badge--warn">
                        Fehler: {m.error}
                      </span>
                    )}
                  </td>
                  <td>{m.recipient ?? "–"}</td>
                  {log.some((x) => x.revision) && (
                    <td>{m.revision ? `${m.revision}.` : "–"}</td>
                  )}
                  <td>{m.sent_by ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
