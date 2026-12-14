import { useEffect, useState, type FormEvent } from "react";
import { api, can, formatDate, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import {
  ERP,
  PURCHASE,
  type ItemDetail,
  type ItemSupplier,
  type Partner,
} from "./types";

type Form = {
  id: string | null;
  partner_id: string;
  valid_from: string;
  valid_until: string;
  preferred: boolean;
  lead_time_days: string;
  supplier_item_number: string;
  note: string;
};

const today = () => new Date().toISOString().slice(0, 10);

const blank = (): Form => ({
  id: null,
  partner_id: "",
  valid_from: today(),
  valid_until: "",
  preferred: false,
  lead_time_days: "0",
  supplier_item_number: "",
  note: "",
});

/**
 * Lieferanten eines Einkaufsteils (EK-001): Gültigkeit (beide Grenztage zählen), bevorzugt,
 * Wiederbeschaffungszeit in Arbeitstagen. Preisstaffeln stehen unter „Preise“ → Einkauf.
 */
export function ItemSuppliers({ me, item }: { me: Me; item: ItemDetail }) {
  const editable = can(me, "erp.purchase.conditions");
  const [rows, setRows] = useState<ItemSupplier[] | null>(null);
  const [partners, setPartners] = useState<Partner[]>([]);
  const [form, setForm] = useState<Form>(blank);
  const save = useSubmit();
  const remove = useSubmit();

  useEffect(() => {
    api<ItemSupplier[]>(`${PURCHASE}/items/${item.id}/suppliers`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
    if (editable) {
      api<Partner[]>(`${ERP}/partners`)
        .then((list) =>
          setPartners(
            Array.isArray(list)
              ? list.filter((p) => p.is_supplier && p.is_active)
              : [],
          ),
        )
        .catch(() => {});
    }
  }, [item.id, editable]);

  const rangeError =
    form.valid_until && form.valid_until < form.valid_from
      ? "„Gültig bis“ darf nicht vor „Gültig ab“ liegen."
      : null;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (rangeError) return;
    const opt = (v: string) => (v.trim() === "" ? null : v.trim());
    const body = {
      partner_id: form.partner_id,
      valid_from: form.valid_from,
      valid_until: opt(form.valid_until),
      preferred: form.preferred,
      lead_time_days: Number(form.lead_time_days || "0"),
      supplier_item_number: opt(form.supplier_item_number),
      note: opt(form.note),
    };
    void save.run(async () => {
      const list = await api<ItemSupplier[]>(
        form.id
          ? `${PURCHASE}/suppliers/${form.id}`
          : `${PURCHASE}/items/${item.id}/suppliers`,
        {
          method: form.id ? "PUT" : "POST",
          body,
        },
      );
      setRows(list);
      setForm(blank());
    }, "Lieferant gespeichert.");
  };

  const edit = (s: ItemSupplier) =>
    setForm({
      id: s.id,
      partner_id: s.partner_id,
      valid_from: s.valid_from,
      valid_until: s.valid_until ?? "",
      preferred: s.preferred,
      lead_time_days: String(s.lead_time_days),
      supplier_item_number: s.supplier_item_number ?? "",
      note: s.note ?? "",
    });

  return (
    <Section id="erp-item-suppliers" title="Lieferanten (Einkauf)">
      <p className="muted">
        Für den Bestellvorschlag gilt: Ist genau ein Lieferant gültig, wird er
        verwendet; bei mehreren der eindeutig bevorzugte. Sonst ist eine Klärung
        im Bestellvorschlag nötig. Preisstaffeln je Lieferant pflegen Sie unter
        „Preise“ → Einkauf.
      </p>
      {rows && rows.length === 0 && (
        <p className="muted">Noch kein Lieferant zugeordnet.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Lieferant</th>
                <th scope="col">gültig</th>
                <th scope="col">Bevorzugt</th>
                <th scope="col" className="num">
                  Wiederbeschaffung
                </th>
                <th scope="col">Lief.-Art.-Nr.</th>
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr
                  key={s.id}
                  className={s.current && s.partner_active ? "" : "row-muted"}
                >
                  <td>
                    {s.partner}
                    {!s.partner_active && (
                      <span className="muted"> · Lieferant inaktiv</span>
                    )}
                  </td>
                  <td>
                    {formatDate(s.valid_from)} –{" "}
                    {s.valid_until ? formatDate(s.valid_until) : "offen"}
                    {s.current && s.partner_active && (
                      <span className="badge badge--ok"> gültig</span>
                    )}
                  </td>
                  <td>{s.preferred ? "ja" : "–"}</td>
                  <td className="num">
                    {s.lead_time_days}{" "}
                    {s.lead_time_days === 1 ? "Arbeitstag" : "Arbeitstage"}
                  </td>
                  <td>{s.supplier_item_number ?? "–"}</td>
                  {editable && (
                    <td className="button-row">
                      <button
                        type="button"
                        className="small"
                        onClick={() => edit(s)}
                      >
                        Ändern
                      </button>
                      <button
                        type="button"
                        className="small"
                        disabled={remove.busy}
                        onClick={() => {
                          if (
                            !window.confirm(
                              "Diese Lieferantenzuordnung entfernen?",
                            )
                          )
                            return;
                          void remove.run(
                            async () =>
                              setRows(
                                await api<ItemSupplier[]>(
                                  `${PURCHASE}/suppliers/${s.id}`,
                                  { method: "DELETE" },
                                ),
                              ),
                            "Zuordnung entfernt.",
                          );
                        }}
                      >
                        Entfernen
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {remove.feedback}
      {editable && (
        <>
          <h3>
            {form.id ? "Lieferantenzuordnung ändern" : "Lieferant zuordnen"}
          </h3>
          <form className="form-grid" onSubmit={submit}>
            <label htmlFor="sup-partner">Lieferant</label>
            <select
              id="sup-partner"
              required
              value={form.partner_id}
              onChange={(e) => setForm({ ...form, partner_id: e.target.value })}
            >
              <option value="">– bitte wählen –</option>
              {partners.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.partner_number} {p.name}
                </option>
              ))}
            </select>
            <label htmlFor="sup-from">Gültig ab</label>
            <input
              id="sup-from"
              type="date"
              required
              value={form.valid_from}
              onChange={(e) => setForm({ ...form, valid_from: e.target.value })}
            />
            <label htmlFor="sup-until">
              Gültig bis{" "}
              <span className="field-hint">
                optional, einschließlich dieses Tages
              </span>
            </label>
            <input
              id="sup-until"
              type="date"
              value={form.valid_until}
              min={form.valid_from}
              aria-invalid={!!rangeError}
              aria-describedby={rangeError ? "sup-range-error" : undefined}
              onChange={(e) =>
                setForm({ ...form, valid_until: e.target.value })
              }
            />
            {rangeError && (
              <p id="sup-range-error" className="error" role="alert">
                {rangeError}
              </p>
            )}
            <label htmlFor="sup-lead">
              Wiederbeschaffungszeit{" "}
              <span className="field-hint">
                in Arbeitstagen (Montag bis Freitag)
              </span>
            </label>
            <input
              id="sup-lead"
              type="number"
              min={0}
              max={999}
              required
              value={form.lead_time_days}
              onChange={(e) =>
                setForm({ ...form, lead_time_days: e.target.value })
              }
            />
            <label className="checkbox" htmlFor="sup-pref">
              <input
                id="sup-pref"
                type="checkbox"
                checked={form.preferred}
                onChange={(e) =>
                  setForm({ ...form, preferred: e.target.checked })
                }
              />
              Bevorzugter Lieferant
            </label>
            <label htmlFor="sup-nr">
              Artikelnummer des Lieferanten{" "}
              <span className="field-hint">optional</span>
            </label>
            <input
              id="sup-nr"
              maxLength={50}
              value={form.supplier_item_number}
              onChange={(e) =>
                setForm({ ...form, supplier_item_number: e.target.value })
              }
            />
            <label htmlFor="sup-note">
              Bemerkung <span className="field-hint">optional</span>
            </label>
            <input
              id="sup-note"
              maxLength={300}
              value={form.note}
              onChange={(e) => setForm({ ...form, note: e.target.value })}
            />
            <div className="button-row">
              <button
                type="submit"
                className="primary"
                disabled={save.busy || !!rangeError}
              >
                Speichern
              </button>
              {form.id && (
                <button type="button" onClick={() => setForm(blank())}>
                  Abbrechen
                </button>
              )}
            </div>
          </form>
          {save.feedback}
        </>
      )}
    </Section>
  );
}
