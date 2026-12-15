import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Me } from "./api";
import { NAV } from "./App";
import { Sidebar, type NavItem } from "./components/Sidebar";

const me = (roles: string[], permissions: string[] = []): Me => ({
  id: "u",
  username: "monika.meyer",
  display_name: "Monika Meyer",
  roles,
  permissions,
  features: [],
  organization_name: null,
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
});

function show(roles: string[], active = "home", permissions: string[] = []) {
  window.localStorage.clear();
  render(
    <Sidebar me={me(roles, permissions)} items={NAV} active={active} open onNavigate={() => {}} onLogout={() => {}} />,
  );
  return screen.getByRole("navigation", { name: "Hauptnavigation" });
}

const ids = (items: NavItem[]): string[] => items.flatMap((i) => [i.id, ...ids(i.children ?? [])]);

describe("Hauptnavigation von VAMIREO.erp (HL-101, TA-N01)", () => {
  it("hat nur die Reiter erp und sys", () => {
    expect(NAV.map((item) => item.short)).toEqual(["erp", "sys"]);
    show(["erp_storekeeper"], "erp:home");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["erp", "sys"]);
  });

  it("enthält keine Menüpunkte aus VAMIREO.doku oder VAMIREO.project", () => {
    const all = ids(NAV);
    expect(all.filter((id) => /clients|docs|messages|project|contact/.test(id))).toEqual([]);
  });

  it("zeigt der Systemadministration den E-Mail-Versand unter sys", () => {
    const nav = show(["system_admin"], "admin:mail");
    expect(screen.getByRole("tab", { name: /sys/ })).toHaveAttribute("aria-selected", "true");
    expect(within(nav).getByRole("button", { name: "E-Mail-Versand" })).toHaveAttribute("aria-current", "page");
  });

  it("zeigt den E-Mail-Versand ohne Systemadministration nicht", () => {
    const nav = show(["erp_storekeeper"], "erp:home");
    fireEvent.click(screen.getByRole("tab", { name: /sys/ }));
    expect(within(nav).queryByRole("button", { name: "E-Mail-Versand" })).toBeNull();
  });
});

describe("Pflichtgliederung des Sys-Bereichs (HL-404, TA §5.1)", () => {
  const sys = NAV.find((m) => m.id === "sys")!;

  it("hat Gruppen und Punkte in der vorgeschriebenen Reihenfolge", () => {
    expect(sys.children!.map((g) => [g.label, g.children!.map((c) => c.label)])).toEqual([
      ["Benutzer und Rechte", ["Benutzer", "Rollen und Rechte"]],
      ["Organisation", ["Organisation"]],
      ["Anbindungen", ["Verzeichnisdienst (LDAP)", "E-Mail-Versand"]],
      ["System", ["Einstellungen", "Audit-Protokoll"]],
      ["Info", ["Software-Info", "Changelog", "Benutzerhandbuch", "Administrationshandbuch"]],
    ]);
  });

  it("zeigt der Systemadministration alle Sys-Punkte und keine fachlichen Seiten", () => {
    const nav = show(["system_admin"], "admin:users");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["sys"]);
    for (const group of ["System", "Info"]) fireEvent.click(within(nav).getByRole("button", { name: group }));
    for (const name of ["Benutzer", "Rollen und Rechte", "Einstellungen", "Audit-Protokoll", "Changelog"]) {
      expect(within(nav).getByRole("button", { name })).toBeInTheDocument();
    }
    expect(within(nav).queryByRole("button", { name: "Artikel" })).toBeNull();
  });

  it("zeigt der ERP-Administration die Fachbereiche bei erp und unter sys nur Info", () => {
    const perms = ["erp.items.read", "erp.catalogs.manage", "departments.manage"];
    const nav = show(["erp_admin"], "erp:home", perms);
    fireEvent.click(within(nav).getByRole("button", { name: "Einstellungen" }));
    expect(within(nav).getByRole("button", { name: "Fachbereiche" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /sys/ }));
    expect(within(nav).queryByRole("button", { name: "Rollen und Rechte" })).toBeNull();
    expect(within(nav).queryByRole("button", { name: "Organisation" })).toBeNull();
    expect(within(nav).getByRole("button", { name: "Info" })).toBeInTheDocument();
  });

  it("zeigt das Administrationshandbuch nur mit Sys-Rechten (TA-H09)", () => {
    const staff = show(["erp_storekeeper"], "info");
    expect(within(staff).getByRole("button", { name: "Benutzerhandbuch" })).toBeInTheDocument();
    expect(within(staff).queryByRole("button", { name: "Administrationshandbuch" })).toBeNull();
    cleanup();
    const admin = show(["system_admin"], "info");
    expect(within(admin).getByRole("button", { name: "Administrationshandbuch" })).toBeInTheDocument();
  });
});
