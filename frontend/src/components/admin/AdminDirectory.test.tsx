import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Me } from "../../api";
import { AdminDirectory } from "./AdminDirectory";
import { AdminUsers } from "./AdminUsers";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const ME: Me = {
  id: "sys",
  username: "demo.admin",
  display_name: "Demo Administration",
  roles: ["system_admin"],
  permissions: [],
  features: [],
  organization_name: null,
  avatar_version: null,
  must_change_password: false,
  csrf_token: "t",
};
const user = (id: string, name: string, roles: string[], auth = "local") => ({
  id,
  username: id,
  display_name: name,
  auth_source: auth,
  is_active: true,
  roles,
  last_login_at: null,
  email: null,
  must_change_password: false,
});
const USERS = [user("anna", "Anna Beispiel", ["staff"]), user("mmeyer", "Monika Meyer", [], "ldap"), user("tom", "Tom Neu", [])];
const MEMBERS = [
  { guid: "g1", login: "mmeyer", display_name: "Monika Meyer", email: null, user_id: "mmeyer", local_user_id: null },
  { guid: "g2", login: "tschulz", display_name: "Tom Schulz", email: "t@example.org", user_id: null, local_user_id: null },
  { guid: "g3", login: "anna", display_name: "Anna Beispiel", email: null, user_id: null, local_user_id: "anna" },
];

const KERBEROS_OFF = {
  enabled: false,
  realm: "",
  auto_login: true,
  version: 0,
  active: false,
  keytab_present: false,
  keytab_entries: [],
  service_principal: null,
  problems: [],
};

afterEach(() => vi.restoreAllMocks());

describe("Active Directory", () => {
  it("zeigt ohne Einrichtung nur einen Hinweis", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ enabled: false }));
    render(<AdminDirectory me={ME} />);
    expect(await screen.findByText(/nicht eingeschaltet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Verbindung testen" })).toBeNull();
  });

  it("Verbindungstest nur für die Verzeichnisadministration (AT-03)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/admin/directory/test") && init?.method === "POST")
        return json({ ok: false, message: "Der Domänencontroller ist nicht erreichbar.", group_dn: null, members: null });
      if (url.endsWith("/admin/kerberos")) return json(KERBEROS_OFF);
      return json({
        enabled: true,
        host: "ad01.beispiel.local",
        port: 636,
        security: "ldaps",
        tls_name: null,
        ca_file: "/etc/vamireo/certs/ad01.pem",
        base_dn: "DC=beispiel,DC=local",
        group: "grp_vamireo_benutzer",
        bind_user: "vamireo@beispiel.local",
        recheck_minutes: 15,
      });
    });
    const { unmount } = render(<AdminDirectory me={{ ...ME, roles: ["directory_admin"] }} />);
    expect(await screen.findByText("grp_vamireo_benutzer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Verbindung testen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("nicht erreichbar");
    unmount();
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/members") ? json([]) : String(input).includes("/users") ? json([]) : json({ enabled: true }),
    );
    render(<AdminDirectory me={ME} />);
    expect(await screen.findByText(/sieht nur die Verzeichnisadministration/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Verbindung testen" })).toBeNull();
  });

  it("zeigt ohne Verzeichnisadministration, wie die Windows-Anmeldung eingerichtet wird (0.2.2)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/members") ? json([]) : String(input).includes("/users") ? json([]) : json({ enabled: true }),
    );
    render(<AdminDirectory me={ME} />);
    const hinweis = await screen.findByRole("note");
    expect(hinweis).toHaveTextContent("Verzeichnisadministration");
    expect(hinweis).toHaveTextContent("grant-directory-admin");
    expect(screen.queryByRole("button", { name: /Windows-Anmeldung.*speichern|Speichern/ })).toBeNull();
  });

  it("zeigt der Verzeichnisadministration die Einrichtung statt des Hinweises", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).endsWith("/admin/kerberos") ? json(KERBEROS_OFF) : json({ enabled: true }),
    );
    render(<AdminDirectory me={{ ...ME, roles: ["directory_admin"] }} />);
    expect(await screen.findByRole("heading", { name: "Windows-Anmeldung" })).toBeInTheDocument();
    expect(screen.queryByText(/grant-directory-admin/)).toBeNull();
  });

  it("übernimmt ausgewählte Mitglieder wie ein bestehendes Konto", async () => {
    const posts: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/admin/directory/import")) {
        posts.push(JSON.parse(String(init?.body)));
        return json([{ guid: "g2", ok: true, message: "Übernommen.", user: null }]);
      }
      if (url.endsWith("/admin/directory/members")) return json(MEMBERS);
      if (url.endsWith("/admin/users")) return json(USERS);
      return json({ enabled: true });
    });
    render(<AdminDirectory me={ME} />);
    // Standard: nur noch nicht übernommene
    expect(await screen.findByText("Tom Schulz")).toBeInTheDocument();
    expect(screen.queryByText("Monika Meyer")).toBeNull();
    fireEvent.click(screen.getByLabelText("Nur noch nicht übernommene"));
    const anna = screen.getAllByRole("row").find((r) => r.textContent?.includes("Anna Beispiel"))!;
    expect(within(anna).getByText(/auf AD umstellen/)).toBeInTheDocument();
    expect(within(anna).queryByRole("checkbox")).toBeNull();
    fireEvent.click(screen.getByLabelText("Tom Schulz auswählen"));
    fireEvent.change(screen.getByLabelText(/Wie Benutzer einrichten/), { target: { value: "anna" } });
    fireEvent.click(screen.getByRole("button", { name: "1 Mitglied übernehmen" }));
    expect(await screen.findByText("1 übernommen, 0 Begrüßungen verschickt.")).toBeInTheDocument();
    expect(posts).toEqual([{ guids: ["g2"], roles: [], template_user_id: "anna", send_welcome_mail: true }]);
  });
});

