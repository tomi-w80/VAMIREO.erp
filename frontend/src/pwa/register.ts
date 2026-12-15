/*
 * Service Worker anmelden und neue Versionen melden (HL-408, TA-W03).
 *
 * Der Service Worker wird mit der Versionsnummer der Oberfläche angemeldet (/sw.js?v=…). Liegt eine
 * neue Version bereit, wartet sie, bis die Person „Neu laden“ wählt; erst dann übernimmt sie und
 * die Seite lädt neu. So laufen nie Programmdateien zweier Versionen nebeneinander.
 */

type Listener = (available: boolean) => void;

let waiting: ServiceWorker | null = null;
const listeners = new Set<Listener>();

function announce(worker: ServiceWorker | null) {
  waiting = worker;
  for (const listener of listeners) listener(worker !== null);
}

/** Meldet, ob eine neue Version bereitliegt; liefert eine Abmeldefunktion. */
export function onUpdateAvailable(listener: Listener): () => void {
  listeners.add(listener);
  listener(waiting !== null);
  return () => listeners.delete(listener);
}

/** Wartende Version übernehmen; die Seite lädt neu, sobald sie aktiv ist. */
export function applyUpdate(): boolean {
  if (!waiting) return false;
  waiting.postMessage({ type: "skip-waiting" });
  return true;
}

/** Beobachtet eine Anmeldung: bereits wartende und neu installierte Versionen werden gemeldet. */
export function watchRegistration(registration: ServiceWorkerRegistration, hasController: boolean) {
  // Beim allerersten Besuch gibt es keine alte Version – dann ist nichts zu melden.
  if (registration.waiting && hasController) announce(registration.waiting);
  registration.addEventListener("updatefound", () => {
    const installing = registration.installing;
    if (!installing) return;
    installing.addEventListener("statechange", () => {
      if (installing.state === "installed" && hasController) announce(installing);
    });
  });
}

const CHECK_EVERY_MS = 30 * 60 * 1000;

export function registerServiceWorker(version: string) {
  if (!("serviceWorker" in navigator)) return;
  const container = navigator.serviceWorker;
  const hasController = container.controller !== null;

  let reloading = false;
  container.addEventListener("controllerchange", () => {
    // Nur nach „Neu laden“ – nicht beim ersten Übernehmen der Seite durch den Service Worker.
    if (!hasController || reloading) return;
    reloading = true;
    window.location.reload();
  });

  container
    .register(`/sw.js?v=${encodeURIComponent(version)}`)
    .then((registration) => {
      watchRegistration(registration, hasController);
      const check = () => void registration.update().catch(() => undefined);
      window.setInterval(check, CHECK_EVERY_MS);
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") check();
      });
    })
    .catch(() => {
      // Ohne Service Worker läuft die Anwendung normal weiter – nur nicht installierbar.
    });

  // Geladene Programmdateien melden, damit die App ab sofort auch ohne Verbindung startet
  void container.ready.then((registration) => {
    const urls = performance
      .getEntriesByType("resource")
      .map((entry) => entry.name)
      .filter((name) => new URL(name).pathname.startsWith("/assets/"));
    registration.active?.postMessage({ type: "cache-assets", urls });
  });
}
