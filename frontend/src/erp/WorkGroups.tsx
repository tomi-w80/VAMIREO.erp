import { useCallback, useEffect, useState } from "react";
import { api, can, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ERP, type WorkGroup } from "./types";

const COST_CENTER = "[A-Za-z0-9][A-Za-z0-9._\\/\\-]{0,19}";

/**
 * Arbeitsgruppen (0.36.0, Nr. 65): Name und Kostenstelle. Sie werden dem Artikel zugeordnet und
 * im Fertigungsauftrag vorgeschlagen. Pflegen darf die ERP-Administration; verwendete Gruppen
 * werden deaktiviert statt gelöscht (der Server prüft das).
 */
export function WorkGroups({ me }: { me: Me }) {
  const [rows, setRows] = useState<WorkGroup[]>([]);
  const [name, setName] = useState("");
  const [costCenter, setCostCenter] = useState("");
  const editable = can(me, "erp.workgroups.manage");
  const load = useCallback(() => {
    api<WorkGroup[]>(`${ERP}/work-groups`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, []);
  const action = useSubmit(load);
  useEffect(load, [load]);
  const save = (g: WorkGroup, patch: Partial<WorkGroup>) =>
    void action.run(
      () =>
        api(`${ERP}/work-groups/${g.id}`, {
          method: "PUT",
          body: {
            name: g.name,
            cost_center: g.cost_center,
            is_active: g.is_active,
            ...patch,
          },
        }),
      "Gespeichert.",
    );
  return (
    <Section id="erp-work-groups" title="Arbeitsgruppen">
      <p className="field-hint">
        Arbeitsgruppen werden dem Artikel zugeordnet und im Fertigungsauftrag
        vorgeschlagen; dort lässt sich die Gruppe bis zur Freigabe ändern. Die
        Kostenstelle ist Text – führende Nullen bleiben erhalten.
      </p>
      {action.feedback}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Arbeitsgruppe</th>
              <th scope="col">Kostenstelle</th>
              <th scope="col" className="num">
                Artikel
              </th>
              <th scope="col" className="num">
                Fertigungsaufträge
              </th>
              <th scope="col">Status</th>
              {editable && <th scope="col">Aktion</th>}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={editable ? 6 : 5} className="muted">
                  Noch keine Arbeitsgruppen angelegt.
                </td>
              </tr>
            )}
            {rows.map((g) => {
              const used = g.items + g.production_orders > 0;
              return (
                <tr key={g.id}>
                  <td>
                    {editable ? (
                      <input
                        aria-label={`Name ${g.name}`}
                        maxLength={100}
                        defaultValue={g.name}
                        onBlur={(e) => {
                          const v = e.target.value.trim();
                          if (v && v !== g.name) save(g, { name: v });
                        }}
                      />
                    ) : (
                      g.name
                    )}
                  </td>
                  <td>
                    {editable ? (
                      <input
                        aria-label={`Kostenstelle ${g.name}`}
                        maxLength={20}
                        pattern={COST_CENTER}
                        defaultValue={g.cost_center ?? ""}
                        onBlur={(e) => {
                          const v = e.target.value.trim() || null;
                          if (v !== g.cost_center) save(g, { cost_center: v });
                        }}
                      />
                    ) : (
                      (g.cost_center ?? "–")
                    )}
                  </td>
                  <td className="num">{g.items}</td>
                  <td className="num">{g.production_orders}</td>
                  <td>{g.is_active ? "aktiv" : "deaktiviert"}</td>
                  {editable && (
                    <td>
                      <div className="button-row">
                        <button
                          type="button"
                          className="small"
                          onClick={() => save(g, { is_active: !g.is_active })}
                        >
                          {g.is_active ? "Deaktivieren" : "Aktivieren"}
                        </button>
                        {!used && (
                          <button
                            type="button"
                            className="small danger"
                            onClick={() => {
                              if (
                                !window.confirm(
                                  `Arbeitsgruppe „${g.name}“ löschen?`,
                                )
                              )
                                return;
                              void action.run(
                                () =>
                                  api(`${ERP}/work-groups/${g.id}`, {
                                    method: "DELETE",
                                  }),
                                "Arbeitsgruppe gelöscht.",
                              );
                            }}
                          >
                            Löschen
                          </button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editable && (
        <form
          className="filter-bar"
          onSubmit={(e) => {
            e.preventDefault();
            void action
              .run(
                () =>
                  api(`${ERP}/work-groups`, {
                    method: "POST",
                    body: {
                      name: name.trim(),
                      cost_center: costCenter.trim() || null,
                    },
                  }),
                "Arbeitsgruppe angelegt.",
              )
              .then((ok) => {
                if (ok) {
                  setName("");
                  setCostCenter("");
                }
              });
          }}
        >
          <label htmlFor="wg-name" className="sr-only">
            Name
          </label>
          <input
            id="wg-name"
            placeholder="Name, z. B. Verpackung"
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <label htmlFor="wg-cost" className="sr-only">
            Kostenstelle
          </label>
          <input
            id="wg-cost"
            placeholder="Kostenstelle (optional)"
            maxLength={20}
            pattern={COST_CENTER}
            title="Buchstaben, Ziffern, . _ / - (höchstens 20 Zeichen)"
            value={costCenter}
            onChange={(e) => setCostCenter(e.target.value)}
          />
          <button type="submit" className="primary" disabled={action.busy}>
            Arbeitsgruppe anlegen
          </button>
        </form>
      )}
    </Section>
  );
}
