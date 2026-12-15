import { useEffect, useState } from "react";
import { applyUpdate, onUpdateAvailable } from "./register";

/** Hinweis „Neue Version verfügbar – neu laden“ (TA-W03). */
export function UpdateBanner() {
  const [available, setAvailable] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => onUpdateAvailable(setAvailable), []);

  if (!available) return null;
  return (
    <div className="update-banner no-print" role="status">
      <span>Neue Version verfügbar.</span>
      <button
        type="button"
        className="primary"
        disabled={busy}
        onClick={() => {
          if (applyUpdate()) setBusy(true);
        }}
      >
        {busy ? "Wird geladen …" : "Neu laden"}
      </button>
    </div>
  );
}
