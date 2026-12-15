import { useState, type FormEvent } from "react";
import { api, ApiError, type Me } from "../api";
import { BrandHeader } from "./Brand";

type Props = { me: Me; onChanged: () => void; onLogout: () => void };

/**
 * Erste Anmeldung mit einem von der Administration vergebenen Passwort (Nr. 39):
 * Bevor irgendetwas anderes möglich ist, legt die Person ihr eigenes Passwort fest.
 * Die Sperre selbst prüft der Server; diese Ansicht führt nur durch den Schritt.
 */
export function FirstPassword({ me, onChanged, onLogout }: Props) {
  const [pw, setPw] = useState({ current: "", next: "", repeat: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (pw.next !== pw.repeat) {
      setError("Die beiden neuen Passwörter stimmen nicht überein.");
      return;
    }
    setBusy(true);
    try {
      await api("/me/password", {
        method: "POST",
        body: { current_password: pw.current, new_password: pw.next },
      });
      setPw({ current: "", next: "", repeat: "" });
      onChanged();
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.message
          : "Das Passwort konnte nicht geändert werden.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <BrandHeader center={me.organization_name} />
      <main className="app-main narrow">
        <form
          className="card"
          onSubmit={submit}
          aria-labelledby="first-pw-title"
        >
          <h2 id="first-pw-title">Eigenes Passwort festlegen</h2>
          <p>
            Guten Tag {me.display_name}, Ihr Passwort wurde von der
            Administration vergeben. Bitte legen Sie jetzt ein eigenes Passwort
            fest – danach können Sie mit VAMIREO arbeiten.
          </p>
          {/* Hilft Passwort-Managern, den Eintrag dem Konto zuzuordnen */}
          <input
            type="text"
            autoComplete="username"
            value={me.username}
            readOnly
            hidden
          />
          <label htmlFor="first-pw-cur">
            Bisheriges Passwort (aus der E-Mail)
          </label>
          <input
            id="first-pw-cur"
            type="password"
            autoComplete="current-password"
            value={pw.current}
            onChange={(e) => setPw({ ...pw, current: e.target.value })}
            required
          />
          <label htmlFor="first-pw-new">
            Neues Passwort{" "}
            <span className="field-hint">mindestens 12 Zeichen</span>
          </label>
          <input
            id="first-pw-new"
            type="password"
            autoComplete="new-password"
            minLength={12}
            value={pw.next}
            onChange={(e) => setPw({ ...pw, next: e.target.value })}
            required
          />
          <label htmlFor="first-pw-rep">Neues Passwort wiederholen</label>
          <input
            id="first-pw-rep"
            type="password"
            autoComplete="new-password"
            value={pw.repeat}
            onChange={(e) => setPw({ ...pw, repeat: e.target.value })}
            required
          />
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Wird gespeichert …" : "Passwort festlegen"}
          </button>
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
