/**
 * Begleitpapiere zur Rechnung (0.3.0, Nr. 82), z. B. unterschriebene Lieferscheine.
 *
 * Im Entwurf hochladen (mehrere Dateien), ordnen und entfernen; mit dem Ausgeben festgeschrieben.
 * Beim Versand gehen sie nach der Rechnung als eigene Dateien mit, in der E-Rechnung stehen sie als
 * zusätzliche Belege. Geprüft wird im Server (Dateityp, Virenprüfung, Grenzen) – die Oberfläche ist
 * keine Zugriffskontrolle.
 */
import { useState } from "react";
import { api, ApiError, formatBytes, formatDateTime } from "../api";
import { SALES, type InvoiceAttachment, type InvoiceDetail } from "./types";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";

export function totalBytes(list: InvoiceAttachment[]): number {
  return list.reduce((sum, a) => sum + a.size, 0);
}

/** Satz für den Versand: was der Mail beiliegt. */
export function mailNote(inv: InvoiceDetail): string {
  const list = inv.attachments ?? [];
  if (list.length === 0) return "Anhang ist das archivierte PDF.";
  const what =
    list.length === 1 ? "ein Begleitpapier" : `${list.length} Begleitpapiere`;
  return `Anhänge: das archivierte PDF, danach ${what} (${formatBytes(totalBytes(list))}).`;
}

export function InvoiceAttachments({
  inv,
  onChange,
}: {
  inv: InvoiceDetail;
  onChange: (inv: InvoiceDetail) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const list = inv.attachments ?? [];
  const limits = inv.attachment_limits;
  const base = `${SALES}/invoices/${inv.id}/attachments`;
  const editable = inv.can_attach;

  const run = async (work: () => Promise<InvoiceDetail | null>) => {
    setBusy(true);
    setErrors([]);
    setStatus(null);
    try {
      const next = await work();
      if (next) onChange(next);
    } catch (e) {
      setErrors([e instanceof ApiError ? e.message : "Das hat nicht geklappt."]);
    } finally {
      setBusy(false);
    }
  };

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy(true);
    setErrors([]);
    setStatus(null);
    const failed: string[] = [];
    let latest: InvoiceDetail | null = null;
    let done = 0;
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      try {
        latest = await api<InvoiceDetail>(base, { method: "POST", form });
        done += 1;
      } catch (e) {
        failed.push(
          `„${file.name}“: ${e instanceof ApiError ? e.message : "nicht hochgeladen"}`,
        );
      }
    }
    if (latest) onChange(latest);
    setErrors(failed);
    setStatus(
      done === 0
        ? null
        : done === 1
          ? "Begleitpapier hinzugefügt."
          : `${done} Begleitpapiere hinzugefügt.`,
    );
    setBusy(false);
  };

  const move = (index: number, step: -1 | 1) => {
    const ids = list.map((a) => a.id);
    const target = index + step;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    void run(() =>
      api<InvoiceDetail>(`${base}/order`, { method: "PUT", body: { ids } }),
    );
  };

  const remove = (a: InvoiceAttachment) =>
    void run(async () => {
      const next = await api<InvoiceDetail>(`${base}/${a.id}`, {
        method: "DELETE",
      });
      setStatus(`„${a.filename}“ entfernt.`);
      return next;
    });

  if (!editable && list.length === 0 && inv.status !== "draft") return null;

  return (
    <section aria-labelledby="ie-attachments" className="invoice-attachments">
      <h3 id="ie-attachments">Begleitpapiere</h3>
      <p className="muted">
        {editable
          ? "Zum Beispiel unterschriebene Lieferscheine. Sie gehen beim Versand nach der Rechnung als eigene Dateien mit und stehen in der E-Rechnung als zusätzliche Belege. Nur im Entwurf änderbar – mit dem Ausgeben werden sie festgeschrieben."
          : inv.status === "draft"
            ? "Begleitpapiere gehen beim Versand nach der Rechnung als eigene Dateien mit."
            : "Mit der Rechnung festgeschrieben; beim Versand gehen sie nach der Rechnung als eigene Dateien mit."}
      </p>
      {list.length === 0 ? (
        <p className="muted">Keine Begleitpapiere.</p>
      ) : (
        <ol className="attachment-list">
          {list.map((a, i) => (
            <li key={a.id}>
              <span className="attachment-name">
                <a href={`/api${base}/${a.id}`} download>
                  {a.filename}
                </a>{" "}
                <span className="muted">
                  · {formatBytes(a.size)} · {formatDateTime(a.created_at)}
                  {a.created_by ? ` von ${a.created_by}` : ""}
                  {a.reference ? ` · Beleg ${a.reference}` : ""}
                </span>
              </span>
              {editable && (
                <span className="button-row attachment-actions">
                  <button
                    type="button"
                    className="small"
                    disabled={busy || i === 0}
                    aria-label={`${a.filename} nach oben`}
                    onClick={() => move(i, -1)}
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="small"
                    disabled={busy || i === list.length - 1}
                    aria-label={`${a.filename} nach unten`}
                    onClick={() => move(i, 1)}
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="small"
                    disabled={busy}
                    aria-label={`${a.filename} entfernen`}
                    onClick={() => remove(a)}
                  >
                    Entfernen
                  </button>
                </span>
              )}
            </li>
          ))}
        </ol>
      )}
      {list.length > 0 && (
        <p className="muted small-text">
          Zusammen {formatBytes(totalBytes(list))}
          {limits
            ? ` – mit der Rechnung höchstens ${formatBytes(limits.max_total_bytes)} je E-Mail`
            : ""}
          .
        </p>
      )}
      {editable && (
        <div className="paper-upload">
          <label htmlFor="ie-attachment-file">
            Begleitpapiere hinzufügen{" "}
            <span className="field-hint">
              mehrere möglich – PDF, JPG oder PNG
              {limits
                ? `, höchstens ${limits.max_files} Dateien, je ${formatBytes(limits.max_file_bytes)}`
                : ""}
            </span>
          </label>
          <input
            id="ie-attachment-file"
            type="file"
            multiple
            accept={ACCEPT}
            disabled={busy || (!!limits && list.length >= limits.max_files)}
            onChange={(e) => {
              void upload(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      )}
      {busy && (
        <p className="muted" role="status">
          Wird verarbeitet …
        </p>
      )}
      {!busy && status && (
        <p className="success" role="status">
          {status}
        </p>
      )}
      {errors.length > 0 && (
        <div className="error" role="alert">
          {errors.length === 1 ? (
            errors[0]
          ) : (
            <ul className="plain-list">
              {errors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
