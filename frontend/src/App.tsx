import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  ERP_ROLES,
  hasErp,
  rememberNoAutoWindowsLogin,
  setCsrfToken,
  setUnauthorizedHandler,
  SYS_ROLES,
  type Me,
} from "./api";
import { ACCESS, Admin, type AdminTab } from "./components/Admin";
import { FirstPassword } from "./components/FirstPassword";
import { Login } from "./components/Login";
import { BrandHeader } from "./components/Brand";
import { Sidebar, type NavItem } from "./components/Sidebar";
import { Changelog, SoftwareInfo } from "./components/SoftwareInfo";
import { HandbookPage } from "./help/HandbookPage";
import { HelpLink } from "./help/HelpLink";
import type { BookKey } from "./help/docs";
import { MfaSetupPage, MfaVerifyPage } from "./components/Mfa";
import { HeaderTools } from "./components/Header";
import { ProfileView } from "./components/Profile";
import { OfflinePage } from "./pwa/ConnectionBanner";
import { ErpView } from "./erp/ErpView";
import type { ErpPage } from "./erp/ErpHome";
import {
  IconArrows,
  IconAudit,
  IconBox,
  IconBuilding,
  IconCart,
  IconDocs,
  IconFactory,
  IconGear,
  IconHome,
  IconInfo,
  IconLink,
  IconSliders,
  IconUsers,
} from "./components/Icons";

export type View =
  | { name: "erp"; page: ErpPage; extra?: string }
  | { name: "admin"; tab: AdminTab }
  | { name: "info" }
  | { name: "changelog" }
  | { name: "handbook"; book: BookKey; section?: string }
  | { name: "profile" };

/** Seiten mit breiten Tabellen nutzen die volle Breite (bis 1500 px) statt 1000 px. */
const WIDE_ADMIN: AdminTab[] = ["users", "directory", "permissions", "audit"];
const WIDE_ERP: ErpPage[] = ["home", "items", "stock", "journal", "inventory", "partners", "boms", "proposals", "orders", "receipts", "quotes", "sales-orders", "deliveries", "returns", "invoices", "batches", "production", "production-proposals", "roasting-log"];
function isWide(view: View): boolean {
  if (view.name === "admin") return WIDE_ADMIN.includes(view.tab);
  if (view.name === "erp") return WIDE_ERP.includes(view.page);
  return false;
}

