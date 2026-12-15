import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PAGE_HELP } from "./context";
import { body, BOOKS, IMAGES, stand } from "./docs";
import { chapters, HandbookPage } from "./HandbookPage";
import { HelpLink } from "./HelpLink";
import { Markdown } from "./Markdown";
import { highlight, search, sections } from "./search";
import { headings, slug } from "./slug";

afterEach(() => vi.restoreAllMocks());

describe("Handbücher aus dem Repository (TA-H01, TA-H02)", () => {
  it("übernimmt beide Handbücher mit Stand-Zeile passend zur Version", () => {
    for (const book of Object.values(BOOKS)) {
      expect(book.source.length).toBeGreaterThan(1000);
      expect(stand(book.source)?.version).toBe(__APP_VERSION__);
    }
  });

  it("liefert jedes eingebundene Bild mit aus", () => {
    for (const book of Object.values(BOOKS)) {
      for (const [, src] of book.source.matchAll(/!\[[^\]]*\]\((bilder\/[^)]+)\)/g)) {
        expect(IMAGES[src!], src).toBeTruthy();
      }
    }
  });
});

describe("Suche (TA-H04)", () => {
  const list = sections(body(BOOKS.user.source));

  it("findet Abschnitte mit allen Wörtern, Titeltreffer zuerst", () => {
    const hits = search(list, "Wareneingang Lieferpapier");
    expect(hits.length).toBeGreaterThan(1);
    expect(hits[0]!.section.title).toMatch(/Wareneingang/);
    expect(search(list, "gibtesnichtxyz")).toEqual([]);
    expect(search(list, "a")).toEqual([]); // mindestens zwei Zeichen
  });

  it("hebt Fundstellen ohne Rücksicht auf Groß- und Kleinschreibung hervor", () => {
    expect(highlight("Mein Profil und profil", "PROFIL").filter((p) => p.match)).toHaveLength(2);
    expect(highlight("a.b", ".")).toEqual([{ text: "a.b", match: false }]); // kein Regex-Ausbruch
  });
});

describe("Inhaltsverzeichnis und Adressen (TA-H05)", () => {
  it("bildet eindeutige Anker aus Überschriften, Code zählt nicht", () => {
    expect(slug("A4. E-Mail-Versand")).toBe("a4-e-mail-versand");
    expect(slug("Übersicht für Größe")).toBe("uebersicht-fuer-groesse");
    const h = headings("# Teil\n## 1. Eins\n```\n## kein Titel\n```\n### Unter\n");
    expect(h.map((x) => x.id)).toEqual(["teil", "1-eins", "unter"]);
  });

  it("zerlegt das Handbuch in Kapitel zum einzelnen Drucken", () => {
    const list = chapters("# Teil A\n\n## 1. Eins\nText\n### Abs\nmehr\n# Teil B\n## 2. Zwei\nX\n");
    expect(list.map((c) => c.id)).toEqual(["1-eins", "2-zwei"]);
    expect(list[0]!.markdown).toContain("### Abs");
    expect(list[0]!.markdown).not.toContain("Teil B");
  });
});

describe("Hilfe im Kontext (TA-H07)", () => {
  it("verweist nur auf Abschnitte, die es gibt", () => {
    const ids = {
      user: new Set(headings(body(BOOKS.user.source)).map((h) => h.id)),
      admin: new Set(headings(body(BOOKS.admin.source)).map((h) => h.id)),
    };
    for (const [page, target] of Object.entries(PAGE_HELP)) {
      expect(ids[target.book].has(target.id), `${page} → ${target.book}#${target.id}`).toBe(true);
    }
  });

  it("zeigt Hilfe zum Administrationshandbuch nur mit Sys-Rechten", () => {
    const onOpen = vi.fn();
    const { rerender } = render(<HelpLink page="admin:mail" canAdmin={false} onOpen={onOpen} />);
    expect(screen.queryByRole("button")).toBeNull();
    rerender(<HelpLink page="admin:mail" canAdmin onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("button", { name: "Hilfe zu dieser Seite im Handbuch" }));
    expect(onOpen).toHaveBeenCalledWith("admin", "a4-e-mail-versand");
    rerender(<HelpLink page="unbekannt" canAdmin onOpen={onOpen} />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("Darstellung", () => {
  it("führt kein HTML aus dem Markdown aus und öffnet fremde Links in neuem Tab", () => {
    const { container } = render(
      <Markdown source={'Text <script>alert(1)</script> <b>fett</b>\n\n[extern](https://example.org) [Datei](INSTALLATION.md)'} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByRole("link", { name: "extern" })).toHaveAttribute("target", "_blank");
    expect(screen.queryByRole("link", { name: "Datei" })).toBeNull();
  });

  it("markiert Suchtreffer im Text", () => {
    const { container } = render(<Markdown source={"## Kapitel\n\nDas **Diktat** im Diktatfeld."} query="diktat" />);
    expect(container.querySelectorAll("mark")).toHaveLength(2);
  });
});

describe("Handbuchseite", () => {
  it("zeigt Mitarbeitenden nur das Benutzerhandbuch, auch wenn das andere verlangt wird (TA-H09)", () => {
    render(<HandbookPage book="admin" canAdmin={false} />);
    expect(screen.getByRole("heading", { level: 1, name: "Benutzerhandbuch" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Handbücher" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Im Handbuch suchen"), { target: { value: "Testmail" } });
    expect(screen.getByText("Keine Treffer.")).toBeInTheDocument(); // steht nur im Administrationshandbuch
  });

  it("sucht mit Sys-Rechten in beiden Handbüchern und wechselt zum Treffer", () => {
    const onOpenBook = vi.fn();
    render(<HandbookPage book="user" canAdmin onOpenBook={onOpenBook} />);
    fireEvent.change(screen.getByLabelText("Im Handbuch suchen"), { target: { value: "Testmail" } });
    const hits = screen.getByRole("search").parentElement!;
    const link = within(hits).getAllByRole("link")[0]!;
    fireEvent.click(link);
    expect(onOpenBook).toHaveBeenCalledWith("admin", expect.any(String));
  });

  it("druckt ein einzelnes Kapitel mit Version im Kopf (TA-H06)", () => {
    vi.useFakeTimers();
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    render(<HandbookPage book="user" canAdmin={false} />);
    fireEvent.change(screen.getByLabelText("Umfang"), { target: { value: "4-mein-profil" } });
    const article = screen.getByRole("article", { name: "Benutzerhandbuch" });
    expect(within(article).getByRole("heading", { name: /4\. Mein Profil/ })).toBeInTheDocument();
    expect(within(article).queryByRole("heading", { name: /9\. Dokumentation erstellen/ })).toBeNull();
    expect(within(article).getByText(/Stand: Version/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Drucken / als PDF speichern" }));
    vi.runAllTimers();
    expect(print).toHaveBeenCalledOnce();
    vi.useRealTimers();
  });
});
