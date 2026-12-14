import { useEffect, useState, type ComponentType, type KeyboardEvent } from "react";
import { api, type Me } from "../api";
import { IconLogout, IconSidebar } from "./Icons";
import { LegalLinks } from "./Imprint";

export type NavItem = {
  id: string;
  label: string;
  /** Nur sichtbar mit einer dieser Rollen … */
  roles?: string[];
  /** … oder mit einem dieser Rechte. Beides leer = für alle angemeldeten Benutzer. */
  perms?: string[];
  /**
   * Unterpunkte. Auf oberster Ebene ein Modul (VAMIREO.erp, VAMIREO.sys),
   * das über die Reiter oben gewählt wird; innerhalb eines Moduls eine aufklappbare Gruppe.
   */
  children?: NavItem[];
  /** Nur Module: Kurzname auf dem Reiter, z. B. "erp"; zugleich Farbschema der Leiste. */
  short?: string;
  /** Piktogramm vor dem Menüpunkt (dekorativ). */
  icon?: ComponentType<{ size?: number }>;
  /** Externer Verweis (z. B. Handbuch als PDF) – öffnet in einem neuen Tab. */
  href?: string;
};

/** Link zu einer anderen VAMIREO-Anwendung (Sys → Einstellungen, TA-Q01–Q04). */
export type AppLink = { name: string; url: string };

/**
 * Feste Navigationsfarbe von VAMIREO.erp für alle Reiter (TA-F01): Die Mitarbeitenden erkennen
 * die Anwendung an der Farbe. Werte und Kontraste: styles.css und docs/ARCHITEKTUR.md.
 */
export const NAV_THEME = "erp";

type Props = {
  me: Me;
  items: NavItem[];
  active: string;
  open: boolean;
  /** Eingeklappt (nur Symbole) – gilt nur in der Desktop-Ansicht. */
  collapsed?: boolean;
  onToggleCollapsed?: () => void;
  onNavigate: (id: string) => void;
  onLogout: () => void;
};

const STORAGE_KEY = "vamireo.nav.open-groups";

function visible(item: NavItem, me: Me): boolean {
  if (!item.roles && !item.perms) return true;
  return (
    (item.roles?.some((r) => me.roles.includes(r)) ?? false) ||
    (item.perms?.some((k) => me.permissions.includes(k)) ?? false)
  );
}

/** Sichtbare Unterpunkte; Gruppen ohne sichtbare Einträge entfallen. */
function visibleChildren(item: NavItem, me: Me): NavItem[] {
  return (item.children ?? [])
    .filter((c) => visible(c, me))
    .map((c) => (c.children ? { ...c, children: visibleChildren(c, me) } : c))
    .filter((c) => !c.children || c.children.length > 0);
}