/** Hauptnavigation (exportiert für Tests der Menüstruktur). */
export const NAV: NavItem[] = [
  {
    // Warenwirtschaft, Lager und Fertigung (Stand VAMIREO 0.37.5)
    id: "erp",
    label: "VAMIREO.erp",
    short: "erp",
    icon: IconBox,
    roles: ERP_ROLES,
    children: [
      { id: "erp:home", label: "Übersicht", icon: IconHome },
      {
        id: "grp-erp-master",
        label: "Stammdaten",
        icon: IconBox,
        children: [
          { id: "erp:items", label: "Artikel", perms: ["erp.items.read"] },
          { id: "erp:boms", label: "Stücklisten", perms: ["erp.bom.read"] },
          { id: "erp:partners", label: "Kunden & Lieferanten", perms: ["erp.partners.read"] },
          { id: "erp:warehouses", label: "Lager" },
          { id: "erp:batches", label: "Chargenverwaltung", perms: ["erp.batches.read"] },
        ],
      },
      {
        id: "grp-erp-stock",
        label: "Lager & Buchungen",
        icon: IconArrows,
        children: [
          { id: "erp:book", label: "Buchen", perms: ["erp.stock.post", "erp.stock.correct"] },
          { id: "erp:stock", label: "Bestände", perms: ["erp.stock.read"] },
          { id: "erp:journal", label: "Bewegungen", perms: ["erp.stock.read"] },
          { id: "erp:inventory", label: "Inventur", perms: ["erp.stock.read"] },
        ],
      },
      {
        id: "grp-erp-production",
        label: "Produktion",
        icon: IconFactory,
        children: [
          { id: "erp:production", label: "Fertigungsaufträge", perms: ["erp.production.read"] },
          { id: "erp:production-proposals", label: "Fertigungsvorschläge", perms: ["erp.production.read"] },
          { id: "erp:roasting-log", label: "Röstprotokoll", perms: ["erp.production.read"] },
        ],
      },
      {
        id: "grp-erp-purchase",
        label: "Einkauf",
        icon: IconCart,
        children: [
          { id: "erp:orders", label: "Bestellungen", perms: ["erp.purchase.read"] },
          { id: "erp:proposals", label: "Bestellvorschläge", perms: ["erp.purchase.read"] },
          { id: "erp:receipts", label: "Wareneingang", perms: ["erp.purchase.receive"] },
        ],
      },
      {
        // Kette Angebot → Auftrag → Lieferschein → Rechnung
        id: "grp-erp-sales",
        label: "Auftragsbearbeitung",
        icon: IconDocs,
        children: [
          { id: "erp:quotes", label: "Angebote", perms: ["erp.sales.read"] },
          { id: "erp:sales-orders", label: "Aufträge", perms: ["erp.sales.read"] },
          { id: "erp:deliveries", label: "Lieferscheine", perms: ["erp.delivery.read"] },
          { id: "erp:returns", label: "Retouren", perms: ["erp.returns.read"] },
          { id: "erp:invoices", label: "Rechnungen", perms: ["erp.invoices.read"] },
          { id: "erp:fibu", label: "Fibu-Export", perms: ["erp.fibu.read"] },
        ],
      },
      {
        id: "grp-erp-settings",
        label: "Einstellungen",
        icon: IconSliders,
        children: [
          { id: "erp:import", label: "CSV-Import", perms: ["erp.items.csv"] },
          { id: "erp:catalogs", label: "Einheiten & Gruppen", perms: ["erp.catalogs.manage"] },
          { id: "admin:departments", label: "Fachbereiche", ...ACCESS["departments"] },
          { id: "erp:purchase-settings", label: "Einkauf", perms: ["erp.catalogs.manage"] },
          { id: "erp:inventory-settings", label: "Inventurschwelle", perms: ["erp.catalogs.manage"] },
          { id: "erp:roasters", label: "Röster", perms: ["erp.catalogs.manage"] },
          { id: "erp:work-groups", label: "Arbeitsgruppen", perms: ["erp.workgroups.manage"] },
          { id: "erp:company", label: "Firmendaten für Belege", perms: ["erp.company.manage"] },
          { id: "erp:forms", label: "Formulare für Belege", perms: ["erp.company.manage"] },
          { id: "erp:texts", label: "Textbausteine", perms: ["erp.sales.texts"] },
          { id: "erp:mail-texts", label: "E-Mail-Texte", perms: ["erp.catalogs.manage"] },
          { id: "erp:assignments", label: "Lagerzuordnung", perms: ["erp.assignments.manage"] },
        ],
      },
    ],
  },
  {
    // Pflichtgliederung des Sys-Bereichs (TA §5.1, HL-404) – Reihenfolge und Bezeichnungen fest
    id: "sys",
    label: "sys",
    short: "sys",
    icon: IconGear,
    children: [
      {
        id: "grp-users",
        label: "Benutzer und Rechte",
        icon: IconUsers,
        children: [
          { id: "admin:users", label: "Benutzer", ...ACCESS["users"] },
          { id: "admin:permissions", label: "Rollen und Rechte", ...ACCESS["permissions"] },
        ],
      },
      {
        id: "grp-organization",
        label: "Organisation",
        icon: IconBuilding,
        children: [{ id: "admin:organization", label: "Organisation", ...ACCESS["organization"] }],
      },
      {
        id: "grp-connections",
        label: "Anbindungen",
        icon: IconLink,
        children: [
          { id: "admin:directory", label: "Verzeichnisdienst (LDAP)", ...ACCESS["directory"] },
          { id: "admin:mail", label: "E-Mail-Versand", ...ACCESS["mail"] },
        ],
      },
      {
        id: "grp-system",
        label: "System",
        icon: IconAudit,
        children: [
          { id: "admin:settings", label: "Einstellungen", ...ACCESS["settings"] },
          { id: "admin:audit", label: "Audit-Protokoll", ...ACCESS["audit"] },
        ],
      },
      {
        // Für alle Angemeldeten sichtbar (TA-S01)
        id: "grp-info",
        label: "Info",
        icon: IconInfo,
        children: [
          { id: "info", label: "Software-Info" },
          { id: "changelog", label: "Changelog" },
          { id: "handbook", label: "Benutzerhandbuch" },
          // Nur mit Sys-Rechten (TA-H09)
          { id: "admin-handbook", label: "Administrationshandbuch", roles: SYS_ROLES },
        ],
      },
    ],
  },
];

