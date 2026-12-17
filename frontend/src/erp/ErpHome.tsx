import { useEffect, useState } from "react";
import { api, can, type Me } from "../api";
import { Section } from "../components/admin/common";
import { IconArrows, IconBox, IconCart, IconChecklist, IconDocs, IconJournal, IconShelves, IconTruck, IconUpload, IconWarehouse } from "../components/Icons";
import { ERP, fmtNum, WAREHOUSE_KINDS, type ErpDashboard } from "./types";

export type ErpPage =
  | "home"
  | "items"
  | "boms"
  | "stock"
  | "book"
  | "journal"
  | "inventory"
  | "inventory-settings"
  | "partners"
  | "warehouses"
  | "catalogs"
  | "assignments"
  | "import"
  | "proposals"
  | "orders"
  | "receipts"
  | "purchase-settings"
  | "quotes"
  | "sales-orders"
  | "deliveries"
  | "returns"
  | "invoices"
  | "batches"
  | "production"
  | "production-proposals"
  | "roasting-log"
  | "roasters"
  | "work-groups"
  | "company"
  | "forms"
  | "texts"
  | "fibu"
  | "mail-texts";

function longDate(): string {
  return new Date().toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
}

/** Übersicht von VAMIREO.erp (UI-ERP-002) – zeigt nur, was die Person sehen darf. */
export function ErpHome({ me, onOpen }: { me: Me; onOpen: (page: ErpPage, extra?: string) => void }) {
  const [data, setData] = useState<ErpDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<ErpDashboard>(`${ERP}/dashboard`)
      .then(setData)
      .catch(() => setError("Die Übersicht konnte nicht geladen werden."));
  }, []);

  const stat = (label: string, value: number | null | undefined, page: ErpPage, cls: string, extra?: string) =>
    value === null ? null : (
      <button type="button" className={`dash-stat ${cls}`} onClick={() => onOpen(page, extra)}>
        <span className="dash-stat-icon" aria-hidden="true">
          {page === "warehouses" ? <IconWarehouse size={24} /> : page === "stock" ? <IconShelves size={24} /> : page === "journal" ? <IconJournal size={24} /> : <IconBox size={24} />}
        </span>
        <span className="dash-stat-num">{value ?? "–"}</span>
        <span className="dash-stat-label">{label}</span>
      </button>
    );

  return (
    <div className="dash dash--erp">
      <p className="dash-date">{longDate()}</p>
      <div className="dash-top">
        <section className="dash-hello dash-hello--erp" aria-labelledby="erp-home">
          <h2 id="erp-home">Guten Tag, {me.display_name}</h2>
          <p>VAMIREO.erp – Artikel, Lager, Einkauf, Auftragsbearbeitung und Fertigung</p>
        </section>
        {stat("unter Mindestbestand", data?.below_min_stock, "stock", "dash-stat--dates", "low")}
        {stat("Bewegungen heute", data?.movements_today, "journal", "dash-stat--tasks")}
        {stat("aktive Artikel", data?.items_active, "items", "dash-stat--clients")}
        {stat("Lager", data?.warehouses.length, "warehouses", "dash-stat--birthdays")}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <Section id="erp-actions" title="Schnellzugriff">
        <div className="quick-actions">
          {can(me, "erp.stock.post") &&
            (
              [
                ["receipt", "Einlagern", "Wareneingang, Rücklage"],
                ["issue", "Auslagern", "Verbrauch, Abgabe, Ausschuss"],
                ["transfer", "Umlagern", "zwischen Lagern und Plätzen"],
              ] as const
            ).map(([kind, title, sub]) => (
              <button key={kind} type="button" className="tile-button tile--erp" onClick={() => onOpen("book", kind)}>
                <span className="tile-icon">
                  <IconArrows />
                </span>
                <span className="tile-text">
                  <span className="tile-title">{title}</span>
                  <span className="tile-sub">{sub}</span>
                </span>
              </button>
            ))}
          {can(me, "erp.sales.quotes") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("quotes")}>
              <span className="tile-icon">
                <IconDocs />
              </span>
              <span className="tile-text">
                <span className="tile-title">Angebote</span>
                <span className="tile-sub">Angebote erstellen und ausgeben</span>
              </span>
            </button>
          )}
          {can(me, "erp.sales.orders") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("sales-orders")}>
              <span className="tile-icon">
                <IconDocs />
              </span>
              <span className="tile-text">
                <span className="tile-title">Aufträge</span>
                <span className="tile-sub">Kundenaufträge erfassen und bestätigen</span>
              </span>
            </button>
          )}
          {can(me, "erp.purchase.receive") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("receipts")}>
              <span className="tile-icon">
                <IconTruck />
              </span>
              <span className="tile-text">
                <span className="tile-title">Wareneingang</span>
                <span className="tile-sub">Lieferung zu einer Bestellung buchen</span>
              </span>
            </button>
          )}
          {can(me, "erp.purchase.read") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("proposals")}>
              <span className="tile-icon">
                <IconChecklist />
              </span>
              <span className="tile-text">
                <span className="tile-title">Bestellvorschläge</span>
                <span className="tile-sub">Bedarf prüfen und freigeben</span>
              </span>
            </button>
          )}
          {can(me, "erp.purchase.read") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("orders")}>
              <span className="tile-icon">
                <IconCart />
              </span>
              <span className="tile-text">
                <span className="tile-title">Bestellungen</span>
                <span className="tile-sub">PDF, E-Mail, Liefertermine</span>
              </span>
            </button>
          )}
          <button type="button" className="tile-button tile--erp" onClick={() => onOpen("items")}>
            <span className="tile-icon">
              <IconBox />
            </span>
            <span className="tile-text">
              <span className="tile-title">Artikel suchen</span>
              <span className="tile-sub">Nummer, Bezeichnung oder Barcode</span>
            </span>
          </button>
          {can(me, "erp.items.edit") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("items", "new")}>
              <span className="tile-icon">
                <IconBox />
              </span>
              <span className="tile-text">
                <span className="tile-title">Neuer Artikel</span>
                <span className="tile-sub">Stammdaten und Preise</span>
              </span>
            </button>
          )}
          {can(me, "erp.items.csv") && (
            <button type="button" className="tile-button tile--erp" onClick={() => onOpen("import")}>
              <span className="tile-icon">
                <IconUpload />
              </span>
              <span className="tile-text">
                <span className="tile-title">CSV-Import</span>
                <span className="tile-sub">Artikel, Preise, Partner übernehmen</span>
              </span>
            </button>
          )}
          <button type="button" className="tile-button tile--erp" onClick={() => onOpen("warehouses")}>
            <span className="tile-icon">
              <IconWarehouse />
            </span>
            <span className="tile-text">
              <span className="tile-title">Lager</span>
              <span className="tile-sub">Standorte und Lagerplätze</span>
            </span>
          </button>
        </div>
      </Section>

      <div className="dash-grid">
        <Section id="erp-my-warehouses" title="Meine Lager">
          {data && data.warehouses.length === 0 && (
            <p className="muted">
              Ihnen ist noch kein Lager zugeordnet. Die ERP-Administration ordnet Lager unter „Lagerzuordnung“ zu.
            </p>
          )}
          <ul className="plain-list">
            {data?.warehouses.map((w) => (
              <li key={w.id}>
                <strong>{w.code}</strong> {w.name} <span className="muted">· {WAREHOUSE_KINDS[w.kind] ?? w.kind}</span>
              </li>
            ))}
          </ul>
        </Section>
        {data?.below_min_stock !== null && data?.below_min_stock !== undefined && (
          <Section
            id="erp-low"
            title="Unter Mindestbestand"
            actions={
              data.below_min_stock > 0 ? (
                <button type="button" className="link" onClick={() => onOpen("stock", "low")}>
                  Alle anzeigen
                </button>
              ) : undefined
            }
          >
            {data.low_stock.length === 0 ? (
              <p className="muted">Alle Artikel mit Mindestbestand sind ausreichend vorhanden.</p>
            ) : (
              <ul className="plain-list">
                {data.low_stock.map((l) => (
                  <li key={l.item_id}>
                    <button type="button" className="link" onClick={() => onOpen("items", l.item_id)}>
                      {l.item_number}
                    </button>{" "}
                    {l.name1} – verfügbar {fmtNum(l.available)} von {fmtNum(l.min_stock)} {l.unit},{" "}
                    <strong>
                      es fehlen {fmtNum(l.missing)} {l.unit}
                    </strong>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}
        {data?.movements_today !== null && data?.movements_today !== undefined && (
          <Section
            id="erp-mine"
            title="Meine letzten Buchungen"
            actions={
              <button type="button" className="link" onClick={() => onOpen("journal")}>
                Alle Bewegungen
              </button>
            }
          >
            {data.my_movements.length === 0 ? (
              <p className="muted">Noch keine eigenen Buchungen.</p>
            ) : (
              <ul className="plain-list">
                {data.my_movements.map((m) => (
                  <li key={m.id}>
                    <strong>{m.doc_number}</strong> {m.type_label} · {m.summary}
                    {m.can_reverse && <span className="field-hint"> – heute noch stornierbar</span>}
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}
      </div>
    </div>
  );
}
