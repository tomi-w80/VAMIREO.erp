import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Me } from "../api";
import { CHANGELOG } from "../changelog";
import { Sidebar, type NavItem } from "./Sidebar";

const NAV: NavItem[] = [
  {
    id: "sys",
    label: "VAMIREO.sys",
    children: [
      {
        id: "grp-contacts",
        label: "Kontakte",
        children: [
          { id: "admin:contact-persons", label: "Kontaktpersonen", roles: ["lead"] },
          { id: "admin:contact-roles", label: "Kontaktrollen", roles: ["lead"] },
        ],
      },
      {
        id: "grp-org",
        label: "Organisation & Benutzer",
        children: [{ id: "admin:users", label: "Benutzer", roles: ["system_admin"] }],
      },
      { id: "info", label: "Software-Info" },
    ],
  },
];

const me = (roles: string[], permissions: string[] = []): Me => ({
  id: "u",
  username: "x",
  display_name: "X",
  roles,
  permissions,
  features: [],
  organization_name: null,
  avatar_version: null,
  must_change_password: false, csrf_token: "t",
});

function renderSidebar(roles: string[], active = "info") {
  const onNavigate = vi.fn();
  render(
    <Sidebar me={me(roles)} items={NAV} active={active} open onNavigate={onNavigate} onLogout={() => {}} />,
  );
  return onNavigate;
}

