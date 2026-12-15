import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, formatDate, type AdminUser, type Me } from "../../api";
import { RoleChecks } from "./AdminUsers";
import { Section } from "./common";
import { WindowsLoginSection } from "./WindowsLogin";

export type DirectoryStatus = {
  enabled: boolean;
  host: string | null;
  port: number | null;
  security: string | null;
  tls_name: string | null;
  ca_file: string | null;
  base_dn: string | null;
  group: string | null;
  bind_user: string | null;
  recheck_minutes: number | null;
};
type Member = {
  guid: string;
  login: string;
  display_name: string;
  email: string | null;
  user_id: string | null;
  local_user_id: string | null;
};
type ImportRow = { guid: string; ok: boolean; message: string; user: AdminUser | null };
type TestResult = { ok: boolean; message: string; group_dn: string | null; members: number | null };

/** Anmeldung über das Active Directory (ADR 0011): Status, Verbindungstest, Übernahme. */
export function AdminDirectory({ me }: { me: Me }) {
  const [status, setStatus] = useState<DirectoryStatus | null>(null);
  useEffect(() => {
    api<DirectoryStatus>("/admin/directory").then(setStatus).catch(() => setStatus({ enabled: false } as DirectoryStatus));
  }, []);
  const isDirectoryAdmin = me.roles.includes("directory_admin");
  const isSystemAdmin = me.roles.includes("system_admin");
  if (!status) return <p role="status">Wird geladen …</p>;
  return (
    <>
      <Section id="adm-dir" title="Active Directory">
        {!status.enabled ? (
          <p>
            Die Anmeldung über das Active Directory ist <strong>nicht eingeschaltet</strong>. Sie wird auf dem Server in{" "}
            <code>.env</code> eingerichtet (<code>LH_LDAP=ad</code> und weitere Angaben, siehe Installationsanleitung). Bis dahin
            gibt es nur lokale Konten.
          </p>
        ) : (
          <p>
            Die Anmeldung über das Active Directory ist <strong>eingeschaltet</strong>. Mitglieder der VAMIREO-Gruppe melden sich mit
            ihrem Windows-Konto an; Rollen und Rechte werden hier in VAMIREO vergeben. Wer sich zum ersten Mal anmeldet, bekommt ein
            Konto ohne Rollen.
          </p>
        )}
        {status.enabled && isDirectoryAdmin && <DirectorySettings status={status} />}
        {status.enabled && !isDirectoryAdmin && (
          <p className="muted">Einstellungen und Verbindungstest sieht nur die Verzeichnisadministration.</p>
        )}
      </Section>
      {isDirectoryAdmin ? (
        <WindowsLoginSection />
      ) : (
        <Section id="adm-dir-windows-hinweis" title="Windows-Anmeldung">
          <p className="muted" role="note">
            Die Windows-Anmeldung (Kerberos) und die Einstellungen zum Verzeichnis richtet nur die Rolle{" "}
            <strong>Verzeichnisadministration</strong> ein. Sie wird nicht hier vergeben, sondern auf dem Server für ein
            lokales Konto: <code>docker compose --env-file .env exec api python -m app.cli grant-directory-admin &lt;Konto&gt;</code>.
            Danach ab- und wieder anmelden.
          </p>
        </Section>
      )}
      {status.enabled && isSystemAdmin && <DirectoryImport me={me} />}
      {status.enabled && isSystemAdmin && <DirectorySync />}
    </>
  );
}

