import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { api, formatDateTime } from "../../api";
import { Section, useSubmit } from "./common";

type RoleInfo = { key: string; label: string };
type PermissionInfo = {
  key: string;
  area: string;
  label: string;
  assignable: string[];
  defaults: string[];
  hint: string | null;
};
type Matrix = {
  roles: RoleInfo[];
  permissions: PermissionInfo[];
  grants: Record<string, string[]>;
};
type HistoryEntry = {
  occurred_at: string;
  actor_name: string | null;
  reset: boolean;
  added: string[];
  removed: string[];
};
type Grants = Record<string, Set<string>>;

const toSets = (g: Record<string, string[]>): Grants =>
  Object.fromEntries(Object.entries(g).map(([r, keys]) => [r, new Set(keys)]));

/**
 * Sys → Benutzer und Rechte → Rollen und Rechte (Entscheidung Nr. 26, AUTH-009, HL-404).
 * Nur die Systemadministration; jede Änderung wird protokolliert.
 * Welche Lager jemand sieht, regelt die Lagerzuordnung (VAMIREO.erp).
 */
export function AdminPermissions({ onSaved }: { onSaved?: () => void }) {
  const [matrix, setMatrix] = useState<Matrix | null>(null);
  const [draft, setDraft] = useState<Grants>({});
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [showHistory, setShowHistory] = useState(false);

  const load = useCallback(() => {
    api<Matrix>("/admin/permissions")
      .then((m) => {
        setMatrix(m);
        setDraft(toSets(m.grants));
      })
      .catch(() => {});
    api<HistoryEntry[]>("/admin/permissions/history").then(setHistory).catch(() => {});
  }, []);
  useEffect(load, [load]);
  const action = useSubmit(() => {
    load();
    onSaved?.();
  });

  const saved = useMemo(() => (matrix ? toSets(matrix.grants) : {}), [matrix]);
  const changes = useMemo(() => {
    if (!matrix) return 0;
    let n = 0;
    for (const r of matrix.roles)
      for (const p of matrix.permissions)
        if ((draft[r.key]?.has(p.key) ?? false) !== (saved[r.key]?.has(p.key) ?? false)) n += 1;
    return n;
  }, [matrix, draft, saved]);

  if (!matrix) return <p role="status">Wird geladen …</p>;

  const labelOf = (code: string) => {
    const [role, key] = code.split(":");
    const r = matrix.roles.find((x) => x.key === role)?.label ?? role;
    const p = matrix.permissions.find((x) => x.key === key)?.label ?? key;
    return `${r}: ${p}`;
  };
  const toggle = (role: string, key: string) => {
    const next = { ...draft, [role]: new Set(draft[role]) };
    if (next[role].has(key)) next[role].delete(key);
    else next[role].add(key);
    setDraft(next);
  };
  const areas = [...new Set(matrix.permissions.map((p) => p.area))];

  return (
    <>
      <Section id="adm-perm" title="Rollen und Rechte">
        <p className="muted">
          Legt fest, was jede Rolle tun darf. <strong>Welche Lager</strong> jemand sieht, regelt
          die Lagerzuordnung der ERP-Administration. Benutzerverwaltung und Rechtevergabe
          liegen bei der Systemadministration. Jede Änderung wird protokolliert.
        </p>
        <div className="table-wrap">
          <table className="grouped perm-matrix">
            <thead>
              <tr>
                <th scope="col">Recht</th>
                {matrix.roles.map((r) => (
                  <th key={r.key} scope="col" className="perm-col">
                    {r.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {areas.map((area) => (
                <Fragment key={area}>
                  <tr className="group-row">
                    <th scope="colgroup" colSpan={matrix.roles.length + 1}>
                      {area}
                    </th>
                  </tr>
                  {matrix.permissions
                    .filter((p) => p.area === area)
                    .map((p) => (
                      <tr key={p.key}>
                        <th scope="row" className="perm-label">
                          {p.label}
                          {p.hint && <div className="muted small-text">{p.hint}</div>}
                        </th>
                        {matrix.roles.map((r) => {
                          const checked = draft[r.key]?.has(p.key) ?? false;
                          const dirty = checked !== (saved[r.key]?.has(p.key) ?? false);
                          const assignable = p.assignable.includes(r.key);
                          const id = `perm-${r.key}-${p.key}`;
                          return (
                            <td key={r.key} className={`perm-cell${dirty ? " perm-cell--dirty" : ""}`}>
                              {assignable ? (
                                <>
                                  <input
                                    id={id}
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => toggle(r.key, p.key)}
                                  />
                                  <label htmlFor={id} className="sr-only">
                                    {r.label}: {p.label}
                                  </label>
                                  {p.defaults.includes(r.key) !== checked && (
                                    <span className="perm-diff" title="abweichend vom Standard">
                                      <span className="sr-only">(abweichend vom Standard)</span>
                                    </span>
                                  )}
                                </>
                              ) : (
                                <span className="muted" title="für diese Rolle nicht vergebbar">
                                  –<span className="sr-only">nicht vergebbar</span>
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small-text">
          <span className="perm-diff perm-diff--legend" aria-hidden="true" /> = abweichend vom
          Standard · „–“ = für diese Rolle nicht vergebbar
        </p>
        <div className="button-row">
          <button
            type="button"
            className="primary"
            disabled={action.busy || changes === 0}
            onClick={() => {
              const grants = Object.fromEntries(
                matrix.roles.map((r) => [r.key, [...(draft[r.key] ?? [])].sort()]),
              );
              void action.run(
                () => api("/admin/permissions", { method: "PUT", body: { grants } }),
                "Rechte gespeichert. Sie gelten ab sofort.",
              );
            }}
          >
            {changes === 0
              ? "Keine Änderungen"
              : `${changes} ${changes === 1 ? "Änderung" : "Änderungen"} speichern`}
          </button>
          <button
            type="button"
            className="small"
            disabled={changes === 0}
            onClick={() => setDraft(toSets(matrix.grants))}
          >
            Verwerfen
          </button>
          <button
            type="button"
            className="small"
            disabled={action.busy}
            onClick={() => {
              if (!window.confirm("Alle Rechte auf die Standardwerte zurücksetzen?")) return;
              void action.run(
                () => api("/admin/permissions/reset", { method: "POST" }),
                "Rechte auf Standard zurückgesetzt.",
              );
            }}
          >
            Auf Standard zurücksetzen
          </button>
        </div>
        {action.feedback}
      </Section>

      <Section id="adm-perm-history" title="Änderungsverlauf">
        {history.length === 0 ? (
          <p className="muted">Noch keine Änderungen – es gelten die Standardrechte.</p>
        ) : (
          <>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={showHistory}
                onChange={(e) => setShowHistory(e.target.checked)}
              />
              Verlauf anzeigen ({history.length})
            </label>
            {showHistory && (
              <ol className="history">
                {history.map((h, i) => (
                  <li key={`${h.occurred_at}-${i}`}>
                    <div className="history-head">
                      <strong>{formatDateTime(h.occurred_at)}</strong> · {h.actor_name ?? "–"}
                      {h.reset && " · auf Standard zurückgesetzt"}
                    </div>
                    <ul className="small-text">
                      {h.added.map((c) => (
                        <li key={`+${c}`}>erteilt: {labelOf(c)}</li>
                      ))}
                      {h.removed.map((c) => (
                        <li key={`-${c}`}>entzogen: {labelOf(c)}</li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
            )}
          </>
        )}
      </Section>
    </>
  );
}