function loadOpenGroups(): string[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/** Vertikale Hauptnavigation links, gegliedert nach VAMIREO-Modulen und aufklappbaren Gruppen. */
export function Sidebar({
  me,
  items,
  active,
  open,
  collapsed = false,
  onToggleCollapsed,
  onNavigate,
  onLogout,
}: Props) {
  const [openGroups, setOpenGroups] = useState<string[]>(loadOpenGroups);
  /** Über die Reiter gewähltes Modul; ohne Wahl das Modul der aktuellen Seite. */
  const [chosen, setChosen] = useState<string | null>(null);
  const [apps, setApps] = useState<AppLink[]>([]);

  // Nur Einträge mit Adresse liefert der Server (TA-Q03); ohne Verbindung einfach keine Links.
  useEffect(() => {
    api<{ apps: AppLink[] }>("/settings/apps")
      .then((r) => setApps(r.apps))
      .catch(() => setApps([]));
  }, []);

  // Die Gruppe mit der aktuellen Seite ist immer aufgeklappt.
  useEffect(() => {
    const group = items
      .flatMap((s) => s.children ?? [])
      .find((g) => g.children?.some((c) => c.id === active));
    if (group && !openGroups.includes(group.id)) setOpenGroups((prev) => [...prev, group.id]);
  }, [active, items, openGroups]);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(openGroups));
    } catch {
      // Speicher nicht verfügbar – Auswahl gilt dann nur bis zum Neuladen.
    }
  }, [openGroups]);

  const toggle = (id: string) =>
    setOpenGroups((prev) => (prev.includes(id) ? prev.filter((g) => g !== id) : [...prev, id]));

  /** Eingeklappt zeigt die Desktop-Ansicht nur Symbole; mobil ist das Menü immer vollständig. */
  const iconsOnly = () =>
    collapsed &&
    (typeof window.matchMedia !== "function" || window.matchMedia("(min-width: 901px)").matches);

  const onGroupClick = (id: string) => {
    if (iconsOnly()) {
      // Symbol einer Gruppe angeklickt: Menü ausklappen und die Gruppe öffnen
      onToggleCollapsed?.();
      setOpenGroups((prev) => (prev.includes(id) ? prev : [...prev, id]));
      return;
    }
    toggle(id);
  };

  const icon = (item: NavItem) => {
    const Icon = item.icon;
    return Icon ? (
      <span className="side-icon">
        <Icon size={20} />
      </span>
    ) : null;
  };

  const link = (item: NavItem) =>
    item.href ? (
      <a
        className={`side-link${item.icon ? " side-link--icon" : ""}`}
        href={item.href}
        target="_blank"
        rel="noopener"
        title={collapsed ? item.label : undefined}
      >
        {icon(item)}
        <span className="side-label">{item.label}</span>
        <span className="sr-only"> (öffnet in neuem Tab)</span>
      </a>
    ) : (
    <button
      type="button"
      className={`side-link${item.icon ? " side-link--icon" : ""}`}
      aria-current={active === item.id ? "page" : undefined}
      title={collapsed ? item.label : undefined}
      onClick={() => onNavigate(item.id)}
    >
      {icon(item)}
      <span className="side-label">{item.label}</span>
    </button>
  );

  const group = (item: NavItem) => {
    const expanded = openGroups.includes(item.id);
    const listId = `nav-group-${item.id}`;
    const containsActive = item.children?.some((c) => c.id === active);
    return (
      <>
        <button
          type="button"
          className={`side-group${containsActive ? " side-group--active" : ""}`}
          aria-expanded={expanded}
          aria-controls={listId}
          title={collapsed ? item.label : undefined}
          onClick={() => onGroupClick(item.id)}
        >
          {icon(item)}
          <span className="side-label">{item.label}</span>
          <span className="side-chevron" aria-hidden="true" />
        </button>
        <ul id={listId} className="side-list side-sublist" hidden={!expanded}>
          {item.children?.map((c) => (
            <li key={c.id}>{link(c)}</li>
          ))}
        </ul>
      </>
    );
  };

  const modules = items
    .filter((i) => i.children && visible(i, me))
    .map((m) => ({ ...m, children: visibleChildren(m, me) }))
    .filter((m) => m.children.length > 0);
  const containing = modules.find((m) =>
    m.children.some((c) => c.id === active || c.children?.some((g) => g.id === active)),
  );
  const shownId =
    modules.find((m) => m.id === chosen)?.id ?? containing?.id ?? modules[0]?.id ?? "";
  const shown = modules.find((m) => m.id === shownId);

  // Navigiert man in ein anderes Modul (z. B. über die Glocke), folgt die Reiterwahl.
  useEffect(() => {
    if (containing) setChosen(containing.id);
  }, [containing?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Pfeiltasten wechseln zwischen den Reitern (WAI-ARIA Tabs). */
  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = modules[(index + step + modules.length) % modules.length];
    setChosen(next.id);
    document.getElementById(`nav-tab-${next.id}`)?.focus();
  };

  return (
    <nav
      id="sidebar"
      className={`sidebar sidebar--${NAV_THEME}${open ? " sidebar--open" : ""}${collapsed ? " sidebar--collapsed" : ""}`}
      aria-label="Hauptnavigation"
    >
      <div className="side-sections">
        {modules.length > 0 && (
          <div className="side-tabs" role="tablist" aria-label="Modul" aria-orientation={collapsed ? "vertical" : "horizontal"}>
            {modules.map((m, index) => {
              const Icon = m.icon;
              const selected = m.id === shownId;
              return (
                <button
                  key={m.id}
                  id={`nav-tab-${m.id}`}
                  type="button"
                  role="tab"
                  className={`side-tab side-tab--${m.short ?? m.id}`}
                  aria-selected={selected}
                  aria-controls="nav-panel"
                  tabIndex={selected ? 0 : -1}
                  title={m.label}
                  onClick={() => setChosen(m.id)}
                  onKeyDown={(e) => onTabKey(e, index)}
                >
                  {Icon && <Icon size={22} />}
                  <span className="side-tab-label">{m.short ?? m.label}</span>
                </button>
              );
            })}
          </div>
        )}
        {shown && (
          <section
            id="nav-panel"
            role="tabpanel"
            className="side-section"
            aria-labelledby={`nav-tab-${shown.id}`}
          >
            <h2 className="side-heading side-module-name">
              {shown.short ? (
                <>
                  VAMIREO<span className="side-module-suffix">.{shown.short}</span>
                </>
              ) : (
                shown.label
              )}
            </h2>
            <ul className="side-list">
              {shown.children.map((c) => (
                <li key={c.id}>{c.children ? group(c) : link(c)}</li>
              ))}
            </ul>
          </section>
        )}
        {items
          .filter((i) => !i.children && visible(i, me))
          .map((item) => (
            <div key={item.id}>{link(item)}</div>
          ))}
      </div>
      <div className="side-footer">
        {apps.length > 0 && (
          <div className="side-apps">
            <h2 className="side-apps-title" id="side-apps-title">
              VAMIREO-Anwendungen
            </h2>
            <ul className="side-list" aria-labelledby="side-apps-title">
              {apps.map((a) => (
                <li key={a.name}>
                  {/* Neuer Tab, ohne Anmeldedaten oder Kennungen (TA-Q04) */}
                  <a
                    className="side-link side-link--icon side-app"
                    href={a.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={collapsed ? a.name : undefined}
                  >
                    <span className="side-app-mark" aria-hidden="true">
                      {a.name.replace(/^VAMIREO\./i, "").slice(0, 1).toUpperCase()}
                    </span>
                    <span className="side-label">{a.name}</span>
                    <span className="sr-only"> (öffnet in neuem Tab)</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
        {onToggleCollapsed && (
          <button
            type="button"
            className="side-collapse"
            aria-pressed={collapsed}
            aria-label={collapsed ? "Menü ausklappen" : "Menü einklappen"}
            title={collapsed ? "Menü ausklappen" : "Menü einklappen"}
            onClick={onToggleCollapsed}
          >
            <span className="side-icon">
              <IconSidebar size={20} />
            </span>
            <span className="side-label">Menü einklappen</span>
          </button>
        )}
        <span className="side-user" title={me.username}>
          {me.display_name}
        </span>
        <button
          type="button"
          className="side-link side-link--icon"
          title={collapsed ? "Abmelden" : undefined}
          onClick={onLogout}
        >
          <span className="side-icon">
            <IconLogout size={20} />
          </span>
          <span className="side-label">Abmelden</span>
        </button>
        <LegalLinks newTab withHandbook className="side-imprint legal-links" />
      </div>
    </nav>
  );
}
