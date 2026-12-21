import { useEffect, useState, type FormEvent } from "react";
import { api, can, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ERP, type CustomerNumber, type ItemDetail, type Partner } from "./types";

type Row = { partner_id: string; customer_item_number: string };

/** Kundenartikelnummern (0.7.0, Nr. 88): je Kunde eine Nummer, unter der er den Artikel bestellt.
 *  Sie steht auf Auftragsbestätigung, Lieferschein und Rechnung („Ihre Art.-Nr.“) und in der
 *  E-Rechnung. */
export function CustomerNumbers({
  me,
  item,
  onChange,
}: {
  me: Me;
  item: ItemDetail;
  onChange: (rows: CustomerNumber[]) => void;
}) {
  const editable = can(me, "erp.items.edit");
  const current = item.customer_numbers ?? [];
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [rows, setRows] = useState<Row[]>(() => current.map(toRow));
  const save = useSubmit();

  useEffect(() => setRows((item.customer_numbers ?? []).map(toRow)), [item.customer_numbers]);
  useEffect(() => {
    if (!editable) return;
    api<Partner[]>(`${ERP}/partners`)
      .then((list) => setCustomers(Array.isArray(list) ? list.filter((p) => p.is_customer) : []))
      .catch(() => {});
  }, [editable]);

  const set = (i: number, patch: Partial<Row>) => setRows((r) => r.map((row, j) => (j === i ? { ...row, ...patch } : row)));
  const dirty = JSON.stringify(rows) !== JSON.stringify(current.map(toRow));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void save.run(async () => {
      const list = await api<CustomerNumber[]>(`${ERP}/items/${item.id}/customer-numbers`, {
        method: "PUT",
        body: {
          entries: rows
            .filter((r) => r.partner_id || r.customer_item_number.trim())
            .map((r) => ({ partner_id: r.partner_id, customer_item_number: r.customer_item_number.trim() })),
        },
      });
      onChange(list);
    }, "Kundenartikelnummern gespeichert.");
  };

  return (
    <Section id="erp-item-customer-numbers" title="Kundenartikelnummern">
      <p className="muted">
        Die Nummer, unter der ein Kunde diesen Artikel bei sich führt und bestellt. Sie steht auf Auftragsbestätigung, Lieferschein und
        Rechnung als „Ihre Art.-Nr.“ und in der E-Rechnung. In Angebot, Auftrag und Rechnung finden Sie den Artikel auch über diese
        Nummer. Je Kunde eine Nummer; beim selben Kunden darf sie nur einmal vorkommen.
      </p>
      {!editable && current.length === 0 && <p className="muted">Keine Kundenartikelnummer hinterlegt.</p>}
      {!editable && current.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Kunde</th>
                <th scope="col">Kundenartikelnummer</th>
              </tr>
            </thead>
            <tbody>
              {current.map((c) => (
                <tr key={c.id}>
                  <td>{c.partner}</td>
                  <td>{c.customer_item_number}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editable && (
        <form onSubmit={submit}>
          {rows.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Kunde</th>
                    <th scope="col">Kundenartikelnummer</th>
                    <th scope="col">
                      <span className="sr-only">Aktion</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={i}>
                      <td>
                        <select
                          aria-label={`Kunde Zeile ${i + 1}`}
                          value={r.partner_id}
                          onChange={(e) => set(i, { partner_id: e.target.value })}
                          required
                        >
                          <option value="">– Kunde wählen –</option>
                          {customers.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.partner_number} {p.name}
                            </option>
                          ))}
                          {r.partner_id && !customers.some((p) => p.id === r.partner_id) && (
                            <option value={r.partner_id}>
                              {current.find((c) => c.partner_id === r.partner_id)?.partner ?? "Kunde"}
                            </option>
                          )}
                        </select>
                      </td>
                      <td>
                        <input
                          aria-label={`Kundenartikelnummer Zeile ${i + 1}`}
                          value={r.customer_item_number}
                          maxLength={60}
                          onChange={(e) => set(i, { customer_item_number: e.target.value })}
                          required
                        />
                      </td>
                      <td>
                        <button type="button" className="link" onClick={() => setRows((all) => all.filter((_, j) => j !== i))}>
                          Entfernen
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="button-row">
            <button type="button" onClick={() => setRows((all) => [...all, { partner_id: "", customer_item_number: "" }])}>
              Kundenartikelnummer hinzufügen
            </button>
            <button type="submit" className="primary" disabled={save.busy || !dirty}>
              Speichern
            </button>
          </div>
          {save.feedback}
        </form>
      )}
    </Section>
  );
}

function toRow(c: CustomerNumber): Row {
  return { partner_id: c.partner_id, customer_item_number: c.customer_item_number };
}
