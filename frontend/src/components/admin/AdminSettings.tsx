import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../../api";
import { MailNotice } from "./AdminMailServer";
import { Section, useSubmit } from "./common";

type App = { name: string; url: string };

const MAX_APPS = 20;

/**
 * Sys → System → Einstellungen (TA §5.1): Links zu anderen VAMIREO-Anwendungen
 * (HL-405, TA-Q01–Q04) und Hinweis auf neue Versionen per E-Mail (TA-M07). Ein Link erscheint unten in der Navigation, sobald eine Adresse
 * eingetragen ist. Erlaubt sind nur https-Adressen; geprüft wird im Server.
 */
export function AdminSettings() {
  return (
    <>
      <AppLinks />
      <MailNotice />
    </>
  );
}

function AppLinks() {
  const [apps, setApps] = useState<App[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<{ apps: App[] }>("/admin/settings/apps")
      .then((r) => setApps(r.apps))
      .catch((e) => setError(e instanceof ApiError ? e.message : "Die Einstellungen konnten nicht geladen werden."));
  }, []);
  useEffect(load, [load]);
  const save = useSubmit(load);

  const update = (index: number, change: Partial<App>) =>
    setApps((list) => list!.map((a, i) => (i === index ? { ...a, ...change } : a)));
  const move = (index: number, step: number) =>
    setApps((list) => {
      const next = [...list!];
      [next[index], next[index + step]] = [next[index + step], next[index]];
      return next;
    });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void save.run(
      () => api("/admin/settings/apps", { method: "PUT", body: { apps } }),
      "Gespeichert. Die Links erscheinen nach dem nächsten Neuladen in der Navigation.",
    );
  };

  return (
    <Section id="adm-settings-apps" title="VAMIREO-Anwendungen">
      <p>
        Links zu den anderen VAMIREO-Anwendungen erscheinen unten in der Navigation, in dieser
        Reihenfolge. Ein Link wird nur angezeigt, wenn eine Adresse eingetragen ist. Erlaubt sind nur
        Adressen mit <code>https://</code>. Die Links öffnen in einem neuen Tab, Anmeldedaten werden
        nicht übergeben.
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {apps && (
        <form onSubmit={submit}>
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Links zu VAMIREO-Anwendungen</caption>
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Adresse</th>
                  <th scope="col">
                    <span className="sr-only">Reihenfolge und Entfernen</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {apps.map((app, i) => (
                  <tr key={i}>
                    <td>
                      <input
                        aria-label={`Name ${i + 1}`}
                        value={app.name}
                        maxLength={60}
                        required
                        onChange={(e) => update(i, { name: e.target.value })}
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`Adresse von ${app.name || `Eintrag ${i + 1}`}`}
                        type="url"
                        inputMode="url"
                        placeholder="https://…"
                        value={app.url}
                        maxLength={500}
                        onChange={(e) => update(i, { url: e.target.value })}
                      />
                    </td>
                    <td>
                      <div className="button-row">
                        <button type="button" className="small" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`${app.name} nach oben`}>
                          ↑
                        </button>
                        <button
                          type="button"
                          className="small"
                          disabled={i === apps.length - 1}
                          onClick={() => move(i, 1)}
                          aria-label={`${app.name} nach unten`}
                        >
                          ↓
                        </button>
                        <button
                          type="button"
                          className="small"
                          onClick={() => setApps(apps.filter((_, j) => j !== i))}
                          aria-label={`${app.name || `Eintrag ${i + 1}`} entfernen`}
                        >
                          Entfernen
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="button-row">
            <button
              type="button"
              className="secondary"
              disabled={apps.length >= MAX_APPS}
              onClick={() => setApps([...apps, { name: "", url: "" }])}
            >
              Anwendung hinzufügen
            </button>
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
          </div>
          {save.feedback}
        </form>
      )}
    </Section>
  );
}
