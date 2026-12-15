import { useEffect, useState } from "react";
import { checkConnection, onConnectionChange, onOfflinePageChange, setOfflinePageShown } from "./connection";

export const OFFLINE_TEXT =
  "VAMIREO.erp arbeitet nur mit Verbindung. Buchungen, Belege und Änderungen sind erst wieder " +
  "möglich, wenn die Verbindung steht.";

/** Hinweis während der Arbeit, solange der Server nicht erreichbar ist (TA-W02). */
export function ConnectionBanner() {
  const [offline, setOffline] = useState(false);
  const [pageShown, setPageShown] = useState(false);
  const [checking, setChecking] = useState(false);

  useEffect(() => onConnectionChange(setOffline), []);
  useEffect(() => onOfflinePageChange(setPageShown), []);

  if (!offline || pageShown) return null;
  return (
    <div className="connection-banner no-print" role="alert">
      <span>
        <strong>Keine Verbindung zum Server.</strong> {OFFLINE_TEXT}
      </span>
      <button
        type="button"
        className="secondary"
        disabled={checking}
        onClick={() => {
          setChecking(true);
          void checkConnection().finally(() => setChecking(false));
        }}
      >
        {checking ? "Wird geprüft …" : "Erneut prüfen"}
      </button>
    </div>
  );
}

/** Ganze Seite, wenn die Anwendung schon beim Start den Server nicht erreicht. */
export function OfflinePage({ onRetry }: { onRetry: () => void }) {
  useEffect(() => {
    setOfflinePageShown(true);
    return () => setOfflinePageShown(false);
  }, []);
  return (
    <main className="app-main narrow offline-page" id="main">
      <h1>Keine Verbindung</h1>
      <p>VAMIREO.erp erreicht den Server gerade nicht. Bitte prüfen Sie die Netzwerkverbindung.</p>
      <p>{OFFLINE_TEXT}</p>
      <button type="button" className="primary" onClick={onRetry}>
        Erneut versuchen
      </button>
    </main>
  );
}
