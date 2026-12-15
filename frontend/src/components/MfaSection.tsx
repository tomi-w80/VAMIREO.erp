import { useState, type FormEvent } from "react";
import { api, type Me } from "../api";
import { MfaSetupForm, RecoveryCodes } from "./Mfa";
import { Section, useSubmit } from "./admin/common";

/**
 * Zwei-Faktor im eigenen Profil (HL-401, TA-P07): für alle lokalen Konten freiwillig, für
 * Konten mit Administrationsrechten Pflicht – dann ohne „Ausschalten“ (TA-P03).
 */
export function MfaSection({ me, onChanged }: { me: Me; onChanged: () => void }) {
  const [mode, setMode] = useState<"idle" | "setup" | "renew" | "disable">("idle");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const form = useSubmit(onChanged);

  const reset = () => {
    setMode("idle");
    setCode("");
    setPassword("");
  };

  const renew = async (e: FormEvent) => {
    e.preventDefault();
    let result: string[] = [];
    const ok = await form.run(async () => {
      result = (
        await api<{ recovery_codes: string[] }>("/auth/mfa/recovery-codes", {
          method: "POST",
          body: { code: code.trim() },
        })
      ).recovery_codes;
    }, "Neue Wiederherstellungscodes erstellt. Die bisherigen gelten nicht mehr.");
    if (ok) {
      reset();
      setCodes(result);
    }
  };

  const disable = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await form.run(
      () => api("/auth/mfa/disable", { method: "POST", body: { code: code.trim(), password } }),
      "Die Zwei-Faktor-Anmeldung ist ausgeschaltet.",
    );
    if (ok) reset();
  };

  const codeField = (id: string) => (
    <>
      <label htmlFor={id}>Sechsstelliger Code aus der App</label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        minLength={6}
        maxLength={40}
        value={code}
        onChange={(e) => setCode(e.target.value)}
        required
      />
    </>
  );

  return (
    <Section id="prof-mfa" title="Zwei-Faktor-Anmeldung">
      {codes ? (
        <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />
      ) : !me.mfa_enabled ? (
        mode === "setup" ? (
          <MfaSetupForm
            onActivated={() => {
              reset();
              onChanged();
            }}
          />
        ) : (
          <>
            <p>
              Ausgeschaltet. Mit einer Authenticator-App auf dem Smartphone schützen Sie Ihr Konto
              zusätzlich: Bei der Anmeldung geben Sie dann neben dem Passwort einen Code ein.
            </p>
            <button type="button" className="primary" onClick={() => setMode("setup")}>
              Einrichten
            </button>
          </>
        )
      ) : (
        <>
          <p>
            <strong>Eingeschaltet.</strong>{" "}
            {me.mfa_required
              ? "Für Konten mit Administrationsrechten ist sie vorgeschrieben und lässt sich nicht ausschalten."
              : "Sie können sie jederzeit wieder ausschalten."}
          </p>
          {mode === "idle" && (
            <div className="button-row">
              <button type="button" className="secondary" onClick={() => setMode("renew")}>
                Neue Wiederherstellungscodes
              </button>
              {!me.mfa_required && (
                <button type="button" className="secondary" onClick={() => setMode("disable")}>
                  Ausschalten
                </button>
              )}
            </div>
          )}
          {mode === "renew" && (
            <form className="form-grid" onSubmit={renew}>
              <p className="muted">Die bisherigen Wiederherstellungscodes werden dabei ungültig.</p>
              {codeField("prof-mfa-renew")}
              <div className="button-row">
                <button type="submit" className="primary" disabled={form.busy}>
                  Codes erstellen
                </button>
                <button type="button" className="secondary" onClick={reset}>
                  Abbrechen
                </button>
              </div>
            </form>
          )}
          {mode === "disable" && (
            <form className="form-grid" onSubmit={disable}>
              <label htmlFor="prof-mfa-pw">Ihr Passwort</label>
              <input
                id="prof-mfa-pw"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              {codeField("prof-mfa-off")}
              <div className="button-row">
                <button type="submit" className="primary" disabled={form.busy}>
                  Ausschalten
                </button>
                <button type="button" className="secondary" onClick={reset}>
                  Abbrechen
                </button>
              </div>
            </form>
          )}
        </>
      )}
      {form.feedback}
    </Section>
  );
}
