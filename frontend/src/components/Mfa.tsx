import { useState, type FormEvent } from "react";
import { api, ApiError, type Me } from "../api";
import { BrandHeader } from "./Brand";

/** Antwort von /auth/mfa/setup: Schlüssel zum Abtippen, Adresse und QR-Code (SVG). */
export type MfaSetup = { secret: string; uri: string; qr_svg: string };

const errorText = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

/** Schlüssel in Vierergruppen – leichter abzutippen. */
const grouped = (secret: string) => secret.replace(/(.{4})(?=.)/g, "$1 ");

/** Eingabefeld für einen sechsstelligen Code oder einen Wiederherstellungscode. */
function CodeField({
  id,
  value,
  onChange,
  allowRecovery = false,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  allowRecovery?: boolean;
}) {
  return (
    <>
      <label htmlFor={id}>
        {allowRecovery ? "Code aus der App oder Wiederherstellungscode" : "Sechsstelliger Code aus der App"}
      </label>
      <input
        id={id}
        type="text"
        inputMode={allowRecovery ? "text" : "numeric"}
        autoComplete="one-time-code"
        autoCapitalize="none"
        spellCheck={false}
        minLength={6}
        maxLength={40}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required
      />
    </>
  );
}

/** Wiederherstellungscodes – werden nur einmal angezeigt. */
export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const download = () => {
    const text = `VAMIREO.erp – Wiederherstellungscodes\nJeder Code gilt einmal.\n\n${codes.join("\n")}\n`;
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "vamireo-erp-wiederherstellungscodes.txt";
    a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="mfa-codes" aria-labelledby="mfa-codes-title">
      <h3 id="mfa-codes-title">Ihre Wiederherstellungscodes</h3>
      <p>
        Mit diesen Codes melden Sie sich an, wenn das Smartphone mit der App nicht zur Hand ist. Jeder
        Code gilt <strong>einmal</strong>. Bewahren Sie sie sicher auf, z. B. ausgedruckt im
        verschlossenen Schrank oder in einem Passwort-Manager. <strong>Sie werden nur jetzt angezeigt.</strong>
      </p>
      <ol className="mfa-code-list">
        {codes.map((c) => (
          <li key={c}>
            <code>{c}</code>
          </li>
        ))}
      </ol>
      <div className="button-row">
        <button type="button" className="secondary" onClick={download}>
          Als Textdatei speichern
        </button>
        <button type="button" className="secondary" onClick={() => window.print()}>
          Drucken
        </button>
      </div>
      <label className="checkbox">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        Ich habe die Codes sicher aufbewahrt.
      </label>
      <button type="button" className="primary" disabled={!saved} onClick={onDone}>
        Weiter
      </button>
    </div>
  );
}

/**
 * Zwei-Faktor einrichten (HL-401, TA-P02): QR-Code scannen, Code bestätigen, Wiederherstellungs-
 * codes sichern. Wird für Pflichtkonten vor der Arbeit und freiwillig im Profil verwendet.
 */
export function MfaSetupForm({ onActivated }: { onActivated: () => void }) {
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const start = async () => {
    setError(null);
    setBusy(true);
    try {
      setSetup(await api<MfaSetup>("/auth/mfa/setup", { method: "POST" }));
    } catch (e) {
      setError(errorText(e, "Die Einrichtung konnte nicht gestartet werden."));
    } finally {
      setBusy(false);
    }
  };

  const activate = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const result = await api<{ recovery_codes: string[] }>("/auth/mfa/activate", {
        method: "POST",
        body: { code: code.trim() },
      });
      setCode("");
      setCodes(result.recovery_codes);
    } catch (e) {
      setError(errorText(e, "Der Code konnte nicht geprüft werden."));
    } finally {
      setBusy(false);
    }
  };

  if (codes) return <RecoveryCodes codes={codes} onDone={onActivated} />;

  if (!setup) {
    return (
      <>
        <p>
          Sie brauchen eine Authenticator-App auf Ihrem Smartphone, z. B. die der Einrichtung, FreeOTP,
          Aegis oder den Passwort-Manager. Die App erzeugt alle 30 Sekunden einen neuen sechsstelligen
          Code.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button type="button" className="primary" onClick={() => void start()} disabled={busy}>
          {busy ? "Wird vorbereitet …" : "Einrichtung starten"}
        </button>
      </>
    );
  }

  return (
    <form className="form-grid" onSubmit={activate}>
      <ol className="mfa-steps">
        <li>Öffnen Sie die Authenticator-App und fügen Sie ein neues Konto hinzu.</li>
        <li>Scannen Sie den QR-Code. Geht das nicht, tippen Sie den Schlüssel darunter ab.</li>
        <li>Geben Sie den sechsstelligen Code ein, den die App anzeigt.</li>
      </ol>
      <img
        className="mfa-qr"
        src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(setup.qr_svg)}`}
        alt="QR-Code zum Einrichten der Authenticator-App"
        width={220}
        height={220}
      />
      <p>
        Schlüssel: <code className="mfa-secret">{grouped(setup.secret)}</code>
      </p>
      <CodeField id="mfa-setup-code" value={code} onChange={setCode} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Wird geprüft …" : "Code bestätigen"}
      </button>
    </form>
  );
}

/** Seite für Konten mit Sys-Rechten ohne zweiten Faktor: erst einrichten, dann arbeiten (TA-P03). */
export function MfaSetupPage({ me, onDone, onLogout }: { me: Me; onDone: () => void; onLogout: () => void }) {
  return (
    <>
      <BrandHeader center={me.organization_name} />
      <main className="app-main narrow" id="main">
        <section className="card" aria-labelledby="mfa-setup-title">
          <h2 id="mfa-setup-title">Zwei-Faktor-Anmeldung einrichten</h2>
          <p>
            Guten Tag {me.display_name}, Ihr Konto hat Administrationsrechte. Dafür ist eine zweite
            Bestätigung bei der Anmeldung vorgeschrieben. Richten Sie sie jetzt einmalig ein.
          </p>
          <MfaSetupForm onActivated={onDone} />
          <p>
            <button type="button" className="link" onClick={onLogout}>
              Abmelden
            </button>
          </p>
        </section>
      </main>
    </>
  );
}

/** Zweiter Schritt der Anmeldung: Code aus der App oder Wiederherstellungscode. */
export function MfaVerifyPage({ me, onDone, onLogout }: { me: Me; onDone: () => void; onLogout: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api("/auth/mfa/verify", { method: "POST", body: { code: code.trim() } });
      setCode("");
      onDone();
    } catch (e) {
      setError(errorText(e, "Der Code konnte nicht geprüft werden."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <BrandHeader center={me.organization_name} />
      <main className="app-main narrow" id="main">
        <form className="card" onSubmit={submit} aria-labelledby="mfa-verify-title">
          <h2 id="mfa-verify-title">Anmeldung bestätigen</h2>
          <p>
            Bitte geben Sie den Code aus Ihrer Authenticator-App ein. Ohne Smartphone nutzen Sie einen
            Ihrer Wiederherstellungscodes.
          </p>
          <CodeField id="mfa-verify-code" value={code} onChange={setCode} allowRecovery />
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Wird geprüft …" : "Bestätigen"}
          </button>
          <p className="muted">
            Kein Zugriff auf App und Codes? Die Systemadministration kann die Zwei-Faktor-Anmeldung
            zurücksetzen.
          </p>
          <p>
            <button type="button" className="link" onClick={onLogout}>
              Abmelden
            </button>
          </p>
        </form>
      </main>
    </>
  );
}
