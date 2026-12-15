/** Schlichte Piktogramme (eigene SVGs, keine externen Abhängigkeiten). Dekorativ: aria-hidden. */

type IconProps = { size?: number };

function Svg({ size = 28, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/** Betreuungsdokumentation: Person mit Herz */
export function IconCare(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="9" cy="7" r="3.2" />
      <path d="M3.5 20v-1.2A4.8 4.8 0 0 1 8.3 14h1.4a4.8 4.8 0 0 1 3 1" />
      <path d="M17.5 20.5s-4-2.4-4-5.1a2 2 0 0 1 4-0.6 2 2 0 0 1 4 0.6c0 2.7-4 5.1-4 5.1Z" />
    </Svg>
  );
}

/** Gruppendokumentation: drei Personen */
export function IconGroup(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="7.5" r="2.8" />
      <circle cx="5.2" cy="9.5" r="2.2" />
      <circle cx="18.8" cy="9.5" r="2.2" />
      <path d="M7.5 19.5v-1a4.5 4.5 0 0 1 9 0v1" />
      <path d="M2 18.5v-.5a3.2 3.2 0 0 1 4.6-2.9" />
      <path d="M22 18.5v-.5a3.2 3.2 0 0 0-4.6-2.9" />
    </Svg>
  );
}

/** Maßnahmennachweis: Klemmbrett mit Haken */
export function IconMeasure(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="5" y="4.5" width="14" height="16.5" rx="2" />
      <path d="M9 4.5V3.8A1.3 1.3 0 0 1 10.3 2.5h3.4A1.3 1.3 0 0 1 15 3.8v.7" />
      <path d="M9 4.5h6v1.5H9z" />
      <path d="m8.8 13.2 2.2 2.2 4.4-4.6" />
    </Svg>
  );
}

/** Meine Klienten: Karteikarte mit Person */
export function IconClients(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="2.5" y="4.5" width="19" height="15" rx="2" />
      <circle cx="8.5" cy="11" r="2.3" />
      <path d="M5 16.5a3.6 3.6 0 0 1 7 0" />
      <path d="M14.5 9.5h4.5M14.5 12.5h4.5M14.5 15.5h3" />
    </Svg>
  );
}

/** Schnelldokumentation: Blitz */
export function IconQuick(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M13 2.5 5 13.5h6l-1 8 8-11h-6l1-8Z" />
    </Svg>
  );
}

/** Übersicht: Haus */
export function IconHome(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M3.5 11 12 4l8.5 7" />
      <path d="M5.5 9.5V20h13V9.5" />
      <path d="M10 20v-5.5h4V20" />
    </Svg>
  );
}

/** Dokumentationen: Dokumentenstapel mit Zeilen */
export function IconDocs(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M7 3.5h7.5L19 8v12.5H7z" />
      <path d="M14.5 3.5V8H19" />
      <path d="M10 12h6M10 15h6M10 18h4" />
      <path d="M4.5 6.5v15h11" />
    </Svg>
  );
}

/** Neue Dokumentation: Dokument mit Plus */
export function IconNewDoc(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M13.5 3.5H6v17h12V8z" />
      <path d="M13.5 3.5V8H18" />
      <path d="M12 11v6M9 14h6" />
    </Svg>
  );
}

/** Kontakte: Adressbuch */
export function IconContacts(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="5" y="3" width="14" height="18" rx="2" />
      <circle cx="12" cy="10" r="2.5" />
      <path d="M8.5 17a3.5 3.5 0 0 1 7 0" />
      <path d="M3 7h2M3 12h2M3 17h2" />
    </Svg>
  );
}

/** Kataloge: Liste mit Markierungen */
export function IconCatalog(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M9 6h11M9 12h11M9 18h11" />
      <path d="M4 5.5h1.5V7H4zM4 11.5h1.5V13H4zM4 17.5h1.5V19H4z" />
    </Svg>
  );
}

/** Organisation & Benutzer: Gebäude */
export function IconBuilding(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 20.5V5.5L12 3v17.5" />
      <path d="M12 9h8v11.5" />
      <path d="M2.5 20.5h19" />
      <path d="M7 8h2M7 11.5h2M7 15h2M15 12.5h2M15 16h2" />
    </Svg>
  );
}

/** Software-Info: Info-Kreis */
export function IconInfo(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5.5" />
      <path d="M12 7.6v.1" />
    </Svg>
  );
}

