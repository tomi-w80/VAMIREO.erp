import { useRef, useState } from "react";
import { api, ApiError, can, type Me } from "../api";
import { Section } from "../components/admin/common";
import { ERP, type ImportResult } from "./types";

const KINDS = {
  items: {
    label: "Artikel",
    perm: "erp.items.edit",
    columns:
      "Artikelnummer (Pflicht), Bezeichnung 1, Bezeichnung 2, Artikelart, Einheit, Verpackungsmenge, Verpackungseinheit, Barcode, Artikelgruppe, Mindestbestand, Zielbestand, Passiv, Passivdatum, Bemerkung",
    hint: "Artikelart: Fertigungsteil, Halbfertigteil, Einkaufsteil, Verbrauchsmaterial oder Dienstleistung. Einheiten als Kürzel (z. B. kg, Stk, Sack). Neue Artikel brauchen Bezeichnung 1, Artikelart und Einheit.",
    exportPath: "/items/export",
  },
  prices: {
    label: "Preise",
    perm: "erp.prices.edit",
    columns:
      "Artikelnummer, Preisart (Einkauf/Verkauf), Preis (Pflicht); Brutto/Netto, Preisgruppe, Partnernummer, Währung, Preiseinheit, Ab Menge, Gültig ab, Gültig bis, Lieferanten-Artikelnummer",
    hint: "Brutto/Netto: „brutto“ oder „netto“ (leer = netto). Ein Preis mit gleichem Artikel, gleicher Preisart, Preisgruppe, Partner und „Gültig ab“ wird aktualisiert, sonst neu angelegt.",
    exportPath: null,
  },
  partners: {
    label: "Kunden und Lieferanten",
    perm: "erp.partners.edit",
    columns:
      "Partnernummer bzw. Kunden-Nr. oder Lieferanten-Nr. (Pflicht), Name1, Name2, Name3, Kunde, Lieferant, Straße, Haus-Nr., PLZ, Ort, Ortsteil, Telefon, E-Mail, Ansprechpartner, Zahlungsbedingung, Versandbedingung, Zahlungsart, Bemerkung",
    hint: "Ohne Spalten „Kunde“/„Lieferant“ unten wählen, ob die Datei Kunden oder Lieferanten enthält; vorhandene Partner erhalten die Kennzeichnung zusätzlich. Zahlungsbedingung, Versandbedingung und Zahlungsart müssen vorher unter „Einheiten & Gruppen“ angelegt sein (Zuordnung über Kennung oder Bezeichnung).",
    exportPath: "/partners/export",
  },
} as const;
type Kind = keyof typeof KINDS;

const STATUS: Record<string, string> = { new: "Neu", changed: "Geändert", unchanged: "Unverändert", error: "Fehler" };

