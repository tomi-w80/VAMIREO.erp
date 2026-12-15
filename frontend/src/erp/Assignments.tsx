import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { api, ROLE_LABELS } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ERP, WAREHOUSE_KINDS, type Assignment, type Warehouse, type WarehouseGroup } from "./types";

type Tab = "groups" | "user-group" | "warehouse-group" | "user-warehouse";
const TABS: { id: Tab; label: string }[] = [
  { id: "groups", label: "Gruppen" },
  { id: "user-group", label: "Mitarbeiter/Gruppe" },
  { id: "warehouse-group", label: "Lager/Gruppe" },
  { id: "user-warehouse", label: "Mitarbeiter/Lager (direkt)" },
];

type Data = { groups: WarehouseGroup[]; users: Assignment[]; warehouses: Warehouse[] };

/**
 * Lagerzuordnung nach dem Vorbild „Gruppen & Zuordnungen“ der Doku (Nr. 42):
 * Mitarbeitende sehen die direkt zugeordneten Lager und die Lager ihrer aktiven Gruppen.
 */
export function Assignments() {
  const [tab, setTab] = useState<Tab>("groups");
  const [anchor, setAnchor] = useState("");
  const [data, setData] = useState<Data>({ groups: [], users: [], warehouses: [] });
  const reload = useCallback(() => {
    Promise.all([
      api<WarehouseGroup[]>(`${ERP}/warehouse-groups`),
      api<Assignment[]>(`${ERP}/assignments`),
      api<Warehouse[]>(`${ERP}/warehouses`),
    ])
      .then(([groups, users, warehouses]) => setData({ groups, users, warehouses }))
      .catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const open = (next: Tab, id: string) => {
    setAnchor(id);
    setTab(next);
  };

  return (
    <Section id="erp-assign" title="Lagerzuordnung">
      <p className="muted">
        Mitarbeitende mit der Rolle Lager sehen und buchen nur in ihren Lagern: direkt zugeordnet oder über eine Gruppe
        (z. B. einen Lagerbereich). Lagerleitung, ERP-Administration und ERP-Revision sehen alle Lager. ERP-Rollen vergibt
        die Systemadministration in der Benutzerverwaltung.
      </p>
      <div className="akte-tabs" role="tablist" aria-label="Bereiche der Lagerzuordnung">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`la-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls="la-panel"
            className="akte-tab"
            onClick={() => open(t.id, "")}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="la-panel" aria-labelledby={`la-tab-${tab}`} className="akte-panel">
        {tab === "groups" && <GroupsPanel data={data} reload={reload} onOpen={open} />}
        {tab === "user-group" && <GroupMembers key={`ug-${anchor}`} data={data} reload={reload} initial={anchor} kind="users" />}
        {tab === "warehouse-group" && (
          <GroupMembers key={`wg-${anchor}`} data={data} reload={reload} initial={anchor} kind="warehouses" />
        )}
        {tab === "user-warehouse" && <DirectPanel key={`uw-${anchor}`} data={data} reload={reload} initial={anchor} />}
      </div>
    </Section>
  );
}

function GroupsPanel({ data, reload, onOpen }: { data: Data; reload: () => void; onOpen: (tab: Tab, id: string) => void }) {
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const create = (e: FormEvent) => {
    e.preventDefault();
    void form.run(() => api(`${ERP}/warehouse-groups`, { method: "POST", body: { name } }), "Gruppe angelegt.").then((ok) => ok && setName(""));
  };
  return (
    <>
      {data.groups.length === 0 ? (
        <p className="muted">Noch keine Gruppen. Beispiel: „Rösterei“ mit den Lagern Rohwaren und Produktion.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Gruppe</th>
                <th scope="col">Mitarbeitende</th>
                <th scope="col">Lager</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.groups.map((g) => (
                <tr key={g.id} className={g.is_active ? "" : "row-muted"}>
                  <td>{g.name}</td>
                  <td>
                    <button type="button" className="link" onClick={() => onOpen("user-group", g.id)}>
                      {g.user_ids.length}
                    </button>
                  </td>
                  <td>
                    <button type="button" className="link" onClick={() => onOpen("warehouse-group", g.id)}>
                      {g.warehouse_ids.length}
                    </button>
                  </td>
                  <td>{g.is_active ? "aktiv" : "inaktiv – gewährt keinen Zugriff"}</td>
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() =>
                        void form.run(
                          () => api(`${ERP}/warehouse-groups/${g.id}`, { method: "PATCH", body: { is_active: !g.is_active } }),
                          g.is_active ? "Gruppe deaktiviert." : "Gruppe aktiviert.",
                        )
                      }
                    >
                      {g.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <form className="inline-form" onSubmit={create}>
        <label htmlFor="la-new" className="sr-only">
          Neue Gruppe
        </label>
        <input id="la-new" value={name} maxLength={100} required placeholder="Neue Gruppe, z. B. Lagerbereich Rösterei" onChange={(e) => setName(e.target.value)} />
        <button type="submit" className="primary" disabled={form.busy}>
          Gruppe anlegen
        </button>
      </form>
      {form.feedback}
    </>
  );
}

/** Mitglieder einer Gruppe pflegen: Mitarbeitende oder Lager – mit Suche, für viele Einträge. */
function GroupMembers({
  data,
  reload,
  initial,
  kind,
}: {
  data: Data;
  reload: () => void;
  initial: string;
  kind: "users" | "warehouses";
}) {
  const [groupId, setGroupId] = useState(initial || data.groups[0]?.id || "");
  const group = data.groups.find((g) => g.id === groupId);
  const current = useMemo(() => (group ? (kind === "users" ? group.user_ids : group.warehouse_ids) : []), [group, kind]);
  const [chosen, setChosen] = useState<string[]>(current);
  const [filter, setFilter] = useState("");
  useEffect(() => setChosen(current), [current]);
  const save = useSubmit(reload);

  const entries =
    kind === "users"
      ? data.users.map((u) => ({ id: u.user_id, label: u.display_name, sub: u.roles.map((r) => ROLE_LABELS[r] ?? r).join(", ") }))
      : data.warehouses.map((w) => ({ id: w.id, label: `${w.code} ${w.name}`, sub: `${WAREHOUSE_KINDS[w.kind] ?? w.kind} · ${w.site}` }));
  const shown = entries.filter((e) => `${e.label} ${e.sub}`.toLowerCase().includes(filter.trim().toLowerCase()));
  const dirty = [...chosen].sort().join() !== [...current].sort().join();
  const what = kind === "users" ? "Mitarbeitende" : "Lager";

  if (data.groups.length === 0) return <p className="muted">Bitte zuerst unter „Gruppen“ eine Gruppe anlegen.</p>;
  return (
    <>
      <div className="filter-bar">
        <label htmlFor={`la-group-${kind}`}>Gruppe</label>
        <select id={`la-group-${kind}`} value={groupId} onChange={(e) => setGroupId(e.target.value)}>
          {data.groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
              {g.is_active ? "" : " (inaktiv)"}
            </option>
          ))}
        </select>
        <label htmlFor={`la-filter-${kind}`} className="sr-only">
          {what} filtern
        </label>
        <input id={`la-filter-${kind}`} type="search" placeholder={`${what} filtern`} value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>
      <p className="muted">
        {chosen.length} {what} in „{group?.name}“
        {kind === "users" && " – nur Konten mit ERP-Rolle stehen zur Auswahl"}
      </p>
      <ul className="check-list">
        {shown.map((e) => (
          <li key={e.id}>
            <label className="checkbox" htmlFor={`la-${kind}-${e.id}`}>
              <input
                id={`la-${kind}-${e.id}`}
                type="checkbox"
                checked={chosen.includes(e.id)}
                onChange={(ev) => setChosen(ev.target.checked ? [...chosen, e.id] : chosen.filter((x) => x !== e.id))}
              />
              <span>
                {e.label} <span className="muted">· {e.sub}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="primary"
        disabled={!dirty || save.busy || !group}
        onClick={() =>
          void save.run(
            () =>
              api(`${ERP}/warehouse-groups/${groupId}/${kind}`, {
                method: "PUT",
                body: kind === "users" ? { user_ids: chosen } : { warehouse_ids: chosen },
              }),
            "Zuordnung gespeichert.",
          )
        }
      >
        Speichern
      </button>
      {save.feedback}
    </>
  );
}

/** Direkte Zuordnung Mitarbeiter/in ↔ Lager, mit Anzeige der Lager über Gruppen. */
function DirectPanel({ data, reload, initial }: { data: Data; reload: () => void; initial: string }) {
  const [userId, setUserId] = useState(initial || data.users[0]?.user_id || "");
  const user = data.users.find((u) => u.user_id === userId);
  const current = useMemo(() => user?.warehouse_ids ?? [], [user]);
  const [chosen, setChosen] = useState<string[]>(current);
  useEffect(() => setChosen(current), [current]);
  const save = useSubmit(reload);
  const groupNames = (id: string) =>
    data.groups.filter((g) => g.is_active && user?.group_ids.includes(g.id) && g.warehouse_ids.includes(id)).map((g) => g.name);
  const dirty = [...chosen].sort().join() !== [...current].sort().join();

  if (data.users.length === 0) return <p className="muted">Noch niemand hat eine ERP-Rolle.</p>;
  return (
    <>
      <div className="filter-bar">
        <label htmlFor="la-user">Mitarbeiter/in</label>
        <select id="la-user" value={userId} onChange={(e) => setUserId(e.target.value)}>
          {data.users.map((u) => (
            <option key={u.user_id} value={u.user_id}>
              {u.display_name} – {u.roles.map((r) => ROLE_LABELS[r] ?? r).join(", ")}
            </option>
          ))}
        </select>
      </div>
      {user?.all_warehouses ? (
        <p className="info">{user.display_name} sieht aufgrund der Rolle alle Lager – eine Zuordnung ist nicht nötig.</p>
      ) : (
        <>
          <p className="muted">
            Sichtbar sind {user?.effective_warehouse_ids.length ?? 0} Lager: direkt angehakte und solche über Gruppen.
          </p>
          <ul className="check-list">
            {data.warehouses.map((w) => {
              const via = groupNames(w.id);
              return (
                <li key={w.id}>
                  <label className="checkbox" htmlFor={`la-direct-${w.id}`}>
                    <input
                      id={`la-direct-${w.id}`}
                      type="checkbox"
                      checked={chosen.includes(w.id)}
                      onChange={(ev) => setChosen(ev.target.checked ? [...chosen, w.id] : chosen.filter((x) => x !== w.id))}
                    />
                    <span>
                      {w.code} {w.name} <span className="muted">· {WAREHOUSE_KINDS[w.kind] ?? w.kind}</span>
                      {via.length > 0 && <span className="chip">über {via.join(", ")}</span>}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
          <button
            type="button"
            className="primary"
            disabled={!dirty || save.busy}
            onClick={() =>
              void save.run(
                () => api(`${ERP}/assignments/${userId}`, { method: "PUT", body: { warehouse_ids: chosen } }),
                "Direkte Zuordnung gespeichert.",
              )
            }
          >
            Speichern
          </button>
          {save.feedback}
        </>
      )}
    </>
  );
}
