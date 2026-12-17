import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, can, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ERP, numInput, TERM_KINDS, toNum, type CatalogEntry, type Partner, type PartnerAddress, type PartnerContact, type PartnerTerm, type TermKind } from "./types";

type TextKey =
  | "name2"
  | "name3"
  | "street"
  | "house_number"
  | "postal_code"
  | "city"
  | "district"
  | "email"
  | "phone"
  | "contact"
  | "billing_name"
  | "billing_name2"
  | "billing_street"
  | "billing_house_number"
  | "billing_postal_code"
  | "billing_city"
  | "billing_district"
  | "leitweg_id"
  | "debtor_account";
type TermField = "payment_terms_id" | "shipping_terms_id" | "payment_method_id";
const TERM_FIELDS: [TermField, TermKind][] = [
  ["payment_terms_id", "payment_terms"],
  ["shipping_terms_id", "shipping_terms"],
  ["payment_method_id", "payment_method"],
];

/** Feld: Schlüssel, Beschriftung, Höchstlänge, Breite in Vierteln der Zeile (Vorgabe: ganze Zeile) */
type Field = [TextKey, string, number, number?];
type Group = { legend: string; hint?: string; fields: Field[] };

/** Freiwillige Felder in Gruppen (Nr. 45) – Reiter „Warenwirtschaft“ */
const ADDRESS: Group = {
  legend: "Anschrift",
  fields: [
    ["street", "Straße", 200, 3],
    ["house_number", "Haus-Nr.", 20, 1],
    ["postal_code", "PLZ", 10, 1],
    ["city", "Ort", 100, 3],
    ["district", "Ortsteil", 100],
  ],
};
const CONTACT: Group = {
  legend: "Kontakt",
  fields: [
    ["phone", "Telefon", 50],
    ["email", "E-Mail", 254],
    ["contact", "Ansprechpartner", 200],
  ],
};
/** Reiter „Rechnungsanschrift“ (0.37.1) */
const BILLING: Group = {
  legend: "Abweichende Rechnungsanschrift",
  hint: "Nur ausfüllen, wenn Rechnungen, Gutschriften und Stornorechnungen an eine andere Anschrift gehen – dann sind Name, PLZ und Ort Pflicht.",
  fields: [
    ["billing_name", "Name", 200],
    ["billing_name2", "Name 2", 200],
    ["billing_street", "Straße", 200, 3],
    ["billing_house_number", "Haus-Nr.", 20, 1],
    ["billing_postal_code", "PLZ", 10, 1],
    ["billing_city", "Ort", 100, 3],
    ["billing_district", "Ortsteil", 100],
  ],
};
const E_INVOICE: Group = {
  legend: "E-Rechnung",
  hint: "Leitweg-ID nur bei öffentlichen Auftraggebern (z. B. 04011000-12345-03) – dann gibt es zur Rechnung zusätzlich die XRechnung.",
  fields: [["leitweg_id", "Leitweg-ID", 46]],
};
/** Fibu-Export (0.5.0, Nr. 86) */
const FIBU: Group = {
  legend: "Finanzbuchhaltung",
  hint: "Debitorenkonto in der Fibu (nur Ziffern, Sachkontenlänge + 1, z. B. 10001) – ohne Debitorenkonto werden Rechnungen nicht an die Fibu exportiert.",
  fields: [["debtor_account", "Debitorenkonto", 20]],
};
const NAME_KEYS: TextKey[] = ["name2", "name3"];
const TEXT_KEYS: TextKey[] = [ADDRESS, CONTACT, BILLING, E_INVOICE, FIBU].flatMap((g) => g.fields.map(([k]) => k)).concat(NAME_KEYS);

const blank = (): Partner => ({
  id: "",
  partner_number: "",
  name: "",
  name2: null,
  name3: null,
  is_customer: false,
  is_supplier: true,
  street: null,
  house_number: null,
  postal_code: null,
  city: null,
  district: null,
  email: null,
  phone: null,
  contact: null,
  billing_name: null,
  billing_name2: null,
  billing_street: null,
  billing_house_number: null,
  billing_postal_code: null,
  billing_city: null,
  billing_district: null,
  leitweg_id: null,
  debtor_account: null,
  payment_terms_id: null,
  shipping_terms_id: null,
  payment_method_id: null,
  price_display: "net",
  default_discount_percent: null,
  price_group_id: null,
  note: null,
  is_active: true,
});