/** Benachrichtigungen: Glocke */
export function IconBell(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z" />
      <path d="M10 20.5a2 2 0 0 0 4 0" />
    </Svg>
  );
}

/** Mein Profil / Einstellungen: Zahnrad */
export function IconGear(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M10.12 4.95 L10.38 2.54 L13.62 2.54 L13.88 4.95 L15.66 5.68 L17.54 4.16 L19.84 6.46 L18.32 8.34 L19.05 10.12 L21.46 10.38 L21.46 13.62 L19.05 13.88 L18.32 15.66 L19.84 17.54 L17.54 19.84 L15.66 18.32 L13.88 19.05 L13.62 21.46 L10.38 21.46 L10.12 19.05 L8.34 18.32 L6.46 19.84 L4.16 17.54 L5.68 15.66 L4.95 13.88 L2.54 13.62 L2.54 10.38 L4.95 10.12 L5.68 8.34 L4.16 6.46 L6.46 4.16 L8.34 5.68Z" />
      <circle cx="12" cy="12" r="3.2" />
    </Svg>
  );
}

/** Diktieren: Mikrofon */
export function IconMic(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0" />
      <path d="M12 18v3M8.5 21h7" />
    </Svg>
  );
}

/** Abmelden: Tür mit Pfeil */
export function IconLogout(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M10 4.5H5.5v15H10" />
      <path d="M9.5 12h10" />
      <path d="m15.5 8 4 4-4 4" />
    </Svg>
  );
}

/** Menü ein-/ausklappen: Seitenleiste mit Pfeil */
export function IconSidebar(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="3" y="4.5" width="18" height="15" rx="2" />
      <path d="M9 4.5v15" />
      <path d="m15.5 9.5-2.5 2.5 2.5 2.5" />
    </Svg>
  );
}

/** Favorit: Stern (gefüllt, wenn aktiv) */
export function IconStar({ size = 22, filled = false }: IconProps & { filled?: boolean }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="m12 3.2 2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 17.1 6.6 20l1.1-6.1-4.5-4.3 6.1-.8z" />
    </svg>
  );
}

/** Fällig: Kalender */
export function IconCalendar(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="3.5" y="5" width="17" height="15.5" rx="2" />
      <path d="M3.5 10h17M8 3v4M16 3v4" />
    </Svg>
  );
}

/** Hinweise: Sprechblase */
export function IconHint(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 5.5h16v11H11l-4.5 3.5v-3.5H4z" />
    </Svg>
  );
}

/** Geburtstag: Torte mit Kerze */
export function IconCake(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 20.5v-7a1.5 1.5 0 0 1 1.5-1.5h13a1.5 1.5 0 0 1 1.5 1.5v7z" />
      <path d="M4 16c1.3 0 1.3 1 2.7 1s1.3-1 2.6-1 1.4 1 2.7 1 1.3-1 2.7-1 1.3 1 2.6 1S18.7 16 20 16" />
      <path d="M12 12V8.5M12 6.2c.9-.9.9-1.8 0-3-.9 1.2-.9 2.1 0 3z" />
    </Svg>
  );
}

/** Suche: Lupe */
export function IconSearch(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="m15 15 5 5" />
    </Svg>
  );
}

/** Kachelansicht */
export function IconGrid(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="4" y="4" width="6.5" height="6.5" rx="1" />
      <rect x="13.5" y="4" width="6.5" height="6.5" rx="1" />
      <rect x="4" y="13.5" width="6.5" height="6.5" rx="1" />
      <rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1" />
    </Svg>
  );
}

/** Zuletzt geöffnet: Uhr */
export function IconClock(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </Svg>
  );
}

/** Mitteilungen: Papierflieger */
export function IconMessage(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M20.5 3.5 3 10.5l6.5 2.5 2.5 6.5z" />
      <path d="M9.5 13 20.5 3.5" />
    </Svg>
  );
}

/** Artikel / Paket (VAMIREO.erp) */
export function IconBox(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m12 3 8.5 4.5v9L12 21l-8.5-4.5v-9z" />
      <path d="m3.5 7.5 8.5 4.5 8.5-4.5M12 12v9" />
    </Svg>
  );
}

/** Lager */
export function IconWarehouse(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M2.5 9 12 4l9.5 5v11.5h-19z" />
      <path d="M6.5 20.5v-8h11v8M6.5 15.5h11" />
    </Svg>
  );
}

