import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { Imprint, legalPageFor } from "./components/Imprint";
import { HandbookStandalone } from "./help/HandbookStandalone";
import { registerServiceWorker } from "./pwa/register";
import { ConnectionBanner } from "./pwa/ConnectionBanner";
import { UpdateBanner } from "./pwa/UpdateBanner";
import "./styles.css";
import { initTheme } from "./theme";

initTheme();

// Impressum und Datenschutzerklärung ohne Anmeldung (eigene Adressen)
const path = window.location.pathname.replace(/\/$/, "");
const legal = legalPageFor(path);
const section = decodeURIComponent(window.location.hash.slice(1)) || undefined;

function page() {
  if (legal) return <Imprint kind={legal} />;
  // Benutzerhandbuch ohne Anmeldung (Nr. 49), Administrationshandbuch nur angemeldet (TA-H09)
  if (path === "/handbuch") return <HandbookStandalone />;
  if (path === "/handbuch/administration") return <App initialView={{ name: "handbook", book: "admin", section }} />;
  return <App />;
}

createRoot(document.getElementById("root")!).render(<StrictMode>
    <ConnectionBanner />
    {page()}
    <UpdateBanner />
  </StrictMode>);

// Installierbare Web-App (PWA): Service Worker nur im fertigen Build und nur über HTTPS/localhost.
if (import.meta.env.PROD) {
  window.addEventListener("load", () => registerServiceWorker(__APP_VERSION__));
}
