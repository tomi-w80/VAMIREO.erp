import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../../api";
import { Section, useSubmit } from "./common";

type Placeholder = { name: string; description: string; required: boolean };
export type MailTemplate = {
  key: string;
  label: string;
  description: string;
  subject: string;
  body: string;
  default_subject: string;
  default_body: string;
  customized: boolean;
  placeholders: Placeholder[];
};

/** Sys → E-Mail → Vorlagen (TA-M05): Betreff und Text mit Platzhaltern, Vorschau, Standardtext. */
export function MailTemplates() {
  const [list, setList] = useState<MailTemplate[] | null>(null);
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<MailTemplate[]>("/admin/mail/templates")
      .then((l) => {
        setList(l);
        setKey((k) => k || l[0]?.key || "");
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Die Vorlagen konnten nicht geladen werden."));
  }, []);
  useEffect(load, [load]);

  const current = list?.find((t) => t.key === key);
  return (
    <Section id="adm-mail-templates" title="Vorlagen">
      <p>
        Betreff und Text der E-Mails lassen sich anpassen. Platzhalter in doppelten geschweiften Klammern, z. B.{" "}
        <code>{"{{name}}"}</code>, ersetzt VAMIREO.erp beim Versand. Pflichtplatzhalter müssen enthalten sein.
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {list && (
        <div className="filter-row">
          <label htmlFor="tpl-key">Vorlage</label>
          <select id="tpl-key" value={key} onChange={(e) => setKey(e.target.value)}>
            {list.map((t) => (
              <option key={t.key} value={t.key}>
                {t.label}
                {t.customized ? " (angepasst)" : ""}
              </option>
            ))}
          </select>
        </div>
      )}
      {current && <TemplateEditor key={`${current.key}-${current.subject}-${current.body}`} template={current} onSaved={load} />}
    </Section>
  );
}

function TemplateEditor({ template, onSaved }: { template: MailTemplate; onSaved: () => void }) {
  const [subject, setSubject] = useState(template.subject);
  const [body, setBody] = useState(template.body);
  const [preview, setPreview] = useState<{ subject: string; body: string } | null>(null);
  const save = useSubmit(onSaved);
  const show = useSubmit();
  const changed = subject !== template.subject || body !== template.body;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void save.run(
      () => api(`/admin/mail/templates/${template.key}`, { method: "PUT", body: { subject, body } }),
      "Vorlage gespeichert.",
    );
  };
  const id = `tpl-${template.key}`;
  return (
    <form onSubmit={submit} className="form-grid spaced">
      <p className="muted">{template.description}</p>
      <label htmlFor={`${id}-subject`}>Betreff</label>
      <input id={`${id}-subject`} value={subject} maxLength={200} required onChange={(e) => setSubject(e.target.value)} />
      <label htmlFor={`${id}-body`}>Text</label>
      <textarea id={`${id}-body`} rows={14} value={body} maxLength={10000} required onChange={(e) => setBody(e.target.value)} />
      <div>
        <h3 className="field-hint">Platzhalter</h3>
        <ul className="placeholder-list">
          {template.placeholders.map((p) => (
            <li key={p.name}>
              <code>{`{{${p.name}}}`}</code> – {p.description}
              {p.required && <strong> (Pflicht)</strong>}
            </li>
          ))}
        </ul>
      </div>
      <div className="button-row">
        <button type="submit" className="primary" disabled={save.busy || !changed}>
          Speichern
        </button>
        <button
          type="button"
          disabled={show.busy}
          onClick={() =>
            void show.run(async () => {
              setPreview(null);
              setPreview(
                await api<{ subject: string; body: string }>(`/admin/mail/templates/${template.key}/preview`, {
                  method: "POST",
                  body: { subject, body },
                }),
              );
            }, "Vorschau mit Beispielwerten – es wurde nichts gesendet.")
          }
        >
          Vorschau
        </button>
        {template.customized && (
          <button
            type="button"
            disabled={save.busy}
            onClick={() =>
              window.confirm("Den Standardtext wiederherstellen? Die Anpassung geht verloren.") &&
              void save.run(() => api(`/admin/mail/templates/${template.key}`, { method: "DELETE" }), "Standardtext wiederhergestellt.")
            }
          >
            Standardtext verwenden
          </button>
        )}
        {!template.customized && changed && (
          <button
            type="button"
            onClick={() => {
              setSubject(template.default_subject);
              setBody(template.default_body);
            }}
          >
            Änderungen verwerfen
          </button>
        )}
      </div>
      {save.feedback}
      {show.feedback}
      {preview && (
        <div className="mail-preview" aria-label="Vorschau">
          <p>
            <strong>Betreff:</strong> {preview.subject}
          </p>
          <pre>{preview.body}</pre>
        </div>
      )}
    </form>
  );
}
