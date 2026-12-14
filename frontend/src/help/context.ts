import type { BookKey } from "./docs";

/** Hilfe im Kontext (TA-H07): Seite → Abschnitt im Handbuch. Ein Test prüft jedes Ziel. */
export type HelpTarget = { book: BookKey; id: string };

const settings: HelpTarget = { book: "user", id: "21-erp-einstellungen" };

export const PAGE_HELP: Record<string, HelpTarget> = {
  "erp:home": { book: "user", id: "6-uebersicht" },
  "erp:items": { book: "user", id: "7-artikel" },
  "erp:book": { book: "user", id: "8-buchen" },
  "erp:stock": { book: "user", id: "9-bestaende" },
  "erp:journal": { book: "user", id: "10-bewegungen" },
  "erp:boms": { book: "user", id: "11-stuecklisten" },
  "erp:partners": { book: "user", id: "12-kunden-lieferanten" },
  "erp:warehouses": { book: "user", id: "13-lager" },
  "erp:proposals": { book: "user", id: "bestellvorschlaege" },
  "erp:orders": { book: "user", id: "bestellungen-ausgeben" },
  "erp:receipts": { book: "user", id: "wareneingang" },
  "erp:quotes": { book: "user", id: "17-auftragsbearbeitung-angebote" },
  "erp:sales-orders": { book: "user", id: "18-auftragsbearbeitung-auftraege-lieferscheine-retouren-und-rechnungen" },
  "erp:deliveries": { book: "user", id: "lieferscheine" },
  "erp:returns": { book: "user", id: "retouren" },
  "erp:invoices": { book: "user", id: "rechnungen-gutschriften-und-stornorechnungen" },
  "erp:batches": { book: "user", id: "19-chargenverwaltung" },
  "erp:production": { book: "user", id: "20-fertigungsauftraege" },
  "erp:production-proposals": { book: "user", id: "fertigungsvorschlaege" },
  "erp:roasting-log": { book: "user", id: "roestprotokoll" },
  "erp:catalogs": settings,
  "erp:assignments": settings,
  "erp:import": settings,
  "erp:purchase-settings": settings,
  "erp:roasters": settings,
  "erp:work-groups": settings,
  "erp:company": settings,
  "erp:forms": { book: "user", id: "formulare-fuer-belege" },
  "erp:texts": settings,
  "admin:departments": settings,
  profile: { book: "user", id: "4-mein-profil" },
  info: { book: "user", id: "22-handbuch-info-und-changelog" },
  changelog: { book: "user", id: "22-handbuch-info-und-changelog" },
  "admin:users": { book: "admin", id: "a1-benutzer-und-rechte" },
  "admin:permissions": { book: "admin", id: "rollen-und-rechte" },
  "admin:organization": { book: "admin", id: "a2-organisation" },
  "admin:directory": { book: "admin", id: "a3-verzeichnisdienst-ldap" },
  "admin:mail": { book: "admin", id: "a4-e-mail-versand" },
  "admin:settings": { book: "admin", id: "a5-einstellungen" },
  "admin:audit": { book: "admin", id: "a6-audit-protokoll" },
};
