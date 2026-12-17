import { useState } from "react";
import { api, ApiError } from "../api";

type Draft = { to: string | null; subject: string; body: string };

/** Betreff und Text einer Beleg-E-Mail für diesen einen Versand ändern (0.5.0, Nr. 86).
 * Vorbelegt aus der Vorlage der Belegart; ohne Änderung gilt die Vorlage. */
export function useMailText(id: string, draftUrl: string) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setError(null);
    try {
      const d = await api<Draft>(draftUrl);
      setDraft(d);
      setSubject(d.subject);
      setBody(d.body);
      setOpen(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Der E-Mail-Text konnte nicht geladen werden.");
    }
  };

  const changed = open && draft !== null && (subject !== draft.subject || body !== draft.body);
  const payload = (): { subject?: string; body?: string } => (changed ? { subject, body } : {});
  const reset = () => {
    setOpen(false);
    setDraft(null);
  };

  const fields = (
    <div className="mail-text">
      {!open ? (
        <button type="button" onClick={() => void load()}>
          Betreff und Text ansehen oder ändern
        </button>
      ) : (
        <>
          <label htmlFor={`${id}-subject`}>
            Betreff <span className="field-hint">aus der Vorlage – nur für diesen Versand änderbar</span>
          </label>
          <input
            id={`${id}-subject`}
            maxLength={200}
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />
          <label htmlFor={`${id}-body`}>Text</label>
          <textarea
            id={`${id}-body`}
            rows={8}
            maxLength={10000}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
          <div className="button-row">
            {changed && draft && (
              <button
                type="button"
                onClick={() => {
                  setSubject(draft.subject);
                  setBody(draft.body);
                }}
              >
                Vorlage wiederherstellen
              </button>
            )}
            <button type="button" onClick={reset}>
              Vorlage unverändert verwenden
            </button>
          </div>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
  return { fields, payload, reset, invalid: open && (!subject.trim() || !body.trim()) };
}
