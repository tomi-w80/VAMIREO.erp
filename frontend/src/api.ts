import { reportReachable, reportUnreachable } from "./pwa/connection";
/**
 * Schlanker API-Client. Sicherheit wird im Backend geprüft – das Frontend zeigt nur an.
 * Ändernde Anfragen senden das CSRF-Token aus der Anmeldung im Header (AUTH-008).
 */

export type Me = {
  id: string;
  username: string;
  display_name: string;
  roles: string[];
  /** Rechte aus „Rollen & Rechte“ – steuert nur die Anzeige; geprüft wird im Server. */
  permissions: string[];
  /** Auf diesem Server eingerichtete Zusatzfunktionen, z. B. "speech" (Spracherfassung). */
  features: string[];
  /** Name aus VAMIREO.sys → Organisation (Anzeige im Seitenkopf). */
  organization_name: string | null;
  /** Kennung des eigenen Profilbilds; null = kein Bild. */
  avatar_version: string | null;
  /** Von der Administration vergebenes Passwort: erst ändern, dann arbeiten (Nr. 39). */
  must_change_password: boolean;
  /** local | ldap – AD-Konten ändern ihr Passwort im Windows-Konto */
  auth_source?: string;
  /** ok | verify (Code eingeben) | setup (Pflicht bei Sys-Rechten: erst einrichten) – HL-401 */
  mfa?: "ok" | "verify" | "setup";
  mfa_enabled?: boolean;
  /** Sys-Rechte: Zwei-Faktor ist Pflicht und nicht abschaltbar (TA-P03) */
  mfa_required?: boolean;
  csrf_token: string;
};

export type AdminUser = {
  id: string;
  username: string;
  display_name: string;
  auth_source: string;
  is_active: boolean;
  roles: string[];
  last_login_at: string | null;
  email: string | null;
  must_change_password: boolean;
  /** Zwei-Faktor eingerichtet bzw. vorgeschrieben (Sys-Rechte, HL-401) */
  mfa_enabled?: boolean;
  mfa_required?: boolean;
  /** Hinweis bei Administrationsrolle am AD-Konto oder gemischten Rollen (HL-402) */
  role_warning?: string | null;
  /** AD-Konto nicht mehr in der VAMIREO-Gruppe seit (Sperre nach Frist) */
  directory_missing_since?: string | null;
  /** Nur nach Anlegen/Zurücksetzen: Ergebnis des E-Mail-Versands */
  mail_status?: string | null;
  mail_message?: string | null;
};

/** Status des E-Mail-Versands (ADR 0008) – nur Systemadministration. */
export type MailStatus = {
  enabled: boolean;
  /** "sys": in VAMIREO.erp gespeichert, "env": aus der Umgebung (.env) */
  source: "sys" | "env";
  version: string;
  /** Update-Mitteilung eingeschaltet (TA-M07) */
  version_notice: boolean;
  announced_version: string | null;
  recipients: number;
  without_address: number;
  own_address: boolean;
};

export type Group = {
  id: string;
  name: string;
  department_id: string;
  department: string;
  is_active: boolean;
};

export type HistoryEntry = {
  id: string;
  changed_at: string;
  changed_by_name: string | null;
  source: string;
  reason: string | null;
  import_job_id: string | null;
  changes: Record<string, [unknown, unknown]>;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Strukturierte Zusatzangaben des Servers (z. B. mögliche Dubletten). */
    public detail?: unknown,
  ) {
    super(message);
  }
}

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

/** Wird aufgerufen, wenn die Sitzung abgelaufen ist (401). */
let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (Array.isArray(detail)) {
    // Validierungsfehler von FastAPI – erste Meldung anzeigen
    const first = detail[0] as { msg?: string };
    return (first?.msg ?? "Ungültige Eingabe.").replace(/^Value error, /, "");
  }
  if (status >= 500) return "Serverfehler. Bitte später erneut versuchen.";
  return `Anfrage fehlgeschlagen (${status}).`;
}

export async function api<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    form?: FormData;
    skipAuthRedirect?: boolean;
  } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  // Bei FormData setzt der Browser Content-Type inkl. Boundary selbst.
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
    });
  } catch {
    reportUnreachable();
    throw new ApiError(0, "Server nicht erreichbar. Bitte Verbindung prüfen.");
  }
  reportReachable();

  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !options.skipAuthRedirect) onUnauthorized();
    throw new ApiError(
      response.status,
      errorMessage(response.status, body),
      (body as { detail?: unknown } | null)?.detail,
    );
  }
  return body as T;
}

