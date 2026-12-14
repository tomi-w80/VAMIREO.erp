import { useEffect, useState } from "react";
import { api, ApiError, formatDate, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ItemPicker } from "./Boms";
import { FormInfo, FormSelect } from "./Forms";
import {
  ERP,
  fmtMoney,
  fmtNum,
  numInput,
  PURCHASE,
  toNum,
  type ItemSummary,
  type OrderDetail,
  type Partner,
} from "./types";

type Open = (page: "items" | "orders" | "receipts", extra?: string) => void;

/**
 * Formular der Bestellung (0.37.5, Nr. 70 B2): wird sofort gespeichert – auch nach der Freigabe,
 * denn das PDF entsteht bei jedem Abruf neu. Ohne Recht zur Freigabe nur die Anzeige.
 */
export function PurchaseFormChoice({
  order,
  onChange,
}: {
  order: OrderDetail;
  onChange: (order: OrderDetail) => void;
}) {
  const action = useSubmit();
  if (!order.can_choose_form)
    return (
      <dl className="facts">
        <FormInfo name={order.form_name ?? null} />
      </dl>
    );
  return (
    <div className="form-grid">
      <FormSelect
        id={`po-form-${order.id}`}
        kind="purchase"
        value={order.form_id ?? ""}
        currentName={order.form_name ?? null}
        onChange={(v) =>
          void action.run(async () => {
            onChange(
              await api<OrderDetail>(`${PURCHASE}/orders/${order.id}/form`, {
                method: "PUT",
                body: { form_id: v || null },
              }),
            );
          }, "Formular gespeichert.")
        }
      />
      {action.feedback}
    </div>
  );
}

