import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, ApiError, can, formatDate, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { CustomerNumbers } from "./CustomerNumbers";
import { FibuSelect, useFibuLists } from "./FibuSelect";
import { ItemPhotos, ItemThumb, MainPhoto } from "./ItemPhotos";
import { ItemSuppliers } from "./ItemSuppliers";
import { NO_SHARE, ShareCell, ShareFields, shareBody, shareFromPrice, type ShareInput } from "./PriceShares";
import { Journal } from "./Journal";
import { LabelPanel, MAX_LABEL_ITEMS, type LabelItem } from "./Labels";
import { findItemByCode, ScanButton } from "./Scanner";
import {
  ERP,
  fmtMoney,
  fmtNum,
  ITEM_TYPE_HINTS,
  ITEM_TYPES,
  numInput,
  PRODUCTION_KIND_LABELS,
  toNum,
  type BinStock,
  type BatchType,
  type CatalogEntry,
  type ItemDetail,
  type ItemSummary,
  type Partner,
  type Price,
  type ProductionKind,
  type TaxRate,
  type Unit,
  type WorkGroup,
  workGroupLabel,
} from "./types";

type Page = { total: number; items: ItemSummary[] };

/** Artikelstamm: Suche, Liste und Bearbeitung (ART-001 ff., Nr. 41). */
export function Items({ me, initial, onOpenBoms }: { me: Me; initial?: string; onOpenBoms?: (itemId: string) => void }) {
  const isId = !!initial && /^[0-9a-f-]{36}$/i.test(initial);
  const [selected, setSelected] = useState<string | null>(initial === "new" ? "new" : isId ? initial : null);
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [group, setGroup] = useState("");
  const [groups, setGroups] = useState<CatalogEntry[]>([]);
  const [passive, setPassive] = useState(initial === "passive" ? "passive" : "active");
  const [page, setPage] = useState<Page | null>(null);
  const [offset, setOffset] = useState(0);
  /** Für Etiketten angekreuzte Artikel – bleiben beim Blättern und Filtern erhalten */
  const [picked, setPicked] = useState<Map<string, LabelItem>>(new Map());
  const [labels, setLabels] = useState(false);
  const limit = 50;

  useEffect(() => {
    api<CatalogEntry[]>(`${ERP}/item-groups`)
      .then((list) => setGroups(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);

  const load = useCallback(() => {
    const params = new URLSearchParams({ passive, limit: String(limit), offset: String(offset) });
    if (q.trim()) params.set("q", q.trim());
    if (type) params.set("item_type", type);
    if (group === "none") params.set("no_group", "true");
    else if (group) params.set("group_id", group);
    api<Page>(`${ERP}/items?${params}`).then(setPage).catch(() => setPage({ total: 0, items: [] }));
  }, [q, type, group, passive, offset]);
  useEffect(load, [load]);

  const full = picked.size >= MAX_LABEL_ITEMS;
  const toggle = (i: ItemSummary, on: boolean) =>
    setPicked((current) => {
      const next = new Map(current);
      if (on && next.size < MAX_LABEL_ITEMS) next.set(i.id, { id: i.id, item_number: i.item_number, name1: i.name1 });
      if (!on) next.delete(i.id);
      return next;
    });
  const pageItems = page?.items ?? [];
  const allOnPage = pageItems.length > 0 && pageItems.every((i) => picked.has(i.id));
  const someOnPage = pageItems.some((i) => picked.has(i.id));
  const togglePage = (on: boolean) =>
    setPicked((current) => {
      const next = new Map(current);
      for (const i of pageItems) {
        if (on && next.size < MAX_LABEL_ITEMS) next.set(i.id, { id: i.id, item_number: i.item_number, name1: i.name1 });
        if (!on) next.delete(i.id);
      }
      return next;
    });
  const chosen = [...picked.values()].sort((a, b) => a.item_number.localeCompare(b.item_number, "de"));

  if (selected) {
    return (
      <ItemEditor
        me={me}
        id={selected === "new" ? null : selected}
        onOpenBoms={onOpenBoms}
        onClose={() => {
          setSelected(null);
          load();
        }}
        onCreated={(id) => setSelected(id)}
      />
    );
  }

  return (
    <Section
      id="erp-items"
      title="Artikel"
      actions={
        can(me, "erp.items.edit") ? (
          <button type="button" className="primary" onClick={() => setSelected("new")}>
            + Neuer Artikel
          </button>
        ) : undefined
      }
    >
      <form className="filter-bar" role="search" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="erp-q" className="sr-only">
          Suche
        </label>
        <div className="scan-field">
          <input
            id="erp-q"
            type="search"
            placeholder="Artikelnummer, Bezeichnung oder Barcode"
            value={q}
            onChange={(e) => {
              setOffset(0);
              setQ(e.target.value);
            }}
          />
          <ScanButton
            label="Artikel mit Kamera suchen"
            onScan={async (code) => {
              const item = await findItemByCode(code).catch(() => null);
              if (item) setSelected(item.id);
              else {
                setOffset(0);
                setQ(code);
              }
            }}
          />
        </div>
        <label htmlFor="erp-type" className="sr-only">
          Artikelart
        </label>
        <select
          id="erp-type"
          value={type}
          onChange={(e) => {
            setOffset(0);
            setType(e.target.value);
          }}
        >
          <option value="">Alle Artikelarten</option>
          {Object.entries(ITEM_TYPES).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <label htmlFor="erp-group" className="sr-only">
          Artikelgruppe
        </label>
        <select
          id="erp-group"
          value={group}
          onChange={(e) => {
            setOffset(0);
            setGroup(e.target.value);
          }}
        >
          <option value="">Alle Artikelgruppen</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
              {g.is_active ? "" : " (deaktiviert)"}
            </option>
          ))}
          <option value="none">Ohne Artikelgruppe</option>
        </select>
        <label htmlFor="erp-passive" className="sr-only">
          Status
        </label>
        <select
          id="erp-passive"
          value={passive}
          onChange={(e) => {
            setOffset(0);
            setPassive(e.target.value);
          }}
        >
          <option value="active">Aktive Artikel</option>
          <option value="passive">Passive Artikel</option>
          <option value="all">Alle Artikel</option>
        </select>
      </form>
      <p className="muted" role="status">
        {page ? `${page.total} Artikel` : "Wird geladen …"}
      </p>
      {picked.size > 0 && (
        <div className="selection-bar" role="region" aria-label="Auswahl für Etiketten">
          <span>
            <strong>{picked.size}</strong> {picked.size === 1 ? "Artikel ausgewählt" : "Artikel ausgewählt"}
            {full && <span className="muted"> – höchstens {MAX_LABEL_ITEMS} je Druck</span>}
          </span>
          <button type="button" className="primary" aria-expanded={labels} onClick={() => setLabels(!labels)}>
            Etiketten drucken
          </button>
          <button
            type="button"
            onClick={() => {
              setPicked(new Map());
              setLabels(false);
            }}
          >
            Auswahl aufheben
          </button>
        </div>
      )}
      {labels && chosen.length > 0 && (
        <LabelPanel
          key={chosen.map((c) => c.id).join()}
          items={chosen}
          onClose={() => setLabels(false)}
          title={`Etiketten für ${chosen.length} ${chosen.length === 1 ? "Artikel" : "ausgewählte Artikel"}`}
        />
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col" className="check-col">
                <input
                  type="checkbox"
                  aria-label="Alle Artikel dieser Seite für Etiketten auswählen"
                  checked={allOnPage}
                  ref={(el) => {
                    if (el) el.indeterminate = someOnPage && !allOnPage;
                  }}
                  disabled={pageItems.length === 0 || (full && !someOnPage)}
                  onChange={(e) => togglePage(e.target.checked)}
                />
              </th>
              <th scope="col" className="thumb-col">
                <span className="sr-only">Foto</span>
              </th>
              <th scope="col">Artikelnr.</th>
              <th scope="col">Bezeichnung</th>
              <th scope="col">Art</th>
              <th scope="col">Gruppe</th>
              <th scope="col">Einheit</th>
              <th scope="col">Verpackung</th>
              <th scope="col">Barcode</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((i) => (
              <tr key={i.id} className={picked.has(i.id) ? "row-selected" : ""}>
                <td className="check-col">
                  <input
                    type="checkbox"
                    aria-label={`${i.item_number} für Etiketten auswählen`}
                    checked={picked.has(i.id)}
                    disabled={full && !picked.has(i.id)}
                    onChange={(e) => toggle(i, e.target.checked)}
                  />
                </td>
                <td className="thumb-col">
                  <ItemThumb item={i} />
                </td>
                <td>
                  <button type="button" className="link" onClick={() => setSelected(i.id)}>
                    {i.item_number}
                  </button>
                </td>
                <td>
                  {i.name1}
                  {i.name2 && <span className="muted"> · {i.name2}</span>}
                  {i.is_organic && <span className="badge badge--ok">Bio</span>}
                </td>
                <td>
                  {ITEM_TYPES[i.item_type] ?? i.item_type}
                  {i.owner && <span className="muted"> · {i.owner}</span>}
                </td>
                <td>{i.group ?? "–"}</td>
                <td>{i.unit}</td>
                <td>{i.pack_unit ? `${fmtNum(i.pack_quantity)} ${i.unit} je ${i.pack_unit}` : "–"}</td>
                <td>{i.barcode ?? "–"}</td>
                <td>{i.passive_now ? `passiv seit ${formatDate(i.passive_since)}` : i.is_passive ? `passiv ab ${formatDate(i.passive_since)}` : "aktiv"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {page && page.total > limit && (
        <div className="pager">
          <button type="button" className="small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
            Zurück
          </button>
          <span>
            {offset + 1}–{Math.min(offset + limit, page.total)} von {page.total}
          </span>
          <button type="button" className="small" disabled={offset + limit >= page.total} onClick={() => setOffset(offset + limit)}>
            Weiter
          </button>
        </div>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ Bearbeiten

type Form = {
  item_number: string;
  name1: string;
  name2: string;
  item_type: string;
  unit_id: string;
  pack_quantity: string;
  pack_unit_id: string;
  barcode: string;
  group_id: string;
  work_group_id: string;
  owner_partner_id: string;
  stock_managed: boolean;
  lot_managed: boolean;
  is_organic: boolean;
  batch_type_id: string;
  batch_numbering: "auto" | "manual";
  best_before_required: boolean;
  shelf_life_days: string;
  pick_strategy: "fifo" | "fefo" | "manual";
  min_stock: string;
  min_lot: string;
  lot_rounding: string;
  production_kind: ProductionKind;
  roast_loss_target: string;
  roast_loss_tolerance: string;
  target_stock: string;
  tax_rate_id: string;
  is_passive: boolean;
  passive_since: string;
  note: string;
};

const empty: Form = {
  item_number: "",
  name1: "",
  name2: "",
  item_type: "purchased",
  unit_id: "",
  pack_quantity: "",
  pack_unit_id: "",
  barcode: "",
  group_id: "",
  work_group_id: "",
  owner_partner_id: "",
  stock_managed: true,
  lot_managed: false,
  is_organic: false,
  batch_type_id: "",
  batch_numbering: "auto",
  best_before_required: false,
  shelf_life_days: "",
  pick_strategy: "fifo",
  min_stock: "",
  min_lot: "",
  lot_rounding: "",
  production_kind: "general",
  roast_loss_target: "",
  roast_loss_tolerance: "",
  target_stock: "",
  tax_rate_id: "",
  is_passive: false,
  passive_since: "",
  note: "",
};

function toForm(i: ItemDetail): Form {
  return {
    item_number: i.item_number,
    name1: i.name1,
    name2: i.name2 ?? "",
    item_type: i.item_type,
    unit_id: i.unit_id,
    pack_quantity: numInput(i.pack_quantity),
    pack_unit_id: i.pack_unit_id ?? "",
    barcode: i.barcode ?? "",
    group_id: i.group_id ?? "",
    work_group_id: i.work_group_id ?? "",
    owner_partner_id: i.owner_partner_id ?? "",
    stock_managed: i.stock_managed,
    lot_managed: i.lot_managed,
    is_organic: !!i.is_organic,
    batch_type_id: i.batch_type_id ?? "",
    batch_numbering: i.batch_numbering ?? "auto",
    best_before_required: !!i.best_before_required,
    shelf_life_days: i.shelf_life_days ? String(i.shelf_life_days) : "",
    pick_strategy: i.pick_strategy ?? "fifo",
    min_stock: numInput(i.min_stock),
    min_lot: numInput(i.min_lot ?? null),
    lot_rounding: numInput(i.lot_rounding ?? null),
    production_kind: i.production_kind ?? "general",
    roast_loss_target: numInput(i.roast_loss_target ?? null),
    roast_loss_tolerance: numInput(i.roast_loss_tolerance ?? null),
    target_stock: numInput(i.target_stock),
    tax_rate_id: i.tax_rate_id ?? "",
    is_passive: i.is_passive,
    passive_since: i.passive_since ?? "",
    note: i.note ?? "",
  };
}

function toBody(f: Form) {
  const opt = (v: string) => (v.trim() === "" ? null : v.trim());
  return {
    item_number: f.item_number.trim(),
    name1: f.name1,
    name2: opt(f.name2),
    item_type: f.item_type,
    unit_id: f.unit_id,
    pack_quantity: toNum(f.pack_quantity),
    pack_unit_id: opt(f.pack_unit_id),
    barcode: opt(f.barcode),
    group_id: opt(f.group_id),
    work_group_id: opt(f.work_group_id),
    owner_partner_id: f.item_type === "supplied" ? opt(f.owner_partner_id) : null,
    stock_managed: f.stock_managed,
    lot_managed: f.lot_managed,
    is_organic: f.is_organic,
    batch_type_id: opt(f.batch_type_id),
    batch_numbering: f.batch_numbering,
    best_before_required: f.best_before_required,
    shelf_life_days: f.shelf_life_days.trim() ? Number(f.shelf_life_days) : null,
    pick_strategy: f.pick_strategy,
    min_stock: toNum(f.min_stock),
    min_lot: toNum(f.min_lot),
    lot_rounding: toNum(f.lot_rounding),
    production_kind: f.production_kind,
    roast_loss_target: toNum(f.roast_loss_target),
    roast_loss_tolerance: toNum(f.roast_loss_tolerance),
    target_stock: toNum(f.target_stock),
    tax_rate_id: opt(f.tax_rate_id),
    is_passive: f.is_passive,
    passive_since: f.is_passive ? opt(f.passive_since) : null,
    note: opt(f.note),
  };
}

type ItemTab = "main" | "units" | "photos" | "purchase" | "prices" | "stock" | "journal";
/** Reiter der Artikelkarte (0.37.3), gegliedert wie die Karte der Kunden und Lieferanten */
const ITEM_TABS: [ItemTab, string][] = [
  ["main", "Stammdaten"],
  ["units", "Einheit und Verpackung"],
  ["photos", "Fotos"],
  ["purchase", "Einkauf"],
  ["prices", "Preise"],
  ["stock", "Bestand"],
  ["journal", "Bewegungen"],
];

function ItemEditor({
  me,
  id,
  onClose,
  onCreated,
  onOpenBoms,
}: {
  me: Me;
  id: string | null;
  onClose: () => void;
  onCreated: (id: string) => void;
  onOpenBoms?: (itemId: string) => void;
}) {
  const [labels, setLabels] = useState(false);
  const [item, setItem] = useState<ItemDetail | null>(null);
  const [form, setForm] = useState<Form>(empty);
  const [units, setUnits] = useState<Unit[]>([]);
  const [groups, setGroups] = useState<CatalogEntry[]>([]);
  const [rates, setRates] = useState<TaxRate[]>([]);
  const [workGroups, setWorkGroups] = useState<WorkGroup[]>([]);
  const [batchTypes, setBatchTypes] = useState<BatchType[]>([]);
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [organicHint, setOrganicHint] = useState<string | null>(null);
  const [tab, setTab] = useState<ItemTab>("main");
  const [missing, setMissing] = useState(false);
  const tabRefs = useRef<Partial<Record<ItemTab, HTMLButtonElement | null>>>({});
  const save = useSubmit();
  const remove = useSubmit();
  const editable = can(me, "erp.items.edit");
  // Reiter Einkauf nur mit Leserecht Einkauf, Preise nur mit Leserecht Preise
  const tabs = ITEM_TABS.filter(([key]) => {
    if (key === "purchase") return can(me, "erp.purchase.read");
    if (key === "prices") return item ? item.prices !== null : can(me, "erp.prices.read");
    // Bestand und Bewegungen nur bei lagergeführten Artikeln und mit Leserecht Lager
    if (key === "stock" || key === "journal") return can(me, "erp.stock.read") && (!item || item.stock_managed);
    return true;
  });
  const dirty = JSON.stringify(form) !== JSON.stringify(item ? toForm(item) : empty);

  useEffect(() => {
    api<Unit[]>(`${ERP}/units`).then(setUnits).catch(() => {});
    api<CatalogEntry[]>(`${ERP}/item-groups`).then(setGroups).catch(() => {});
    api<WorkGroup[]>(`${ERP}/work-groups`)
      .then((list) => setWorkGroups(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<TaxRate[]>(`${ERP}/tax-rates`)
      .then((list) => setRates(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<BatchType[]>(`${ERP}/batch-types`)
      .then((list) => setBatchTypes(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, []);
  // Kunden für die Beistellung (0.6.0) – erst laden, wenn die Artikelart gewählt ist
  const needsCustomers = form.item_type === "supplied" && customers.length === 0;
  useEffect(() => {
    if (!needsCustomers) return;
    api<Partner[]>(`${ERP}/partners`)
      .then((list) => setCustomers(Array.isArray(list) ? list.filter((p) => p.is_customer) : []))
      .catch(() => {});
  }, [needsCustomers]);
  useEffect(() => {
    if (!id) return;
    api<ItemDetail>(`${ERP}/items/${id}`)
      .then((i) => {
        setItem(i);
        setForm(toForm(i));
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Artikel nicht gefunden."));
  }, [id]);

  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    // Pflichtfelder liegen in zwei Reitern – der Browser prüft nur den sichtbaren
    const mainMissing =
      !form.item_number.trim() || !form.name1.trim() || (form.item_type === "supplied" && !form.owner_partner_id);
    if (mainMissing || !form.unit_id) {
      setMissing(true);
      setTab(mainMissing ? "main" : "units");
      return;
    }
    setMissing(false);
    setOrganicHint(null);
    void save.run(async () => {
      if (!item) {
        const created = await api<ItemDetail>(`${ERP}/items`, { method: "POST", body: toBody(form) });
        onCreated(created.id);
        return;
      }
      const updated = await api<ItemDetail>(`${ERP}/items/${item.id}`, {
        method: "PATCH",
        body: { version: item.version, ...toBody(form) },
      });
      setItem(updated);
      setForm(toForm(updated));
      setOrganicHint(updated.organic_hint ?? null);
    }, item ? "Artikel gespeichert." : "Artikel angelegt.");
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

  if (error) {
    return (
      <Section id="erp-item" title="Artikel">
        <p className="error" role="alert">
          {error}
        </p>
        <button type="button" className="link" onClick={onClose}>
          ← Zurück zur Liste
        </button>
      </Section>
    );
  }
  if (id && !item) return <p role="status">Wird geladen …</p>;

  const baseUnits = units.filter((u) => u.dimension !== "package" && (u.is_active || u.id === form.unit_id));
  const packUnits = units.filter((u) => u.is_active || u.id === form.pack_unit_id);
  const unitCode = units.find((u) => u.id === form.unit_id)?.code ?? "";

  return (
    <>
      <Section
        id="erp-item"
        title={item ? `Artikel ${item.item_number}` : "Neuer Artikel"}
        actions={
          <button type="button" className="link" onClick={onClose}>
            ← Zurück zur Liste
          </button>
        }
      >
        {item && <MainPhoto item={item} />}
        {item && <p className="muted">Version {item.version}{item.passive_now ? " · passiv" : ""}</p>}
        {item && (
          <div className="button-row tight">
            <button type="button" aria-expanded={labels} onClick={() => setLabels(!labels)}>
              Etikett drucken
            </button>
            {onOpenBoms && can(me, "erp.bom.read") && ["manufactured", "semi_finished"].includes(item.item_type) && (
              <button type="button" onClick={() => onOpenBoms(item.id)}>
                Stücklisten
              </button>
            )}
            {editable && (
              <button
                type="button"
                className="danger"
                disabled={remove.busy}
                onClick={async () => {
                  if (
                    !window.confirm(
                      `Artikel ${item.item_number} endgültig löschen? Das geht nur, solange er nirgends verwendet wird; Fotos, Preise, Lieferanten und Kundenartikelnummern werden mitgelöscht.`,
                    )
                  )
                    return;
                  if (await remove.run(() => api<void>(`${ERP}/items/${item.id}`, { method: "DELETE" }), "Artikel gelöscht.")) onClose();
                }}
              >
                Artikel löschen
              </button>
            )}
            {labels && <LabelPanel items={[item]} onClose={() => setLabels(false)} title="Etikett drucken" />}
          </div>
        )}
        {item && remove.feedback}
        <div className="akte-tabs" role="tablist" aria-label="Bereiche des Artikels">
          {tabs.map(([key, label]) => (
            <button
              key={key}
              ref={(el) => {
                tabRefs.current[key] = el;
              }}
              type="button"
              role="tab"
              id={`it-tab-${key}`}
              aria-selected={tab === key}
              aria-controls={`it-panel-${key}`}
              tabIndex={tab === key ? 0 : -1}
              className="akte-tab"
              onClick={() => setTab(key)}
              onKeyDown={onTabKey}
            >
              {label}
            </button>
          ))}
        </div>
        <div role="tabpanel" id={`it-panel-${tab}`} aria-labelledby={`it-tab-${tab}`} className="akte-panel item-panel">
          {(tab === "main" || tab === "units") && (
            <form onSubmit={submit}>
              <div className="form-grid form-grid--two">
                {tab === "main" ? (
                  <>
                    <fieldset disabled={!editable}>
                      <legend>Stammdaten</legend>
                      <label htmlFor="it-nr">Artikelnummer</label>
                      <div className="scan-field">
                        <input id="it-nr" value={form.item_number} maxLength={50} required autoCapitalize="none" onChange={(e) => set({ item_number: e.target.value })} />
                        <ScanButton label="Artikelnummer mit Kamera scannen" disabled={!editable} onScan={(code) => set({ item_number: code.slice(0, 50) })} />
                      </div>
                      <label htmlFor="it-n1">Bezeichnung 1</label>
                      <input id="it-n1" value={form.name1} maxLength={200} required onChange={(e) => set({ name1: e.target.value })} />
                      <label htmlFor="it-n2">
                        Bezeichnung 2 <span className="field-hint">optional</span>
                      </label>
                      <input id="it-n2" value={form.name2} maxLength={200} onChange={(e) => set({ name2: e.target.value })} />
                      <label htmlFor="it-type">Artikelart</label>
                      <select
                        id="it-type"
                        value={form.item_type}
                        onChange={(e) => {
                          const next = e.target.value;
                          // Dienstleistungen haben nie Lagerführung; beim Wechsel weg von Dienstleistung
                          // oder Beistellung ist sie wieder eingeschaltet (0.7.1) – abwählbar bleibt sie.
                          const leaving = form.item_type === "service" || form.item_type === "supplied";
                          set({
                            item_type: next,
                            stock_managed: next === "service" ? false : leaving ? true : form.stock_managed,
                          });
                        }}
                      >
                        {Object.entries(ITEM_TYPES).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                      <p className="field-hint">{ITEM_TYPE_HINTS[form.item_type]}</p>
                      {form.item_type === "supplied" && (
                        <>
                          <label htmlFor="it-owner">Eigentümer (Kunde)</label>
                          <select
                            id="it-owner"
                            value={form.owner_partner_id}
                            required
                            onChange={(e) => set({ owner_partner_id: e.target.value })}
                          >
                            <option value="">– bitte wählen –</option>
                            {customers
                              .filter((p) => p.is_active || p.id === form.owner_partner_id)
                              .map((p) => (
                                <option key={p.id} value={p.id}>
                                  {p.partner_number} {p.name}
                                  {p.is_active ? "" : " (deaktiviert)"}
                                </option>
                              ))}
                          </select>
                        </>
                      )}
                      {form.item_type !== "service" && (
                        <>
                          <label className="checkbox" htmlFor="it-stock-managed">
                            <input
                              id="it-stock-managed"
                              type="checkbox"
                              checked={form.stock_managed}
                              onChange={(e) => set({ stock_managed: e.target.checked })}
                            />
                            Lagerführung
                          </label>
                          <p className="field-hint">
                            {form.item_type === "supplied"
                              ? "Mit Lagerführung kommen die Teile über die Buchung „Zugang Beistellung“ ins Lager und werden in der Fertigung abgebucht. Ohne Lagerführung laufen sie nur über die Stückliste."
                              : "Mit Lagerführung hat der Artikel Bestände und Buchungen; Fertigungsaufträge, Wareneingänge und Lieferscheine aus dem Lager brauchen sie."}{" "}
                            {form.item_type === "supplied"
                              ? "Kunde und Lagerführung lassen sich nur ohne Bestand ändern."
                              : "Die Lagerführung lässt sich nur ohne Bestand ändern."}
                          </p>
                        </>
                      )}
                      <label htmlFor="it-group">
                        Artikelgruppe <span className="field-hint">optional</span>
                      </label>
                      <select id="it-group" value={form.group_id} onChange={(e) => set({ group_id: e.target.value })}>
                        <option value="">– keine –</option>
                        {groups
                          .filter((g) => g.is_active || g.id === form.group_id)
                          .map((g) => (
                            <option key={g.id} value={g.id}>
                              {g.name}
                            </option>
                          ))}
                      </select>
                      <label htmlFor="it-work-group">
                        Arbeitsgruppe <span className="field-hint">optional · Vorschlag im Fertigungsauftrag</span>
                      </label>
                      <select id="it-work-group" value={form.work_group_id} onChange={(e) => set({ work_group_id: e.target.value })}>
                        <option value="">– keine –</option>
                        {workGroups
                          .filter((g) => g.is_active || g.id === form.work_group_id)
                          .map((g) => (
                            <option key={g.id} value={g.id}>
                              {workGroupLabel(g)}
                              {g.is_active ? "" : " (deaktiviert)"}
                            </option>
                          ))}
                      </select>
                      <label htmlFor="it-barcode">
                        Barcode <span className="field-hint">EAN/GTIN oder eigener Code</span>
                      </label>
                      <div className="scan-field">
                        <input id="it-barcode" value={form.barcode} maxLength={64} inputMode="numeric" onChange={(e) => set({ barcode: e.target.value })} />
                        <ScanButton label="Barcode mit Kamera scannen" disabled={!editable} onScan={(code) => set({ barcode: code.slice(0, 64) })} />
                      </div>
                      <label className="checkbox" htmlFor="it-organic">
                        <input id="it-organic" type="checkbox" checked={form.is_organic} onChange={(e) => set({ is_organic: e.target.checked })} />
                        Bio (z. B. Bio-Rohkaffee)
                      </label>
                      <p className="field-hint">Bio-Artikel werden nur in ein Biolager eingelagert – bei Anfangsbestand, Wareneingang, Korrektur und Umlagerung. Produktion und Versand sind nicht betroffen.</p>
                    </fieldset>
                    <fieldset disabled={!editable}>
                      <legend>Status</legend>
                      <label className="checkbox" htmlFor="it-passive">
                        <input id="it-passive" type="checkbox" checked={form.is_passive} onChange={(e) => set({ is_passive: e.target.checked })} />
                        Passiv (keine neuen Vorgänge)
                      </label>
                      {form.is_passive && (
                        <>
                          <label htmlFor="it-passive-date">
                            Passivdatum <span className="field-hint">leer = heute; ein späteres Datum ist möglich</span>
                          </label>
                          <input id="it-passive-date" type="date" value={form.passive_since} onChange={(e) => set({ passive_since: e.target.value })} />
                        </>
                      )}
                      <label htmlFor="it-note">
                        Bemerkung <span className="field-hint">optional</span>
                      </label>
                      <textarea id="it-note" value={form.note} maxLength={5000} rows={3} onChange={(e) => set({ note: e.target.value })} />
                    </fieldset>
                  </>
                ) : (
                  <>
                    <fieldset disabled={!editable}>
                      <legend>Einheit und Verpackung</legend>
                      <label htmlFor="it-unit">Einheit</label>
                      <select id="it-unit" value={form.unit_id} required onChange={(e) => set({ unit_id: e.target.value })}>
                        <option value="">– bitte wählen –</option>
                        {baseUnits.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.code} – {u.name}
                          </option>
                        ))}
                      </select>
                      <label htmlFor="it-packunit">
                        Verpackungseinheit <span className="field-hint">optional, z. B. Sack, Karton</span>
                      </label>
                      <select id="it-packunit" value={form.pack_unit_id} onChange={(e) => set({ pack_unit_id: e.target.value })}>
                        <option value="">– keine –</option>
                        {packUnits.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.code} – {u.name}
                          </option>
                        ))}
                      </select>
                      <label htmlFor="it-packqty">
                        Verpackungsmenge <span className="field-hint">{unitCode ? `${unitCode} je Verpackungseinheit` : "Menge je Verpackungseinheit"}</span>
                      </label>
                      <input id="it-packqty" value={form.pack_quantity} inputMode="decimal" onChange={(e) => set({ pack_quantity: e.target.value })} />
                      <label htmlFor="it-tax">
                        Steuersatz <span className="field-hint">Umsatzsteuer, wird auf Bestellungen angedruckt</span>
                      </label>
                      <select id="it-tax" value={form.tax_rate_id} onChange={(e) => set({ tax_rate_id: e.target.value })}>
                        <option value="">– keiner –</option>
                        {rates
                          .filter((r) => r.is_active || r.id === form.tax_rate_id)
                          .map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.name}
                              {r.is_active ? "" : " (deaktiviert)"}
                            </option>
                          ))}
                      </select>
                    </fieldset>
                    <fieldset disabled={!editable}>
                      <legend>Bestand und Vorschläge</legend>
                      <label htmlFor="it-min">
                        Mindestbestand <span className="field-hint">optional{unitCode ? `, in ${unitCode}` : ""}</span>
                      </label>
                      <input id="it-min" value={form.min_stock} inputMode="decimal" onChange={(e) => set({ min_stock: e.target.value })} />
                      <label htmlFor="it-target">
                        Zielbestand <span className="field-hint">optional; Sollbestand für Bestell- und Fertigungsvorschläge, mindestens der Mindestbestand</span>
                      </label>
                      <input id="it-target" value={form.target_stock} inputMode="decimal" onChange={(e) => set({ target_stock: e.target.value })} />
                      <label htmlFor="it-minlot">
                        Mindestlos <span className="field-hint">optional; kleinste Bestell- bzw. Fertigungsmenge</span>
                      </label>
                      <input id="it-minlot" value={form.min_lot} inputMode="decimal" onChange={(e) => set({ min_lot: e.target.value })} />
                      <label htmlFor="it-rounding">
                        Rundungswert <span className="field-hint">optional; Vorschläge auf ein Vielfaches aufrunden (z. B. 30 kg)</span>
                      </label>
                      <input id="it-rounding" value={form.lot_rounding} inputMode="decimal" onChange={(e) => set({ lot_rounding: e.target.value })} />
                    </fieldset>
                    {(form.item_type === "semi_finished" || form.item_type === "manufactured") && (
                      <fieldset disabled={!editable}>
                        <legend>Fertigung</legend>
                        <label htmlFor="it-kind">
                          Fertigungsstufe <span className="field-hint">„Röstung“: Rückmeldung als Röstmeldung mit Einbrand</span>
                        </label>
                        <select id="it-kind" value={form.production_kind} onChange={(e) => set({ production_kind: e.target.value as ProductionKind })}>
                          {(Object.keys(PRODUCTION_KIND_LABELS) as ProductionKind[]).map((k) => (
                            <option key={k} value={k}>
                              {PRODUCTION_KIND_LABELS[k]}
                            </option>
                          ))}
                        </select>
                        {form.production_kind === "roasting" && (
                          <>
                            <label htmlFor="it-roast">
                              Richtwert Einbrand (%) <span className="field-hint">optional, z. B. 16; Abweichung nur als Warnung</span>
                            </label>
                            <input id="it-roast" value={form.roast_loss_target} inputMode="decimal" onChange={(e) => set({ roast_loss_target: e.target.value })} />
                            <label htmlFor="it-roast-tol">
                              Toleranz (± Prozentpunkte) <span className="field-hint">leer = 3</span>
                            </label>
                            <input id="it-roast-tol" value={form.roast_loss_tolerance} inputMode="decimal" onChange={(e) => set({ roast_loss_tolerance: e.target.value })} />
                          </>
                        )}
                      </fieldset>
                    )}
                    <fieldset disabled={!editable}>
                      <legend>Chargen</legend>
                      <label className="checkbox" htmlFor="it-lot">
                        <input id="it-lot" type="checkbox" checked={form.lot_managed} onChange={(e) => set({ lot_managed: e.target.checked })} />
                        Chargenpflichtig (z. B. Rohkaffee, Röstkaffee)
                      </label>
                      <p className="field-hint">Nur änderbar, solange der Artikel keinen Bestand hat. Jede Buchung braucht dann eine Charge.</p>
                      {form.lot_managed && (
                        <div className="form-grid batch-fields">
                          <label htmlFor="it-btype">Chargenart</label>
                          <select id="it-btype" value={form.batch_type_id} onChange={(e) => set({ batch_type_id: e.target.value })}>
                            <option value="">nach Artikelart vorbelegen</option>
                            {batchTypes
                              .filter((t) => t.is_active || t.id === form.batch_type_id)
                              .map((t) => (
                                <option key={t.id} value={t.id}>
                                  {t.name} ({t.prefix})
                                </option>
                              ))}
                          </select>
                          <label htmlFor="it-bnum">Chargennummer</label>
                          <select id="it-bnum" value={form.batch_numbering} onChange={(e) => set({ batch_numbering: e.target.value as Form["batch_numbering"] })}>
                            <option value="auto">automatisch (Präfix-JJJJMMTT-0001)</option>
                            <option value="manual">von Hand</option>
                          </select>
                          <label htmlFor="it-pick">Entnahmestrategie</label>
                          <select id="it-pick" value={form.pick_strategy} onChange={(e) => set({ pick_strategy: e.target.value as Form["pick_strategy"] })}>
                            <option value="fifo">FIFO – älteste Charge zuerst</option>
                            <option value="fefo">FEFO – kürzestes MHD zuerst</option>
                            <option value="manual">manuell</option>
                          </select>
                          <label htmlFor="it-shelf">
                            Standardhaltbarkeit in Tagen <span className="field-hint">optional, ergibt das MHD</span>
                          </label>
                          <input id="it-shelf" inputMode="numeric" value={form.shelf_life_days} onChange={(e) => set({ shelf_life_days: e.target.value.replace(/[^0-9]/g, "") })} />
                          <label className="checkbox" htmlFor="it-mhd">
                            <input id="it-mhd" type="checkbox" checked={form.best_before_required} onChange={(e) => set({ best_before_required: e.target.checked })} />
                            Mindesthaltbarkeitsdatum erforderlich
                          </label>
                        </div>
                      )}
                    </fieldset>
                  </>
                )}
              </div>
              {missing && (
                <p className="error" role="alert">
                  Artikelnummer, Bezeichnung 1, bei einer Beistellung der Kunde (Reiter Stammdaten) und Einheit (Reiter Einheit und Verpackung) sind Pflicht.
                </p>
              )}
              <div className="partner-save">
                {editable && (
                  <button type="submit" className="primary" disabled={save.busy}>
                    {item ? "Speichern" : "Artikel anlegen"}
                  </button>
                )}
                {editable && dirty && !save.busy && <span className="muted">Ungespeicherte Änderungen</span>}
              </div>
            </form>
          )}
          {tab === "photos" &&
            (!item ? (
              <p className="muted">Legen Sie den Artikel zuerst an – danach können Sie hier Fotos hochladen.</p>
            ) : (
              <ItemPhotos item={item} editable={editable} onMainChange={(photo_id) => setItem({ ...item, photo_id })} />
            ))}
          {tab === "purchase" &&
            (!item ? (
              <p className="muted">Legen Sie den Artikel zuerst an – danach können Sie hier Lieferanten und Preisstaffeln erfassen.</p>
            ) : item.item_type !== "purchased" ? (
              <p className="muted">Lieferanten gibt es nur bei Einkaufsteilen. Stellen Sie dazu im Reiter Stammdaten die Artikelart „Einkaufsteil“ ein und speichern Sie.</p>
            ) : (
              <ItemSuppliers me={me} item={item} />
            ))}
          {tab === "prices" &&
            (!item || item.prices === null ? (
              <p className="muted">Legen Sie den Artikel zuerst an – danach können Sie hier Preise erfassen.</p>
            ) : item.item_type === "supplied" ? (
              <p className="muted">
                Eine Beistellung gehört dem Kunden und hat keine Preise. Den Preis für Material und Lohnarbeit bekommt der gefertigte
                Artikel, der verkauft wird.
              </p>
            ) : (
              <>
                <Prices me={me} item={item} unitCode={unitCode} onChange={(prices) => setItem({ ...item, prices })} />
                <CustomerNumbers me={me} item={item} onChange={(customer_numbers) => setItem({ ...item, customer_numbers })} />
              </>
            ))}
          {(tab === "stock" || tab === "journal") && !item && (
            <p className="muted">Legen Sie den Artikel zuerst an – Bestand und Bewegungen entstehen mit den Buchungen.</p>
          )}
          {tab === "stock" && item && <ItemStock item={item} />}
          {tab === "journal" && item && <Journal itemId={item.id} />}
          {!["main", "units"].includes(tab) && dirty && (
            <p className="partner-unsaved" role="status">
              Änderungen in den Reitern Stammdaten und Einheit und Verpackung sind noch nicht gespeichert.
            </p>
          )}
        </div>
        {(tab === "main" || tab === "units") && save.feedback}
        {organicHint && (
          <p className="warning" role="status">
            {organicHint}
          </p>
        )}
      </Section>
    </>
  );
}

// ------------------------------------------------------------------- Bestand

function ItemStock({ item }: { item: ItemDetail }) {
  const [rows, setRows] = useState<BinStock[] | null>(null);
  useEffect(() => {
    api<BinStock[]>(`${ERP}/stock/items/${item.id}`).then(setRows).catch(() => setRows([]));
  }, [item.id]);
  const total = rows?.reduce((sum, r) => sum + Number(r.quantity), 0) ?? 0;
  return (
    <Section id="erp-item-stock" title="Bestand">
      {rows?.length === 0 ? (
        <p className="muted">Kein Bestand in Ihren Lagern.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Lager</th>
                <th scope="col">Lagerplatz</th>
                <th scope="col" className="num">
                  Menge
                </th>
              </tr>
            </thead>
            <tbody>
              {rows?.map((r) => (
                <tr key={r.bin_id} className={r.kind === "quarantine" || r.kind === "scrap" ? "row-muted" : ""}>
                  <td>
                    {r.warehouse}
                    {(r.kind === "quarantine" || r.kind === "scrap") && <span className="muted"> · nicht verfügbar</span>}
                  </td>
                  <td>{r.bin}</td>
                  <td className="num">
                    {fmtNum(r.quantity)} {item.unit}
                  </td>
                </tr>
              ))}
              {rows && rows.length > 1 && (
                <tr>
                  <th scope="row" colSpan={2}>
                    Summe
                  </th>
                  <td className="num">
                    <strong>
                      {fmtNum(String(total))} {item.unit}
                    </strong>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------- Preise

type PriceForm = {
  kind: "sale" | "purchase";
  tax_mode: "net" | "gross";
  price_group_id: string;
  partner_id: string;
  price: string;
  per_quantity: string;
  min_quantity: string;
  valid_from: string;
  valid_until: string;
  supplier_item_number: string;
  currency: string;
  /** Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84) – nur Verkauf */
  contra_account: string;
  cost_center: string;
};

type Fibu = { contra_account: string; cost_center: string };

/** Gegenkonto und Kostenstelle eines Verkaufspreises (0.3.2, Nr. 84); seit 0.8.0 Auswahl aus Sachkonten und Arbeitsgruppen (Nr. 89). */
function FibuFields({ idPrefix, value, onChange }: { idPrefix: string; value: Fibu; onChange: (next: Fibu) => void }) {
  const lists = useFibuLists();
  return (
    <>
      <label htmlFor={`${idPrefix}-account`}>
        Gegenkonto <span className="field-hint">optional, Erlöskonto aus den Sachkonten</span>
      </label>
      <FibuSelect kind="contra" id={`${idPrefix}-account`} lists={lists} value={value.contra_account} onChange={(v) => onChange({ ...value, contra_account: v })} />
      <label htmlFor={`${idPrefix}-cost`}>
        Kostenstelle <span className="field-hint">optional, aus den Arbeitsgruppen</span>
      </label>
      <FibuSelect kind="cost" id={`${idPrefix}-cost`} lists={lists} value={value.cost_center} onChange={(v) => onChange({ ...value, cost_center: v })} />
    </>
  );
}

const fibuBody = (f: Fibu) => ({ contra_account: f.contra_account.trim() || null, cost_center: f.cost_center.trim() || null });

function FibuCell({ p }: { p: Price }) {
  if (!p.contra_account && !p.cost_center) return <>–</>;
  return (
    <>
      {p.contra_account && <div>Konto {p.contra_account}</div>}
      {p.cost_center && <div>KSt {p.cost_center}</div>}
    </>
  );
}

const today = () => new Date().toISOString().slice(0, 10);

function Prices({
  me,
  item,
  unitCode,
  onChange,
}: {
  me: Me;
  item: ItemDetail;
  unitCode: string;
  onChange: (prices: Price[]) => void;
}) {
  const editable = can(me, "erp.prices.edit");
  const [groups, setGroups] = useState<CatalogEntry[]>([]);
  const [partners, setPartners] = useState<Partner[]>([]);
  const defaultKind = item.item_type === "purchased" || item.item_type === "consumable" ? "purchase" : "sale";
  const blank: PriceForm = {
    kind: defaultKind,
    tax_mode: "net",
    price_group_id: "",
    partner_id: "",
    price: "",
    per_quantity: "1",
    min_quantity: "",
    valid_from: today(),
    valid_until: "",
    supplier_item_number: "",
    currency: "EUR",
    contra_account: "",
    cost_center: "",
  };
  const [form, setForm] = useState<PriceForm>(blank);
  const [share, setShare] = useState<ShareInput>(NO_SHARE);
  // Anteile eines vorhandenen Verkaufspreises zuordnen (Nr. 65)
  const [editing, setEditing] = useState<{ id: string; share: ShareInput; fibu: Fibu } | null>(null);
  const add = useSubmit();
  const remove = useSubmit();
  const assign = useSubmit();

  useEffect(() => {
    if (!editable) return;
    api<CatalogEntry[]>(`${ERP}/price-groups`)
      .then((list) => setGroups(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<Partner[]>(`${ERP}/partners`)
      .then((list) => setPartners(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, [editable]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void add.run(async () => {
      const opt = (v: string) => (v.trim() === "" ? null : v.trim());
      const prices = await api<Price[]>(`${ERP}/items/${item.id}/prices`, {
        method: "POST",
        body: {
          kind: form.kind,
          price_group_id: opt(form.price_group_id),
          partner_id: opt(form.partner_id),
          price: toNum(form.price),
          currency: form.currency.trim().toUpperCase() || "EUR",
          tax_mode: form.tax_mode,
          per_quantity: toNum(form.per_quantity) ?? "1",
          min_quantity: toNum(form.min_quantity),
          valid_from: form.valid_from,
          valid_until: opt(form.valid_until),
          supplier_item_number: opt(form.supplier_item_number),
          ...(form.kind === "sale" ? { ...shareBody(share), ...fibuBody(form) } : {}),
        },
      });
      onChange(prices);
      setForm({ ...blank, kind: form.kind, tax_mode: form.tax_mode, currency: form.currency });
      setShare(NO_SHARE);
    }, "Preis gespeichert.");
  };

  const saveShares = (p: Price, input: ShareInput, fibu: Fibu) =>
    void assign.run(async () => {
      const prices = await api<Price[]>(`${ERP}/prices/${p.id}`, {
        method: "PUT",
        body: {
          kind: p.kind,
          price_group_id: p.price_group_id,
          partner_id: p.partner_id,
          price: p.price,
          currency: p.currency,
          tax_mode: p.tax_mode,
          per_quantity: p.per_quantity,
          min_quantity: p.min_quantity,
          valid_from: p.valid_from,
          valid_until: p.valid_until,
          supplier_item_number: p.supplier_item_number,
          note: p.note,
          ...shareBody(input),
          ...fibuBody(fibu),
        },
      });
      onChange(prices);
      setEditing(null);
    }, "Anteile und Fibu-Angaben gespeichert.");

  const rows = (kind: "sale" | "purchase") => (item.prices ?? []).filter((p) => p.kind === kind);
  const table = (kind: "sale" | "purchase", title: string) => (
    <>
      <h3>{title}</h3>
      {rows(kind).length === 0 ? (
        <p className="muted">Noch keine {kind === "sale" ? "Verkaufspreise" : "Einkaufspreise"}.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">{kind === "sale" ? "Preisgruppe / Kunde" : "Lieferant"}</th>
                <th scope="col">Preis</th>
                <th scope="col">je</th>
                <th scope="col">ab Menge</th>
                <th scope="col">gültig</th>
                {kind === "purchase" && <th scope="col">Lief.-Art.-Nr.</th>}
                {kind === "sale" && <th scope="col">Material / Lohn</th>}
                {kind === "sale" && <th scope="col">Fibu</th>}
                {editable && (
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows(kind).map((p) => (
                <Fragment key={p.id}>
                <tr className={p.current ? "" : "row-muted"}>
                  <td>{[p.price_group, p.partner].filter(Boolean).join(" · ") || "Standard"}</td>
                  <td>
                    {fmtMoney(p.price, p.currency)} <span className="muted">{p.tax_mode === "gross" ? "brutto" : "netto"}</span>
                  </td>
                  <td>
                    {fmtNum(p.per_quantity)} {unitCode}
                  </td>
                  <td>{p.min_quantity ? `${fmtNum(p.min_quantity)} ${unitCode}` : "–"}</td>
                  <td>
                    {formatDate(p.valid_from)} – {p.valid_until ? formatDate(p.valid_until) : "offen"}
                    {p.current && <span className="badge badge--ok"> aktuell</span>}
                  </td>
                  {kind === "purchase" && <td>{p.supplier_item_number ?? "–"}</td>}
                  {kind === "sale" && (
                    <td>
                      <ShareCell p={p} />
                    </td>
                  )}
                  {kind === "sale" && (
                    <td>
                      <FibuCell p={p} />
                    </td>
                  )}
                  {editable && (
                    <td>
                      <div className="button-row">
                      {kind === "sale" && (
                        <button
                          type="button"
                          className="small"
                          aria-expanded={editing?.id === p.id}
                          onClick={() =>
                            setEditing(
                              editing?.id === p.id
                                ? null
                                : { id: p.id, share: shareFromPrice(p), fibu: { contra_account: p.contra_account ?? "", cost_center: p.cost_center ?? "" } },
                            )
                          }
                        >
                          Anteile / Fibu
                        </button>
                      )}
                      <button
                        type="button"
                        className="small"
                        disabled={remove.busy}
                        onClick={() => {
                          if (!window.confirm("Diesen Preis löschen?")) return;
                          void remove.run(async () => onChange(await api<Price[]>(`${ERP}/prices/${p.id}`, { method: "DELETE" })), "Preis gelöscht.");
                        }}
                      >
                        Löschen
                      </button>
                      </div>
                    </td>
                  )}
                </tr>
                {editing?.id === p.id && (
                  <tr>
                    <td colSpan={8}>
                      <form
                        className="form-grid"
                        onSubmit={(e) => {
                          e.preventDefault();
                          saveShares(p, editing.share, editing.fibu);
                        }}
                      >
                        <ShareFields
                          idPrefix={`ps-${p.id}`}
                          price={numInput(p.price)}
                          value={editing.share}
                          onChange={(next) => setEditing({ ...editing, share: next })}
                        />
                        <FibuFields idPrefix={`pf-${p.id}`} value={editing.fibu} onChange={(next) => setEditing({ ...editing, fibu: next })} />
                        <div className="button-row">
                          <button type="submit" className="primary" disabled={assign.busy}>
                            Anteile und Fibu speichern
                          </button>
                          <button type="button" onClick={() => setEditing(null)}>
                            Abbrechen
                          </button>
                        </div>
                      </form>
                    </td>
                  </tr>
                )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );

  const partnerChoices = partners.filter((p) => (form.kind === "purchase" ? p.is_supplier : p.is_customer));
  return (
    <Section id="erp-prices" title="Preise">
      <p className="muted">
        Verkaufspreise je Preisgruppe (z. B. Kundenpreis, interner Preis) oder je Kunde; Einkaufspreise je Lieferant. Einkaufspreise mit
        „Ab Menge“ sind Staffeln: Die Bestellung nimmt die am Bestelldatum gültige Staffel mit der höchsten erreichten Mindestmenge.
        Verkaufspreise können Material- und Lohnanteil tragen (in % und absolut, je Preiszeile) – für den späteren Ausweis des
        Lohnanteils auf der Rechnung – sowie Gegenkonto und Kostenstelle für den Export der Rechnungen an die Fibu. Ein Preis ohne
        Preisgruppe und Kunde gilt für alle Kunden; ein Preis in der Standard-Preisgruppe gilt für Kunden ohne eigene Preisgruppe.
        Sichtbar für Lagerleitung, Auftragsbearbeitung und ERP-Administration.
      </p>
      {table("sale", "Verkaufspreise")}
      {table("purchase", "Einkaufspreise")}
      {remove.feedback}
      {assign.feedback}
      {editable && (
        <>
          <h3>Preis hinzufügen</h3>
          <form className="form-grid" onSubmit={submit}>
            <fieldset>
              <legend>Preisart</legend>
              {(["sale", "purchase"] as const).map((k) => (
                <label key={k} className="checkbox" htmlFor={`pr-kind-${k}`}>
                  <input
                    id={`pr-kind-${k}`}
                    type="radio"
                    name="pr-kind"
                    checked={form.kind === k}
                    onChange={() => setForm({ ...form, kind: k, price_group_id: "", partner_id: "" })}
                  />
                  {k === "sale" ? "Verkauf" : "Einkauf"}
                </label>
              ))}
            </fieldset>
            <label htmlFor="pr-group">
              Preisgruppe{" "}
              <span className="field-hint">
                {form.kind === "sale" ? "optional – „keine“ gilt für alle Kunden, eine Gruppe nur für ihre Kunden" : "optional"}
              </span>
            </label>
            <select id="pr-group" value={form.price_group_id} onChange={(e) => setForm({ ...form, price_group_id: e.target.value })}>
              <option value="">– keine –</option>
              {groups
                .filter((g) => g.is_active && g.kind === form.kind)
                .map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                    {g.is_default ? " (Standard: auch für Kunden ohne Preisgruppe)" : ""}
                  </option>
                ))}
            </select>
            <label htmlFor="pr-partner">
              {form.kind === "purchase" ? "Lieferant" : "Kunde"} <span className="field-hint">optional</span>
            </label>
            <select id="pr-partner" value={form.partner_id} onChange={(e) => setForm({ ...form, partner_id: e.target.value })}>
              <option value="">– keiner –</option>
              {partnerChoices.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.partner_number} {p.name}
                </option>
              ))}
            </select>
            <label htmlFor="pr-price">Preis</label>
            <input id="pr-price" value={form.price} inputMode="decimal" required onChange={(e) => setForm({ ...form, price: e.target.value })} />
            <label htmlFor="pr-currency">
              Währung <span className="field-hint">ISO-Kürzel, z. B. EUR</span>
            </label>
            <input
              id="pr-currency"
              value={form.currency}
              maxLength={3}
              pattern="[A-Za-z]{3}"
              required
              onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })}
            />
            <fieldset className="segmented">
              <legend>Preis ist</legend>
              {(["net", "gross"] as const).map((m) => (
                <label key={m} className="checkbox" htmlFor={`pr-tax-${m}`}>
                  <input id={`pr-tax-${m}`} type="radio" name="pr-tax" checked={form.tax_mode === m} onChange={() => setForm({ ...form, tax_mode: m })} />
                  {m === "net" ? "netto" : "brutto"}
                </label>
              ))}
            </fieldset>
            <label htmlFor="pr-per">
              Preiseinheit <span className="field-hint">Preis gilt je {unitCode ? `… ${unitCode}` : "Menge"}</span>
            </label>
            <input id="pr-per" value={form.per_quantity} inputMode="decimal" required onChange={(e) => setForm({ ...form, per_quantity: e.target.value })} />
            <label htmlFor="pr-min">
              Ab Menge <span className="field-hint">optional, für Staffelpreise</span>
            </label>
            <input id="pr-min" value={form.min_quantity} inputMode="decimal" onChange={(e) => setForm({ ...form, min_quantity: e.target.value })} />
            <label htmlFor="pr-from">Gültig ab</label>
            <input id="pr-from" type="date" value={form.valid_from} required onChange={(e) => setForm({ ...form, valid_from: e.target.value })} />
            <label htmlFor="pr-until">
              Gültig bis <span className="field-hint">optional</span>
            </label>
            <input id="pr-until" type="date" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} />
            {form.kind === "sale" && <ShareFields idPrefix="pr" price={form.price} value={share} onChange={setShare} />}
            {form.kind === "sale" && <FibuFields idPrefix="pr" value={form} onChange={(next) => setForm({ ...form, ...next })} />}
            {form.kind === "purchase" && (
              <>
                <label htmlFor="pr-supnr">
                  Artikelnummer des Lieferanten <span className="field-hint">optional</span>
                </label>
                <input id="pr-supnr" value={form.supplier_item_number} maxLength={50} onChange={(e) => setForm({ ...form, supplier_item_number: e.target.value })} />
              </>
            )}
            <div>
              <button type="submit" className="primary" disabled={add.busy}>
                Preis speichern
              </button>
            </div>
          </form>
          {add.feedback}
        </>
      )}
    </Section>
  );
}
