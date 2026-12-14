import { readFileSync } from "node:fs";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { join } from "node:path";
import { watchRegistration } from "./register";
import { UpdateBanner } from "./UpdateBanner";

// Tests laufen im Ordner frontend/
const root = process.cwd();
const read = (name: string) => readFileSync(join(root, "public", name), "utf-8");

/** Nachgebauter Service Worker mit Zustand und Nachrichten. */
class FakeWorker extends EventTarget {
  state = "installing";
  messages: unknown[] = [];
  postMessage(message: unknown) {
    this.messages.push(message);
  }
  become(state: string) {
    this.state = state;
    this.dispatchEvent(new Event("statechange"));
  }
}

class FakeRegistration extends EventTarget {
  waiting: FakeWorker | null = null;
  installing: FakeWorker | null = null;
}

function registration(): FakeRegistration {
  return new FakeRegistration();
}

describe("Manifest (HL-408, TA-W01)", () => {
  const manifest = JSON.parse(read("manifest.webmanifest"));

  it("trägt den Namen VAMIREO.erp und die Navigationsfarbe", () => {
    expect(manifest.name).toBe("VAMIREO.erp");
    expect(manifest.short_name).toBe("VAMIREO.erp");
    expect(manifest.display).toBe("standalone");
    expect(manifest.start_url).toBe("/");
    const styles = readFileSync(join(root, "src", "styles.css"), "utf-8");
    const nav = styles.match(/--nav-bg:\s*(#[0-9a-f]{6})/i)?.[1];
    expect(manifest.theme_color.toLowerCase()).toBe(nav?.toLowerCase());
  });

  it("nennt Symbole 192, 512 und maskable, die es auch gibt", () => {
    const sizes = manifest.icons.map((i: { sizes: string; purpose: string }) => `${i.sizes}/${i.purpose}`);
    expect(sizes).toEqual(expect.arrayContaining(["192x192/any", "512x512/any", "512x512/maskable"]));
    for (const icon of manifest.icons) expect(() => read(icon.src.slice(1))).not.toThrow();
    const index = readFileSync(join(root, "index.html"), "utf-8");
    expect(index).toContain('rel="apple-touch-icon" href="/apple-touch-icon.png"');
    expect(index).toContain("<title>VAMIREO.erp</title>");
    expect(() => read("apple-touch-icon.png")).not.toThrow();
  });
});

describe("Seite „Keine Verbindung“ (TA-W02)", () => {
  it("ist vorhanden, wird vorab gespeichert und kommt ohne eingebettete Skripte oder Stile aus", () => {
    const page = read("offline.html");
    expect(page).toContain("<h1>Keine Verbindung</h1>");
    expect(page).toContain('lang="de"');
    expect(page).not.toMatch(/<script|<style|style=/);
    const sw = read("sw.js");
    expect(sw).toContain('"/offline.html"');
    expect(sw).toContain('"/offline.css"');
  });

  it("der Service Worker speichert keine API-Antworten", () => {
    const sw = read("sw.js");
    expect(sw).toContain('url.pathname.startsWith("/api/")) return;');
  });
});

describe("Neue Version (TA-W03)", () => {
  it("ohne wartende Version gibt es nichts zu übernehmen", async () => {
    vi.resetModules();
    const fresh = await import("./register");
    expect(fresh.applyUpdate()).toBe(false);
  });

  it("meldet eine wartende Version und übernimmt sie erst nach „Neu laden“", () => {
    const reg = registration();
    const worker = new FakeWorker();
    render(<UpdateBanner />);
    expect(screen.queryByText("Neue Version verfügbar.")).toBeNull();

    act(() => {
      watchRegistration(reg as unknown as ServiceWorkerRegistration, true);
      reg.installing = worker;
      reg.dispatchEvent(new Event("updatefound"));
      worker.become("installed");
    });
    expect(screen.getByRole("status")).toHaveTextContent("Neue Version verfügbar.");
    expect(worker.messages).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Neu laden" }));
    expect(worker.messages).toEqual([{ type: "skip-waiting" }]);
    expect(screen.getByRole("button", { name: "Wird geladen …" })).toBeDisabled();
  });

  it("meldet beim allerersten Besuch nichts", () => {
    const reg = registration();
    const worker = new FakeWorker();
    reg.waiting = worker;
    watchRegistration(reg as unknown as ServiceWorkerRegistration, false);
    reg.installing = worker;
    reg.dispatchEvent(new Event("updatefound"));
    worker.become("installed");
    expect(worker.messages).toEqual([]);
  });

  it("verwendet je Version einen eigenen Zwischenspeicher", () => {
    const sw = read("sw.js");
    expect(sw).toMatch(/const CACHE = `vamireo-erp-\$\{VERSION\}`/);
    expect(sw).not.toMatch(/install[\s\S]{0,200}skipWaiting/);
  });
});

describe("Service Worker im Ablauf (TA-W02, TA-W03)", () => {
  type Handler = (event: Record<string, unknown>) => void;

  /** Lädt public/sw.js in eine nachgebaute Umgebung. */
  function loadWorker(online: boolean) {
    const handlers: Record<string, Handler> = {};
    const stores = new Map<string, Map<string, string>>();
    const store = (name: string) => {
      if (!stores.has(name)) stores.set(name, new Map());
      const entries = stores.get(name)!;
      const key = (r: unknown) => (typeof r === "string" ? r : new URL((r as { url: string }).url).pathname);
      return {
        match: async (r: unknown, opts?: { ignoreVary?: boolean }) => (opts?.ignoreVary ? entries.get(key(r)) : undefined),
        put: async (r: unknown, v: string) => void entries.set(key(r), v),
        add: async (r: string) => void entries.set(r, `netz:${r}`),
        addAll: async (list: string[]) => list.forEach((r) => entries.set(r, `netz:${r}`)),
      };
    };
    const caches = {
      open: async (name: string) => store(name),
      keys: async () => [...stores.keys()],
      delete: async (name: string) => stores.delete(name),
    };
    const self = {
      location: { href: "https://erp.example/sw.js?v=9.9.9", origin: "https://erp.example" },
      addEventListener: (type: string, handler: Handler) => (handlers[type] = handler),
      skipWaiting: vi.fn(),
      clients: { claim: async () => undefined },
    };
    const fetchFn = vi.fn(async (r: { url: string }) => {
      if (!online) throw new TypeError("offline");
      return { ok: true, clone: () => `netz:${new URL(r.url).pathname}` };
    });
    new Function("self", "caches", "fetch", read("sw.js"))(self, caches, fetchFn);

    async function request(path: string, mode = "no-cors", method = "GET") {
      let answer: Promise<unknown> | undefined;
      handlers.fetch({
        request: { url: `https://erp.example${path}`, mode, method },
        respondWith: (p: Promise<unknown>) => (answer = p),
      });
      return answer === undefined ? "nicht abgefangen" : await answer;
    }
    async function install() {
      let done: Promise<unknown> = Promise.resolve();
      handlers.install({ waitUntil: (p: Promise<unknown>) => (done = p) });
      await done;
    }
    return { self, stores, request, install, handlers };
  }

  it("fasst Anfragen an die API nie an, auch nicht ohne Verbindung", async () => {
    const sw = loadWorker(false);
    await sw.install();
    expect(await sw.request("/api/clients")).toBe("nicht abgefangen");
    expect(await sw.request("/api/auth/login", "cors", "POST")).toBe("nicht abgefangen");
  });

  it("zeigt ohne Verbindung die gespeicherte Oberfläche, sonst „Keine Verbindung“", async () => {
    const sw = loadWorker(false);
    await sw.install();
    expect(sw.stores.has("vamireo-erp-9.9.9")).toBe(true);
    expect(await sw.request("/handbuch", "navigate")).toBe("netz:/");
    sw.stores.get("vamireo-erp-9.9.9")!.delete("/");
    expect(await sw.request("/klienten", "navigate")).toBe("netz:/offline.html");
  });

  it("speichert mit Verbindung geladene Seiten nicht", async () => {
    const sw = loadWorker(true);
    expect(await sw.request("/", "navigate")).toMatchObject({ ok: true });
    expect(sw.stores.get("vamireo-erp-9.9.9")?.get("/")).toBeUndefined();
  });

  it("übernimmt eine neue Version nur auf Nachricht „skip-waiting“", async () => {
    const sw = loadWorker(true);
    await sw.install();
    expect(sw.self.skipWaiting).not.toHaveBeenCalled();
    sw.handlers.message({ data: { type: "unbekannt" } });
    expect(sw.self.skipWaiting).not.toHaveBeenCalled();
    sw.handlers.message({ data: { type: "skip-waiting" } });
    expect(sw.self.skipWaiting).toHaveBeenCalledOnce();
  });

  it("löscht beim Aktivieren die Speicher älterer Versionen", async () => {
    const sw = loadWorker(true);
    sw.stores.set("vamireo-erp-0.3.0", new Map());
    sw.stores.set("vamireo-shell-v3", new Map());
    await sw.install();
    let done: Promise<unknown> = Promise.resolve();
    sw.handlers.activate({ waitUntil: (p: Promise<unknown>) => (done = p) });
    await done;
    expect([...sw.stores.keys()]).toEqual(["vamireo-erp-9.9.9"]);
  });
});