/** Geschäftspartner */
export function IconHandshake(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m2.5 11 4-4 4 1.5 3-1.5 4 1 4 3" />
      <path d="m6.5 7 5.5 7.5a1.6 1.6 0 0 0 2.4.2l.6-.6M9 13.5l2.2 2.6a1.5 1.5 0 0 0 2.2.1M17.5 9l-3.5 1.5-2.5-1" />
      <path d="M2.5 11v5l3 1M21.5 11.5v4.5l-3 1" />
    </Svg>
  );
}

/** Datei hochladen (CSV-Import) */
export function IconUpload(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M12 15V4M7.5 8.5 12 4l4.5 4.5" />
      <path d="M4 15v4.5h16V15" />
    </Svg>
  );
}

/** Einstellungen (Regler) */
export function IconSliders(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="10" cy="17" r="2" />
    </Svg>
  );
}

/** Buchen (Pfeile rein/raus) */
export function IconArrows(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 8h13M13.5 4.5 17 8l-3.5 3.5" />
      <path d="M20 16H7M10.5 12.5 7 16l3.5 3.5" />
    </Svg>
  );
}

/** Bestand (Regal) */
export function IconShelves(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 3.5v17M20 3.5v17M4 9h16M4 15h16M4 20.5h16" />
      <path d="M7 6.5h3M13 12h4M7 18h5" />
    </Svg>
  );
}

/** Journal (Liste mit Uhr) */
export function IconJournal(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 5h10M4 10h8M4 15h6" />
      <circle cx="17" cy="16" r="4.5" />
      <path d="M17 13.8V16l1.6 1" />
    </Svg>
  );
}

/** Stückliste (Baum aus Teilen) */
export function IconTree(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="9" y="3" width="6" height="4.5" rx="1" />
      <rect x="3" y="16.5" width="6" height="4.5" rx="1" />
      <rect x="15" y="16.5" width="6" height="4.5" rx="1" />
      <path d="M12 7.5V12M6 16.5V12h12v4.5" />
    </Svg>
  );
}

/** Kamera (Scannen) */
export function IconCamera(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 8.5h3l1.6-2.5h6.8L17 8.5h3v10.5H4z" />
      <circle cx="12" cy="13.5" r="3.4" />
    </Svg>
  );
}

/** Einkauf: Einkaufswagen */
export function IconCart(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M2.5 3.5h2.5l2.2 11.5h11.3l2-8H6" />
      <circle cx="9" cy="19.5" r="1.4" />
      <circle cx="17" cy="19.5" r="1.4" />
    </Svg>
  );
}

/** Wareneingang: Lieferwagen */
export function IconTruck(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M2.5 6.5h11v10h-11zM13.5 10h4l3 3.5v3h-7" />
      <circle cx="6.5" cy="17.5" r="1.8" />
      <circle cx="17" cy="17.5" r="1.8" />
    </Svg>
  );
}

/** Produktion: Fabrik mit Schornstein */
export function IconFactory(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M3 20.5V10l5 3V10l5 3V10l5 3V4h3v16.5zM7 17h2M12 17h2M17 17h1" />
    </Svg>
  );
}

/** Bestellvorschlag: Liste mit Häkchen */
export function IconChecklist(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m3.5 6.5 1.5 1.5 3-3M3.5 13.5l1.5 1.5 3-3M11 6.5h9.5M11 13.5h9.5M11 19.5h9.5M4 19.5h3" />
    </Svg>
  );
}

/** Benutzer und Rechte: Person mit Schild */
export function IconUsers(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="9" cy="7.5" r="3.2" />
      <path d="M3 20v-1a5 5 0 0 1 5-5h2a5 5 0 0 1 2.5 0.7" />
      <path d="M17.5 12.5l3.5 1.4v2.6c0 2.2-1.5 3.6-3.5 4.4-2-0.8-3.5-2.2-3.5-4.4v-2.6Z" />
    </Svg>
  );
}

/** Anbindungen: zwei Kettenglieder */
export function IconLink(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M10 14a4 4 0 0 0 5.7 0l3.2-3.2a4 4 0 0 0-5.7-5.7l-1.1 1.1" />
      <path d="M14 10a4 4 0 0 0-5.7 0l-3.2 3.2a4 4 0 0 0 5.7 5.7l1.1-1.1" />
    </Svg>
  );
}

/** Audit-Protokoll: Liste mit Lupe */
export function IconAudit(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M5 6h9M5 10h9M5 14h5" />
      <circle cx="16" cy="16" r="3" />
      <path d="M18.2 18.2 21 21" />
    </Svg>
  );
}
