/*
 * VAMIREO.erp Service Worker – macht die Anwendung installierbar (PWA, HL-408).
 *
 * Datenschutz (TA-W02): Es werden AUSSCHLIESSLICH statische Programmdateien zwischengespeichert
 * (Oberfläche, Symbole). Anfragen an /api/ – also alle Artikel-, Lager-, Kunden- und
 * Belegdaten, Dateien und Anmeldedaten – gehen immer direkt an den Server und werden nie
 * gespeichert. VAMIREO.erp arbeitet nur mit Verbindung; ohne Verbindung erscheint die Seite
 * „Keine Verbindung“.
 *
 * Neue Version (TA-W03): Die Seite registriert diesen Service Worker als /sw.js?v=<Version>.
 * Jede Version hat einen eigenen Zwischenspeicher, damit Programmdateien verschiedener Versionen
 * nie gemischt werden. Ein neuer Service Worker wartet, bis die Person „Neu laden“ wählt
 * (Nachricht „skip-waiting“); erst dann wird der alte Zwischenspeicher gelöscht.
 */
const VERSION = new URL(self.location.href).searchParams.get("v") || "0";
const CACHE = `vamireo-erp-${VERSION}`;
const OFFLINE = "/offline.html";
const SHELL = ["/", OFFLINE, "/offline.css", "/theme.js", "/favicon.png", "/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function fromCache(request) {
  // ignoreVary: Programmdateien tragen ihren Inhalt im Namen; ein „Vary“ des Servers (z. B. Origin
  // oder Accept-Encoding) darf das Finden ohne Verbindung nicht verhindern.
  return caches.open(CACHE).then((cache) => cache.match(request, { ignoreVary: true }));
}

function offlineShell() {
  return fromCache("/").then((shell) => shell || fromCache(OFFLINE));
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  // Nur eigene GET-Anfragen; die API wird nie angefasst.
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;

  if (request.mode === "navigate") {
    // Seite immer frisch vom Server; nur ohne Verbindung die gespeicherte Hülle dieser Version
    // zeigen. Die frische Seite wird nicht in den Speicher übernommen: Sie könnte schon zu einer
    // neueren Version gehören, deren Programmdateien dieser Service Worker nicht kennt.
    event.respondWith(fetch(request).catch(() => offlineShell()));
    return;
  }

  if (url.pathname.startsWith("/assets/")) {
    // Vite-Dateien tragen einen Inhalts-Hash im Namen und ändern sich nie.
    event.respondWith(
      fromCache(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE).then((cache) => cache.put(request, copy));
            }
            return response;
          }),
      ),
    );
    return;
  }

  if (SHELL.includes(url.pathname)) {
    event.respondWith(fetch(request).catch(() => fromCache(url.pathname)));
  }
});

self.addEventListener("message", (event) => {
  const data = event.data;
  if (!data) return;

  // „Neu laden“ in der Seite: wartende Version sofort übernehmen.
  if (data.type === "skip-waiting") {
    self.skipWaiting();
    return;
  }

  // Die Seite meldet nach dem Laden ihre Programmdateien, damit die App schon nach dem ersten
  // Besuch ohne Verbindung startet (beim allerersten Laden ist der Service Worker noch nicht aktiv).
  if (data.type !== "cache-assets" || !Array.isArray(data.urls)) return;
  const urls = data.urls.filter((u) => {
    try {
      const url = new URL(u, self.location.origin);
      return url.origin === self.location.origin && url.pathname.startsWith("/assets/");
    } catch {
      return false;
    }
  });
  event.waitUntil(
    caches.open(CACHE).then((cache) =>
      Promise.all(
        urls.map((u) => cache.match(u).then((hit) => hit || cache.add(u).catch(() => undefined))),
      ),
    ),
  );
});
