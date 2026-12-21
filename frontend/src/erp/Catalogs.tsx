import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, can, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { DIMENSIONS, ERP, fmtNum, TERM_KINDS, toNum, type BatchType, type CatalogEntry, type GlAccount, type PartnerTerm, type Reason, type TaxRate, type TermKind, type Unit } from "./types";

type CatalogTab = "items" | "stock" | "sales" | "fibu";
const CATALOG_TABS: [CatalogTab, string][] = [
  ["items", "Artikel"],
  ["stock", "Lager"],
  ["sales", "Auftragsbearbeitung"],
  ["fibu", "Fibu"],
];

/**
 * Einheiten & Gruppen in Reitern (0.5.1): Artikel (Einheiten, Artikel- und Preisgruppen), Lager
 * (Buchungsgründe, Chargenarten), Auftragsbearbeitung (Zahlungs- und Versandbedingungen), Fibu
 * (Sachkonten ab 0.8.0, Zahlungsarten, Steuersätze).
 */
export function Catalogs({ me }: { me: Me }) {
  const editable = can(me, "erp.catalogs.manage");
  const [tab, setTab] = useState<CatalogTab>("items");
  const tabRefs = useRef<Partial<Record<CatalogTab, HTMLButtonElement | null>>>({});
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const i = CATALOG_TABS.findIndex(([key]) => key === tab);
    const last = CATALOG_TABS.length - 1;
    const next =
      e.key === "ArrowRight" ? (i === last ? 0 : i + 1) : e.key === "ArrowLeft" ? (i === 0 ? last : i - 1) : e.key === "Home" ? 0 : e.key === "End" ? last : -1;
    if (next < 0) return;
    e.preventDefault();
    const key = CATALOG_TABS[next][0];
    setTab(key);
    tabRefs.current[key]?.focus();
  };
  return (
    <>
      <div className="akte-tabs" role="tablist" aria-label="Bereiche von Einheiten & Gruppen">
        {CATALOG_TABS.map(([key, label]) => (
          <button
            key={key}
            ref={(el) => {
              tabRefs.current[key] = el;
            }}
            type="button"
            role="tab"
            id={`cat-tab-${key}`}
            aria-selected={tab === key}
            aria-controls={`cat-panel-${key}`}
            tabIndex={tab === key ? 0 : -1}
            className="akte-tab"
            onClick={() => setTab(key)}
            onKeyDown={onTabKey}
          >
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`cat-panel-${tab}`} aria-labelledby={`cat-tab-${tab}`} className="akte-panel item-panel">
        {tab === "items" && (
          <>
            <Units editable={editable} />
            <Groups path="item-groups" title="Artikelgruppen" usage="Artikel" editable={editable} />
            <Groups path="price-groups" title="Preisgruppen" usage="Preise" editable={editable} withKind />
          </>
        )}
        {tab === "stock" && (
          <>
            <Reasons editable={editable} />
            <BatchTypes editable={editable} />
          </>
        )}
        {tab === "sales" && (
          <>
            <Terms kind="payment_terms" editable={editable} />
            <Terms kind="shipping_terms" editable={editable} />
          </>
        )}
        {tab === "fibu" && (
          <>
            <GlAccounts editable={editable} />
            <Terms kind="payment_method" editable={editable} />
            <TaxRates editable={editable} />
          </>
        )}
      </div>
    </>
  );
}

/**
 * Bezeichnung oder Kennung direkt in der Tabelle ändern (0.5.1), auch wenn der Eintrag schon
 * verwendet wird: Verweise hängen an der ID, ausgegebene Belege behalten den Text von damals.
 */
function EditableText({
  value,
  label,
  editable,
  busy,
  allowEmpty = false,
  maxLength = 100,
  onSave,
}: {
  value: string | null;
  label: string;
  editable: boolean;
  busy: boolean;
  allowEmpty?: boolean;
  maxLength?: number;
  onSave: (value: string) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  if (!editable) return <>{value || "–"}</>;
  if (draft === null)
    return (
      <span className="inline-edit">
        {value || "–"}{" "}
        <button type="button" className="small link" aria-label={`${label} ändern`} onClick={() => setDraft(value ?? "")}>
          Ändern
        </button>
      </span>
    );
  const text = draft.trim();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void onSave(text).then((ok) => ok && setDraft(null));
  };
  return (
    <form className="inline-edit" onSubmit={submit}>
      <input
        aria-label={label}
        value={draft}
        maxLength={maxLength}
        required={!allowEmpty}
        autoFocus
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setDraft(null);
        }}
      />
      <button type="submit" className="small" disabled={busy || (!allowEmpty && !text) || text === (value ?? "")}>
        Übernehmen
      </button>
      <button type="button" className="small link" onClick={() => setDraft(null)}>
        Abbrechen
      </button>
    </form>
  );
}

