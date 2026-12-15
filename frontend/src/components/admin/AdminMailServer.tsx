import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type MailStatus } from "../../api";
import { Section, useSubmit } from "./common";

export type MailSettings = {
  source: "sys" | "env";
  active: boolean;
  host: string;
  port: number;
  security: "starttls" | "ssl" | "none";
  tls_name: string;
  tls_verify: boolean;
  ca_pem: string;
  user: string;
  has_password: boolean;
  password_unreadable: boolean;
  timeout_s: number;
  from_address: string;
  from_name: string;
  reply_to: string;
};

const SECURITY: Record<MailSettings["security"], string> = {
  starttls: "STARTTLS (meist Port 587)",
  ssl: "SSL/TLS (meist Port 465)",
  none: "ohne Verschlüsselung (nur im internen Netz, ohne Anmeldung)",
};

/** Sys → E-Mail: Mailserver einstellen (TA-M01) und Testmail senden (TA-M02). */
export function MailServer({ onSaved }: { onSaved?: () => void }) {
  const [form, setForm] = useState<MailSettings | null>(null);
  const [password, setPassword] = useState("");
  const [clearPassword, setClearPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<MailSettings>("/admin/mail/settings")
      .then((s) => {
        setForm(s);
        setPassword("");
        setClearPassword(false);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Die Einstellungen konnten nicht geladen werden."));
  }, []);
  useEffect(load, [load]);
  const save = useSubmit(() => {
    load();
    onSaved?.();
  });

  if (error) {
    return (
      <Section id="adm-mail-server" title="Mailserver">
        <p className="error" role="alert">
          {error}
        </p>
      </Section>
    );
  }
  if (!form) return null;
  const set = (change: Partial<MailSettings>) => setForm({ ...form, ...change });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const values = {
      active: form.active,
      host: form.host,
      port: form.port,
      security: form.security,
      tls_name: form.tls_name,
      tls_verify: form.tls_verify,
      ca_pem: form.ca_pem,
      user: form.user,
      timeout_s: form.timeout_s,
      from_address: form.from_address,
      from_name: form.from_name,
      reply_to: form.reply_to,
    };
    void save.run(
      () =>
        api("/admin/mail/settings", {
          method: "PUT",
          body: { ...values, password: password || null, clear_password: clearPassword },
        }),
      form.active ? "Gespeichert. Neue E-Mails gehen ab sofort über diesen Mailserver." : "Gespeichert. Der E-Mail-Versand ist ausgeschaltet.",
    );
  };

  return (
    <Section id="adm-mail-server" title="Mailserver">
      <p>
        Über diesen Mailserver verschickt VAMIREO.erp Zugangsdaten, Begrüßungen und den Hinweis auf neue Versionen.
        {form.source === "env"
          ? " Zurzeit gelten die Werte aus der Installation (.env). Mit dem ersten Speichern gelten nur noch die Werte hier."
          : " Die Werte hier haben Vorrang vor der Installation (.env)."}{" "}
        Das Passwort wird verschlüsselt gespeichert und nie angezeigt.
      </p>
      <form onSubmit={submit} className="form-grid">
        <label className="checkbox" htmlFor="ms-active">
          <input id="ms-active" type="checkbox" checked={form.active} onChange={(e) => set({ active: e.target.checked })} />
          E-Mail-Versand eingeschaltet
        </label>
        <label htmlFor="ms-host">Mailserver (Name)</label>
        <input id="ms-host" value={form.host} maxLength={255} required={form.active} onChange={(e) => set({ host: e.target.value })} placeholder="z. B. mail.example.org" />
        <label htmlFor="ms-security">Verschlüsselung</label>
        <select id="ms-security" value={form.security} onChange={(e) => set({ security: e.target.value as MailSettings["security"] })}>
          {Object.entries(SECURITY).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <label htmlFor="ms-port">Port</label>
        <input id="ms-port" type="number" min={1} max={65535} value={form.port} required onChange={(e) => set({ port: Number(e.target.value) })} />
        <label htmlFor="ms-user">
          Benutzername <span className="field-hint">leer = ohne Anmeldung</span>
        </label>
        <input id="ms-user" value={form.user} maxLength={255} autoComplete="off" onChange={(e) => set({ user: e.target.value })} />
        <label htmlFor="ms-password">
          Passwort{" "}
          <span className="field-hint">
            {form.password_unreadable
              ? "das gespeicherte Passwort lässt sich nicht lesen – bitte neu eingeben"
              : form.has_password
                ? "hinterlegt – leer lassen, um es zu behalten"
                : "nicht hinterlegt"}
          </span>
        </label>
        <input
          id="ms-password"
          type="password"
          value={password}
          maxLength={500}
          autoComplete="new-password"
          disabled={clearPassword}
          onChange={(e) => setPassword(e.target.value)}
        />
        {form.has_password && (
          <label className="checkbox" htmlFor="ms-clear">
            <input id="ms-clear" type="checkbox" checked={clearPassword} onChange={(e) => setClearPassword(e.target.checked)} />
            Gespeichertes Passwort löschen
          </label>
        )}
        <label htmlFor="ms-from">Absenderadresse</label>
        <input id="ms-from" type="email" value={form.from_address} maxLength={255} required={form.active} onChange={(e) => set({ from_address: e.target.value })} placeholder="z. B. erp@example.org" />
        <label htmlFor="ms-from-name">
          Absendername <span className="field-hint">optional</span>
        </label>
        <input id="ms-from-name" value={form.from_name} maxLength={100} onChange={(e) => set({ from_name: e.target.value })} placeholder="VAMIREO.erp" />
        <label htmlFor="ms-reply">
          Antwortadresse <span className="field-hint">optional – Antworten gehen dorthin</span>
        </label>
        <input id="ms-reply" type="email" value={form.reply_to} maxLength={255} onChange={(e) => set({ reply_to: e.target.value })} />
        <details className="spaced">
          <summary>Weitere Einstellungen (Zertifikat, Zeitlimit)</summary>
          <div className="form-grid">
            <label htmlFor="ms-tls-name">
              Zertifikatsname <span className="field-hint">nur nötig, wenn er vom Servernamen abweicht</span>
            </label>
            <input id="ms-tls-name" value={form.tls_name} maxLength={255} onChange={(e) => set({ tls_name: e.target.value })} />
            <label htmlFor="ms-ca">
              Eigene Zertifizierungsstelle <span className="field-hint">optional, im PEM-Format</span>
            </label>
            <textarea id="ms-ca" rows={4} value={form.ca_pem} maxLength={20000} onChange={(e) => set({ ca_pem: e.target.value })} />
            <label className="checkbox" htmlFor="ms-verify">
              <input id="ms-verify" type="checkbox" checked={form.tls_verify} onChange={(e) => set({ tls_verify: e.target.checked })} />
              Zertifikat prüfen (nur zum Testen ausschalten)
            </label>
            <label htmlFor="ms-timeout">Zeitlimit in Sekunden</label>
            <input id="ms-timeout" type="number" min={2} max={120} value={form.timeout_s} onChange={(e) => set({ timeout_s: Number(e.target.value) })} />
          </div>
        </details>
        <button type="submit" className="primary" disabled={save.busy}>
          Speichern
        </button>
      </form>
      {save.feedback}
    </Section>
  );
}

/** Testmail an eine frei eingegebene Adresse (TA-M02); leer = eigene Adresse. */
export function MailTest({ status }: { status: MailStatus }) {
  const [to, setTo] = useState("");
  const test = useSubmit();
  if (!status.enabled) {
    return (
      <Section id="adm-mail-test" title="Testmail">
        <p className="muted">Der E-Mail-Versand ist ausgeschaltet. Bitte zuerst den Mailserver einrichten.</p>
      </Section>
    );
  }
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void test.run(
      () => api("/admin/mail/test", { method: "POST", body: { to: to.trim() || null } }),
      to.trim() ? `Testmail an ${to.trim()} verschickt.` : "Testmail an Ihre eigene Adresse verschickt.",
    );
  };
  return (
    <Section id="adm-mail-test" title="Testmail">
      <p>Prüft, ob der Mailserver Nachrichten annimmt. Ob sie ankommt, sehen Sie im Postfach der Empfängeradresse.</p>
      <form onSubmit={submit} className="filter-row">
        <label htmlFor="mt-to">Empfänger</label>
        <input
          id="mt-to"
          type="email"
          value={to}
          maxLength={255}
          placeholder={status.own_address ? "leer = eigene Adresse" : "E-Mail-Adresse"}
          required={!status.own_address}
          onChange={(e) => setTo(e.target.value)}
        />
        <button type="submit" className="small" disabled={test.busy}>
          Testmail senden
        </button>
      </form>
      {test.feedback}
    </Section>
  );
}