function DirectorySettings({ status }: { status: DirectoryStatus }) {
  const [result, setResult] = useState<TestResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const test = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api<TestResult>("/admin/directory/test", { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Fehler.");
    } finally {
      setBusy(false);
    }
  };
  const rows: [string, string | number | null][] = [
    ["Domänencontroller", status.host],
    ["Port / Verschlüsselung", `${status.port ?? "–"} / ${status.security === "starttls" ? "StartTLS" : "LDAPS"}`],
    ["Name im Zertifikat", status.tls_name ?? status.host],
    ["Zertifikatsdatei", status.ca_file ?? "– Systemzertifikate –"],
    ["Basis-DN", status.base_dn],
    ["VAMIREO-Gruppe", status.group],
    ["Dienstkonto", status.bind_user],
    ["Nachprüfung laufender Sitzungen", status.recheck_minutes ? `alle ${status.recheck_minutes} Minuten` : null],
  ];
  return (
    <>
      <h3>Einstellungen</h3>
      <p className="muted">Nur lesbar – geändert wird in .env auf dem Server. Das Passwort des Dienstkontos wird nie angezeigt.</p>
      <dl className="facts">
        {rows.map(([label, value]) => (
          <div key={label} className="facts-row">
            <dt>{label}</dt>
            <dd>{value ?? "–"}</dd>
          </div>
        ))}
      </dl>
      <button type="button" className="primary" disabled={busy} onClick={() => void test()}>
        {busy ? "Wird geprüft …" : "Verbindung testen"}
      </button>
      {result && (
        <p className={result.ok ? "success" : "error"} role={result.ok ? "status" : "alert"}>
          {result.message}
          {result.ok && result.members !== null && ` ${result.members} aktive Mitglieder.`}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

function DirectoryImport({ me }: { me: Me }) {
  const [members, setMembers] = useState<Member[] | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [onlyNew, setOnlyNew] = useState(true);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [roles, setRoles] = useState<string[]>([]);
  const [template, setTemplate] = useState("");
  const [sendMail, setSendMail] = useState(true);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<ImportRow[] | null>(null);

  const load = useCallback(() => {
    setError(null);
    api<Member[]>("/admin/directory/members")
      .then(setMembers)
      .catch((e) => {
        setMembers([]);
        setError(e instanceof ApiError ? e.message : "Die Gruppe konnte nicht gelesen werden.");
      });
    api<AdminUser[]>("/admin/users").then(setUsers).catch(() => setUsers([]));
  }, []);
  useEffect(load, [load]);

  const q = search.trim().toLocaleLowerCase("de");
  const shown = useMemo(
    () =>
      (members ?? []).filter(
        (m) =>
          (!onlyNew || (!m.user_id && !m.local_user_id)) &&
          (!q || `${m.display_name} ${m.login}`.toLocaleLowerCase("de").includes(q)),
      ),
    [members, onlyNew, q],
  );
  const selectable = shown.filter((m) => !m.user_id && !m.local_user_id);
  const allSelected = selectable.length > 0 && selectable.every((m) => selected.has(m.guid));

  const submit = async () => {
    setBusy(true);
    setResults(null);
    try {
      const rows = await api<ImportRow[]>("/admin/directory/import", {
        method: "POST",
        body: { guids: [...selected], roles, template_user_id: template || null, send_welcome_mail: sendMail },
      });
      setResults(rows);
      setSelected(new Set());
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Fehler.");
    } finally {
      setBusy(false);
    }
  };
  const ok = results?.filter((r) => r.ok).length ?? 0;

  return (
    <Section id="adm-dir-import" title="Mitglieder der VAMIREO-Gruppe übernehmen">
      <p className="muted">
        Übernommene Konten melden sich mit ihrem Windows-Passwort an. Rollen vergeben Sie hier oder übernehmen alles von einem
        bestehenden Benutzer (Rollen ohne Administrationsrollen, Lagergruppen, Lager).
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="filter-bar">
        <label htmlFor="dir-q" className="sr-only">
          Suche
        </label>
        <input id="dir-q" type="search" placeholder="Name oder Anmeldename" value={search} onChange={(e) => setSearch(e.target.value)} />
        <label className="checkbox" htmlFor="dir-new">
          <input id="dir-new" type="checkbox" checked={onlyNew} onChange={(e) => setOnlyNew(e.target.checked)} />
          Nur noch nicht übernommene
        </label>
      </div>
      <p className="muted" role="status">
        {members === null ? "Wird geladen …" : `${members.length} Mitglieder, ${shown.length} angezeigt, ${selected.size} ausgewählt`}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">
                <input
                  type="checkbox"
                  aria-label="Alle angezeigten auswählen"
                  checked={allSelected}
                  disabled={selectable.length === 0}
                  onChange={() => {
                    const next = new Set(selected);
                    selectable.forEach((m) => (allSelected ? next.delete(m.guid) : next.add(m.guid)));
                    setSelected(next);
                  }}
                />
              </th>
              <th scope="col">Name</th>
              <th scope="col">Anmeldename</th>
              <th scope="col">E-Mail</th>
              <th scope="col">In VAMIREO</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((m) => {
              const free = !m.user_id && !m.local_user_id;
              return (
                <tr key={m.guid}>
                  <td>
                    {free && (
                      <input
                        type="checkbox"
                        aria-label={`${m.display_name} auswählen`}
                        checked={selected.has(m.guid)}
                        onChange={() => {
                          const next = new Set(selected);
                          if (next.has(m.guid)) next.delete(m.guid);
                          else next.add(m.guid);
                          setSelected(next);
                        }}
                      />
                    )}
                  </td>
                  <td>{m.display_name}</td>
                  <td>{m.login}</td>
                  <td>{m.email ?? "–"}</td>
                  <td>
                    {m.user_id
                      ? "übernommen"
                      : m.local_user_id
                        ? "lokales Konto vorhanden (gleicher Name oder E-Mail) – unter „Benutzer“ auf AD umstellen"
                        : "neu"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {members?.length === 0 && !error && <p className="muted">Die Gruppe hat keine aktiven Mitglieder.</p>}

      <div className="form-grid spaced">
        <label htmlFor="dir-template">
          Wie Benutzer einrichten <span className="field-hint">optional – übernimmt Rollen, Lagergruppen und Lager</span>
        </label>
        <select id="dir-template" value={template} onChange={(e) => setTemplate(e.target.value)}>
          <option value="">– keine Vorlage –</option>
          {users
            .filter((u) => u.is_active)
            .map((u) => (
              <option key={u.id} value={u.id}>
                {u.display_name} ({u.username})
              </option>
            ))}
        </select>
        <RoleChecks me={me} roles={roles} onChange={setRoles} idPrefix="dir-role" local={false} />
        <label className="checkbox" htmlFor="dir-mail">
          <input id="dir-mail" type="checkbox" checked={sendMail} onChange={(e) => setSendMail(e.target.checked)} />
          Begrüßung per E-Mail senden (Adresse, Anmeldename, Rollen, Gruppen – ohne Passwort)
        </label>
        <button type="button" className="primary" disabled={busy || selected.size === 0} onClick={() => void submit()}>
          {busy ? "Wird übernommen …" : `${selected.size} ${selected.size === 1 ? "Mitglied" : "Mitglieder"} übernehmen`}
        </button>
      </div>
      {results && (
        <div role="status">
          <p className={ok ? "success" : "muted"}>
            {`${ok} übernommen${sendMail && ok > 0 ? `, ${results.filter((r) => r.user?.mail_status === "sent").length} Begrüßungen verschickt` : ""}.`}
          </p>
          {sendMail && results.some((r) => r.ok && r.user?.mail_status && r.user.mail_status !== "sent") && (
            <ul className="row-warning">
              {results
                .filter((r) => r.ok && r.user?.mail_status && r.user.mail_status !== "sent")
                .map((r) => (
                  <li key={r.guid}>
                    {r.user?.display_name}: {r.user?.mail_message}
                  </li>
                ))}
            </ul>
          )}
          {results.some((r) => !r.ok) && (
            <ul className="error">
              {results
                .filter((r) => !r.ok)
                .map((r) => (
                  <li key={r.guid}>
                    {members?.find((m) => m.guid === r.guid)?.display_name ?? r.guid}: {r.message}
                  </li>
                ))}
            </ul>
          )}
        </div>
      )}
    </Section>
  );
}

type Missing = {
  user_id: string;
  username: string;
  display_name: string;
  is_active: boolean;
  missing_since: string;
  deactivate_at: string;
};
type SyncOut = {
  members: number;
  marked: number;
  returned: number;
  deactivated: number;
  skipped: string | null;
  inactive_days: number;
  missing: Missing[];
};

/** Konten außerhalb der Gruppe: Sperre nach Frist (Nr. 46). Läuft auch automatisch. */
function DirectorySync() {
  const [data, setData] = useState<SyncOut | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<SyncOut>("/admin/directory/missing").then(setData).catch(() => {});
  }, []);
  const run = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const out = await api<SyncOut>("/admin/directory/sync", { method: "POST" });
      setData(out);
      setResult(
        out.skipped === "empty_group"
          ? "Die Gruppe hat keine Mitglieder – zur Sicherheit wurde nichts geändert. Bitte die Gruppe im AD prüfen."
          : `Abgeglichen: ${out.members} Mitglieder, ${out.marked} neu außerhalb der Gruppe, ${out.returned} wieder in der Gruppe, ${out.deactivated} gesperrt.`,
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Fehler.");
    } finally {
      setBusy(false);
    }
  };
  const days = data?.inactive_days ?? 30;
  const list = Array.isArray(data?.missing) ? data.missing : [];
  return (
    <Section id="adm-dir-sync" title="Nicht mehr in der VAMIREO-Gruppe">
      <p className="muted">
        Wer aus der Gruppe entfernt oder im AD deaktiviert wird, kann sich sofort nicht mehr anmelden. Nach {days} Tagen außerhalb der
        Gruppe wird das Konto auch in VAMIREO gesperrt. Kommt die Person vorher zurück, entfällt die Sperre; ein gesperrtes Konto
        entsperren Sie unter „Benutzer“. Der Abgleich läuft automatisch mehrmals täglich.
      </p>
      <button type="button" disabled={busy} onClick={() => void run()}>
        {busy ? "Wird abgeglichen …" : "Jetzt abgleichen"}
      </button>
      {result && (
        <p className="success" role="status">
          {result}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {data && list.length === 0 ? (
        <p className="muted">Alle AD-Konten sind in der Gruppe.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Anmeldename</th>
                <th scope="col">Nicht in der Gruppe seit</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {list.map((m) => (
                <tr key={m.user_id}>
                  <td>{m.display_name}</td>
                  <td>{m.username}</td>
                  <td>{formatDate(m.missing_since)}</td>
                  <td>{m.is_active ? `wird am ${formatDate(m.deactivate_at)} gesperrt` : "gesperrt"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}