/** Wert eines Links aus einem QR-Code lesen und aus der Adresszeile entfernen. */
function paramFromUrl(name: string): string | null {
  try {
    const params = new URLSearchParams(window.location.search);
    const value = params.get(name);
    if (!value) return null;
    params.delete(name);
    const rest = params.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${rest ? `?${rest}` : ""}${window.location.hash}`);
    return value.slice(0, 60);
  } catch {
    return null;
  }
}

/** Start nach der Anmeldung: ERP-Übersicht mit fachlicher Rolle, sonst die Benutzerverwaltung. */
function startView(me: Me): View {
  if (hasErp(me)) {
    // QR-Code eines Chargenetiketts: /?charge=<Chargennummer> öffnet die Charge (CH-ETI-003)
    const charge = paramFromUrl("charge");
    if (charge) return { name: "erp", page: "batches", extra: `number:${charge}` };
    // QR-Code eines Fertigungsauftrags (Ausdruck): /?fa=<Auftragsnummer>
    const fa = paramFromUrl("fa");
    if (fa) return { name: "erp", page: "production", extra: `number:${fa}` };
    return { name: "erp", page: "home" };
  }
  if (me.roles.includes("system_admin")) return { name: "admin", tab: "users" };
  if (me.roles.includes("directory_admin")) return { name: "admin", tab: "directory" };
  return { name: "info" };
}

function navId(view: View): string {
  switch (view.name) {
    case "admin":
      return `admin:${view.tab}`;
    case "erp":
      return `erp:${view.page}`;
    case "info":
      return "info";
    case "changelog":
      return "changelog";
    case "handbook":
      return view.book === "admin" ? "admin-handbook" : "handbook";
    default:
      return ""; // Profil: eigener Knopf im Seitenkopf
  }
}

export default function App({ initialView }: { initialView?: View } = {}) {
  // undefined = wird geladen, null = nicht angemeldet
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [view, setView] = useState<View>({ name: "info" });
  const [menuOpen, setMenuOpen] = useState(false);
  // Zählt Navigationen: ein erneuter Klick auf denselben ERP-Menüpunkt führt zurück zur Liste
  const [navCount, setNavCount] = useState(0);
  // Seitenleiste eingeklappt (nur Symbole) – je Gerät gemerkt
  const [navCollapsed, setNavCollapsed] = useState(() => {
    try {
      return window.localStorage.getItem("vamireo.nav.collapsed") === "1";
    } catch {
      return false;
    }
  });
  const toggleNavCollapsed = useCallback(() => {
    setNavCollapsed((value) => {
      try {
        window.localStorage.setItem("vamireo.nav.collapsed", value ? "0" : "1");
      } catch {
        // Speicher nicht verfügbar – gilt dann nur bis zum Neuladen.
      }
      return !value;
    });
  }, []);
  const [notice, setNotice] = useState<string | null>(null);

  const applyMe = useCallback((value: Me | null) => {
    setCsrfToken(value?.csrf_token ?? null);
    setMe(value);
  }, []);

  // Neu angemeldet: auf der Startseite der Rolle beginnen
  const startFor = me ? `${me.id}|${me.roles.join(",")}` : "";
  // Aufruf über eine feste Adresse (z. B. /handbuch/administration#…): nach der Anmeldung dorthin
  const pending = useRef(initialView);
  useEffect(() => {
    if (!startFor || !me) return;
    const target = pending.current;
    pending.current = undefined;
    setView(target ?? startView(me));
  }, [startFor]); // eslint-disable-line react-hooks/exhaustive-deps

  // Beim Start den Server nicht erreicht: Seite „Keine Verbindung“ statt Anmeldemaske (TA-W02)
  const [startOffline, setStartOffline] = useState(false);
  const loadMe = useCallback(() => {
    setStartOffline(false);
    api<Me>("/auth/me", { skipAuthRedirect: true })
      .then(applyMe)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 0) setStartOffline(true);
        else applyMe(null);
      });
  }, [applyMe]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      applyMe(null);
      setNotice("Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an.");
    });
    loadMe();
  }, [applyMe, loadMe]);

  const go = (next: View) => {
    setView(next);
    setNavCount((n) => n + 1);
    setMenuOpen(false);
    window.scrollTo(0, 0);
    document.getElementById("main")?.focus();
  };

  const logout = async () => {
    // Nach bewusstem Abmelden nicht gleich wieder per Windows anmelden (TA-SSO25)
    rememberNoAutoWindowsLogin(true);
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      applyMe(null);
      setView({ name: "info" });
      setNotice("Sie wurden abgemeldet.");
    }
  };

  const navigate = (id: string) => {
    if (id.startsWith("admin:")) return go({ name: "admin", tab: id.slice(6) as AdminTab });
    if (id.startsWith("erp:")) return go({ name: "erp", page: id.slice(4) as ErpPage });
    if (id === "info") return go({ name: "info" });
    if (id === "changelog") return go({ name: "changelog" });
    if (id === "handbook") return go({ name: "handbook", book: "user" });
    if (id === "admin-handbook") return go({ name: "handbook", book: "admin" });
    if (me) go(startView(me));
  };

  const refreshMe = () => {
    api<Me>("/auth/me")
      .then(applyMe)
      .catch(() => {});
  };

  if (me === undefined && startOffline) {
    return <OfflinePage onRetry={loadMe} />;
  }

  if (me === undefined) {
    return (
      <main className="app-main">
        <p role="status">Wird geladen …</p>
      </main>
    );
  }

  if (me === null) {
    return (
      <Login
        notice={notice}
        onLoggedIn={(value) => {
          setNotice(null);
          applyMe(value);
        }}
      />
    );
  }

  const current: View = view;

  // Reihenfolge wie im Server: zweiter Faktor, eigenes Passwort, Pflicht-Einrichtung (HL-401)
  if (me.mfa === "verify") {
    return <MfaVerifyPage me={me} onDone={refreshMe} onLogout={() => void logout()} />;
  }
  if (me.must_change_password) {
    return <FirstPassword me={me} onChanged={refreshMe} onLogout={() => void logout()} />;
  }
  if (me.mfa === "setup") {
    return <MfaSetupPage me={me} onDone={refreshMe} onLogout={() => void logout()} />;
  }

  // Neues AD-Konto ohne Rollen (Nr. 46): verständlicher Hinweis statt leerer Seiten
  if (me.roles.length === 0) {
    return (
      <>
        <BrandHeader center={me.organization_name} />
        <main className="app-main narrow" id="main">
          <section className="card no-roles" aria-labelledby="no-roles-title">
            <h2 id="no-roles-title">Noch keine Berechtigungen</h2>
            <p>
              Hallo {me.display_name}, Ihre Anmeldung hat geklappt. Für Ihr Konto sind in VAMIREO.erp aber noch keine Rollen vergeben.
            </p>
            <p>Bitte wenden Sie sich an die Administration. Sobald Rollen vergeben sind, melden Sie sich einfach erneut an.</p>
            <button type="button" className="primary" onClick={() => void logout()}>
              Abmelden
            </button>
          </section>
        </main>
      </>
    );
  }

  return (
    <>
      <a className="skip-link" href="#main">
        Zum Inhalt springen
      </a>
      <BrandHeader center={me.organization_name}>
        <HeaderTools
          me={me}
          profileActive={current.name === "profile"}
          onOpenProfile={() => go({ name: "profile" })}
        />
        <button
          type="button"
          className="menu-toggle"
          aria-expanded={menuOpen}
          aria-controls="sidebar"
          onClick={() => setMenuOpen((o) => !o)}
        >
          {menuOpen ? "Menü schließen" : "Menü"}
        </button>
      </BrandHeader>
      <div className={`layout${navCollapsed ? " layout--collapsed" : ""}`}>
        <Sidebar
          me={me}
          items={NAV}
          active={navId(current)}
          open={menuOpen}
          collapsed={navCollapsed}
          onToggleCollapsed={toggleNavCollapsed}
          onNavigate={navigate}
          onLogout={logout}
        />
        <main
          id="main"
          className={`app-main${isWide(current) ? " wide" : ""}`}
          tabIndex={-1}
        >
          <HelpLink
            page={current.name === "admin" ? `admin:${current.tab}` : current.name === "erp" ? `erp:${current.page}` : current.name}
            canAdmin={me.roles.some((r) => SYS_ROLES.includes(r))}
            onOpen={(book, section) => go({ name: "handbook", book, section })}
          />
          {current.name === "erp" && (
            <ErpView
              key={`${current.page}-${current.extra ?? ""}-${navCount}`}
              me={me}
              page={current.page}
              extra={current.extra}
              onOpen={(page, extra) => go({ name: "erp", page, extra })}
            />
          )}
          {current.name === "admin" && <Admin me={me} tab={current.tab} onMeChanged={refreshMe} />}
          {current.name === "info" && <SoftwareInfo />}
          {current.name === "changelog" && <Changelog />}
          {current.name === "handbook" && (
            <HandbookPage
              book={current.book}
              section={current.section}
              canAdmin={me.roles.some((r) => SYS_ROLES.includes(r))}
              onOpenBook={(book, section) => go({ name: "handbook", book, section })}
            />
          )}
          {current.name === "profile" && (
            <ProfileView me={me} onChanged={refreshMe} onNavigate={navigate} />
          )}
        </main>
      </div>
    </>
  );
}