/** Neue Bestellung ohne Vorschlag (0.29.1): Lieferant wählen → Entwurf. */
export function NewPurchaseOrder({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const [suppliers, setSuppliers] = useState<Partner[]>([]);
  const [partner, setPartner] = useState("");
  const create = useSubmit();
  useEffect(() => {
    api<Partner[]>(`${ERP}/partners?kind=supplier`)
      .then((list) =>
        setSuppliers(
          Array.isArray(list) ? list.filter((p) => p.is_active !== false) : [],
        ),
      )
      .catch(() => setSuppliers([]));
  }, []);
  return (
    <form
      className="form-grid new-quote"
      onSubmit={(e) => {
        e.preventDefault();
        void create.run(async () => {
          const order = await api<OrderDetail>(`${PURCHASE}/orders`, {
            method: "POST",
            body: { partner_id: partner },
          });
          onCreated(order.id);
        }, "Bestellentwurf angelegt.");
      }}
    >
      <label htmlFor="npo-partner">Lieferant</label>
      <select
        id="npo-partner"
        required
        value={partner}
        onChange={(e) => setPartner(e.target.value)}
      >
        <option value="">– bitte wählen –</option>
        {suppliers.map((s) => (
          <option key={s.id} value={s.id}>
            {s.partner_number} {s.name}
            {s.city ? ` · ${s.city}` : ""}
          </option>
        ))}
      </select>
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || !partner}
        >
          Bestellung ohne Vorschlag anlegen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

type DraftLine = {
  key: string;
  item_id: string;
  item_number: string;
  name: string;
  unit: string;
  quantity: string;
  /** leer = Lieferantenpreis */
  unit_price: string;
  per_quantity: string;
  /** leer = aus der Wiederbeschaffungszeit */
  expected_date: string;
};

let seq = 0;
const key = () => `d${++seq}`;

function toLines(order: OrderDetail): DraftLine[] {
  return order.lines.map((l) => {
    const manual = l.price_source === "manuell";
    return {
      key: key(),
      item_id: l.item.id,
      item_number: l.item.item_number,
      name: l.item.name1,
      unit: l.unit,
      quantity: numInput(l.quantity),
      unit_price: manual ? numInput(l.unit_price) : "",
      per_quantity: manual ? numInput(l.per_quantity) : "",
      expected_date: l.manual_expected_date ?? "",
    };
  });
}

/** Bestellentwurf: Positionen, Preis aus der Staffel oder von Hand, Freigeben. */
export function PurchaseDraftEditor({
  order,
  onChange,
  onBack,
  onOpen,
}: {
  me: Me;
  order: OrderDetail;
  onChange: (order: OrderDetail) => void;
  onBack: () => void;
  onOpen: Open;
}) {
  const [lines, setLines] = useState<DraftLine[]>(() => toLines(order));
  const [note, setNote] = useState(order.note ?? "");
  const [dirty, setDirty] = useState(false);
  const action = useSubmit();
  const editable = !!order.can_edit;

  const apply = (o: OrderDetail) => {
    onChange(o);
    setLines(toLines(o));
    setNote(o.note ?? "");
    setDirty(false);
  };
  const change = (k: string, patch: Partial<DraftLine>) => {
    setLines((ls) => ls.map((l) => (l.key === k ? { ...l, ...patch } : l)));
    setDirty(true);
  };
  const add = (item: ItemSummary) => {
    setLines((ls) => [
      ...ls,
      {
        key: key(),
        item_id: item.id,
        item_number: item.item_number,
        name: item.name1,
        unit: item.unit,
        quantity: "1",
        unit_price: "",
        per_quantity: "",
        expected_date: "",
      },
    ]);
    setDirty(true);
  };
  const save = async () => {
    const saved = await api<OrderDetail>(`${PURCHASE}/orders/${order.id}`, {
      method: "PUT",
      body: {
        version: order.version,
        note: note.trim() || null,
        lines: lines.map((l) => ({
          item_id: l.item_id,
          quantity: toNum(l.quantity),
          unit_price: toNum(l.unit_price),
          per_quantity: l.unit_price.trim() ? toNum(l.per_quantity) : null,
          expected_date: l.expected_date || null,
        })),
      },
    });
    apply(saved);
    return saved;
  };
  // gespeicherte Werte je Artikelzeile (gleiche Reihenfolge, solange nicht geändert)
  const stored = dirty ? [] : order.lines;
  const problems = order.problems ?? [];

  return (
    <Section
      id="erp-order-draft"
      title={`Bestellung ${order.order_number}`}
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
        <span className="status-badge status-badge--draft">Entwurf</span>{" "}
        <span className="muted">
          Bestellung ohne Vorschlag – erst „Freigeben“ schreibt Preise,
          Konditionen und Anschriften fest. Danach drucken oder per E-Mail
          senden wie gewohnt.
        </span>
      </p>
      <dl className="facts">
        <dt>Lieferant</dt>
        <dd className="pre-line">{order.supplier_address}</dd>
      </dl>
      <PurchaseFormChoice order={order} onChange={onChange} />
      <h3>Positionen</h3>
      {lines.length === 0 && (
        <p className="muted">Noch keine Position – Artikel unten hinzufügen.</p>
      )}
      {lines.length > 0 && (
        <div className="table-wrap">
          <table className="quote-lines">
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
                <th scope="col">USt.</th>
                <th scope="col">Liefertermin</th>
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {lines.map((l, index) => {
                const s = stored[index];
                return (
                  <tr key={l.key}>
                    <td>{index + 1}</td>
                    <td>
                      <button
                        type="button"
                        className="link"
                        onClick={() => onOpen("items", l.item_id)}
                      >
                        {l.item_number}
                      </button>{" "}
                      {l.name}
                      {s?.supplier_item_number && (
                        <span className="field-hint block">
                          Art.-Nr. Lieferant {s.supplier_item_number}
                        </span>
                      )}
                      {s?.hints?.map((h) => (
                        <span key={h} className="field-hint block">
                          {h}
                        </span>
                      ))}
                      {s?.problems?.map((p) => (
                        <span key={p} className="error block">
                          {p}
                        </span>
                      ))}
                    </td>
                    <td className="num">
                      {editable ? (
                        <input
                          className="qty-input"
                          inputMode="decimal"
                          aria-label={`Menge ${l.item_number}`}
                          value={l.quantity}
                          onChange={(e) =>
                            change(l.key, { quantity: e.target.value })
                          }
                        />
                      ) : (
                        fmtNum(l.quantity)
                      )}{" "}
                      {l.unit}
                    </td>
                    <td className="num">
                      {editable ? (
                        <input
                          className="qty-input"
                          inputMode="decimal"
                          aria-label={`Einzelpreis ${l.item_number}`}
                          placeholder={
                            s?.unit_price && s.price_source !== "manuell"
                              ? fmtMoney(s.unit_price).replace(/\s€$/, "")
                              : "Preis"
                          }
                          value={l.unit_price}
                          onChange={(e) =>
                            change(l.key, { unit_price: e.target.value })
                          }
                        />
                      ) : (
                        s?.unit_price && fmtMoney(s.unit_price)
                      )}
                      {s?.price_source && (
                        <span className="field-hint block">
                          {s.price_source === "manuell"
                            ? "von Hand"
                            : "Lieferantenpreis"}
                          {s.per_quantity && s.per_quantity !== "1"
                            ? ` je ${fmtNum(s.per_quantity)}`
                            : ""}
                        </span>
                      )}
                    </td>
                    <td className="tax-cell">
                      {s?.tax_rate ? `${fmtNum(s.tax_rate)} %` : "–"}
                    </td>
                    <td>
                      {editable ? (
                        <input
                          type="date"
                          className="date-input"
                          aria-label={`Liefertermin ${l.item_number}`}
                          value={l.expected_date}
                          onChange={(e) =>
                            change(l.key, { expected_date: e.target.value })
                          }
                        />
                      ) : (
                        formatDate(s?.expected_date ?? null)
                      )}
                      {!l.expected_date && s?.expected_date && (
                        <span className="field-hint block">
                          aus Wiederbeschaffungszeit:{" "}
                          {formatDate(s.expected_date)}
                        </span>
                      )}
                    </td>
                    {editable && (
                      <td className="line-actions">
                        <button
                          type="button"
                          className="small"
                          aria-label={`Zeile ${index + 1} entfernen`}
                          onClick={() => {
                            setLines((ls) => ls.filter((x) => x.key !== l.key));
                            setDirty(true);
                          }}
                        >
                          ✕
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {dirty && lines.length > 0 && (
        <p className="field-hint">
          Preise und Liefertermine aus den Lieferantenkonditionen erscheinen
          nach dem Speichern.
        </p>
      )}
      {editable && (
        <div className="add-lines">
          <ItemPicker id="po-add" label="Artikel hinzufügen" onPick={add} />
        </div>
      )}
      <div className="form-grid">
        <label htmlFor="po-note">
          Hinweis an den Lieferanten{" "}
          <span className="field-hint">optional, wird gedruckt</span>
        </label>
        <textarea
          id="po-note"
          rows={2}
          maxLength={500}
          value={note}
          disabled={!editable}
          onChange={(e) => {
            setNote(e.target.value);
            setDirty(true);
          }}
        />
      </div>
      {problems.length > 0 && !dirty && (
        <div className="changes" role="status">
          <strong>Vor dem Freigeben zu klären:</strong>
          <ul>
            {problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      {action.feedback}
      {editable && (
        <div className="button-row">
          <button
            type="button"
            className="primary"
            disabled={action.busy || !dirty}
            onClick={() => void action.run(save, "Gespeichert.")}
          >
            Speichern
          </button>
          <button
            type="button"
            disabled={
              action.busy ||
              lines.length === 0 ||
              (!dirty && !order.can_release)
            }
            title={
              !dirty && !order.can_release
                ? "Erst die Hinweise klären"
                : undefined
            }
            onClick={() => {
              if (
                !window.confirm(
                  "Bestellung freigeben? Preise, Konditionen und Anschriften werden festgeschrieben.",
                )
              )
                return;
              void action.run(async () => {
                const current = dirty ? await save() : order;
                try {
                  apply(
                    await api<OrderDetail>(
                      `${PURCHASE}/orders/${order.id}/release`,
                      { method: "POST", body: { version: current.version } },
                    ),
                  );
                } catch (e) {
                  if (e instanceof ApiError && e.status === 422) {
                    throw new ApiError(
                      e.status,
                      `Freigabe nicht möglich: ${e.message}`,
                    );
                  }
                  throw e;
                }
              }, "Bestellung freigegeben.");
            }}
          >
            Freigeben
          </button>
          <button
            type="button"
            className="danger"
            onClick={() => {
              if (!window.confirm("Diesen Bestellentwurf löschen?")) return;
              void action.run(async () => {
                await api(`${PURCHASE}/orders/${order.id}`, {
                  method: "DELETE",
                });
                onBack();
              }, "Entwurf gelöscht.");
            }}
          >
            Entwurf löschen
          </button>
        </div>
      )}
    </Section>
  );
}
