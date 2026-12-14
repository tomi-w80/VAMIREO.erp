import { useState, type ReactNode } from "react";
import { ApiError } from "../../api";

/** Formular absenden, Erfolg/Fehler anzeigen, danach neu laden. */
export function useSubmit(reload: () => void = () => {}) {
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage({ kind: "ok", text: success });
      reload();
      return true;
    } catch (e) {
      setMessage({ kind: "error", text: e instanceof ApiError ? e.message : "Fehler." });
      return false;
    } finally {
      setBusy(false);
    }
  };
  const feedback = message && (
    <p
      className={message.kind === "ok" ? "success" : "error"}
      role={message.kind === "ok" ? "status" : "alert"}
    >
      {message.text}
    </p>
  );
  return { run, busy, feedback, message, clear: () => setMessage(null) };
}

export function Section({
  id,
  title,
  children,
  actions,
}: {
  id: string;
  title: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <section className="card" aria-labelledby={id}>
      <div className="card-head">
        <h2 id={id}>{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}