/** CSV-Import mit Vorschau – erst nach Bestätigung wird gespeichert, alles oder nichts (ART-006). */
export function ErpImport({ me, initial }: { me: Me; initial?: string }) {
  const allowed = (Object.keys(KINDS) as Kind[]).filter((k) => can(me, KINDS[k].perm));
  const [kind, setKind] = useState<Kind>(allowed.includes(initial as Kind) ? (initial as Kind) : (allowed[0] ?? "items"));
  const [role, setRole] = useState<"column" | "customer" | "supplier">("column");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const send = async (step: "preview" | "execute") => {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("file", file);
    if (step === "execute" && result) form.append("checksum", result.checksum);
    if (kind === "partners") form.append("role", role);
    try {
      setResult(await api<ImportResult>(`${ERP}/imports/${kind}/${step}`, { method: "POST", form }));
      setConfirmed(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Die Datei konnte nicht verarbeitet werden.");
    } finally {
      setBusy(false);
    }
  };
  const reset = () => {
    setResult(null);
    setFile(null);
    setConfirmed(false);
    if (input.current) input.current.value = "";
  };

  const spec = KINDS[kind];
  const errors = result ? result.counts.error + result.file_errors.length : 0;
  const shown = result?.rows.filter((r) => showAll || r.status !== "unchanged") ?? [];

  return (
    <Section id="erp-import" title="CSV-Import">
      {!result && (
        <>
          <fieldset className="segmented">
            <legend>Was soll importiert werden?</legend>
            {allowed.map((k) => (
              <label key={k} className="checkbox" htmlFor={`imp-${k}`}>
                <input id={`imp-${k}`} type="radio" name="imp-kind" checked={kind === k} onChange={() => setKind(k)} />
                {KINDS[k].label}
              </label>
            ))}
          </fieldset>
          <p>
            Spalten: <code>{spec.columns}</code>
          </p>
          <p className="muted">
            {spec.hint} Leere Zellen ändern nichts. Zahlen mit Komma (1,5), Datum als TT.MM.JJJJ. Nummern bleiben Text –
            führende Nullen bleiben erhalten.
          </p>
          {spec.exportPath && can(me, "erp.items.csv") && (
            <p>
              <a href={`/api${ERP}${spec.exportPath}`} download>
                Aktuellen Bestand als CSV herunterladen
              </a>{" "}
              (als Vorlage)
            </p>
          )}
          {kind === "partners" && (
            <fieldset className="segmented">
              <legend>Die Datei enthält</legend>
              {(
                [
                  ["column", "laut Spalten „Kunde“ und „Lieferant“"],
                  ["customer", "Kunden"],
                  ["supplier", "Lieferanten"],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="checkbox" htmlFor={`imp-role-${value}`}>
                  <input id={`imp-role-${value}`} type="radio" name="imp-role" checked={role === value} onChange={() => setRole(value)} />
                  {label}
                </label>
              ))}
            </fieldset>
          )}
          <div className="form-grid">
            <label htmlFor="imp-file">CSV-Datei</label>
            <input
              id="imp-file"
              ref={input}
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <div>
              <button type="button" className="primary" disabled={!file || busy} onClick={() => void send("preview")}>
                {busy ? "Wird geprüft …" : "Datei prüfen (Vorschau)"}
              </button>
            </div>
          </div>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <>
          <p role="status" className={result.executed ? "success" : undefined}>
            {result.executed ? "Import ausgeführt: " : "Vorschau: "}
            {result.counts.new} neu · {result.counts.changed} geändert · {result.counts.unchanged} unverändert ·{" "}
            {result.counts.error} fehlerhaft
          </p>
          {result.file_errors.map((m) => (
            <p key={m} className="error" role="alert">
              {m}
            </p>
          ))}
          {result.file_warnings.map((m) => (
            <p key={m} className="info">
              {m}
            </p>
          ))}
          {result.rows.length > 0 && (
            <>
              <label className="checkbox" htmlFor="imp-all">
                <input id="imp-all" type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
                Auch unveränderte Zeilen zeigen
              </label>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Zeile</th>
                      <th scope="col">Nummer</th>
                      <th scope="col">Status</th>
                      <th scope="col">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.slice(0, 500).map((r) => (
                      <tr key={r.line} className={r.status === "error" ? "row-error" : ""}>
                        <td>{r.line}</td>
                        <td>{r.key ?? "–"}</td>
                        <td>{STATUS[r.status]}</td>
                        <td>
                          {r.errors.map((m) => (
                            <div key={m} className="error-text">
                              {m}
                            </div>
                          ))}
                          {Object.entries(r.changes).map(([field, [from, to]]) => (
                            <div key={field}>
                              {field}: {String(from ?? "(leer)")} → {String(to ?? "(leer)")}
                            </div>
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {shown.length > 500 && <p className="muted">Es werden die ersten 500 Zeilen gezeigt.</p>}
            </>
          )}
          {!result.executed && errors === 0 && result.counts.new + result.counts.changed > 0 && (
            <div className="form-grid">
              <label className="checkbox" htmlFor="imp-ok">
                <input id="imp-ok" type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                Ich habe die Vorschau geprüft.
              </label>
              <div>
                <button type="button" className="primary" disabled={!confirmed || busy} onClick={() => void send("execute")}>
                  Import ausführen
                </button>
              </div>
            </div>
          )}
          {!result.executed && errors > 0 && (
            <p className="error" role="alert">
              Die Datei enthält Fehler. Bitte korrigieren und erneut prüfen – es wird nichts gespeichert.
            </p>
          )}
          <button type="button" className="link" onClick={reset}>
            ← Neue Datei
          </button>
        </>
      )}
    </Section>
  );
}
