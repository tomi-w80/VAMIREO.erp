import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../../api";
import { Section } from "./common";

export type KerberosStatus = {
  enabled: boolean;
  realm: string;
  auto_login: boolean;
  version: number;
  active: boolean;
  keytab_present: boolean;
  keytab_entries: { principal: string; kvno: number; enctype: string; strong: boolean }[];
  service_principal: string | null;
  problems: string[];
};

/** Windows-Anmeldung über Kerberos einrichten (HL-403, TA-SSO24) – nur Verzeichnisadministration. */
export function WindowsLoginSection() {
  const [status, setStatus] = useState<KerberosStatus | null>(null);
  const [form, setForm] = useState({ enabled: false, realm: "", auto_login: true });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const show = (value: KerberosStatus) => {
    setStatus(value);
    setForm({ enabled: value.enabled, realm: value.realm, auto_login: value.auto_login });
  };
  const load = useCallback(
    () =>
      api<KerberosStatus>("/admin/kerberos")
        .then(show)
        .catch((e) => setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Fehler." })),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!status) return;
    setBusy(true);
    setMessage(null);
    try {
      show(await api<KerberosStatus>("/admin/kerberos", { method: "PUT", body: { ...form, version: status.version } }));
      setMessage({ ok: true, text: "Gespeichert." });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Fehler." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Section id="adm-kerberos" title="Windows-Anmeldung">
      <p>
        Auf dem Terminalserver und auf Rechnern der Domäne meldet VAMIREO.erp die Person mit ihrer Windows-Anmeldung an, ohne
        erneute Passworteingabe. Es gelten dieselben Regeln wie bei der Anmeldung über das Active Directory. Konten aus der
        Windows-Anmeldung erhalten keine Sys-Rechte.
      </p>
      {!status ? (
        !message && <p role="status">Wird geladen …</p>
      ) : (
        <>
          <p>
            Zustand:{" "}
            <strong>
              {status.active ? "eingeschaltet und nutzbar" : status.enabled ? "eingeschaltet, aber nicht nutzbar" : "ausgeschaltet"}
            </strong>
          </p>
          {status.problems.length > 0 && (
            <div className="warning" role="status">
              <p>Hinweise zur Einrichtung:</p>
              <ul>
                {status.problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          )}
          <form onSubmit={save}>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
              />
              Windows-Anmeldung einschalten
            </label>
            <label htmlFor="kerberos-realm">Kerberos-Bereich (Realm)</label>
            <input
              id="kerberos-realm"
              value={form.realm}
              placeholder="z. B. FIRMA.LOCAL"
              autoCapitalize="characters"
              spellCheck={false}
              aria-describedby="kerberos-realm-hint"
              onChange={(e) => setForm({ ...form, realm: e.target.value })}
            />
            <p id="kerberos-realm-hint" className="muted">
              Der Name der Windows-Domäne in Großbuchstaben, wie er in der Keytab steht.
            </p>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={form.auto_login}
                onChange={(e) => setForm({ ...form, auto_login: e.target.checked })}
              />
              Beim Öffnen der Anmeldeseite automatisch anmelden
            </label>
            <p className="muted">
              Nach bewusstem Abmelden versucht die Anmeldeseite es nicht gleich wieder. Die Schaltfläche „Mit
              Windows-Anmeldung anmelden“ und die Anmeldung mit Benutzername und Passwort bleiben immer erreichbar.
            </p>
            <button type="submit" className="primary" disabled={busy}>
              {busy ? "Wird gespeichert …" : "Speichern"}
            </button>
          </form>
          <h3>Keytab</h3>
          <p className="muted">
            Die Keytab liegt auf dem Server in <code>secrets/kerberos.keytab</code>. Angezeigt werden nur Prinzipal,
            Schlüsselversion und Verschlüsselungsart, nie die Schlüssel.
            {status.service_principal && (
              <>
                {" "}
                Erwarteter Dienstprinzipal: <code>{status.service_principal}</code>.
              </>
            )}
          </p>
          {!status.keytab_present ? (
            <p>Keine Keytab hinterlegt.</p>
          ) : status.keytab_entries.length === 0 ? (
            <p>Die Keytab enthält keine lesbaren Einträge.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Prinzipal</th>
                    <th scope="col">Schlüsselversion</th>
                    <th scope="col">Verschlüsselung</th>
                  </tr>
                </thead>
                <tbody>
                  {status.keytab_entries.map((e) => (
                    <tr key={`${e.principal}-${e.kvno}-${e.enctype}`}>
                      <td>
                        <code>{e.principal}</code>
                      </td>
                      <td>{e.kvno}</td>
                      <td>{e.strong ? e.enctype : `${e.enctype} – unsicher, wird nicht verwendet`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {message && (
        <p className={message.ok ? "success" : "error"} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      )}
    </Section>
  );
}
