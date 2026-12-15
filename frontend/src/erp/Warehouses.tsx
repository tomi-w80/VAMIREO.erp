import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, can, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ERP, WAREHOUSE_KINDS, type Site, type Warehouse } from "./types";

/** Erklärung zum Kennzeichen „Biolager“ (0.37.3, Nr. 68) */
const ORGANIC_HINT =
  "Ins Biolager kommen nur Bio-Artikel, Bio-Artikel nur ins Biolager – beim Einlagern und Umlagern. Sperr-, Ausschuss- und Produktionslager sind davon ausgenommen.";

type WhTab = "overview" | "free" | "sites" | "new" | "bins";
/** Reiter der Lagermaske (0.37.4), gegliedert wie die Karten der Kunden und Artikel */
const WH_TABS: [WhTab, string][] = [
  ["overview", "Lagerübersicht"],
  ["free", "Freilager"],
  ["sites", "Standort"],
  ["new", "Lager anlegen"],
  ["bins", "Lagerplätze"],
];

/** Lagerstamm: Standort → Lager → Lagerplatz (LAG-001/002). Lager-Rolle sieht nur zugeordnete Lager. */
export function Warehouses({ me }: { me: Me }) {
  const [sites, setSites] = useState<Site[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [departments, setDepartments] = useState<{ id: string; name: string }[]>([]);
  const manage = can(me, "erp.warehouses.manage");
  const reload = useCallback(() => {
    api<Site[]>(`${ERP}/sites`).then(setSites).catch(() => {});
    api<Warehouse[]>(`${ERP}/warehouses`).then(setWarehouses).catch(() => {});
  }, []);
  useEffect(reload, [reload]);
  useEffect(() => {
    if (manage) api<{ id: string; name: string }[]>("/admin/departments").then(setDepartments).catch(() => {});
  }, [manage]);
  const siteForm = useSubmit(reload);
  const whForm = useSubmit(reload);
  const [site, setSite] = useState({ name: "", department_id: "" });
  const [wh, setWh] = useState({ site_id: "", code: "", name: "", kind: "normal", is_organic: false });
  const [binWarehouse, setBinWarehouse] = useState("");
  const [tab, setTab] = useState<WhTab>("overview");
  const tabRefs = useRef<Partial<Record<WhTab, HTMLButtonElement | null>>>({});
  // Freilager nur mit Steuerrecht, Standort, Anlage und Lagerplätze nur mit Verwaltungsrecht – der Server prüft ebenso
  const tabs = WH_TABS.filter(([key]) => {
    if (key === "overview") return true;
    if (key === "free") return can(me, "erp.warehouses.tax");
    return manage;
  });

  const createSite = (e: FormEvent) => {
    e.preventDefault();
    void siteForm
      .run(() => api(`${ERP}/sites`, { method: "POST", body: { name: site.name, department_id: site.department_id || null } }), "Standort angelegt.")
      .then((ok) => ok && setSite({ name: "", department_id: "" }));
  };
  const createWarehouse = (e: FormEvent) => {
    e.preventDefault();
    void whForm
      .run(() => api(`${ERP}/warehouses`, { method: "POST", body: wh }), "Lager angelegt (mit Standardplatz).")
      .then((ok) => ok && setWh({ ...wh, code: "", name: "", is_organic: false }));
  };
  const [editing, setEditing] = useState<string | null>(null);
  const toggle = (path: string, active: boolean) =>
    void whForm.run(() => api(path, { method: "PATCH", body: { is_active: !active } }), active ? "Deaktiviert." : "Aktiviert.");
  const openBins = (id: string) => {
    setBinWarehouse(id);
    setTab("bins");
  };

  // Reiter nach WAI-ARIA: Pfeiltasten, Pos1 und Ende wechseln den Reiter
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const i = tabs.findIndex(([key]) => key === tab);
    const next =
      e.key === "ArrowRight" ? (i + 1) % tabs.length : e.key === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    const key = tabs[next][0];
    setTab(key);
    tabRefs.current[key]?.focus();
  };

  const overview = (
    <>
      {warehouses.length === 0 && (
        <p className="muted">{manage ? "Noch keine Lager angelegt." : "Ihnen ist noch kein Lager zugeordnet."}</p>
      )}
      {sites
        .filter((s) => warehouses.some((w) => w.site_id === s.id) || manage)
        .map((s) => (
          <div key={s.id} className="wh-site">
            <h3>
              {s.name}
              {s.department && <span className="muted"> · {s.department}</span>}
              {!s.is_active && <span className="muted"> · inaktiv</span>}
            </h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Lager</th>
                    <th scope="col">Art</th>
                    <th scope="col">Lagerplätze</th>
                    <th scope="col">Status</th>
                    {manage && (
                      <th scope="col">
                        <span className="sr-only">Aktion</span>
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {warehouses
                    .filter((w) => w.site_id === s.id)
                    .map((w) =>
                      editing === w.id ? (
                        <tr key={w.id}>
                          <td colSpan={manage ? 5 : 4}>
                            <WarehouseEditor
                              warehouse={w}
                              onBins={() => openBins(w.id)}
                              onDone={() => {
                                setEditing(null);
                                reload();
                              }}
                            />
                          </td>
                        </tr>
                      ) : (
                        <tr key={w.id} className={w.is_active ? "" : "row-muted"}>
                          <td>
                            <strong>{w.code}</strong> {w.name}
                          </td>
                          <td>
                            {WAREHOUSE_KINDS[w.kind] ?? w.kind}
                            {w.is_free_warehouse && (
                              <span className="badge badge--ok" title={`${w.free_warehouse_reference ?? ""} · ${w.customs_office ?? ""}`}>
                                Freilager
                              </span>
                            )}
                            {w.is_organic && <span className="badge badge--ok">Biolager</span>}
                          </td>
                          <td>
                            {w.bins.map((b) => (
                              <span key={b.id} className={`chip${b.is_active ? "" : " chip--off"}`} title={b.name ?? undefined}>
                                {b.code}
                                {b.is_default ? " (Standard)" : ""}
                              </span>
                            ))}
                          </td>
                          <td>{w.is_active ? "aktiv" : "inaktiv"}</td>
                          {manage && (
                            <td>
                              <button type="button" className="small" onClick={() => setEditing(w.id)}>
                                Bearbeiten
                              </button>{" "}
                              <button type="button" className="small" aria-label={`Lagerplätze von ${w.code}`} onClick={() => openBins(w.id)}>
                                Lagerplätze
                              </button>{" "}
                              <button type="button" className="small" onClick={() => toggle(`${ERP}/warehouses/${w.id}`, w.is_active)}>
                                {w.is_active ? "Deaktivieren" : "Aktivieren"}
                              </button>
                            </td>
                          )}
                        </tr>
                      ),
                    )}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      {whForm.feedback}
    </>
  );

  const sitePanel = (
    <>
      <h3>Standorte</h3>
      {sites.length === 0 ? (
        <p className="muted">Noch keine Standorte angelegt.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Standort</th>
                <th scope="col">Fachbereich</th>
                <th scope="col">Lager</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {sites.map((s) => (
                <tr key={s.id} className={s.is_active ? "" : "row-muted"}>
                  <td>{s.name}</td>
                  <td>{s.department ?? "–"}</td>
                  <td>{warehouses.filter((w) => w.site_id === s.id).length}</td>
                  <td>{s.is_active ? "aktiv" : "inaktiv"}</td>
                  <td>
                    <button
                      type="button"
                      className="small"
                      aria-label={`Standort ${s.name} umbenennen`}
                      onClick={() => {
                        const name = window.prompt("Neuer Name des Standorts", s.name);
                        if (name && name.trim() && name.trim() !== s.name)
                          void siteForm.run(() => api(`${ERP}/sites/${s.id}`, { method: "PATCH", body: { name: name.trim() } }), "Standort umbenannt.");
                      }}
                    >
                      Umbenennen
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <h3>Standort anlegen</h3>
      <form className="form-grid" onSubmit={createSite}>
        <label htmlFor="si-name">Name des Standorts</label>
        <input id="si-name" value={site.name} maxLength={100} required onChange={(e) => setSite({ ...site, name: e.target.value })} />
        {departments.length > 0 && (
          <>
            <label htmlFor="si-dep">
              Fachbereich <span className="field-hint">optional</span>
            </label>
            <select id="si-dep" value={site.department_id} onChange={(e) => setSite({ ...site, department_id: e.target.value })}>
              <option value="">– keiner –</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </>
        )}
        <div>
          <button type="submit" className="primary" disabled={siteForm.busy}>
            Standort anlegen
          </button>
        </div>
      </form>
      {siteForm.feedback}
    </>
  );

  const newPanel = (
    <>
      <form className="form-grid" onSubmit={createWarehouse}>
        <label htmlFor="wh-site">Standort</label>
        <select id="wh-site" value={wh.site_id} required onChange={(e) => setWh({ ...wh, site_id: e.target.value })}>
          <option value="">– bitte wählen –</option>
          {sites
            .filter((s) => s.is_active)
            .map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
        </select>
        {sites.length === 0 && <p className="field-hint">Legen Sie zuerst im Reiter „Standort“ einen Standort an.</p>}
        <label htmlFor="wh-code">
          Kürzel <span className="field-hint">z. B. ROH, FW-1</span>
        </label>
        <input id="wh-code" value={wh.code} maxLength={20} required autoCapitalize="characters" onChange={(e) => setWh({ ...wh, code: e.target.value })} />
        <label htmlFor="wh-name">Bezeichnung</label>
        <input id="wh-name" value={wh.name} maxLength={100} required onChange={(e) => setWh({ ...wh, name: e.target.value })} />
        <label htmlFor="wh-kind">Lagerart</label>
        <select id="wh-kind" value={wh.kind} onChange={(e) => setWh({ ...wh, kind: e.target.value })}>
          {Object.entries(WAREHOUSE_KINDS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <p className="field-hint">Bestände im Sperrlager und im Ausschuss zählen nicht als verfügbar.</p>
        <label className="checkbox" htmlFor="wh-organic">
          <input id="wh-organic" type="checkbox" checked={wh.is_organic} onChange={(e) => setWh({ ...wh, is_organic: e.target.checked })} />
          Biolager
        </label>
        <p className="field-hint">{ORGANIC_HINT}</p>
        <p className="field-hint">Jedes neue Lager erhält den Lagerplatz STANDARD; weitere Plätze im Reiter „Lagerplätze“.</p>
        <div>
          <button type="submit" className="primary" disabled={whForm.busy}>
            Lager anlegen
          </button>
        </div>
      </form>
      {whForm.feedback}
    </>
  );

  return (
    <Section id="erp-wh" title={manage ? "Lager" : "Meine Lager"}>
      {tabs.length > 1 ? (
        <>
          <div className="akte-tabs" role="tablist" aria-label="Bereiche des Lagers">
            {tabs.map(([key, label]) => (
              <button
                key={key}
                ref={(el) => {
                  tabRefs.current[key] = el;
                }}
                type="button"
                role="tab"
                id={`wh-tab-${key}`}
                aria-selected={tab === key}
                aria-controls={`wh-panel-${key}`}
                tabIndex={tab === key ? 0 : -1}
                className="akte-tab"
                onClick={() => setTab(key)}
                onKeyDown={onTabKey}
              >
                {label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`wh-panel-${tab}`} aria-labelledby={`wh-tab-${tab}`} className="akte-panel item-panel">
            {tab === "overview" && overview}
            {tab === "free" &&
              (warehouses.length > 0 ? <FreeWarehouse warehouses={warehouses} onChange={reload} /> : <p className="muted">Noch keine Lager angelegt.</p>)}
            {tab === "sites" && sitePanel}
            {tab === "new" && newPanel}
            {tab === "bins" && <BinsPanel warehouses={warehouses} chosen={binWarehouse} onChoose={setBinWarehouse} onChange={reload} />}
          </div>
        </>
      ) : (
        overview
      )}
    </Section>
  );
}

/** Lager bearbeiten: Name und Lagerart immer; Kürzel nur ohne Buchungen (prüft der Server).
 * Die Lagerplätze pflegt der Reiter „Lagerplätze“. */
function WarehouseEditor({ warehouse, onDone, onBins }: { warehouse: Warehouse; onDone: () => void; onBins: () => void }) {
  const [form, setForm] = useState({ code: warehouse.code, name: warehouse.name, kind: warehouse.kind, is_organic: !!warehouse.is_organic });
  const [hint, setHint] = useState<string | null>(null);
  const save = useSubmit();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body: Record<string, string | boolean> = {};
    if (form.code.trim().toUpperCase() !== warehouse.code) body.code = form.code.trim();
    if (form.name.trim() !== warehouse.name) body.name = form.name.trim();
    if (form.kind !== warehouse.kind) body.kind = form.kind;
    if (form.is_organic !== !!warehouse.is_organic) body.is_organic = form.is_organic;
    setHint(null);
    void save.run(async () => {
      const saved = await api<Warehouse>(`${ERP}/warehouses/${warehouse.id}`, { method: "PATCH", body });
      setHint(saved.organic_hint ?? null);
    }, "Lager gespeichert.");
  };
  return (
    <div className="wh-editor">
      <form className="form-grid" onSubmit={submit}>
        <fieldset>
          <legend>Lager {warehouse.code}</legend>
          <label htmlFor={`we-code-${warehouse.id}`}>
            Kürzel <span className="field-hint">nur änderbar, solange nichts gebucht ist</span>
          </label>
          <input id={`we-code-${warehouse.id}`} value={form.code} maxLength={20} required onChange={(e) => setForm({ ...form, code: e.target.value })} />
          <label htmlFor={`we-name-${warehouse.id}`}>Bezeichnung</label>
          <input id={`we-name-${warehouse.id}`} value={form.name} maxLength={100} required onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <label htmlFor={`we-kind-${warehouse.id}`}>Lagerart</label>
          <select id={`we-kind-${warehouse.id}`} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
            {Object.entries(WAREHOUSE_KINDS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <label className="checkbox" htmlFor={`we-organic-${warehouse.id}`}>
            <input id={`we-organic-${warehouse.id}`} type="checkbox" checked={form.is_organic} onChange={(e) => setForm({ ...form, is_organic: e.target.checked })} />
            Biolager
          </label>
          <p className="field-hint">{ORGANIC_HINT}</p>
          <div className="button-row">
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
            <button type="button" onClick={onBins}>
              Lagerplätze bearbeiten
            </button>
            <button type="button" onClick={onDone}>
              Fertig
            </button>
          </div>
          {save.feedback}
          {hint && (
            <p className="warning" role="status">
              {hint}
            </p>
          )}
        </fieldset>
      </form>
    </div>
  );
}

/** Reiter „Lagerplätze“ (0.37.4): Plätze eines Lagers ändern, Standardplatz setzen, deaktivieren und neu anlegen.
 * Deaktivieren nur ohne Bestand (prüft der Server). */
function BinsPanel({
  warehouses,
  chosen,
  onChoose,
  onChange,
}: {
  warehouses: Warehouse[];
  chosen: string;
  onChoose: (id: string) => void;
  onChange: () => void;
}) {
  const warehouse = warehouses.find((w) => w.id === chosen);
  const [bins, setBins] = useState<{ id: string; code: string; name: string; is_default: boolean; is_active: boolean }[]>([]);
  const [bin, setBin] = useState({ code: "", name: "" });
  const binSave = useSubmit(onChange);
  const binForm = useSubmit(onChange);
  useEffect(() => {
    setBins(warehouse ? warehouse.bins.map((b) => ({ ...b, name: b.name ?? "" })) : []);
  }, [warehouse]);
  const patchBin = (id: string, body: Record<string, unknown>, text: string) =>
    void binSave.run(async () => {
      const updated = await api<Warehouse>(`${ERP}/bins/${id}`, { method: "PATCH", body });
      setBins(updated.bins.map((b) => ({ ...b, name: b.name ?? "" })));
    }, text);
  const createBin = (e: FormEvent) => {
    e.preventDefault();
    if (!warehouse) return;
    void binForm
      .run(
        () => api(`${ERP}/warehouses/${warehouse.id}/bins`, { method: "POST", body: { code: bin.code, name: bin.name || null } }),
        "Lagerplatz angelegt.",
      )
      .then((ok) => ok && setBin({ code: "", name: "" }));
  };
  return (
    <>
      <div className="form-grid">
        <label htmlFor="bi-wh">Lager</label>
        <select id="bi-wh" value={chosen} onChange={(e) => onChoose(e.target.value)}>
          <option value="">– bitte wählen –</option>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} {w.name}
            </option>
          ))}
        </select>
      </div>
      {!warehouse ? (
        <p className="muted">Wählen Sie ein Lager, um seine Lagerplätze zu sehen.</p>
      ) : (
        <>
          <h3>Lagerplätze von {warehouse.code}</h3>
          <div className="table-wrap">
            <table className="bin-table">
              <thead>
                <tr>
                  <th scope="col">Platz</th>
                  <th scope="col">Bezeichnung</th>
                  <th scope="col">Status</th>
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {bins.map((b) => (
                  <tr key={b.id} className={b.is_active ? "" : "row-muted"}>
                    <td>
                      <input aria-label={`Kürzel ${b.code}`} value={b.code} maxLength={30} onChange={(e) => setBins(bins.map((x) => (x.id === b.id ? { ...x, code: e.target.value } : x)))} />
                    </td>
                    <td>
                      <input aria-label={`Bezeichnung ${b.code}`} placeholder="Bezeichnung" value={b.name} maxLength={100} onChange={(e) => setBins(bins.map((x) => (x.id === b.id ? { ...x, name: e.target.value } : x)))} />
                    </td>
                    <td>{b.is_default ? "Standard" : b.is_active ? "aktiv" : "inaktiv"}</td>
                    <td>
                      <div className="button-row tight">
                        <button type="button" className="small" onClick={() => patchBin(b.id, { code: b.code, name: b.name || null }, "Lagerplatz gespeichert.")}>
                          Speichern
                        </button>
                        {!b.is_default && (
                          <>
                            {b.is_active && (
                              <button type="button" className="small" onClick={() => patchBin(b.id, { is_default: true }, "Standardplatz geändert.")}>
                                Als Standard
                              </button>
                            )}
                            <button type="button" className="small" onClick={() => patchBin(b.id, { is_active: !b.is_active }, b.is_active ? "Platz deaktiviert." : "Platz aktiviert.")}>
                              {b.is_active ? "Deaktivieren" : "Aktivieren"}
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {binSave.feedback}
          <h3>Lagerplatz anlegen</h3>
          <form className="form-grid" onSubmit={createBin}>
            <label htmlFor="bi-code">
              Platz <span className="field-hint">z. B. A-01</span>
            </label>
            <input id="bi-code" value={bin.code} maxLength={30} required onChange={(e) => setBin({ ...bin, code: e.target.value })} />
            <label htmlFor="bi-name">
              Bezeichnung <span className="field-hint">optional</span>
            </label>
            <input id="bi-name" value={bin.name} maxLength={100} onChange={(e) => setBin({ ...bin, name: e.target.value })} />
            <div>
              <button type="submit" className="primary" disabled={binForm.busy}>
                Lagerplatz anlegen
              </button>
            </div>
          </form>
          {binForm.feedback}
        </>
      )}
    </>
  );
}

/** Freilager kennzeichnen (Kaffeesteuer, Nr. 52): Aktenzeichen, Hauptzollamt, gültig ab. */
function FreeWarehouse({ warehouses, onChange }: { warehouses: Warehouse[]; onChange: () => void }) {
  const [id, setId] = useState("");
  const chosen = warehouses.find((w) => w.id === id);
  const [form, setForm] = useState({ is_free_warehouse: false, reference: "", office: "", since: "" });
  const save = useSubmit(onChange);
  useEffect(() => {
    if (!chosen) return;
    setForm({
      is_free_warehouse: !!chosen.is_free_warehouse,
      reference: chosen.free_warehouse_reference ?? "",
      office: chosen.customs_office ?? "",
      since: chosen.free_warehouse_since ?? "",
    });
  }, [chosen]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!chosen) return;
    void save.run(
      () =>
        api(`${ERP}/warehouses/${chosen.id}/free-warehouse`, {
          method: "PUT",
          body: {
            is_free_warehouse: form.is_free_warehouse,
            free_warehouse_reference: form.reference.trim() || null,
            customs_office: form.office.trim() || null,
            free_warehouse_since: form.since || null,
          },
        }),
      form.is_free_warehouse ? "Als Freilager gekennzeichnet." : "Kennzeichnung entfernt.",
    );
  };
  return (
    <Section id="erp-free-warehouse" title="Freilager (Kaffeesteuer)">
      <p className="muted">
        Kaffee in einem Freilager ist unversteuert; die Kaffeesteuer entsteht erst beim Verkauf. Änderungen werden protokolliert; das
        Gültig-ab-Datum darf nicht in der Vergangenheit liegen.
      </p>
      <form className="form-grid" onSubmit={submit}>
        <label htmlFor="fw-wh">Lager</label>
        <select id="fw-wh" value={id} onChange={(e) => setId(e.target.value)} required>
          <option value="">– bitte wählen –</option>
          {warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.code} {w.name}
              {w.is_free_warehouse ? " (Freilager)" : ""}
            </option>
          ))}
        </select>
        {chosen && (
          <>
            <label className="checkbox" htmlFor="fw-flag">
              <input id="fw-flag" type="checkbox" checked={form.is_free_warehouse} onChange={(e) => setForm({ ...form, is_free_warehouse: e.target.checked })} />
              Dieses Lager ist ein Freilager
            </label>
            {form.is_free_warehouse && (
              <>
                <label htmlFor="fw-ref">Aktenzeichen der Bestätigung</label>
                <input id="fw-ref" maxLength={100} required value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} />
                <label htmlFor="fw-office">Zuständiges Hauptzollamt</label>
                <input id="fw-office" maxLength={200} required value={form.office} onChange={(e) => setForm({ ...form, office: e.target.value })} />
                <label htmlFor="fw-since">
                  Gültig ab <span className="field-hint">leer = heute</span>
                </label>
                <input id="fw-since" type="date" value={form.since} onChange={(e) => setForm({ ...form, since: e.target.value })} />
              </>
            )}
            <div>
              <button type="submit" className="primary" disabled={save.busy}>
                Speichern
              </button>
            </div>
          </>
        )}
      </form>
      {save.feedback}
    </Section>
  );
}
