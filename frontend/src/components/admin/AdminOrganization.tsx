import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api";
import { LEGAL_PAGES, type LegalKind } from "../Imprint";
import { Section, useSubmit } from "./common";

type Organization = { name: string | null; has_logo: boolean; imprint: string | null; privacy: string | null };

/** Organisationsname und -logo für PDF-Berichte (DAT-004, UI-002). */
export function AdminOrganization() {
  const [org, setOrg] = useState<Organization | null>(null);
  const [name, setName] = useState("");
  const [logoKey, setLogoKey] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const reload = useCallback(() => {
    api<Organization>("/admin/organization")
      .then((o) => {
        setOrg(o);
        setName(o.name ?? "");
      })
      .catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const nameForm = useSubmit();
  const logoForm = useSubmit();

  const uploadLogo = async (file: File) => {
    const data = new FormData();
    data.append("file", file);
    await logoForm.run(async () => {
      setOrg(await api<Organization>("/admin/organization/logo", { method: "PUT", form: data }));
      setLogoKey((k) => k + 1);
    }, "Logo gespeichert.");
    if (fileInput.current) fileInput.current.value = "";
  };

  return (
    <Section id="adm-org" title="Organisation">
      <p className="muted">
        Name und Logo erscheinen im Kopf aller PDF-Berichte. Das Logo wird verkleinert und ohne
        Metadaten gespeichert.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void nameForm.run(async () => {
            setOrg(await api<Organization>("/admin/organization", { method: "PUT", body: { name } }));
          }, "Name gespeichert.");
        }}
      >
        <label htmlFor="org-name">Name der Organisation</label>
        <input id="org-name" value={name} maxLength={200} onChange={(e) => setName(e.target.value)} required />
        <button type="submit" className="primary" disabled={nameForm.busy}>
          Name speichern
        </button>
      </form>
      {nameForm.feedback}

      <h3>Logo</h3>
      {org?.has_logo ? (
        <img
          className="org-logo-preview"
          src={`/api/admin/organization/logo?v=${logoKey}`}
          alt={`Logo ${org.name ?? "der Organisation"}`}
        />
      ) : (
        <p className="muted">Kein Logo hinterlegt.</p>
      )}
      <label htmlFor="org-logo">Logo hochladen (PNG, JPG oder WebP, max. 5 MB)</label>
      <input
        id="org-logo"
        ref={fileInput}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => e.target.files?.[0] && uploadLogo(e.target.files[0])}
      />
      {org?.has_logo && (
        <button
          type="button"
          className="small spaced"
          disabled={logoForm.busy}
          onClick={() =>
            window.confirm("Logo entfernen?") &&
            logoForm.run(async () => {
              setOrg(await api<Organization>("/admin/organization/logo", { method: "DELETE" }));
            }, "Logo entfernt.")
          }
        >
          Logo entfernen
        </button>
      )}
      {logoForm.feedback}

      <LegalText kind="imprint" value={org?.imprint ?? null} onSaved={setOrg} />
      <LegalText kind="privacy" value={org?.privacy ?? null} onSaved={setOrg} />
    </Section>
  );
}

const LEGAL_HINTS: Record<LegalKind, string> = {
  imprint: "z. B. Name, Anschrift, Vertretung, Kontakt, Register, USt-IdNr.",
  privacy: "z. B. Verantwortliche Stelle, Datenschutzbeauftragte, Zwecke, Rechtsgrundlagen, Speicherdauer, Rechte der Betroffenen",
};

/** Impressum bzw. Datenschutzerklärung pflegen – öffentlich ohne Anmeldung (Nr. 45). */
function LegalText({ kind, value, onSaved }: { kind: LegalKind; value: string | null; onSaved: (o: Organization) => void }) {
  const page = LEGAL_PAGES[kind];
  const [text, setText] = useState(value ?? "");
  useEffect(() => setText(value ?? ""), [value]);
  const form = useSubmit();
  const id = `org-${kind}`;
  return (
    <>
      <h3>{page.title}</h3>
      <p className="muted">
        Erscheint ohne Anmeldung unter{" "}
        <a href={page.path} target="_blank" rel="noopener">
          {window.location.host}
          {page.path}
        </a>{" "}
        und ist auf der Anmeldeseite und im Menü verlinkt. Nur Text: Zeilenumbrüche bleiben erhalten, Web- und E-Mail-Adressen werden
        automatisch verlinkt.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void form.run(async () => {
            const saved = await api<Organization>(`/admin/organization/${kind}`, { method: "PUT", body: { text } });
            onSaved(saved);
          }, `${page.title} gespeichert.`);
        }}
      >
        <label htmlFor={id}>
          Text: {page.title} <span className="field-hint">{LEGAL_HINTS[kind]}</span>
        </label>
        <textarea id={id} className="imprint-edit" rows={12} maxLength={20000} value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className="primary" disabled={form.busy}>
          {page.title} speichern
        </button>
      </form>
      {form.feedback}
    </>
  );
}
