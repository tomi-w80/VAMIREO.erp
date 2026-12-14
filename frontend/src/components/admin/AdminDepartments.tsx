import { useCallback, useEffect, useState } from "react";
import { api } from "../../api";
import { Section, useSubmit } from "./common";

type Department = { id: string; name: string; is_active: boolean; site_count: number };

/** Fachbereiche pflegen – Auswahl für den Fachbereich eines ERP-Standorts (Nr. 78). */
export function AdminDepartments() {
  const [items, setItems] = useState<Department[]>([]);
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null);
  const reload = useCallback(() => {
    api<Department[]>("/admin/departments").then(setItems).catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);

  return (
    <Section id="adm-dep" title="Fachbereiche">
      <p className="muted">
        Fachbereiche (z. B. Werkstatt, Rösterei, Verpackung) ordnen die Standorte unter
        „Stammdaten → Lager“. Deaktivierte Fachbereiche bleiben an bestehenden Standorten
        erhalten, sind aber für neue Standorte nicht mehr wählbar.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Fachbereich</th>
              <th scope="col">Standorte</th>
              <th scope="col">Status</th>
              <th scope="col">
                <span className="sr-only">Aktionen</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((d) => (
              <tr key={d.id}>
                <td>
                  {editing?.id === d.id ? (
                    <form
                      className="inline-form"
                      onSubmit={async (e) => {
                        e.preventDefault();
                        if (
                          await form.run(
                            () =>
                              api(`/admin/departments/${d.id}`, {
                                method: "PATCH",
                                body: { name: editing.name },
                              }),
                            "Fachbereich umbenannt.",
                          )
                        )
                          setEditing(null);
                      }}
                    >
                      <label htmlFor={`dep-${d.id}`} className="sr-only">
                        Neuer Name für {d.name}
                      </label>
                      <input
                        id={`dep-${d.id}`}
                        value={editing.name}
                        maxLength={100}
                        onChange={(e) => setEditing({ id: d.id, name: e.target.value })}
                        required
                      />
                      <button type="submit" className="small" disabled={form.busy}>
                        Speichern
                      </button>
                      <button type="button" className="small" onClick={() => setEditing(null)}>
                        Abbrechen
                      </button>
                    </form>
                  ) : (
                    d.name
                  )}
                </td>
                <td>{d.site_count}</td>
                <td>{d.is_active ? "aktiv" : <span className="badge">deaktiviert</span>}</td>
                <td className="actions">
                  {editing?.id !== d.id && (
                    <button type="button" className="small" onClick={() => setEditing({ id: d.id, name: d.name })}>
                      Umbenennen
                    </button>
                  )}
                  <button
                    type="button"
                    className="small"
                    disabled={form.busy}
                    onClick={() =>
                      form.run(
                        () =>
                          api(`/admin/departments/${d.id}/${d.is_active ? "deactivate" : "activate"}`, {
                            method: "POST",
                          }),
                        `Fachbereich „${d.name}“ ${d.is_active ? "deaktiviert" : "aktiviert"}.`,
                      )
                    }
                  >
                    {d.is_active ? "Deaktivieren" : "Aktivieren"}
                  </button>
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={4} className="muted">
                  Noch keine Fachbereiche angelegt.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <form
        className="form-grid"
        onSubmit={async (e) => {
          e.preventDefault();
          if (
            await form.run(
              () => api("/admin/departments", { method: "POST", body: { name } }),
              `Fachbereich „${name}“ angelegt.`,
            )
          )
            setName("");
        }}
      >
        <label htmlFor="dep-name">Neuer Fachbereich</label>
        <input
          id="dep-name"
          value={name}
          maxLength={100}
          placeholder="z. B. Wohnen"
          onChange={(e) => setName(e.target.value)}
          required
        />
        <button type="submit" className="primary" disabled={form.busy}>
          Fachbereich anlegen
        </button>
      </form>
      {form.feedback}
    </Section>
  );
}
