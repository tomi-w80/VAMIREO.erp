import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  api,
  ApiError,
  noAutoWindowsLogin,
  rememberNoAutoWindowsLogin,
  windowsLogin,
  type Me,
  type WindowsLoginAvailability,
} from "../api";
import { BrandHeader } from "./Brand";
import { LegalLinks } from "./Imprint";
import { MeaningFigure } from "./Meaning";

type Props = { notice: string | null; onLoggedIn: (me: Me) => void };

export function Login({ notice, onLoggedIn }: Props) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [windows, setWindows] = useState<WindowsLoginAvailability | null>(null);
  const [windowsBusy, setWindowsBusy] = useState(false);
  const autoTried = useRef(false);

  // Windows-Anmeldung nur zeigen, wenn sie eingerichtet ist (TA-SSO24)
  useEffect(() => {
    let active = true;
    api<WindowsLoginAvailability>("/auth/kerberos", { skipAuthRedirect: true })
      .then((value) => active && setWindows(value))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  // Automatischer Versuch, aber nicht nach bewusstem Abmelden; scheitert er, bleibt einfach
  // die normale Anmeldung stehen (TA-SSO25).
  useEffect(() => {
    if (!windows?.available || !windows.auto_login || autoTried.current) return;
    autoTried.current = true;
    if (noAutoWindowsLogin()) return;
    windowsLogin().then(onLoggedIn, () => {});
  }, [windows, onLoggedIn]);

  const tryWindows = async () => {
    setWindowsBusy(true);
    setError(null);
    try {
      rememberNoAutoWindowsLogin(false);
      onLoggedIn(await windowsLogin());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Die Windows-Anmeldung war nicht möglich.");
    } finally {
      setWindowsBusy(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await api<Me>("/auth/login", {
        method: "POST",
        body: { username, password },
        skipAuthRedirect: true,
      });
      setPassword("");
      onLoggedIn(me);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Anmeldung fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <BrandHeader />
      <main className="app-main login-page">
        {/* Grafik links nur auf breiten Bildschirmen; mobil nur die Anmeldung */}
        <MeaningFigure className="login-art" loading="eager" />
        <div className="login-panel">
          <form
            className="card"
            onSubmit={submit}
            aria-labelledby="login-title"
          >
            <h2 id="login-title">Anmelden</h2>
            {notice && (
              <p className="info" role="status">
                {notice}
              </p>
            )}
            {windows?.available && (
              <div className="windows-login">
                <button
                  type="button"
                  className="primary"
                  disabled={windowsBusy || busy}
                  onClick={() => void tryWindows()}
                >
                  {windowsBusy ? "Windows-Anmeldung läuft …" : "Mit Windows-Anmeldung anmelden"}
                </button>
                <p className="muted">
                  Auf Rechnern und Terminalservern der Domäne ohne erneute Passworteingabe.
                </p>
                <p className="or-divider" aria-hidden="true">
                  oder
                </p>
              </div>
            )}
            <label htmlFor="username">Benutzername</label>
            <input
              id="username"
              autoComplete="username"
              autoCapitalize="none"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
            <label htmlFor="password">Passwort</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <button
              type="submit"
              className={windows?.available ? "primary secondary" : "primary"}
              disabled={busy || windowsBusy}
            >
              {busy ? "Anmeldung läuft …" : "Anmelden"}
            </button>
          </form>
          <p className="login-footer">
            <LegalLinks withHandbook className="legal-links" />
          </p>
        </div>
      </main>
    </>
  );
}