/** Hinweis auf neue Versionen (TA-M07, in Sys → Einstellungen): ein/aus und wer ihn bekommt. */
export function MailNotice() {
  const [status, setStatus] = useState<MailStatus | null>(null);
  const load = useCallback(() => {
    api<MailStatus>("/admin/mail").then(setStatus).catch(() => setStatus(null));
  }, []);
  useEffect(load, [load]);
  const toggle = useSubmit(load);
  if (!status) return null;
  return (
    <Section id="adm-mail-notice" title="Hinweis auf neue Versionen">
      <p>
        Nach einem Update informiert VAMIREO.erp alle aktiven Konten mit der Rolle Lagerleitung, ERP- oder
        Systemadministration, die eine E-Mail-Adresse hinterlegt haben. Die E-Mail nennt Versionsnummer und Neuerungen.
        {!status.enabled && " Zurzeit ist der E-Mail-Versand ausgeschaltet (Sys → E-Mail-Versand)."}
      </p>
      <label className="checkbox" htmlFor="mn-enabled">
        <input
          id="mn-enabled"
          type="checkbox"
          checked={status.version_notice}
          disabled={toggle.busy}
          onChange={(e) => {
            const enabled = e.target.checked;
            void toggle.run(
              () => api("/admin/mail/version-notice", { method: "PUT", body: { enabled } }),
              enabled ? "Der Hinweis auf neue Versionen ist eingeschaltet." : "Der Hinweis auf neue Versionen ist ausgeschaltet.",
            );
          }}
        />
        Hinweis auf neue Versionen per E-Mail senden
      </label>
      {toggle.feedback}
      <dl className="facts">
        <dt>Empfänger mit Adresse</dt>
        <dd>{status.recipients}</dd>
        <dt>Ohne Adresse</dt>
        <dd>
          {status.without_address}
          {status.without_address > 0 && " – Adresse im Konto oder im eigenen Profil eintragen"}
        </dd>
        <dt>Zuletzt gemeldet</dt>
        <dd>{status.announced_version ?? "–"}</dd>
      </dl>
    </Section>
  );
}