describe("Sidebar-Gruppen", () => {
  it("klappt Gruppen auf und zu und navigiert", () => {
    window.localStorage.clear();
    const onNavigate = renderSidebar(["lead"]);
    const group = screen.getByRole("button", { name: "Kontakte" });
    expect(group).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: "Kontaktpersonen" })).toBeNull();
    fireEvent.click(group);
    expect(group).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(screen.getByRole("button", { name: "Kontaktpersonen" }));
    expect(onNavigate).toHaveBeenCalledWith("admin:contact-persons");
    fireEvent.click(group);
    expect(screen.queryByRole("button", { name: "Kontaktpersonen" })).toBeNull();
  });

  it("blendet Gruppen ohne berechtigte Einträge aus", () => {
    renderSidebar(["staff"]);
    expect(screen.queryByRole("button", { name: "Kontakte" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Organisation & Benutzer" })).toBeNull();
    expect(screen.getByRole("button", { name: "Software-Info" })).toBeInTheDocument();
  });

  it("öffnet die Gruppe der aktuellen Seite automatisch", () => {
    window.localStorage.clear();
    renderSidebar(["lead"], "admin:contact-roles");
    expect(screen.getByRole("button", { name: "Kontakte" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Kontaktrollen" })).toHaveAttribute("aria-current", "page");
  });
});

describe("Einklappen", () => {
  const items: NavItem[] = [
    {
      id: "sys",
      label: "VAMIREO.sys",
      children: [
        {
          id: "grp-contacts",
          label: "Kontakte",
          children: [{ id: "admin:contact-persons", label: "Kontaktpersonen" }],
        },
        { id: "info", label: "Software-Info" },
      ],
    },
  ];

  it("meldet den Wunsch zum Ein- und Ausklappen", () => {
    const onToggle = vi.fn();
    const { rerender } = render(
      <Sidebar me={me(["staff"])} items={items} active="info" open onToggleCollapsed={onToggle} onNavigate={() => {}} onLogout={() => {}} />,
    );
    const button = screen.getByRole("button", { name: "Menü einklappen" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(button);
    expect(onToggle).toHaveBeenCalledTimes(1);
    rerender(
      <Sidebar me={me(["staff"])} items={items} active="info" open collapsed onToggleCollapsed={onToggle} onNavigate={() => {}} onLogout={() => {}} />,
    );
    expect(screen.getByRole("button", { name: "Menü ausklappen" })).toHaveAttribute("aria-pressed", "true");
    // Beschriftungen bleiben für Screenreader vorhanden
    expect(screen.getByRole("button", { name: "Software-Info" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abmelden" })).toBeInTheDocument();
  });

  it("klappt beim Klick auf ein Gruppensymbol aus und öffnet die Gruppe", () => {
    window.localStorage.clear();
    const onToggle = vi.fn();
    render(
      <Sidebar me={me(["staff"])} items={items} active="info" open collapsed onToggleCollapsed={onToggle} onNavigate={() => {}} onLogout={() => {}} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Kontakte" }));
    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Kontakte" })).toHaveAttribute("aria-expanded", "true");
  });

  it("ohne Einklapp-Funktion gibt es keinen Knopf", () => {
    render(<Sidebar me={me(["staff"])} items={items} active="info" open onNavigate={() => {}} onLogout={() => {}} />);
    expect(screen.queryByRole("button", { name: /Menü (ein|aus)klappen/ })).toBeNull();
  });
});

describe("Sichtbarkeit nach Rechten", () => {
  it("zeigt Menüpunkte mit passendem Recht auch ohne passende Rolle", () => {
    window.localStorage.clear();
    const items: NavItem[] = [
      {
        id: "sys",
        label: "VAMIREO.sys",
        children: [
          { id: "a", label: "Kontaktpersonen", perms: ["contacts.read"] },
          { id: "b", label: "Kontaktrollen", perms: ["contact_roles.manage"] },
          { id: "c", label: "Rollen & Rechte", roles: ["org_admin"] },
        ],
      },
    ];
    render(
      <Sidebar
        me={me(["staff"], ["contacts.read"])}
        items={items}
        active="x"
        open
        onNavigate={() => {}}
        onLogout={() => {}}
      />,
    );
    expect(screen.getByRole("button", { name: "Kontaktpersonen" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Kontaktrollen" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Rollen & Rechte" })).toBeNull();
  });
});

describe("Versionshistorie", () => {
  it("beginnt mit der aktuellen Version, absteigend sortiert", () => {
    expect(CHANGELOG[0].version).toBe(__APP_VERSION__);
    const nums = CHANGELOG.map((e) => e.version.split(".").map(Number));
    for (let i = 1; i < nums.length; i++) {
      const [a, b] = [nums[i - 1], nums[i]];
      expect(a[0] * 1e6 + a[1] * 1e3 + a[2]).toBeGreaterThan(b[0] * 1e6 + b[1] * 1e3 + b[2]);
    }
  });
});

describe("Modul-Reiter", () => {
  const modules: NavItem[] = [
    {
      id: "doku",
      label: "VAMIREO.doku",
      short: "doku",
      children: [
        { id: "home", label: "Übersicht" },
        { id: "clients", label: "Meine Klienten" },
      ],
    },
    {
      id: "erp",
      label: "VAMIREO.erp",
      short: "erp",
      roles: ["erp_admin"],
      children: [{ id: "erp:items", label: "Artikel" }],
    },
    {
      id: "sys",
      label: "VAMIREO.sys",
      short: "sys",
      children: [
        { id: "grp-org", label: "Organisation & Benutzer", children: [{ id: "admin:users", label: "Benutzer", roles: ["system_admin"] }] },
        { id: "info", label: "Software-Info" },
      ],
    },
  ];

  const show = (active: string, roles = ["erp_storekeeper"]) => {
    const onNavigate = vi.fn();
    render(<Sidebar me={me(roles)} items={modules} active={active} open onNavigate={onNavigate} onLogout={() => {}} />);
    return onNavigate;
  };

  it("zeigt nur Module mit Berechtigung und wählt das Modul der aktuellen Seite", () => {
    show("clients");
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["doku", "sys"]);
    expect(screen.getByRole("tab", { name: /doku/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAccessibleName(/doku/);
    expect(screen.getByRole("button", { name: "Meine Klienten" })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("button", { name: "Software-Info" })).toBeNull();
    expect(document.getElementById("sidebar")).toHaveClass("sidebar--erp");
  });

  it("wechselt per Klick das Menü, die Farbe bleibt die feste Anwendungsfarbe (TA-F01)", () => {
    const onNavigate = show("home");
    fireEvent.click(screen.getByRole("tab", { name: /sys/ }));
    expect(onNavigate).not.toHaveBeenCalled();
    expect(screen.getByRole("tab", { name: /sys/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("button", { name: "Software-Info" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Übersicht" })).toBeNull();
    expect(document.getElementById("sidebar")).toHaveClass("sidebar--erp");
    expect(document.getElementById("sidebar")).not.toHaveClass("sidebar--sys");
    fireEvent.click(screen.getByRole("button", { name: "Software-Info" }));
    expect(onNavigate).toHaveBeenCalledWith("info");
  });

  it("bedient sich mit den Pfeiltasten", () => {
    show("home");
    const doku = screen.getByRole("tab", { name: /doku/ });
    expect(doku).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tab", { name: /sys/ })).toHaveAttribute("tabindex", "-1");
    fireEvent.keyDown(doku, { key: "ArrowRight" });
    const sys = screen.getByRole("tab", { name: /sys/ });
    expect(sys).toHaveAttribute("aria-selected", "true");
    expect(sys).toHaveFocus();
    fireEvent.keyDown(sys, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: /doku/ })).toHaveAttribute("aria-selected", "true");
  });

  it("zeigt den ERP-Reiter nur mit ERP-Berechtigung", () => {
    show("erp:items", ["erp_admin"]);
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["doku", "erp", "sys"]);
    expect(screen.getByRole("tab", { name: /erp/ })).toHaveAttribute("aria-selected", "true");
    // Eine feste Farbe je Anwendung, nicht je Reiter
    expect(document.getElementById("sidebar")).toHaveClass("sidebar--erp");
  });

  it("folgt dem Modul, wenn von außen in ein anderes Modul navigiert wird", () => {
    const onNavigate = vi.fn();
    const { rerender } = render(
      <Sidebar me={me(["system_admin"])} items={modules} active="home" open onNavigate={onNavigate} onLogout={() => {}} />,
    );
    rerender(
      <Sidebar me={me(["system_admin"])} items={modules} active="admin:users" open onNavigate={onNavigate} onLogout={() => {}} />,
    );
    expect(screen.getByRole("tab", { name: /sys/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("button", { name: "Benutzer" })).toHaveAttribute("aria-current", "page");
  });
});

describe("Links zu anderen VAMIREO-Anwendungen (HL-405, TA-Q01–Q04)", () => {
  const json = (b: unknown) => new Response(JSON.stringify(b), { headers: { "Content-Type": "application/json" } });

  it("zeigt nur die vom Server gelieferten Links, im neuen Tab und ohne Kennungen", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ apps: [{ name: "VAMIREO.erp", url: "https://erp.example" }] }),
    );
    render(<Sidebar me={me(["staff"])} items={NAV} active="info" open onNavigate={() => {}} onLogout={() => {}} />);
    const link = await screen.findByRole("link", { name: /VAMIREO\.erp/ });
    expect(link).toHaveAttribute("href", "https://erp.example");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(screen.getByRole("heading", { name: "VAMIREO-Anwendungen" })).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("zeigt ohne Links keinen Abschnitt", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ apps: [] }));
    render(<Sidebar me={me(["staff"])} items={NAV} active="info" open onNavigate={() => {}} onLogout={() => {}} />);
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/settings/apps", expect.anything()));
    expect(screen.queryByRole("heading", { name: "VAMIREO-Anwendungen" })).toBeNull();
    vi.restoreAllMocks();
  });
});
