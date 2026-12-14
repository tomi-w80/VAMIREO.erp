import { can, type Me } from "../api";
import { AdminPermissions } from "./admin/AdminPermissions";
import { AdminDepartments } from "./admin/AdminDepartments";
import { AdminDirectory } from "./admin/AdminDirectory";
import { AdminOrganization } from "./admin/AdminOrganization";
import { AdminMail } from "./admin/AdminMail";
import { AdminUsers } from "./admin/AdminUsers";
import { AdminAudit } from "./admin/AdminAudit";
import { AdminSettings } from "./admin/AdminSettings";

export type AdminTab =
  | "departments"
  | "organization"
  | "permissions"
  | "users"
  | "directory"
  | "mail"
  | "settings"
  | "audit";

/** Wer einen Bereich sieht: feste Rolle oder Recht aus „Rollen & Rechte“. */
export const ACCESS: Record<AdminTab, { roles?: string[]; perms?: string[] }> = {
  // Fachbereiche für die Standorte (Nr. 78) – fachlich, bei der ERP-Administration
  departments: { perms: ["departments.manage"] },
  // Sys-Bereich (HL-402, HL-404): nur die Systemadministration – lokale Konten mit Zwei-Faktor
  users: { roles: ["system_admin"] },
  permissions: { roles: ["system_admin"] },
  organization: { roles: ["system_admin"] },
  // AD: Übernahme durch die Systemadministration, Einstellungen/Test nur Verzeichnisadministration
  directory: { roles: ["system_admin", "directory_admin"] },
  // E-Mail-Warteschlange (HL-103): entscheidet die Systemadministration
  mail: { roles: ["system_admin"] },
  settings: { roles: ["system_admin"] },
  audit: { roles: ["system_admin"] },
};

export function mayOpen(me: Me, tab: AdminTab): boolean {
  const { roles, perms } = ACCESS[tab];
  return (
    (roles?.some((r) => me.roles.includes(r)) ?? false) || (perms ? can(me, ...perms) : false)
  );
}

/** Verwaltungsbereich; die Auswahl erfolgt über die linke Navigation. */
export function Admin({ me, tab, onMeChanged }: { me: Me; tab: AdminTab; onMeChanged?: () => void }) {
  // Nur Anzeige – die eigentliche Rechteprüfung macht das Backend.
  if (!mayOpen(me, tab)) {
    return (
      <p className="error" role="alert">
        Für diesen Bereich fehlt Ihnen die Berechtigung.
      </p>
    );
  }
  return (
    <div className="panel">
      {tab === "departments" && <AdminDepartments />}
      {tab === "organization" && <AdminOrganization />}
      {tab === "permissions" && <AdminPermissions onSaved={onMeChanged} />}
      {tab === "users" && <AdminUsers me={me} />}
      {tab === "directory" && <AdminDirectory me={me} />}
      {tab === "mail" && <AdminMail />}
      {tab === "settings" && <AdminSettings />}
      {tab === "audit" && <AdminAudit />}
    </div>
  );
}
