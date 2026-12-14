import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminMail } from "./AdminMail";
import { MailNotice } from "./AdminMailServer";

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const STATUS = {
  enabled: true,
  source: "sys",
  version: "0.4.0",
  announced_version: "0.3.0",
  version_notice: true,
  recipients: 3,
  without_address: 1,
  own_address: true,
};

const SETTINGS = {
  source: "sys",
  active: true,
  host: "mail.example.org",
  port: 587,
  security: "starttls",
  tls_name: "",
  tls_verify: true,
  ca_pem: "",
  user: "postfach",
  has_password: true,
  password_unreadable: false,
  timeout_s: 15,
  from_address: "erp@example.org",
  from_name: "VAMIREO.erp",
  reply_to: "",
};

const TEMPLATES = [
  {
    key: "test",
    label: "Testmail",
    description: "Wird mit „Testmail senden“ verschickt.",
    subject: "VAMIREO.erp: Testnachricht",
    body: "Guten Tag {{name}},\n\nder Versand funktioniert.",
    default_subject: "VAMIREO.erp: Testnachricht",
    default_body: "Guten Tag {{name}},\n\nder Versand funktioniert.",
    customized: false,
    placeholders: [{ name: "name", description: "Name der Person", required: false }],
  },
];

const JOBS = {
  enabled: true,
  worker_seen: null,
  counts: { sent: 1 },
  total: 1,
  items: [
    {
      id: "j1",
      kind: "version_notice",
      kind_label: "Hinweis auf neue Version",
      recipient_name: "Monika Meyer",
      recipient_email: "monika@example.org",
      status: "sent",
      reason: null,
      attempts: 1,
      created_at: "2026-12-12T10:00:00Z",
      next_attempt_at: null,
      sent_at: "2026-12-12T10:00:05Z",
      finished_at: null,
      last_error_category: null,
      last_error_at: null,
      error_text: null,
    },
  ],
};

type Call = { url: string; method: string; body: unknown };

function mockApi(overrides: (c: Call) => Response | undefined = () => undefined) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const call = {
      url: String(input),
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    };
    calls.push(call);
    const custom = overrides(call);
    if (custom) return custom;
    const path = new URL(call.url, "http://x").pathname;
    if (call.method !== "GET") return path.endsWith("/preview") ? json({ subject: "S", body: "Guten Tag Monika Meyer" }) : json(SETTINGS);
    if (path.endsWith("/admin/mail")) return json(STATUS);
    if (path.endsWith("/admin/mail/settings")) return json(SETTINGS);
    if (path.endsWith("/admin/mail/templates")) return json(TEMPLATES);
    if (path.endsWith("/admin/mail/jobs")) return json(JOBS);
    return json({});
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("Sys → E-Mail", () => {
  it("speichert den Mailserver und behält das Passwort, wenn das Feld leer bleibt", async () => {
    const calls = mockApi();
    render(<AdminMail />);
    const host = await screen.findByLabelText("Mailserver (Name)");
    expect(host).toHaveValue("mail.example.org");
    expect(screen.getByText(/hinterlegt – leer lassen/)).toBeInTheDocument();
    fireEvent.change(host, { target: { value: "smtp.example.org" } });
    const server = screen.getByRole("region", { name: "Mailserver" });
    fireEvent.click(within(server).getByRole("button", { name: "Speichern" }));
    expect(await screen.findByText(/Neue E-Mails gehen ab sofort/)).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT" && c.url.endsWith("/admin/mail/settings"));
    expect(put?.body).toMatchObject({ host: "smtp.example.org", password: null, clear_password: false });
    expect(put?.body).not.toHaveProperty("has_password");
  });

  it("zeigt Fehler des Servers beim Speichern", async () => {
    mockApi((c) =>
      c.method === "PUT" && c.url.endsWith("/settings")
        ? json({ detail: "Bitte den Mailserver angeben." }, 422)
        : undefined,
    );
    render(<AdminMail />);
    const server = await screen.findByRole("region", { name: "Mailserver" });
    fireEvent.click(await within(server).findByRole("button", { name: "Speichern" }));
    expect(await within(server).findByRole("alert")).toHaveTextContent("Bitte den Mailserver angeben.");
  });

  it("sendet die Testmail an eine eingegebene Adresse", async () => {
    const calls = mockApi((c) => (c.url.endsWith("/admin/mail/test") ? new Response(null, { status: 204 }) : undefined));
    render(<AdminMail />);
    fireEvent.change(await screen.findByLabelText("Empfänger"), { target: { value: "probe@example.org" } });
    fireEvent.click(screen.getByRole("button", { name: "Testmail senden" }));
    expect(await screen.findByText("Testmail an probe@example.org verschickt.")).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/admin/mail/test"))?.body).toEqual({ to: "probe@example.org" });
  });

  it("meldet Fehler des Mailservers bei der Testmail", async () => {
    mockApi((c) =>
      c.url.endsWith("/admin/mail/test") ? json({ detail: "Der Mailserver ist nicht erreichbar." }, 502) : undefined,
    );
    render(<AdminMail />);
    fireEvent.click(await screen.findByRole("button", { name: "Testmail senden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("nicht erreichbar");
  });

  it("bietet ohne Versand keine Testmail an", async () => {
    mockApi((c) => (c.url.endsWith("/admin/mail") && c.method === "GET" ? json({ ...STATUS, enabled: false }) : undefined));
    render(<AdminMail />);
    expect(await screen.findByText(/Bitte zuerst den Mailserver einrichten/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Testmail senden" })).toBeNull();
  });

  it("schaltet den Hinweis auf neue Versionen aus", async () => {
    const calls = mockApi((c) =>
      c.url.endsWith("/version-notice") ? json({ ...STATUS, version_notice: false }) : undefined,
    );
    render(<MailNotice />);
    const box = await screen.findByLabelText("Hinweis auf neue Versionen per E-Mail senden");
    expect(box).toBeChecked();
    fireEvent.click(box);
    expect(await screen.findByText("Der Hinweis auf neue Versionen ist ausgeschaltet.")).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/version-notice"))?.body).toEqual({ enabled: false });
  });

  it("zeigt die Vorschau einer Vorlage ohne zu senden", async () => {
    const calls = mockApi();
    render(<AdminMail />);
    const body = await screen.findByLabelText("Text");
    fireEvent.change(body, { target: { value: "Hallo {{name}}" } });
    fireEvent.click(screen.getByRole("button", { name: "Vorschau" }));
    const preview = await screen.findByLabelText("Vorschau");
    expect(within(preview).getByText("Guten Tag Monika Meyer")).toBeInTheDocument();
    const post = calls.find((c) => c.url.endsWith("/templates/test/preview"));
    expect(post?.body).toEqual({ subject: "VAMIREO.erp: Testnachricht", body: "Hallo {{name}}" });
    expect(calls.some((c) => c.url.endsWith("/admin/mail/test"))).toBe(false);
  });

  it("zeigt Empfänger im Protokoll und filtert nach Art und Datum", async () => {
    const calls = mockApi();
    render(<AdminMail />);
    expect(await screen.findByText("Monika Meyer")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Art"), { target: { value: "version_notice" } });
    fireEvent.change(screen.getByLabelText("Von"), { target: { value: "2026-12-01" } });
    await waitFor(() =>
      expect(calls.some((c) => c.url.includes("kind=version_notice") && c.url.includes("date_from=2026-12-01"))).toBe(
        true,
      ),
    );
  });
});