/** POST mit Formulardaten, Antwort als Datei (z. B. Probedruck als PDF). */
export async function apiBlob(path: string, form: FormData): Promise<Blob> {
  const headers: Record<string, string> = {};
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: "POST",
      headers,
      credentials: "same-origin",
      body: form,
    });
  } catch {
    reportUnreachable();
    throw new ApiError(0, "Server nicht erreichbar. Bitte Verbindung prüfen.");
  }
  reportReachable();
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    if (response.status === 401) onUnauthorized();
    throw new ApiError(
      response.status,
      errorMessage(response.status, body),
      (body as { detail?: unknown } | null)?.detail,
    );
  }
  return response.blob();
}

export const ROLE_LABELS: Record<string, string> = {
  system_admin: "Systemadministration",
  directory_admin: "Verzeichnis-Administration (AD)",
  erp_storekeeper: "Lager",
  erp_lead: "Lagerleitung",
  erp_admin: "ERP-Administration",
  erp_auditor: "ERP-Revision",
  erp_sales: "Auftragsbearbeitung",
};

/** Wer den Bereich erp sieht – die Systemadministration nicht (HL-402). */
export const ERP_ROLES = ["erp_storekeeper", "erp_lead", "erp_admin", "erp_auditor", "erp_sales"];
export const hasErp = (me: Me) => me.roles.some((r) => ERP_ROLES.includes(r));
/** Administrationsrollen – nur lokale Konten, getrennt von fachlichen Rollen (HL-402) */
export const SYS_ROLES = ["system_admin", "directory_admin"];

export const FIELD_LABELS: Record<string, string> = {
  customer_number: "Kundennummer",
  first_name: "Vorname",
  last_name: "Nachname",
  birth_date: "Geburtsdatum",
  birth_place: "Geburtsort",
  entry_date: "Eintrittsdatum",
  salutation: "Anrede",
  street: "Straße",
  house_number: "Hausnummer",
  postal_code: "PLZ",
  city: "Ort",
  district: "Ortsteil",
  contract_start: "Vertragsbeginn",
  personnel_number: "Personalnummer",
  department: "Fachbereich",
  is_active: "Aktivstatus",
  photo: "Profilfoto",
};

const dateTimeFormat = new Intl.DateTimeFormat("de-DE", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/Berlin",
});

/** Zeitpunkte werden in UTC gespeichert und in Europe/Berlin angezeigt (DB-002). */
export function formatDateTime(value: string | null): string {
  return value ? dateTimeFormat.format(new Date(value)) : "–";
}

export function formatDate(value: string | null): string {
  if (!value) return "–";
  const [y, m, d] = value.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

// ------------------------------------------------------------------ Dokumentation (P3)

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

/** Heutiges Datum in Europe/Berlin als JJJJ-MM-TT (für Datumsfelder). */
export function todayIso(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin" }).format(new Date());
}

/** Hat der Benutzer mindestens eines der Rechte? (nur Anzeige, AUTH-001) */
export const can = (me: Me, ...keys: string[]) => keys.some((k) => me.permissions.includes(k));

// ---------------------------------------------------------------- Mitteilungen (ADR 0006)

/** Nach bewusstem Abmelden keine automatische Windows-Anmeldung (TA-SSO25). */
export const NO_AUTO_WINDOWS_LOGIN = "vamireo-erp.no-auto-windows-login";

export function rememberNoAutoWindowsLogin(on: boolean) {
  try {
    if (on) sessionStorage.setItem(NO_AUTO_WINDOWS_LOGIN, "1");
    else sessionStorage.removeItem(NO_AUTO_WINDOWS_LOGIN);
  } catch {
    // ohne Sitzungsspeicher (z. B. privates Fenster) einfach weiter
  }
}

export function noAutoWindowsLogin(): boolean {
  try {
    return sessionStorage.getItem(NO_AUTO_WINDOWS_LOGIN) === "1";
  } catch {
    return false;
  }
}

export type WindowsLoginAvailability = { available: boolean; auto_login: boolean };

/**
 * Windows-Anmeldung (HL-403): Der Server antwortet zuerst mit 401 „Negotiate“; ein Browser auf
 * einem Domänenrechner sendet daraufhin selbst das Kerberos-Ticket. Der Kopf X-VAMIREO-Login
 * zeigt dem Server, dass die Anfrage von dieser Seite kommt (TA-SSO26).
 */
export async function windowsLogin(): Promise<Me> {
  let response: Response;
  try {
    response = await fetch("/api/auth/kerberos", {
      method: "POST",
      headers: { Accept: "application/json", "X-VAMIREO-Login": "1" },
      credentials: "same-origin",
    });
  } catch {
    reportUnreachable();
    throw new ApiError(0, "Server nicht erreichbar. Bitte Verbindung prüfen.");
  }
  reportReachable();
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      response.status === 401 && (body as { code?: string } | null)?.code === "negotiate"
        ? "Dieser Rechner hat keine Windows-Anmeldung mitgeschickt. Bitte mit Benutzername und Passwort anmelden."
        : errorMessage(response.status, body);
    throw new ApiError(response.status, message);
  }
  return body as Me;
}