describe("Abgleich mit der Gruppe", () => {
  it("zeigt Konten außerhalb der Gruppe mit Sperrdatum und gleicht auf Knopfdruck ab", async () => {
    const missing = {
      members: 0,
      marked: 0,
      returned: 0,
      deactivated: 0,
      skipped: null,
      inactive_days: 30,
      missing: [
        { user_id: "u1", username: "tschulz", display_name: "Tom Schulz", is_active: true, missing_since: "2026-11-01T08:00:00Z", deactivate_at: "2026-12-01T08:00:00Z" },
        { user_id: "u2", username: "alt", display_name: "Alte Kraft", is_active: false, missing_since: "2026-09-01T08:00:00Z", deactivate_at: "2026-10-01T08:00:00Z" },
      ],
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/admin/directory/sync") && init?.method === "POST") return json({ ...missing, members: 12, marked: 1, deactivated: 1 });
      if (url.endsWith("/admin/directory/missing")) return json(missing);
      if (url.endsWith("/admin/directory/members")) return json([]);
      if (url.endsWith("/admin/users")) return json([]);
      return json({ enabled: true });
    });
    render(<AdminDirectory me={ME} />);
    expect(await screen.findByText("wird am 01.12.2026 gesperrt")).toBeInTheDocument();
    expect(screen.getByText("gesperrt")).toBeInTheDocument();
    expect(screen.getByText(/Nach 30 Tagen außerhalb der Gruppe/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Jetzt abgleichen" }));
    expect(await screen.findByText(/12 Mitglieder, 1 neu außerhalb der Gruppe, 0 wieder in der Gruppe, 1 gesperrt/)).toBeInTheDocument();
  });
});

describe("Zuordnungen kopieren", () => {
  it("zeigt erst eine Vorschau, dann wird übernommen", async () => {
    const bodies: { dry_run: boolean }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/admin/users/copy-assignments")) {
        const body = JSON.parse(String(init?.body));
        bodies.push(body);
        return json({
          applied: !body.dry_run,
          skipped_parts: ["erp"],
          rows: [{ user_id: "tom", display_name: "Tom Neu", roles: ["erp_storekeeper"], erp_groups: 2, erp_warehouses: 1 }],
        });
      }
      if (url.endsWith("/admin/directory")) return json({ enabled: true });
      if (url.endsWith("/admin/users")) return json(USERS);
      return json({ enabled: false, recipients: [] });
    });
    render(<AdminUsers me={ME} />);
    const none = await screen.findAllByText("keine – bitte Rollen vergeben");
    expect(none).toHaveLength(2);
    expect(screen.getAllByText("AD")).toHaveLength(1);
    const copy = screen.getByRole("button", { name: /Zuordnungen kopieren/ });
    expect(copy).toBeDisabled();
    fireEvent.click(screen.getByLabelText("Tom Neu auswählen"));
    fireEvent.click(screen.getByRole("button", { name: "Zuordnungen kopieren (1)" }));
    fireEvent.change(screen.getByLabelText("Wie dieses Konto einrichten"), { target: { value: "anna" } });
    expect(screen.getByRole("button", { name: "Übernehmen" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Vorschau" }));
    const preview = await screen.findByRole("region", { name: "Vorschau" });
    expect(within(preview).getByText("+2")).toBeInTheDocument();
    expect(within(preview).getByText(/nicht übertragbar: Lagergruppen und Lager/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Übernehmen" }));
    expect(await screen.findByText("Zuordnungen für 1 Konto übernommen.")).toBeInTheDocument();
    expect(bodies.map((b) => b.dry_run)).toEqual([true, false]);
    expect(bodies[0]).toMatchObject({ source_user_id: "anna", target_user_ids: ["tom"], parts: ["roles", "erp"] });
  });

  it("stellt ein lokales Konto auf AD um", async () => {
    const posts: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/directory-link")) {
        posts.push(String(init?.body));
        return json({ ...USERS[0], auth_source: "ldap" });
      }
      if (url.endsWith("/admin/directory")) return json({ enabled: true });
      if (url.endsWith("/admin/users")) return json(USERS);
      return json({ enabled: false, recipients: [] });
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<AdminUsers me={ME} />);
    fireEvent.click(await screen.findByRole("button", { name: "Anna Beispiel bearbeiten" }));
    fireEvent.change(screen.getByLabelText(/Anmeldename im AD/), { target: { value: "abeispiel" } });
    fireEvent.click(screen.getByRole("button", { name: "Auf AD umstellen" }));
    expect(await screen.findByText("Auf Active Directory umgestellt.")).toBeInTheDocument();
    expect(posts).toEqual([JSON.stringify({ login: "abeispiel", send_mail: false })]);
  });

  it("löscht nur ungenutzte Konten und nennt sonst die Gründe", async () => {
    const deleted: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/tom/deletion-check")) return json({ deletable: true, reasons: {}, message: null });
      if (url.endsWith("/anna/deletion-check"))
        return json({ deletable: false, reasons: { Dokumentationen: 3 }, message: "Das Konto wurde bereits genutzt …" });
      if (init?.method === "DELETE") {
        deleted.push(url);
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/admin/directory")) return json({ enabled: true });
      if (url.endsWith("/admin/users")) return json(USERS);
      return json({ enabled: false, recipients: [] });
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { unmount } = render(<AdminUsers me={ME} />);
    fireEvent.click(await screen.findByRole("button", { name: "Anna Beispiel bearbeiten" }));
    expect(await screen.findByText("Dokumentationen: 3")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Konto löschen" })).toBeNull();
    unmount();
    render(<AdminUsers me={ME} />);
    fireEvent.click(await screen.findByRole("button", { name: "Tom Neu bearbeiten" }));
    fireEvent.click(await screen.findByRole("button", { name: "Konto löschen" }));
    await waitFor(() => expect(deleted).toEqual(["/api/admin/users/tom"]));
    expect(await screen.findByRole("heading", { name: "Benutzerkonten" })).toBeInTheDocument();
  });

  it("sendet die Begrüßung noch einmal und zeigt das Ergebnis", async () => {
    const posts: string[] = [];
    const withMail = { ...USERS[1], email: "monika.meyer@example.org" };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/welcome") && init?.method === "POST") {
        posts.push(url);
        return json({ ...withMail, mail_status: "sent", mail_message: "Die Begrüßung wurde per E-Mail verschickt." });
      }
      if (url.endsWith("/admin/directory")) return json({ enabled: true });
      if (url.endsWith("/admin/users")) return json([withMail, USERS[2]]);
      return json({ enabled: false, recipients: [] });
    });
    const { unmount } = render(<AdminUsers me={ME} />);
    fireEvent.click(await screen.findByRole("button", { name: "Monika Meyer bearbeiten" }));
    fireEvent.click(screen.getByRole("button", { name: "Begrüßung noch einmal senden" }));
    expect(await screen.findByText("Die Begrüßung wurde per E-Mail verschickt.")).toBeInTheDocument();
    expect(posts).toEqual(["/api/admin/users/mmeyer/welcome"]);
    unmount();
    render(<AdminUsers me={ME} />);
    fireEvent.click(await screen.findByRole("button", { name: "Tom Neu bearbeiten" }));
    expect(screen.getByRole("button", { name: "Begrüßung noch einmal senden" })).toBeDisabled();
  });
});