function Units({ editable }: { editable: boolean }) {
  const [units, setUnits] = useState<Unit[]>([]);
  const reload = useCallback(() => {
    api<Unit[]>(`${ERP}/units`).then(setUnits).catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [draft, setDraft] = useState({ code: "", name: "", dimension: "package", factor: "", unece_code: "" });
  /** UN/ECE-Code je Einheit in Bearbeitung (E-Rechnung, 0.37.1) */
  const [codes, setCodes] = useState<Record<string, string>>({});
  const saveCode = (u: Unit) =>
    void form
      .run(
        () => api(`${ERP}/units/${u.id}`, { method: "PATCH", body: { unece_code: (codes[u.id] ?? "").trim() } }),
        "UN/ECE-Code gespeichert.",
      )
      .then((ok) => {
        if (ok) {
          const next = { ...codes };
          delete next[u.id];
          setCodes(next);
        }
      });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void form
      .run(
        () =>
          api(`${ERP}/units`, {
            method: "POST",
            body: {
              ...draft,
              factor: draft.dimension === "package" ? null : toNum(draft.factor),
              unece_code: draft.unece_code.trim() || null,
            },
          }),
        "Einheit angelegt.",
      )
      .then((ok) => ok && setDraft({ code: "", name: "", dimension: "package", factor: "", unece_code: "" }));
  };
  return (
    <Section id="erp-units" title="Einheiten">
      <p className="muted">
        Umgerechnet wird nur innerhalb einer Größe (z. B. g ↔ kg). Verpackungen wie Sack oder Karton werden je Artikel über
        die Verpackungsmenge umgerechnet. Der UN/ECE-Code (z. B. H87 Stück, KGM Kilogramm) steht in der E-Rechnung; ohne
        Code steht dort „C62“ (Einheit).
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Kürzel</th>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Größe</th>
              <th scope="col">Faktor</th>
              <th scope="col">UN/ECE-Code</th>
              <th scope="col">Artikel</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {units.map((u) => (
              <tr key={u.id} className={u.is_active ? "" : "row-muted"}>
                <td>
                  <strong>{u.code}</strong>
                </td>
                <td><EditableText value={u.name} label={`Bezeichnung der Einheit ${u.code}`} editable={editable} busy={form.busy} onSave={(v) => form.run(() => api(`${ERP}/units/${u.id}`, { method: "PATCH", body: { name: v } }), "Bezeichnung geändert.")} /></td>
                <td>{DIMENSIONS[u.dimension] ?? u.dimension}</td>
                <td>{u.factor ? fmtNum(u.factor) : "–"}</td>
                <td>
                  {editable ? (
                    <span className="inline-edit">
                      <input
                        aria-label={`UN/ECE-Code für ${u.code}`}
                        size={4}
                        maxLength={3}
                        value={codes[u.id] ?? u.unece_code ?? ""}
                        onChange={(e) => setCodes({ ...codes, [u.id]: e.target.value.toUpperCase() })}
                      />
                      {codes[u.id] !== undefined && codes[u.id] !== (u.unece_code ?? "") && (
                        <button type="button" className="small" disabled={form.busy} onClick={() => saveCode(u)}>
                          Speichern
                        </button>
                      )}
                    </span>
                  ) : (
                    (u.unece_code ?? "–")
                  )}
                </td>
                <td>{u.usage}</td>
                <td>{u.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() =>
                        void form.run(
                          () => api(`${ERP}/units/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } }),
                          u.is_active ? "Deaktiviert." : "Aktiviert.",
                        )
                      }
                    >
                      {u.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <form className="form-grid" onSubmit={submit}>
          <h3>Neue Einheit</h3>
          <label htmlFor="un-code">Kürzel</label>
          <input id="un-code" value={draft.code} maxLength={20} required onChange={(e) => setDraft({ ...draft, code: e.target.value })} />
          <label htmlFor="un-name">Bezeichnung</label>
          <input id="un-name" value={draft.name} maxLength={100} required onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
          <label htmlFor="un-dim">Größe</label>
          <select id="un-dim" value={draft.dimension} onChange={(e) => setDraft({ ...draft, dimension: e.target.value })}>
            {Object.entries(DIMENSIONS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <label htmlFor="un-unece">
            UN/ECE-Code <span className="field-hint">optional – für die E-Rechnung, z. B. H87</span>
          </label>
          <input
            id="un-unece"
            value={draft.unece_code}
            maxLength={3}
            onChange={(e) => setDraft({ ...draft, unece_code: e.target.value.toUpperCase() })}
          />
          {draft.dimension !== "package" && (
            <>
              <label htmlFor="un-factor">
                Faktor zur Basiseinheit <span className="field-hint">z. B. 0,001 für g (Basis kg)</span>
              </label>
              <input id="un-factor" value={draft.factor} inputMode="decimal" required onChange={(e) => setDraft({ ...draft, factor: e.target.value })} />
            </>
          )}
          <div>
            <button type="submit" className="primary" disabled={form.busy}>
              Einheit anlegen
            </button>
          </div>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

function Groups({
  path,
  title,
  usage,
  editable,
  withKind = false,
}: {
  path: string;
  title: string;
  usage: string;
  editable: boolean;
  withKind?: boolean;
}) {
  const [rows, setRows] = useState<CatalogEntry[]>([]);
  const reload = useCallback(() => {
    api<CatalogEntry[]>(`${ERP}/${path}`).then(setRows).catch(() => {});
  }, [path]);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("sale");
  // Standard-Preisgruppe für Kunden ohne eigene Preisgruppe (0.3.2, Nr. 84)
  const setDefault = (r: CatalogEntry, value: boolean) =>
    void form.run(
      () => api(`${ERP}/${path}/${r.id}/default`, { method: "PUT", body: { is_default: value } }),
      value ? `„${r.name}“ ist jetzt Standard.` : "Kein Standard mehr.",
    );
  return (
    <Section id={`erp-${path}`} title={title}>
      {withKind && (
        <p className="muted">
          Verkaufspreise einer Preisgruppe gelten für Kunden, denen diese Gruppe zugeordnet ist. Die als <strong>Standard</strong>{" "}
          markierte Verkaufsgruppe gilt zusätzlich für alle Kunden ohne eigene Preisgruppe. Reihenfolge der Preisfindung: Preis
          für den Kunden, dann Preisgruppe des Kunden (oder Standard), dann Preis ohne Preisgruppe.
        </p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Bezeichnung</th>
              {withKind && <th scope="col">Art</th>}
              <th scope="col">{usage}</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                <td>
                  <EditableText
                    value={r.name}
                    label={`Bezeichnung ${r.name}`}
                    editable={editable}
                    busy={form.busy}
                    onSave={(v) => form.run(() => api(`${ERP}/${path}/${r.id}`, { method: "PATCH", body: { name: v } }), "Bezeichnung geändert.")}
                  />
                  {r.is_default && <span className="badge badge--ok"> Standard</span>}
                </td>
                {withKind && <td>{r.kind === "purchase" ? "Einkauf" : "Verkauf"}</td>}
                <td>{r.usage}</td>
                <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <div className="button-row">
                      <button
                        type="button"
                        className="small"
                        onClick={() =>
                          void form.run(
                            () => api(`${ERP}/${path}/${r.id}`, { method: "PATCH", body: { is_active: !r.is_active } }),
                            r.is_active ? "Deaktiviert." : "Aktiviert.",
                          )
                        }
                      >
                        {r.is_active ? "Deaktivieren" : "Aktivieren"}
                      </button>
                      {withKind && r.kind === "sale" && r.is_active && (
                        <button type="button" className="small" disabled={form.busy} onClick={() => setDefault(r, !r.is_default)}>
                          {r.is_default ? "Kein Standard" : "Als Standard"}
                        </button>
                      )}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="muted">Noch keine Einträge.</p>}
      {editable && (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            void form
              .run(() => api(`${ERP}/${path}`, { method: "POST", body: withKind ? { name, kind } : { name } }), "Angelegt.")
              .then((ok) => ok && setName(""));
          }}
        >
          <label htmlFor={`${path}-name`} className="sr-only">
            Neue Bezeichnung
          </label>
          <input id={`${path}-name`} value={name} maxLength={100} required placeholder="Neue Bezeichnung" onChange={(e) => setName(e.target.value)} />
          {withKind && (
            <select aria-label="Art" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="sale">Verkauf</option>
              <option value="purchase">Einkauf</option>
            </select>
          )}
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

const DIRECTIONS: Record<string, string> = { in: "Zugang", out: "Abgang", both: "Zu- und Abgang", transfer: "Umlagerung" };

/** Gründe für Handbuchungen (F-16). */
function Reasons({ editable }: { editable: boolean }) {
  const [rows, setRows] = useState<Reason[]>([]);
  const reload = useCallback(() => {
    api<Reason[]>(`${ERP}/stock/reasons`).then(setRows).catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const [direction, setDirection] = useState("out");
  return (
    <Section id="erp-reasons" title="Buchungsgründe">
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Grund</th>
              <th scope="col">Gilt für</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                <td><EditableText value={r.name} label={`Bezeichnung des Grundes ${r.name}`} editable={editable} busy={form.busy} onSave={(v) => form.run(() => api(`${ERP}/stock/reasons/${r.id}`, { method: "PATCH", body: { name: v } }), "Bezeichnung geändert.")} /></td>
                <td>{DIRECTIONS[r.direction]}</td>
                <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() =>
                        void form.run(
                          () => api(`${ERP}/stock/reasons/${r.id}`, { method: "PATCH", body: { is_active: !r.is_active } }),
                          r.is_active ? "Deaktiviert." : "Aktiviert.",
                        )
                      }
                    >
                      {r.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            void form.run(() => api(`${ERP}/stock/reasons`, { method: "POST", body: { name, direction } }), "Grund angelegt.").then((ok) => ok && setName(""));
          }}
        >
          <label htmlFor="rs-name" className="sr-only">
            Neuer Grund
          </label>
          <input id="rs-name" value={name} maxLength={100} required placeholder="Neuer Grund, z. B. Verkostung" onChange={(e) => setName(e.target.value)} />
          <select aria-label="Gilt für" value={direction} onChange={(e) => setDirection(e.target.value)}>
            {Object.entries(DIRECTIONS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

const TERM_TITLES: Record<TermKind, string> = {
  payment_terms: "Zahlungsbedingungen",
  shipping_terms: "Versandbedingungen",
  payment_method: "Zahlungsarten",
};

/** Konditionen für Kunden und Lieferanten – nur diese Einträge sind wählbar (Nr. 45). */
function Terms({ kind, editable }: { kind: TermKind; editable: boolean }) {
  const [rows, setRows] = useState<PartnerTerm[]>([]);
  const reload = useCallback(() => {
    api<PartnerTerm[]>(`${ERP}/partner-terms?kind=${kind}`).then(setRows).catch(() => {});
  }, [kind]);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const create = (e: FormEvent) => {
    e.preventDefault();
    void form
      .run(() => api(`${ERP}/partner-terms`, { method: "POST", body: { kind, name, code: code.trim() || null } }), "Angelegt.")
      .then((ok) => {
        if (ok) {
          setName("");
          setCode("");
        }
      });
  };
  return (
    <Section id={`erp-terms-${kind}`} title={TERM_TITLES[kind]}>
      <p className="muted">
        Für Kunden und Lieferanten wählbar. Die Kennung (optional) ordnet beim CSV-Import Werte aus dem bisherigen System zu; sonst zählt die
        Bezeichnung.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Kennung</th>
              <th scope="col">Partner</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                <td><EditableText value={r.name} label={`Bezeichnung ${r.name}`} editable={editable} busy={form.busy} maxLength={200} onSave={(v) => form.run(() => api(`${ERP}/partner-terms/${r.id}`, { method: "PATCH", body: { name: v } }), "Bezeichnung geändert.")} /></td>
                <td><EditableText value={r.code} label={`Kennung ${r.name}`} editable={editable} busy={form.busy} allowEmpty maxLength={30} onSave={(v) => form.run(() => api(`${ERP}/partner-terms/${r.id}`, { method: "PATCH", body: { code: v || null } }), "Kennung geändert.")} /></td>
                <td>{r.usage}</td>
                <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() =>
                        void form.run(
                          () => api(`${ERP}/partner-terms/${r.id}`, { method: "PATCH", body: { is_active: !r.is_active } }),
                          r.is_active ? "Deaktiviert." : "Aktiviert.",
                        )
                      }
                    >
                      {r.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="muted">Noch keine Einträge.</p>}
      {editable && (
        <form className="inline-form" onSubmit={create}>
          <label htmlFor={`term-${kind}-name`} className="sr-only">
            Neue {TERM_KINDS[kind]}
          </label>
          <input id={`term-${kind}-name`} value={name} maxLength={200} required placeholder={`Neue ${TERM_KINDS[kind]}`} onChange={(e) => setName(e.target.value)} />
          <label htmlFor={`term-${kind}-code`} className="sr-only">
            Kennung (optional)
          </label>
          <input id={`term-${kind}-code`} value={code} maxLength={30} placeholder="Kennung (optional)" onChange={(e) => setCode(e.target.value)} />
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

/** Umsatzsteuersätze für Artikel; der Satz wird bei der Bestellung festgeschrieben. */
function TaxRates({ editable }: { editable: boolean }) {
  const [rows, setRows] = useState<TaxRate[]>([]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [buEdits, setBuEdits] = useState<Record<string, string>>({});
  const reload = useCallback(() => {
    api<TaxRate[]>(`${ERP}/tax-rates`)
      .then((list) => {
        setRows(Array.isArray(list) ? list : []);
        setEdits({});
        setBuEdits({});
      })
      .catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const [rate, setRate] = useState("");
  const [code, setCode] = useState("");
  const create = (e: FormEvent) => {
    e.preventDefault();
    void form
      .run(() => api(`${ERP}/tax-rates`, { method: "POST", body: { name, rate: toNum(rate), code: code.trim() || null } }), "Angelegt.")
      .then((ok) => {
        if (ok) {
          setName("");
          setRate("");
          setCode("");
        }
      });
  };
  return (
    <Section id="erp-tax-rates" title="Steuersätze">
      <p className="muted">
        Umsatzsteuersatz je Artikel; er wird auf Bestellungen angedruckt. Eine Änderung des Prozentsatzes gilt für neue Bestellungen –
        bestehende behalten ihren Satz. Die Kennung oder der Prozentwert ordnet beim CSV-Import zu. Der DATEV-BU-Schlüssel gilt nur für den
        Fibu-Export; leer lassen, wenn die Erlöskonten in der Fibu Automatikkonten sind.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Satz</th>
              <th scope="col">Kennung</th>
              <th scope="col">DATEV-BU</th>
              <th scope="col">Artikel</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const edit = edits[r.id];
              return (
                <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                  <td><EditableText value={r.name} label={`Bezeichnung des Steuersatzes ${r.name}`} editable={editable} busy={form.busy} onSave={(v) => form.run(() => api(`${ERP}/tax-rates/${r.id}`, { method: "PATCH", body: { name: v } }), "Bezeichnung geändert.")} /></td>
                  <td>
                    {editable ? (
                      <span className="inline-edit">
                        <input
                          className="qty-input"
                          inputMode="decimal"
                          aria-label={`Prozentsatz ${r.name}`}
                          value={edit ?? r.rate.replace(".", ",")}
                          onChange={(e) => setEdits({ ...edits, [r.id]: e.target.value })}
                        />{" "}
                        %
                        {edit !== undefined && toNum(edit) !== r.rate && (
                          <button
                            type="button"
                            className="small"
                            disabled={form.busy}
                            onClick={() => void form.run(() => api(`${ERP}/tax-rates/${r.id}`, { method: "PATCH", body: { rate: toNum(edit) } }), "Satz geändert.")}
                          >
                            Übernehmen
                          </button>
                        )}
                      </span>
                    ) : (
                      `${fmtNum(r.rate)} %`
                    )}
                  </td>
                  <td><EditableText value={r.code} label={`Kennung ${r.name}`} editable={editable} busy={form.busy} allowEmpty maxLength={30} onSave={(v) => form.run(() => api(`${ERP}/tax-rates/${r.id}`, { method: "PATCH", body: { code: v || null } }), "Kennung geändert.")} /></td>
                  <td>
                    {editable ? (
                      <span className="inline-edit">
                        <input
                          className="qty-input"
                          inputMode="numeric"
                          maxLength={4}
                          aria-label={`DATEV-BU-Schlüssel ${r.name}`}
                          value={buEdits[r.id] ?? r.datev_bu_key ?? ""}
                          onChange={(e) => setBuEdits({ ...buEdits, [r.id]: e.target.value })}
                        />
                        {buEdits[r.id] !== undefined && buEdits[r.id].trim() !== (r.datev_bu_key ?? "") && (
                          <button
                            type="button"
                            className="small"
                            disabled={form.busy}
                            onClick={() =>
                              void form.run(
                                () =>
                                  api(`${ERP}/tax-rates/${r.id}`, {
                                    method: "PATCH",
                                    body: { datev_bu_key: buEdits[r.id].trim() || null },
                                  }),
                                "BU-Schlüssel geändert.",
                              )
                            }
                          >
                            Übernehmen
                          </button>
                        )}
                      </span>
                    ) : (
                      (r.datev_bu_key ?? "–")
                    )}
                  </td>
                  <td>{r.usage}</td>
                  <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                  {editable && (
                    <td>
                      <button
                        type="button"
                        className="small"
                        onClick={() =>
                          void form.run(
                            () => api(`${ERP}/tax-rates/${r.id}`, { method: "PATCH", body: { is_active: !r.is_active } }),
                            r.is_active ? "Deaktiviert." : "Aktiviert.",
                          )
                        }
                      >
                        {r.is_active ? "Deaktivieren" : "Aktivieren"}
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="muted">Noch keine Steuersätze.</p>}
      {editable && (
        <form className="inline-form" onSubmit={create}>
          <label htmlFor="tax-name" className="sr-only">
            Bezeichnung des Steuersatzes
          </label>
          <input id="tax-name" value={name} maxLength={100} required placeholder="Bezeichnung, z. B. Regelsatz 19 %" onChange={(e) => setName(e.target.value)} />
          <label htmlFor="tax-rate" className="sr-only">
            Prozentsatz
          </label>
          <input id="tax-rate" value={rate} inputMode="decimal" required placeholder="Prozent" onChange={(e) => setRate(e.target.value)} />
          <label htmlFor="tax-code" className="sr-only">
            Kennung (optional)
          </label>
          <input id="tax-code" value={code} maxLength={30} placeholder="Kennung (optional)" onChange={(e) => setCode(e.target.value)} />
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

/**
 * Sachkonten (0.8.0, Nr. 89): Gegenkonten für Verkaufspreis und Rechnungsposition. Die Nummer ist
 * Text (führende Nullen bleiben) und lässt sich nur ändern, solange kein Preis und keine Rechnung
 * sie nutzt; verwendete Konten werden deaktiviert.
 */
function GlAccounts({ editable }: { editable: boolean }) {
  const [rows, setRows] = useState<GlAccount[]>([]);
  const reload = useCallback(() => {
    api<GlAccount[]>(`${ERP}/gl-accounts`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [number, setNumber] = useState("");
  const [name, setName] = useState("");
  const create = (e: FormEvent) => {
    e.preventDefault();
    void form.run(() => api(`${ERP}/gl-accounts`, { method: "POST", body: { number: number.trim(), name } }), "Sachkonto angelegt.").then((ok) => {
      if (ok) {
        setNumber("");
        setName("");
      }
    });
  };
  const patch = (row: GlAccount, body: Record<string, unknown>, done: string) => form.run(() => api(`${ERP}/gl-accounts/${row.id}`, { method: "PATCH", body }), done);
  return (
    <Section id="erp-gl-accounts" title="Sachkonten">
      <p className="muted">
        Gegenkonten (Erlöskonten) für den Fibu-Export. Am Verkaufspreis und in der Rechnungsposition wählen Sie das Gegenkonto aus dieser
        Liste. Die Kontonummer lässt sich ändern, solange kein Preis und keine Rechnung sie verwendet; danach legen Sie ein neues Sachkonto an
        und deaktivieren das alte.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Kontonummer</th>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Preise</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                <td>
                  <EditableText
                    value={r.number}
                    label={`Kontonummer ${r.number}`}
                    editable={editable && !r.number_locked}
                    busy={form.busy}
                    maxLength={20}
                    onSave={(v) => patch(r, { number: v }, "Kontonummer geändert.")}
                  />
                </td>
                <td>
                  <EditableText value={r.name} label={`Bezeichnung des Sachkontos ${r.number}`} editable={editable} busy={form.busy} onSave={(v) => patch(r, { name: v }, "Bezeichnung geändert.")} />
                </td>
                <td>{r.usage}</td>
                <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <button type="button" className="small" onClick={() => void patch(r, { is_active: !r.is_active }, r.is_active ? "Deaktiviert." : "Aktiviert.")}>
                      {r.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="muted">Noch keine Sachkonten.</p>}
      {editable && (
        <form className="inline-form" onSubmit={create}>
          <label htmlFor="gl-number" className="sr-only">
            Kontonummer
          </label>
          <input id="gl-number" value={number} inputMode="numeric" pattern="[0-9]{1,20}" maxLength={20} required placeholder="Kontonummer, z. B. 8400" onChange={(e) => setNumber(e.target.value)} />
          <label htmlFor="gl-name" className="sr-only">
            Bezeichnung des Sachkontos
          </label>
          <input id="gl-name" value={name} maxLength={100} required placeholder="Bezeichnung, z. B. Erlöse 19 % USt" onChange={(e) => setName(e.target.value)} />
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}

/** Chargenarten mit Präfix und Anfangsstatus (CH-NR-001/003, Nr. 55). */
function BatchTypes({ editable }: { editable: boolean }) {
  const [rows, setRows] = useState<BatchType[]>([]);
  const reload = useCallback(() => {
    api<BatchType[]>(`${ERP}/batch-types`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  const form = useSubmit(reload);
  const [name, setName] = useState("");
  const [prefix, setPrefix] = useState("");
  const [initial, setInitial] = useState<"released" | "quarantine">("released");
  const update = (r: BatchType, patch: Partial<BatchType>, message: string) =>
    void form.run(
      () =>
        api(`${ERP}/batch-types/${r.id}`, {
          method: "PUT",
          body: { name: r.name, prefix: r.prefix, initial_status: r.initial_status, is_active: r.is_active, ...patch },
        }),
      message,
    );
  const create = (e: FormEvent) => {
    e.preventDefault();
    void form
      .run(() => api(`${ERP}/batch-types`, { method: "POST", body: { name, prefix: prefix.trim().toUpperCase(), initial_status: initial } }), "Angelegt.")
      .then((ok) => {
        if (ok) {
          setName("");
          setPrefix("");
          setInitial("released");
        }
      });
  };
  return (
    <Section id="erp-batch-types" title="Chargenarten">
      <p className="muted">
        Automatische Chargennummer: Präfix-JJJJMMTT-laufende Nummer je Tag, z. B. RM-20261127-0001. Der Anfangsstatus gilt für neue
        Chargen – „In Quarantäne“ sperrt die Charge, bis jemand den Wareneingang geprüft und sie freigegeben hat.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Präfix</th>
              <th scope="col">Neue Chargen</th>
              <th scope="col">Verwendung</th>
              <th scope="col">Status</th>
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.is_active ? "" : "row-muted"}>
                <td><EditableText value={r.name} label={`Bezeichnung der Chargenart ${r.prefix}`} editable={editable} busy={form.busy} onSave={(v) => form.run(() => api(`${ERP}/batch-types/${r.id}`, { method: "PUT", body: { name: v, prefix: r.prefix, initial_status: r.initial_status, is_active: r.is_active } }), "Bezeichnung geändert.")} /></td>
                <td>{r.prefix}</td>
                <td>
                  {editable ? (
                    <select
                      aria-label={`Anfangsstatus ${r.name}`}
                      value={r.initial_status}
                      disabled={form.busy}
                      onChange={(e) => update(r, { initial_status: e.target.value as BatchType["initial_status"] }, "Gespeichert.")}
                    >
                      <option value="quarantine">In Quarantäne bis zur Prüfung</option>
                      <option value="released">Sofort freigegeben</option>
                    </select>
                  ) : r.initial_status === "quarantine" ? (
                    "In Quarantäne bis zur Prüfung"
                  ) : (
                    "Sofort freigegeben"
                  )}
                </td>
                <td>{r.usage}</td>
                <td>{r.is_active ? "aktiv" : "inaktiv"}</td>
                {editable && (
                  <td>
                    <button
                      type="button"
                      className="small"
                      onClick={() => update(r, { is_active: !r.is_active }, r.is_active ? "Deaktiviert." : "Aktiviert.")}
                    >
                      {r.is_active ? "Deaktivieren" : "Aktivieren"}
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <form className="inline-form" onSubmit={create}>
          <label htmlFor="bt-name" className="sr-only">
            Bezeichnung der Chargenart
          </label>
          <input id="bt-name" value={name} maxLength={100} required placeholder="Bezeichnung, z. B. Mahlcharge" onChange={(e) => setName(e.target.value)} />
          <label htmlFor="bt-prefix" className="sr-only">
            Präfix
          </label>
          <input
            id="bt-prefix"
            value={prefix}
            maxLength={10}
            required
            placeholder="Präfix, z. B. MA"
            onChange={(e) => setPrefix(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))}
          />
          <label htmlFor="bt-initial" className="sr-only">
            Anfangsstatus
          </label>
          <select id="bt-initial" value={initial} onChange={(e) => setInitial(e.target.value as "released" | "quarantine")}>
            <option value="released">Sofort freigegeben</option>
            <option value="quarantine">In Quarantäne bis zur Prüfung</option>
          </select>
          <button type="submit" className="primary" disabled={form.busy}>
            Anlegen
          </button>
        </form>
      )}
      {form.feedback}
    </Section>
  );
}
