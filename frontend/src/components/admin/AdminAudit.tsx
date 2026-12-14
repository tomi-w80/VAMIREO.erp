import { useCallback, useEffect, useState } from "react";
import { api, ApiError, formatDateTime } from "../../api";
import { Section } from "./common";

type Entry = {
  id: string;
  occurred_at: string;
  actor_id: string | null;
  actor_name: string;
  action: string;
  entity: string | null;
  entity_id: string | null;
  details: Record<string, unknown> | null;
};
type Page = { total: number; entries: Entry[]; actions: string[] };

const LIMIT = 50;

/** Bereiche der Aktionen (Teil vor dem Punkt) – nur für die Anzeige im Filter. */
export const AREA_LABELS: Record<string, string> = {
  auth: "Anmeldung",
  user: "Benutzer",
  directory: "Verzeichnisdienst",
  organization: "Organisation",
  settings: "Einstellungen",
  mail: "E-Mail",
  mail_job: "E-Mail-Warteschlange",
  department: "Fachbereiche",
  erp: "VAMIREO.erp",
  version: "Versionen",
};

const area = (action: string) => action.split(".")[0];

/** Kurze Darstellung der Details – das Protokoll enthält nur Metadaten (SEC-003). */
export function detailText(details: Entry["details"]): string {
  if (!details) return "";
  return Object.entries(details)
    .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join("; ");
}

const SHORT = 80;

/** Lange Details (z. B. Vorher/Nachher) aufklappbar, damit die Tabelle lesbar bleibt. */
function Details({ details }: { details: Entry["details"] }) {
  const text = detailText(details);
  if (!text) return <>–</>;
  if (text.length <= SHORT) return <>{text}</>;
  return (
    <details>
      <summary>{text.slice(0, SHORT)} …</summary>
      <pre className="audit-json">{JSON.stringify(details, null, 2)}</pre>
    </details>
  );
}

/** Sys → System → Audit-Protokoll (TA §5.1): Anzeige und Filter, nur Systemadministration. */
export function AdminAudit() {
  const [action, setAction] = useState("");
  const [actor, setActor] = useState<{ id: string; name: string } | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const p = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (action) p.set("action", action);
    if (actor) p.set("actor_id", actor.id);
    if (from) p.set("date_from", from);
    if (to) p.set("date_to", to);
    setError(null);
    api<Page>(`/admin/audit?${p}`)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Das Protokoll konnte nicht geladen werden."));
  }, [action, actor, from, to, offset]);
  useEffect(load, [load]);

  const filter = (apply: () => void) => {
    setOffset(0);
    apply();
  };
  const areas = [...new Set((data?.actions ?? []).map(area))];

  return (
    <Section id="adm-audit" title="Audit-Protokoll">
      <p>
        Wer hat wann was getan – Anmeldungen, Änderungen an Benutzern, Rechten und Einstellungen sowie
        fachliche Aktionen. Das Protokoll enthält nur Kennungen und Metadaten, keine Inhalte. Einträge
        lassen sich nicht ändern oder löschen.
      </p>
      <form className="filter-row" aria-label="Protokoll filtern" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="audit-action">
          Aktion
          <select id="audit-action" value={action} onChange={(e) => filter(() => setAction(e.target.value))}>
            <option value="">Alle</option>
            {areas.map((a) => (
              <optgroup key={a} label={AREA_LABELS[a] ?? a}>
                <option value={`${a}.`}>alle aus „{AREA_LABELS[a] ?? a}“</option>
                {data!.actions
                  .filter((x) => area(x) === a)
                  .map((x) => (
                    <option key={x} value={x}>
                      {x}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label htmlFor="audit-from">
          von
          <input id="audit-from" type="date" value={from} onChange={(e) => filter(() => setFrom(e.target.value))} />
        </label>
        <label htmlFor="audit-to">
          bis
          <input id="audit-to" type="date" value={to} onChange={(e) => filter(() => setTo(e.target.value))} />
        </label>
      </form>
      {actor && (
        <p>
          Nur Einträge von <strong>{actor.name}</strong>{" "}
          <button type="button" className="small" onClick={() => filter(() => setActor(null))}>
            Filter aufheben
          </button>
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {data && data.entries.length === 0 && <p className="muted">Keine Einträge.</p>}
      {data && data.entries.length > 0 && (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Protokolleinträge, neueste zuerst</caption>
            <thead>
              <tr>
                <th scope="col">Zeitpunkt</th>
                <th scope="col">Person</th>
                <th scope="col">Aktion</th>
                <th scope="col">Objekt</th>
                <th scope="col">Details</th>
              </tr>
            </thead>
            <tbody>
              {data.entries.map((e) => (
                <tr key={e.id}>
                  <td>{formatDateTime(e.occurred_at)}</td>
                  <td>
                    {e.actor_id ? (
                      <button
                        type="button"
                        className="link"
                        title="Nur Einträge dieser Person zeigen"
                        onClick={() => filter(() => setActor({ id: e.actor_id!, name: e.actor_name }))}
                      >
                        {e.actor_name}
                      </button>
                    ) : (
                      <span className="muted">{e.actor_name}</span>
                    )}
                  </td>
                  <td>
                    <code>{e.action}</code>
                  </td>
                  <td>
                    {e.entity ?? "–"}
                    {e.entity_id && (
                      <span className="field-hint" title={e.entity_id}>
                        {e.entity_id.length > 12 ? `${e.entity_id.slice(0, 8)} …` : e.entity_id}
                      </span>
                    )}
                  </td>
                  <td className="audit-details">
                    <Details details={e.details} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > LIMIT && (
        <div className="button-row">
          <button type="button" className="small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>
            Zurück
          </button>
          <span>
            {offset + 1}–{Math.min(offset + LIMIT, data.total)} von {data.total}
          </span>
          <button
            type="button"
            className="small"
            disabled={offset + LIMIT >= data.total}
            onClick={() => setOffset(offset + LIMIT)}
          >
            Weiter
          </button>
        </div>
      )}
    </Section>
  );
}
