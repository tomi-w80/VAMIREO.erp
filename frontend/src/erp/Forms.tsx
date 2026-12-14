/**
 * Eigene Formulare für Verkaufsbelege (0.37.1, Nr. 66 F1–F10): Briefpapier als PDF mit Fassungen
 * („gültig ab“), Rändern und Probedruck; Zuordnung zu Mitarbeitenden direkt oder über Gruppen;
 * Auswahl im Belegkopf. Ohne Formular gilt der Briefkopf aus den Firmendaten (v1).
 */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, apiBlob, ApiError, formatDate } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import {
  FORM_KIND_LABELS,
  SALES,
  type ErpForm,
  type FormAssignable,
  type FormChoice,
  type FormKind,
  type FormVersion,
} from "./types";

export const FORMS = `${SALES}/forms`;

// =================================================================== Auswahl im Belegkopf

/**
 * Formular im Belegkopf (F7): nur aktive, der Person zugeordnete Formulare der Belegart. Ein nicht
 * mehr wählbares, bereits eingetragenes Formular bleibt sichtbar. Gibt es nichts zu wählen, entfällt
 * das Feld.
 */
export function FormSelect({
  id,
  kind,
  value,
  currentName,
  onChange,
}: {
  id: string;
  kind: FormKind;
  value: string;
  currentName: string | null;
  onChange: (value: string) => void;
}) {
  const [choices, setChoices] = useState<FormChoice[] | null>(null);
  useEffect(() => {
    api<FormChoice[]>(`${FORMS}/choices?kind=${kind}`)
      .then((list) => setChoices(Array.isArray(list) ? list : []))
      .catch(() => setChoices([]));
  }, [kind]);
  if (choices === null || (choices.length === 0 && !value)) return null;
  const missing = !!value && !choices.some((c) => c.id === value);
  return (
    <>
      <label htmlFor={id}>Formular</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Briefkopf aus den Firmendaten</option>
        {missing && (
          <option value={value}>
            {currentName ?? "Formular"} (nicht mehr zur Wahl)
          </option>
        )}
        {choices.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </select>
    </>
  );
}

/** Anzeige im ausgegebenen Beleg. */
export function FormInfo({ name }: { name: string | null }) {
  return (
    <>
      <dt>Formular</dt>
      <dd>{name ?? "Briefkopf aus den Firmendaten"}</dd>
    </>
  );
}

// =================================================================== Pflege

const KINDS = Object.keys(FORM_KIND_LABELS) as FormKind[];

type Margins = {
  margin_top_first: string;
  margin_top_later: string;
  margin_bottom: string;
  margin_left: string;
  margin_right: string;
};

const DEFAULT_MARGINS: Margins = {
  margin_top_first: "52",
  margin_top_later: "40",
  margin_bottom: "36",
  margin_left: "20",
  margin_right: "15",
};

const MARGIN_LABELS: [keyof Margins, string][] = [
  ["margin_top_first", "oben, Seite 1"],
  ["margin_top_later", "oben, Folgeseiten"],
  ["margin_bottom", "unten"],
  ["margin_left", "links"],
  ["margin_right", "rechts"],
];

const mm = (v: string) => String(Number(v)).replace(".", ",");

const marginsOf = (v: FormVersion | undefined): Margins =>
  v
    ? {
        margin_top_first: String(Number(v.margin_top_first)),
        margin_top_later: String(Number(v.margin_top_later)),
        margin_bottom: String(Number(v.margin_bottom)),
        margin_left: String(Number(v.margin_left)),
        margin_right: String(Number(v.margin_right)),
      }
    : DEFAULT_MARGINS;

const count = (n: number, one: string, many: string) =>
  `${n} ${n === 1 ? one : many}`;

const todayIso = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

/** PDF im neuen Fenster öffnen (Probedruck). */
function openPdf(blob: Blob) {
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function FormsAdmin() {
  const [forms, setForms] = useState<ErpForm[] | null>(null);
  const [people, setPeople] = useState<FormAssignable>({
    users: [],
    groups: [],
  });
  const [selected, setSelected] = useState<string | "new" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const reload = useCallback(() => {
    api<ErpForm[]>(FORMS)
      .then(setForms)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Die Formulare konnten nicht geladen werden.",
        ),
      );
  }, []);
  useEffect(() => {
    reload();
    api<FormAssignable>(`${FORMS}/assignable`)
      .then(setPeople)
      .catch(() => {});
  }, [reload]);
  const form = forms?.find((f) => f.id === selected);
  // Löschen nur, solange das Formular auf keinem Beleg steht (prüft auch der Server)
  const remove = (f: ErpForm) => {
    if (
      !window.confirm(
        `Formular „${f.name}“ mit allen Fassungen und Zuordnungen löschen?`,
      )
    )
      return;
    setError(null);
    api(`${FORMS}/${f.id}`, { method: "DELETE" })
      .then(() => {
        if (selected === f.id) setSelected(null);
        setNotice(`Formular „${f.name}“ gelöscht.`);
        reload();
      })
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Das Formular konnte nicht gelöscht werden.",
        ),
      );
  };

  return (
    <>
      <Section
        id="erp-forms"
        title="Formulare für Belege"
        actions={
          <button
            type="button"
            className="primary"
            onClick={() => setSelected("new")}
          >
            Neues Formular
          </button>
        }
      >
        <p className="muted">
          Eigenes Briefpapier als PDF: Kopf, Fuß, Logo und Rücksendezeile stehen
          im Formular, VAMIREO druckt Anschrift, Infoblock und Positionen in den
          freien Bereich. Ohne Formular gilt der Briefkopf aus den Firmendaten.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {notice && (
          <p className="success" role="status">
            {notice}
          </p>
        )}
        {forms === null ? (
          <p className="muted">Wird geladen …</p>
        ) : forms.length === 0 ? (
          <p className="muted">Noch keine Formulare angelegt.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Formular</th>
                  <th scope="col">Belegarten</th>
                  <th scope="col">Gilt seit</th>
                  <th scope="col">Zugeordnet</th>
                  <th scope="col">Status</th>
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {forms.map((f) => {
                  const current = f.versions.find(
                    (v) => v.id === f.current_version_id,
                  );
                  return (
                    <tr key={f.id} className={f.is_active ? "" : "row-muted"}>
                      <td>{f.name}</td>
                      <td>{f.kind_labels.join(", ")}</td>
                      <td>
                        {current
                          ? formatDate(current.valid_from)
                          : "– noch keine gültige Fassung –"}
                      </td>
                      <td>
                        {count(f.user_ids.length, "Person", "Personen")},{" "}
                        {count(f.group_ids.length, "Gruppe", "Gruppen")}
                      </td>
                      <td>
                        {f.is_active ? "aktiv" : "inaktiv – nicht wählbar"}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="small"
                          onClick={() => {
                            setSelected(f.id);
                            setNotice(null);
                          }}
                        >
                          Bearbeiten
                        </button>
                        {!f.in_use && (
                          <>
                            {" "}
                            <button
                              type="button"
                              className="small danger"
                              aria-label={`Formular ${f.name} löschen`}
                              onClick={() => remove(f)}
                            >
                              Löschen
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Section>
      {selected === "new" && (
        <FormEditor
          key="new"
          people={people}
          onSaved={(saved) => {
            reload();
            setSelected(saved.id);
            setNotice(
              `Formular „${saved.name}“ angelegt – bitte jetzt eine Fassung hochladen.`,
            );
          }}
          onClose={() => setSelected(null)}
        />
      )}
      {form && (
        <>
          <FormEditor
            key={form.id}
            form={form}
            people={people}
            onSaved={reload}
            onClose={() => setSelected(null)}
            onDelete={() => remove(form)}
          />
          <Versions key={`v-${form.id}`} form={form} onChanged={reload} />
        </>
      )}
    </>
  );
}

function CheckList({
  prefix,
  entries,
  chosen,
  onChange,
}: {
  prefix: string;
  entries: { id: string; label: string }[];
  chosen: string[];
  onChange: (ids: string[]) => void;
}) {
  return (
    <ul className="check-list">
      {entries.map((e) => (
        <li key={e.id}>
          <label className="checkbox" htmlFor={`${prefix}-${e.id}`}>
            <input
              id={`${prefix}-${e.id}`}
              type="checkbox"
              checked={chosen.includes(e.id)}
              onChange={(ev) =>
                onChange(
                  ev.target.checked
                    ? [...chosen, e.id]
                    : chosen.filter((x) => x !== e.id),
                )
              }
            />
            <span>{e.label}</span>
          </label>
        </li>
      ))}
    </ul>
  );
}

function FormEditor({
  form,
  people,
  onSaved,
  onClose,
  onDelete,
}: {
  form?: ErpForm;
  people: FormAssignable;
  onSaved: (form: ErpForm) => void;
  onClose: () => void;
  onDelete?: () => void;
}) {
  const [name, setName] = useState(form?.name ?? "");
  const [kinds, setKinds] = useState<string[]>(form?.kinds ?? []);
  const [active, setActive] = useState(form?.is_active ?? true);
  const [users, setUsers] = useState<string[]>(form?.user_ids ?? []);
  const [groups, setGroups] = useState<string[]>(form?.group_ids ?? []);
  const save = useSubmit();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = {
      name,
      kinds,
      is_active: active,
      user_ids: users,
      group_ids: groups,
    };
    void save.run(async () => {
      const saved = await api<ErpForm>(form ? `${FORMS}/${form.id}` : FORMS, {
        method: form ? "PUT" : "POST",
        body,
      });
      onSaved(saved);
    }, "Formular gespeichert.");
  };
  return (
    <Section
      id="erp-form-edit"
      title={form ? `Formular „${form.name}“` : "Neues Formular"}
      actions={
        <button type="button" onClick={onClose}>
          Schließen
        </button>
      }
    >
      <form onSubmit={submit}>
        <div className="form-grid two-col">
          <label htmlFor="ef-name">Name</label>
          <input
            id="ef-name"
            required
            maxLength={100}
            value={name}
            placeholder="z. B. Briefpapier Rösterei"
            onChange={(e) => setName(e.target.value)}
          />
          <span>Status</span>
          <label className="checkbox" htmlFor="ef-active">
            <input
              id="ef-active"
              type="checkbox"
              checked={active}
              onChange={(e) => setActive(e.target.checked)}
            />
            <span>aktiv (im Belegkopf wählbar)</span>
          </label>
        </div>
        <fieldset>
          <legend>Belegarten</legend>
          <CheckList
            prefix="ef-kind"
            entries={KINDS.map((k) => ({ id: k, label: FORM_KIND_LABELS[k] }))}
            chosen={kinds}
            onChange={setKinds}
          />
          <p className="muted">
            Eine Stornorechnung nutzt auch ein Formular für Gutschriften.
            Packzettel werden immer ohne Formular gedruckt.
          </p>
        </fieldset>
        <fieldset>
          <legend>Mitarbeitende (direkt)</legend>
          {people.users.length === 0 ? (
            <p className="muted">Keine Konten mit ERP-Rolle.</p>
          ) : (
            <CheckList
              prefix="ef-user"
              entries={people.users.map((u) => ({ id: u.id, label: u.name }))}
              chosen={users}
              onChange={setUsers}
            />
          )}
        </fieldset>
        <fieldset>
          <legend>Gruppen (aus der Lagerzuordnung)</legend>
          {people.groups.length === 0 ? (
            <p className="muted">Keine Gruppen angelegt.</p>
          ) : (
            <CheckList
              prefix="ef-group"
              entries={people.groups.map((g) => ({
                id: g.id,
                label: g.is_active ? g.name : `${g.name} (inaktiv)`,
              }))}
              chosen={groups}
              onChange={setGroups}
            />
          )}
        </fieldset>
        <div className="button-row">
          <button
            type="submit"
            className="primary"
            disabled={save.busy || kinds.length === 0}
          >
            {form ? "Speichern" : "Anlegen"}
          </button>
          {form && onDelete && !form.in_use && (
            <button type="button" className="danger" onClick={onDelete}>
              Formular löschen
            </button>
          )}
        </div>
        {form?.in_use && (
          <p className="muted">
            Das Formular steht schon auf Belegen und lässt sich nicht löschen –
            damit es nicht mehr zur Wahl steht, „aktiv“ abwählen.
          </p>
        )}
      </form>
      {save.feedback}
    </Section>
  );
}

function Versions({
  form,
  onChanged,
}: {
  form: ErpForm;
  onChanged: () => void;
}) {
  const latest = form.versions[form.versions.length - 1];
  const [file, setFile] = useState<File | null>(null);
  const [validFrom, setValidFrom] = useState(todayIso());
  const [margins, setMargins] = useState<Margins>(marginsOf(latest));
  const action = useSubmit(onChanged);
  const print = useSubmit();

  const data = (extra: Record<string, string | Blob>) => {
    const fd = new FormData();
    for (const [key, value] of Object.entries({ ...margins, ...extra }))
      fd.append(key, value);
    return fd;
  };
  const testPrint = (extra: Record<string, string | Blob>) =>
    void print.run(
      async () => openPdf(await apiBlob(`${FORMS}/test-print`, data(extra))),
      "Probedruck geöffnet – bitte Anschriftfeld, Infoblock und Ränder prüfen.",
    );
  const upload = (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    void action
      .run(
        () =>
          api(`${FORMS}/${form.id}/versions`, {
            method: "POST",
            form: data({ file, valid_from: validFrom }),
          }),
        "Fassung hochgeladen.",
      )
      .then((ok) => ok && setFile(null));
  };

  return (
    <Section id="erp-form-versions" title="Fassungen">
      {form.versions.length === 0 ? (
        <p className="muted">
          Noch keine Fassung – solange gilt beim Drucken der Briefkopf aus den
          Firmendaten.
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Gültig ab</th>
                <th scope="col">Datei</th>
                <th scope="col">Seiten</th>
                <th scope="col">
                  Ränder in mm (oben 1/folgende, unten, links, rechts)
                </th>
                <th scope="col">
                  <span className="sr-only">Aktionen</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {form.versions.map((v) => (
                <tr key={v.id}>
                  <td>
                    {formatDate(v.valid_from)}
                    {v.id === form.current_version_id && " (gilt heute)"}
                  </td>
                  <td>
                    <a
                      href={`/api${FORMS}/${form.id}/versions/${v.id}/pdf`}
                      target="_blank"
                      rel="noopener"
                    >
                      {v.filename}
                    </a>
                  </td>
                  <td>
                    {v.page_count === 2
                      ? "Seite 1 und Folgeseite"
                      : "eine Seite für alle"}
                  </td>
                  <td>
                    {[
                      v.margin_top_first,
                      v.margin_top_later,
                      v.margin_bottom,
                      v.margin_left,
                      v.margin_right,
                    ]
                      .map(mm)
                      .join(" / ")}
                  </td>
                  <td className="actions">
                    <button
                      type="button"
                      className="small"
                      disabled={print.busy}
                      onClick={() =>
                        testPrint({ ...marginsOf(v), version_id: v.id })
                      }
                    >
                      Probedruck
                    </button>
                    {v.deletable && (
                      <button
                        type="button"
                        className="small danger"
                        disabled={action.busy}
                        onClick={() =>
                          void action.run(
                            () =>
                              api(`${FORMS}/${form.id}/versions/${v.id}`, {
                                method: "DELETE",
                              }),
                            "Fassung gelöscht.",
                          )
                        }
                      >
                        Löschen
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">
        Fassungen bleiben unverändert, damit ältere Belege gleich aussehen. Für
        Änderungen eine neue Fassung mit „gültig ab“ hochladen. Löschen lassen
        sich noch nicht gültige Fassungen und solche, die noch auf keinem Beleg
        stehen (z. B. ein Testupload von heute).
      </p>

      <h3>Neue Fassung</h3>
      <form onSubmit={upload}>
        <div className="form-grid two-col">
          <label htmlFor="ev-file">PDF-Datei</label>
          <div>
            <input
              id="ev-file"
              type="file"
              accept="application/pdf,.pdf"
              aria-describedby="ev-file-hint"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <p className="muted" id="ev-file-hint">
              A4 hoch, eine Seite (für alle Seiten) oder zwei Seiten (Seite 1
              und Folgeseite), Schriften eingebettet, keine Formularfelder,
              höchstens 5 MB.
            </p>
          </div>
          <label htmlFor="ev-valid">Gültig ab</label>
          <input
            id="ev-valid"
            type="date"
            required
            value={validFrom}
            onChange={(e) => setValidFrom(e.target.value)}
          />
          {MARGIN_LABELS.map(([key, label]) => (
            <MarginInput
              key={key}
              id={`ev-${key}`}
              label={`Rand ${label} (mm)`}
              value={margins[key]}
              onChange={(value) => setMargins({ ...margins, [key]: value })}
            />
          ))}
        </div>
        <div className="button-row">
          <button
            type="button"
            disabled={!file || print.busy}
            onClick={() => file && testPrint({ file })}
          >
            Probedruck
          </button>
          <button
            type="submit"
            className="primary"
            disabled={!file || action.busy}
          >
            Fassung hochladen
          </button>
        </div>
      </form>
      {print.feedback}
      {action.feedback}
    </Section>
  );
}

function MarginInput({
  id,
  label,
  value,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        min={0}
        max={200}
        step={0.5}
        required
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </>
  );
}
