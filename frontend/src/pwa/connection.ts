/*
 * Verbindungszustand (TA-W02): VAMIREO.erp arbeitet nur mit Verbindung. Dieses Modul führt zwei
 * Quellen zusammen – die Meldung des Browsers (online/offline) und das Ergebnis der Anfragen an den
 * Server. Scheitert eine Anfrage, weil der Server nicht erreichbar ist, gilt die Verbindung als
 * unterbrochen, bis wieder eine Antwort vom Server kommt (gleich welcher Status).
 */

type Listener = (offline: boolean) => void;

const listeners = new Set<Listener>();
let serverUnreachable = false;
let browserOffline = typeof navigator !== "undefined" && navigator.onLine === false;
let retryTimer: number | undefined;
// Zeigt die Anwendung schon die ganze Seite „Keine Verbindung“, braucht es den Balken nicht.
let fullPage = false;
const pageListeners = new Set<(on: boolean) => void>();

export function setOfflinePageShown(on: boolean) {
  fullPage = on;
  for (const listener of pageListeners) listener(on);
}

export function onOfflinePageChange(listener: (on: boolean) => void): () => void {
  pageListeners.add(listener);
  listener(fullPage);
  return () => pageListeners.delete(listener);
}

/** Abstand der automatischen Prüfung, solange keine Verbindung besteht. */
export const RETRY_MS = 15_000;

export function isOffline(): boolean {
  return serverUnreachable || browserOffline;
}

function notify() {
  const offline = isOffline();
  for (const listener of listeners) listener(offline);
  if (offline && retryTimer === undefined && typeof window !== "undefined") {
    retryTimer = window.setInterval(() => void checkConnection(), RETRY_MS);
  }
  if (!offline && retryTimer !== undefined) {
    window.clearInterval(retryTimer);
    retryTimer = undefined;
  }
}

/** Eine Anfrage hat den Server nicht erreicht. */
export function reportUnreachable() {
  if (serverUnreachable) return;
  serverUnreachable = true;
  notify();
}

/** Eine Anfrage hat eine Antwort vom Server bekommen. */
export function reportReachable() {
  if (!serverUnreachable) return;
  serverUnreachable = false;
  notify();
}

/** Meldet Änderungen des Verbindungszustands; liefert eine Abmeldefunktion. */
export function onConnectionChange(listener: Listener): () => void {
  listeners.add(listener);
  listener(isOffline());
  return () => listeners.delete(listener);
}

/** Fragt den Server ohne Zwischenspeicher, ob er erreichbar ist. */
export async function checkConnection(): Promise<boolean> {
  try {
    await fetch("/api/health", { cache: "no-store", credentials: "same-origin" });
    reportReachable();
    return true;
  } catch {
    reportUnreachable();
    return false;
  }
}

if (typeof window !== "undefined") {
  window.addEventListener("offline", () => {
    browserOffline = true;
    notify();
  });
  window.addEventListener("online", () => {
    browserOffline = false;
    notify();
    void checkConnection();
  });
}

/** Nur für Tests: Zustand zurücksetzen. */
export function resetConnectionForTests() {
  serverUnreachable = false;
  browserOffline = false;
  if (retryTimer !== undefined) window.clearInterval(retryTimer);
  retryTimer = undefined;
  listeners.clear();
  fullPage = false;
  pageListeners.clear();
}