/** Kunden und Lieferanten (PARTY-001) – getrennt von den Kontaktpersonen der Klientenakte. */
export function Partners({ me, onImport }: { me: Me; onImport?: () => void }) {
  const [list, setList] = useState<Partner[]>([]);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("all");
  const [inactive, setInactive] = useState(false);
  const [editing, setEditing] = useState<Partner | null>(null);
  const editable = can(me, "erp.partners.edit");

  const load = useCallback(() => {
    const params = new URLSearchParams({ kind, include_inactive: String(inactive) });
    if (q.trim()) params.set("q", q.trim());
    api<Partner[]>(`${ERP}/partners?${params}`).then(setList).catch(() => setList([]));
  }, [q, kind, inactive]);
  useEffect(load, [load]);

  if (editing) {
    return (
      <PartnerEditor
        partner={editing}
        editable={editable}
        onClose={() => {
          setEditing(null);
          load();
        }}
      />
    );
  }
  return (
    <Section
      id="erp-partners"
      title="Kunden und Lieferanten"
      actions={
        editable ? (
          <div className="button-row tight">
            {onImport && (
              <button type="button" onClick={onImport}>
                CSV-Import
              </button>
            )}
            <button type="button" className="primary" onClick={() => setEditing(blank())}>
              + Neuer Partner
            </button>
          </div>
        ) : undefined
      }
    >
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="pa-q" className="sr-only">
          Suche
        </label>
        <input id="pa-q" type="search" placeholder="Nummer, Name oder Ort" value={q} onChange={(e) => setQ(e.target.value)} />
        <label htmlFor="pa-kind" className="sr-only">
          Art
        </label>
        <select id="pa-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="all">Kunden und Lieferanten</option>
          <option value="customer">Nur Kunden</option>
          <option value="supplier">Nur Lieferanten</option>
        </select>
        <label className="checkbox" htmlFor="pa-inactive">
          <input id="pa-inactive" type="checkbox" checked={inactive} onChange={(e) => setInactive(e.target.checked)} />
          Inaktive anzeigen
        </label>
      </form>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Nummer</th>
              <th scope="col">Name</th>
              <th scope="col">Art</th>
              <th scope="col">Ort</th>
              <th scope="col">Kontakt</th>
            </tr>
          </thead>
          <tbody>
            {list.map((p) => (
              <tr key={p.id} className={p.is_active ? "" : "row-muted"}>
                <td>
                  <button type="button" className="link" onClick={() => setEditing(p)}>
                    {p.partner_number}
                  </button>
                </td>
                <td>
                  {p.name}
                  {p.name2 && <span className="muted"> · {p.name2}</span>}
                </td>
                <td>{[p.is_customer && "Kunde", p.is_supplier && "Lieferant"].filter(Boolean).join(", ")}</td>
                <td>{[p.postal_code, p.city].filter(Boolean).join(" ") || "–"}</td>
                <td>{p.email ?? p.phone ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {list.length === 0 && <p className="muted">Keine Einträge.</p>}
    </Section>
  );
}

type Tab = "main" | "billing" | "addresses" | "contacts";
const TABS: [Tab, string][] = [
  ["main", "Warenwirtschaft"],
  ["billing", "Rechnungsanschrift"],
  ["addresses", "Lieferanschriften"],
  ["contacts", "Ansprechpartner"],
];

/** Felder, die mit „Speichern“ in den Reitern Warenwirtschaft und Rechnungsanschrift gesichert werden */
const snapshot = (p: Partner, discount: string) =>
  JSON.stringify([p.partner_number, p.name, p.is_customer, p.is_supplier, p.is_active, p.note ?? "", p.price_display, p.price_group_id ?? null, discount, TEXT_KEYS.map((k) => p[k] ?? ""), TERM_FIELDS.map(([k]) => p[k] ?? null)]);

/** Stammkarte eines Kunden oder Lieferanten, gegliedert in Reiter (0.37.2). */
function PartnerEditor({ partner, editable, onClose }: { partner: Partner; editable: boolean; onClose: () => void }) {
  const [saved, setSaved] = useState<Partner>(partner);
  const [form, setForm] = useState<Partner>(partner);
  const [discount, setDiscount] = useState(numInput(partner.default_discount_percent ?? null));
  const [baseline, setBaseline] = useState(() => snapshot(partner, numInput(partner.default_discount_percent ?? null)));
  const [tab, setTab] = useState<Tab>("main");
  const [terms, setTerms] = useState<PartnerTerm[]>([]);
  const [groups, setGroups] = useState<CatalogEntry[]>([]);
  const [contacts, setContacts] = useState<PartnerContact[]>([]);
  const [addresses, setAddresses] = useState<PartnerAddress[]>([]);
  const [missing, setMissing] = useState(false);
  const tabRefs = useRef<Record<Tab, HTMLButtonElement | null>>({ main: null, billing: null, addresses: null, contacts: null });
  useEffect(() => {
    api<PartnerTerm[]>(`${ERP}/partner-terms`).then(setTerms).catch(() => setTerms([]));
    api<CatalogEntry[]>(`${ERP}/price-groups`)
      .then((list) => setGroups(Array.isArray(list) ? list.filter((g) => g.kind === "sale") : []))
      .catch(() => setGroups([]));
  }, []);
  const partnerId = saved.id;
  useEffect(() => {
    if (!partnerId) return;
    api<PartnerContact[]>(`${ERP}/partners/${partnerId}/contacts`)
      .then((list) => setContacts(Array.isArray(list) ? list : []))
      .catch(() => setContacts([]));
    api<PartnerAddress[]>(`${ERP}/partners/${partnerId}/addresses`)
      .then((list) => setAddresses(Array.isArray(list) ? list : []))
      .catch(() => setAddresses([]));
  }, [partnerId]);
  const save = useSubmit();
  const isNew = !partnerId;
  const dirty = snapshot(form, discount) !== baseline;
  const set = (patch: Partial<Partner>) => setForm({ ...form, ...patch });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    // Pflichtfelder stehen im Reiter Warenwirtschaft – von dort aus prüft der Browser selbst
    if (!form.partner_number.trim() || !form.name.trim()) {
      setMissing(true);
      setTab("main");
      return;
    }
    setMissing(false);
    const opt = (v: string | null | undefined) => (v && v.trim() ? v.trim() : null);
    const body = {
      partner_number: form.partner_number.trim(),
      name: form.name,
      ...Object.fromEntries(TEXT_KEYS.map((k) => [k, opt(form[k])])),
      ...Object.fromEntries(TERM_FIELDS.map(([k]) => [k, form[k] || null])),
      is_customer: form.is_customer,
      is_supplier: form.is_supplier,
      price_display: form.price_display ?? "net",
      default_discount_percent: toNum(discount),
      price_group_id: form.price_group_id || null,
      note: opt(form.note),
      is_active: form.is_active,
    };
    void save.run(async () => {
      const result = await api<Partner>(isNew ? `${ERP}/partners` : `${ERP}/partners/${partnerId}`, {
        method: isNew ? "POST" : "PUT",
        body,
      });
      const next = { ...form, ...result };
      const nextDiscount = numInput(next.default_discount_percent ?? null);
      setSaved(next);
      setForm(next);
      setDiscount(nextDiscount);
      setBaseline(snapshot(next, nextDiscount));
    }, isNew ? "Partner angelegt." : "Gespeichert.");
  };

  // Reiter nach WAI-ARIA: Pfeiltasten, Pos1 und Ende wechseln den Reiter
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const i = TABS.findIndex(([key]) => key === tab);
    const next =
      e.key === "ArrowRight" ? (i + 1) % TABS.length : e.key === "ArrowLeft" ? (i - 1 + TABS.length) % TABS.length : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    const key = TABS[next][0];
    setTab(key);
    tabRefs.current[key]?.focus();
  };
  const count = (key: Tab) => (key === "addresses" && saved.is_customer ? addresses.length : key === "contacts" ? contacts.length : null);

  const textGroup = (group: Group) => (
    <fieldset key={group.legend} className="partner-group">
      <legend>{group.legend}</legend>
      {group.hint && <p className="field-hint">{group.hint}</p>}
      <div className="partner-fields">{group.fields.map(([key, label, max, span]) => textField(key, label, max, span))}</div>
    </fieldset>
  );
  const textField = (key: TextKey, label: string, max: number, span = 4) => (
    <div key={key} className={`form-grid partner-span-${span}`}>
      <label htmlFor={`pa-${key}`}>
        {label} <span className="field-hint field-hint--inline">optional</span>
      </label>
      <input
        id={`pa-${key}`}
        type={key === "email" ? "email" : key === "phone" ? "tel" : "text"}
        maxLength={max}
        value={form[key] ?? ""}
        onChange={(e) => set({ [key]: e.target.value })}
      />
    </div>
  );
  const unsavedHint = dirty && (
    <p className="partner-unsaved" role="status">
      Änderungen in den Reitern Warenwirtschaft und Rechnungsanschrift sind noch nicht gespeichert.
    </p>
  );
  const saveRow = (
    <div className="partner-save">
      {editable && (
        <button type="submit" className="primary" disabled={save.busy}>
          {isNew ? "Partner anlegen" : "Speichern"}
        </button>
      )}
      {editable && dirty && !save.busy && <span className="muted">Ungespeicherte Änderungen</span>}
    </div>
  );

  return (
    <Section
      id="erp-partner"
      title={isNew ? "Neuer Geschäftspartner" : `${saved.partner_number} ${saved.name}`}
      actions={
        <button type="button" className="link" onClick={onClose}>
          ← Zurück zur Liste
        </button>
      }
    >
      {!isNew && (
        <p className="partner-kind">
          {saved.is_customer && <span className="badge">Kunde</span>}
          {saved.is_supplier && <span className="badge">Lieferant</span>}
          {!saved.is_active && <span className="badge badge--warn">inaktiv</span>}
        </p>
      )}
      <div className="akte-tabs" role="tablist" aria-label="Bereiche des Geschäftspartners">
        {TABS.map(([key, label]) => {
          const n = count(key);
          return (
            <button
              key={key}
              ref={(el) => {
                tabRefs.current[key] = el;
              }}
              type="button"
              role="tab"
              id={`pa-tab-${key}`}
              aria-selected={tab === key}
              aria-controls={`pa-panel-${key}`}
              tabIndex={tab === key ? 0 : -1}
              className="akte-tab"
              onClick={() => setTab(key)}
              onKeyDown={onTabKey}
            >
              {label}
              {n !== null && n > 0 && <span className="partner-count"> ({n})</span>}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`pa-panel-${tab}`} aria-labelledby={`pa-tab-${tab}`} className="akte-panel">
        {(tab === "main" || tab === "billing") && (
          <form onSubmit={submit}>
            <fieldset disabled={!editable} className="partner-plain">
              {tab === "main" ? (
                <div className="partner-columns">
                  <div>
                    <fieldset className="partner-group">
                      <legend>Stammdaten</legend>
                      <div className="form-grid">
                        <label htmlFor="pa-nr">Partnernummer</label>
                        <input id="pa-nr" value={form.partner_number ?? ""} maxLength={50} required onChange={(e) => set({ partner_number: e.target.value })} />
                      </div>
                      <div className="form-grid">
                        <label htmlFor="pa-name">Name / Firma</label>
                        <input id="pa-name" value={form.name ?? ""} maxLength={200} required onChange={(e) => set({ name: e.target.value })} />
                      </div>
                      <div className="partner-fields">
                        {textField("name2", "Name 2", 200)}
                        {textField("name3", "Name 3", 200)}
                      </div>
                      <div className="segmented">
                        <label className="checkbox" htmlFor="pa-cust">
                          <input id="pa-cust" type="checkbox" checked={form.is_customer} onChange={(e) => set({ is_customer: e.target.checked })} />
                          Kunde
                        </label>
                        <label className="checkbox" htmlFor="pa-sup">
                          <input id="pa-sup" type="checkbox" checked={form.is_supplier} onChange={(e) => set({ is_supplier: e.target.checked })} />
                          Lieferant
                        </label>
                        {!isNew && (
                          <label className="checkbox" htmlFor="pa-active">
                            <input id="pa-active" type="checkbox" checked={form.is_active} onChange={(e) => set({ is_active: e.target.checked })} />
                            Aktiv
                          </label>
                        )}
                      </div>
                    </fieldset>
                    {textGroup(ADDRESS)}
                  </div>
                  <div>
                    {textGroup(CONTACT)}
                    <fieldset className="partner-group">
                      <legend>Konditionen</legend>
                      <p className="field-hint">Optional – die Auswahl pflegen Sie unter Einheiten &amp; Gruppen.</p>
                      {TERM_FIELDS.map(([field, kind]) => {
                        // Inaktive Einträge nur anzeigen, wenn sie schon gewählt sind
                        const choices = terms.filter((t) => t.kind === kind && (t.is_active || t.id === form[field]));
                        return (
                          <div key={field} className="form-grid">
                            <label htmlFor={`pa-${field}`}>{TERM_KINDS[kind]}</label>
                            <select id={`pa-${field}`} value={form[field] ?? ""} onChange={(e) => set({ [field]: e.target.value || null })}>
                              <option value="">– keine –</option>
                              {choices.map((t) => (
                                <option key={t.id} value={t.id}>
                                  {t.name}
                                  {t.is_active ? "" : " (inaktiv)"}
                                </option>
                              ))}
                            </select>
                          </div>
                        );
                      })}
                    </fieldset>
                    {form.is_customer && (
                      <fieldset className="partner-group">
                        <legend>Verkauf</legend>
                        <div className="form-grid">
                          <label htmlFor="pa-display">
                            Preisausweis <span className="field-hint">auf Angeboten und Rechnungen; im Beleg änderbar</span>
                          </label>
                          <select id="pa-display" value={form.price_display ?? "net"} onChange={(e) => set({ price_display: e.target.value as "net" | "gross" })}>
                            <option value="net">netto zzgl. USt. (Geschäftskunde)</option>
                            <option value="gross">brutto inkl. USt. (Privat-/Endkunde)</option>
                          </select>
                        </div>
                        <div className="form-grid">
                          <label htmlFor="pa-group">
                            Preisgruppe{" "}
                            <span className="field-hint">
                              optional – Verkaufspreise dieser Gruppe gelten vor dem Preis ohne Preisgruppe; ohne Angabe gilt die
                              Standard-Preisgruppe
                            </span>
                          </label>
                          <select id="pa-group" value={form.price_group_id ?? ""} onChange={(e) => set({ price_group_id: e.target.value || null })}>
                            <option value="">
                              – keine –{groups.some((g) => g.is_default) ? ` (Standard: ${groups.find((g) => g.is_default)?.name})` : ""}
                            </option>
                            {groups
                              .filter((g) => g.is_active || g.id === form.price_group_id)
                              .map((g) => (
                                <option key={g.id} value={g.id}>
                                  {g.name}
                                </option>
                              ))}
                          </select>
                        </div>
                        <div className="form-grid">
                          <label htmlFor="pa-discount">
                            Standardrabatt in % <span className="field-hint">optional – wird auf neuen Angeboten vorgeschlagen</span>
                          </label>
                          <input id="pa-discount" inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} />
                        </div>
                      </fieldset>
                    )}
                  </div>
                  <div className="partner-wide form-grid">
                    <label htmlFor="pa-note">
                      Bemerkung <span className="field-hint">optional – keine Angaben über Klienten</span>
                    </label>
                    <textarea id="pa-note" rows={3} value={form.note ?? ""} onChange={(e) => set({ note: e.target.value })} />
                  </div>
                </div>
              ) : (
                <div className="partner-columns">
                  <div>{textGroup(BILLING)}</div>
                  <div>
                    <BillingTarget form={form} />
                    {textGroup(E_INVOICE)}
                    {form.is_customer && textGroup(FIBU)}
                  </div>
                </div>
              )}
            </fieldset>
            {missing && (
              <p className="error" role="alert">
                Partnernummer und Name / Firma sind Pflicht.
              </p>
            )}
            {saveRow}
          </form>
        )}
        {tab === "addresses" &&
          (isNew ? (
            <p className="muted">Legen Sie den Partner zuerst an – danach können Sie hier Lieferanschriften erfassen.</p>
          ) : !saved.is_customer ? (
            <p className="muted">Lieferanschriften gibt es nur bei Kunden. Setzen Sie dazu im Reiter Warenwirtschaft das Häkchen „Kunde“ und speichern Sie.</p>
          ) : (
            <Addresses partnerId={partnerId} rows={addresses} setRows={setAddresses} editable={editable} />
          ))}
        {tab === "contacts" &&
          (isNew ? (
            <p className="muted">Legen Sie den Partner zuerst an – danach können Sie hier Ansprechpartner erfassen.</p>
          ) : (
            <Contacts partnerId={partnerId} rows={contacts} setRows={setContacts} editable={editable} />
          ))}
        {(tab === "addresses" || tab === "contacts") && unsavedHint}
      </div>
      {(tab === "main" || tab === "billing") && save.feedback}
    </Section>
  );
}

/** Zeigt, wohin Rechnungen gehen – abweichende Rechnungsanschrift oder die Anschrift des Partners. */
function BillingTarget({ form }: { form: Partner }) {
  const own = BILLING.fields.some(([k]) => (form[k] ?? "").trim());
  const lines = own
    ? [form.billing_name, form.billing_name2, [form.billing_street, form.billing_house_number], [form.billing_postal_code, form.billing_city], form.billing_district]
    : [form.name, form.name2, form.name3, [form.street, form.house_number], [form.postal_code, form.city], form.district];
  const text = lines
    .map((l) => (Array.isArray(l) ? l.filter((v) => v && v.trim()).join(" ") : l?.trim()))
    .filter(Boolean) as string[];
  return (
    <div className="partner-target" aria-live="polite">
      <p className="partner-target-head">
        Rechnungen gehen an {own ? "die abweichende Rechnungsanschrift" : "die Anschrift aus dem Reiter Warenwirtschaft"}:
      </p>
      {text.length > 0 ? (
        <address>
          {text.map((l, i) => (
            <span key={i}>
              {l}
              <br />
            </span>
          ))}
        </address>
      ) : (
        <p className="muted">Noch keine Anschrift erfasst.</p>
      )}
    </div>
  );
}

type ContactForm = {
  id: string | null;
  salutation: string;
  first_name: string;
  last_name: string;
  function: string;
  phone: string;
  email: string;
  note: string;
  is_primary: boolean;
  is_active: boolean;
};
const blankContact = (): ContactForm => ({
  id: null,
  salutation: "",
  first_name: "",
  last_name: "",
  function: "",
  phone: "",
  email: "",
  note: "",
  is_primary: false,
  is_active: true,
});

/** Ansprechpartner beim Kunden oder Lieferanten (0.28.0) – auswählbar auf Belegen. */
function Contacts({
  partnerId,
  rows,
  setRows,
  editable,
}: {
  partnerId: string;
  rows: PartnerContact[];
  setRows: (rows: PartnerContact[]) => void;
  editable: boolean;
}) {
  const [form, setForm] = useState<ContactForm | null>(null);
  const save = useSubmit();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    const opt = (v: string) => (v.trim() ? v.trim() : null);
    const body = {
      salutation: opt(form.salutation),
      first_name: opt(form.first_name),
      last_name: form.last_name.trim(),
      function: opt(form.function),
      phone: opt(form.phone),
      email: opt(form.email),
      note: opt(form.note),
      is_primary: form.is_primary,
      is_active: form.is_active,
    };
    void save.run(async () => {
      setRows(
        await api<PartnerContact[]>(form.id ? `${ERP}/partner-contacts/${form.id}` : `${ERP}/partners/${partnerId}/contacts`, {
          method: form.id ? "PUT" : "POST",
          body,
        }),
      );
      setForm(null);
    }, "Ansprechpartner gespeichert.");
  };
  const field = (key: keyof ContactForm, label: string, max: number, type = "text") => (
    <>
      <label htmlFor={`ct-${key}`}>{label}</label>
      <input
        id={`ct-${key}`}
        type={type}
        maxLength={max}
        required={key === "last_name"}
        value={(form?.[key] as string) ?? ""}
        onChange={(e) => form && setForm({ ...form, [key]: e.target.value })}
      />
    </>
  );
  return (
    <section aria-label="Ansprechpartner">
      {rows.length === 0 && <p className="muted">Noch keine Ansprechpartner.</p>}
      {rows.length > 0 && (
        <div className="table-wrap partner-list">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Funktion</th>
                <th scope="col">Telefon</th>
                <th scope="col">E-Mail</th>
                <th scope="col">Status</th>
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id} className={c.is_active ? "" : "row-muted"}>
                  <td>
                    <strong>{c.full_name}</strong>
                  </td>
                  <td>{c.function ?? "–"}</td>
                  <td>{c.phone ?? "–"}</td>
                  <td>{c.email ?? "–"}</td>
                  <td>
                    {c.is_primary && <span className="badge badge--ok">Standard</span>}
                    {!c.is_active && <span className="muted">inaktiv</span>}
                  </td>
                  {editable && (
                    <td>
                      <button
                        type="button"
                        className="small"
                        aria-label={`${c.full_name} ändern`}
                        onClick={() =>
                          setForm({
                            id: c.id,
                            salutation: c.salutation ?? "",
                            first_name: c.first_name ?? "",
                            last_name: c.last_name,
                            function: c.function ?? "",
                            phone: c.phone ?? "",
                            email: c.email ?? "",
                            note: c.note ?? "",
                            is_primary: c.is_primary,
                            is_active: c.is_active,
                          })
                        }
                      >
                        Ändern
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editable && !form && (
        <button type="button" onClick={() => setForm(blankContact())}>
          + Ansprechpartner
        </button>
      )}
      {editable && form && (
        <form className="form-grid" onSubmit={submit}>
          {field("salutation", "Anrede (optional)", 30)}
          {field("first_name", "Vorname (optional)", 100)}
          {field("last_name", "Nachname", 100)}
          {field("function", "Funktion (optional)", 100)}
          {field("phone", "Telefon (optional)", 50, "tel")}
          {field("email", "E-Mail (optional)", 254, "email")}
          {field("note", "Bemerkung (optional)", 300)}
          <label className="checkbox" htmlFor="ct-primary">
            <input id="ct-primary" type="checkbox" checked={form.is_primary} onChange={(e) => setForm({ ...form, is_primary: e.target.checked })} />
            Standard-Ansprechpartner (wird auf neuen Belegen vorgeschlagen)
          </label>
          <label className="checkbox" htmlFor="ct-active">
            <input id="ct-active" type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
            Aktiv
          </label>
          <div className="button-row">
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
            <button type="button" onClick={() => setForm(null)}>
              Abbrechen
            </button>
          </div>
        </form>
      )}
      {save.feedback}
    </section>
  );
}

type AddressForm = {
  id: string | null;
  label: string;
  name: string;
  name2: string;
  street: string;
  house_number: string;
  postal_code: string;
  city: string;
  district: string;
  note: string;
  is_default: boolean;
  is_active: boolean;
};
const blankAddress = (): AddressForm => ({
  id: null,
  label: "",
  name: "",
  name2: "",
  street: "",
  house_number: "",
  postal_code: "",
  city: "",
  district: "",
  note: "",
  is_default: false,
  is_active: true,
});
type AddressText = Exclude<keyof AddressForm, "id" | "is_default" | "is_active">;

/** Lieferanschriften eines Kunden (0.29.0) – wählbar im Kundenauftrag. */
function Addresses({
  partnerId,
  rows,
  setRows,
  editable,
}: {
  partnerId: string;
  rows: PartnerAddress[];
  setRows: (rows: PartnerAddress[]) => void;
  editable: boolean;
}) {
  const [form, setForm] = useState<AddressForm | null>(null);
  const save = useSubmit();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    const opt = (v: string) => (v.trim() ? v.trim() : null);
    const body = {
      label: form.label.trim(),
      name: form.name.trim(),
      name2: opt(form.name2),
      street: opt(form.street),
      house_number: opt(form.house_number),
      postal_code: opt(form.postal_code),
      city: opt(form.city),
      district: opt(form.district),
      note: opt(form.note),
      is_default: form.is_default,
      is_active: form.is_active,
    };
    void save.run(async () => {
      setRows(
        await api<PartnerAddress[]>(form.id ? `${ERP}/partner-addresses/${form.id}` : `${ERP}/partners/${partnerId}/addresses`, {
          method: form.id ? "PUT" : "POST",
          body,
        }),
      );
      setForm(null);
    }, "Lieferanschrift gespeichert.");
  };
  const field = (key: AddressText, label: string, max: number, required = false) => (
    <>
      <label htmlFor={`ad-${key}`}>{label}</label>
      <input
        id={`ad-${key}`}
        maxLength={max}
        required={required}
        value={form?.[key] ?? ""}
        onChange={(e) => form && setForm({ ...form, [key]: e.target.value })}
      />
    </>
  );
  const line = (a: PartnerAddress) =>
    [a.name, a.name2, [a.street, a.house_number].filter(Boolean).join(" "), [a.postal_code, a.city].filter(Boolean).join(" ")]
      .filter(Boolean)
      .join(", ");
  return (
    <section aria-label="Lieferanschriften">
      {rows.length === 0 && <p className="muted">Keine abweichende Lieferanschrift – geliefert wird an die Anschrift des Kunden.</p>}
      {rows.length > 0 && (
        <div className="table-wrap partner-list">
          <table>
            <thead>
              <tr>
                <th scope="col">Bezeichnung</th>
                <th scope="col">Anschrift</th>
                <th scope="col">Bemerkung</th>
                <th scope="col">Status</th>
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id} className={a.is_active ? "" : "row-muted"}>
                  <td>
                    <strong>{a.label}</strong>
                  </td>
                  <td>{line(a)}</td>
                  <td>{a.note ?? "–"}</td>
                  <td>
                    {a.is_default && <span className="badge badge--ok">Standard</span>}
                    {!a.is_active && <span className="muted">inaktiv</span>}
                  </td>
                  {editable && (
                    <td>
                      <button
                        type="button"
                        className="small"
                        aria-label={`${a.label} ändern`}
                        onClick={() =>
                          setForm({
                            id: a.id,
                            label: a.label,
                            name: a.name,
                            name2: a.name2 ?? "",
                            street: a.street ?? "",
                            house_number: a.house_number ?? "",
                            postal_code: a.postal_code ?? "",
                            city: a.city ?? "",
                            district: a.district ?? "",
                            note: a.note ?? "",
                            is_default: a.is_default,
                            is_active: a.is_active,
                          })
                        }
                      >
                        Ändern
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editable && !form && (
        <button type="button" onClick={() => setForm(blankAddress())}>
          + Lieferanschrift
        </button>
      )}
      {editable && form && (
        <form className="form-grid" onSubmit={submit}>
          {field("label", "Bezeichnung, z. B. Filiale Markt", 100, true)}
          {field("name", "Name", 200, true)}
          {field("name2", "Zusatz (optional)", 200)}
          {field("street", "Straße (optional)", 200)}
          {field("house_number", "Hausnummer (optional)", 20)}
          {field("postal_code", "PLZ (optional)", 10)}
          {field("city", "Ort", 100, true)}
          {field("district", "Ortsteil (optional)", 100)}
          {field("note", "Bemerkung, z. B. Anlieferzeiten (optional)", 300)}
          <label className="checkbox" htmlFor="ad-default">
            <input id="ad-default" type="checkbox" checked={form.is_default} onChange={(e) => setForm({ ...form, is_default: e.target.checked })} />
            Standard-Lieferanschrift (wird in neuen Aufträgen vorgeschlagen)
          </label>
          <label className="checkbox" htmlFor="ad-active">
            <input id="ad-active" type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
            Aktiv
          </label>
          <div className="button-row">
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
            <button type="button" onClick={() => setForm(null)}>
              Abbrechen
            </button>
          </div>
        </form>
      )}
      {save.feedback}
    </section>
  );
}
