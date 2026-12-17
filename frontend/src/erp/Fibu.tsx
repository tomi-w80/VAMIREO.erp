import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, can, formatDate, formatDateTime, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { MailTemplates } from "../components/admin/AdminMailTemplates";
import { ERP, fmtMoney } from "./types";

const FIBU = `${ERP}/sales/fibu`;
const KINDS: Record<string, string> = { invoice: "Rechnung", credit: "Gutschrift", cancellation: "Stornorechnung" };
const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

type Settings = {
  consultant_number: number | null;
  client_number: number | null;
  account_length: number;
  fiscal_year_start: number;
  complete: boolean;
};
type Booking = {
  amount: string;
  side: string;
  debtor: string;
  contra: string;
  bu_key: string | null;
  cost_center: string | null;
  rate: string;
};
type Entry = {
  invoice_id: string;
  invoice_number: string | null;
  kind: string;
  invoice_date: string;
  customer: string;
  gross_total: string;
  bookings: Booking[];
  problems: string[];
};
type Preview = {
  date_from: string;
  date_to: string;
  fiscal_year_begin: string;
  settings_complete: boolean;
  entries: Entry[];
  ready: number;
  blocked: number;
  rows: number;
  balance: string;
  already_exported: number;
};
type Run = {
  id: string;
  number: string;
  date_from: string;
  date_to: string;
  invoice_count: number;
  row_count: number;
  balance: string;
  filename: string;
  sha256: string;
  created_at: string;
  created_by_name: string | null;
};

function iso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Erlöse an die Fibu: Ausgangsrechnungen als DATEV-Buchungsstapel (0.5.0, Nr. 86). */
export function FibuExport({ me }: { me: Me }) {
  const exporter = can(me, "erp.fibu.export");
  const [settings, setSettings] = useState<Settings | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const today = new Date();
  const [from, setFrom] = useState(iso(new Date(today.getFullYear(), today.getMonth(), 1)));
  const [to, setTo] = useState(iso(today));
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = useCallback(() => {
    api<Run[]>(`${FIBU}/exports`).then(setRuns).catch(() => setRuns([]));
  }, []);
  const loadSettings = useCallback(() => {
    api<Settings>(`${FIBU}/settings`)
      .then(setSettings)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Die Einstellungen konnten nicht geladen werden."));
  }, []);
  useEffect(loadRuns, [loadRuns]);
  useEffect(loadSettings, [loadSettings]);

  const check = useSubmit();
  const run = useSubmit(() => {
    loadRuns();
    setPreview(null);
  });
  const revert = useSubmit(loadRuns);

  const showPreview = (e?: FormEvent) => {
    e?.preventDefault();
    void check.run(async () => {
      setPreview(null);
      setPreview(await api<Preview>(`${FIBU}/preview?${new URLSearchParams({ date_from: from, date_to: to })}`));
    }, "Geprüft – es wurde noch nichts exportiert.");
  };

  return (
    <>
      <Section id="erp-fibu" title="Fibu-Export (DATEV)">
        <p className="muted">
          Exportiert ausgegebene Rechnungen, Gutschriften und Stornorechnungen eines Zeitraums als DATEV-Buchungsstapel für die
          Finanzbuchhaltung. Jeder Beleg wird nur einmal exportiert. Belege ohne Debitorenkonto beim Kunden oder ohne Gegenkonto in einer
          Position werden genannt und nicht exportiert.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {settings && !settings.complete && (
          <p className="info-box" role="note">
            Vor dem ersten Export bitte unten Berater- und Mandantennummer eintragen.
          </p>
        )}
        <form className="filter-row" onSubmit={showPreview}>
          <label htmlFor="fibu-from">Von</label>
          <input id="fibu-from" type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} required />
          <label htmlFor="fibu-to">Bis</label>
          <input id="fibu-to" type="date" value={to} min={from} max={iso(today)} onChange={(e) => setTo(e.target.value)} required />
          <button type="submit" disabled={check.busy}>
            Prüfen
          </button>
        </form>
        {check.feedback}
        {preview && (
          <PreviewTable
            preview={preview}
            canExport={exporter}
            busy={run.busy}
            onExport={() =>
              void run.run(async () => {
                const done = await api<{ export: Run; skipped: number }>(`${FIBU}/exports`, {
                  method: "POST",
                  body: { date_from: preview.date_from, date_to: preview.date_to },
                });
                return done;
              }, "Exportlauf angelegt – die Datei steht unten zum Herunterladen bereit.")
            }
          />
        )}
        {run.feedback}
      </Section>

      <Section id="erp-fibu-runs" title="Exportläufe">
        {runs.length === 0 ? (
          <p className="muted">Noch keine Exportläufe.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Lauf</th>
                  <th scope="col">Zeitraum</th>
                  <th scope="col">Belege</th>
                  <th scope="col">Buchungen</th>
                  <th scope="col">Saldo Debitoren</th>
                  <th scope="col">angelegt</th>
                  <th scope="col">
                    <span className="sr-only">Aktion</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td>{r.number}</td>
                    <td>
                      {formatDate(r.date_from)} – {formatDate(r.date_to)}
                    </td>
                    <td>{r.invoice_count}</td>
                    <td>{r.row_count}</td>
                    <td>{fmtMoney(r.balance)}</td>
                    <td>
                      {formatDateTime(r.created_at)}
                      {r.created_by_name ? `, ${r.created_by_name}` : ""}
                    </td>
                    <td className="button-row">
                      <a className="button-link small" href={`/api${FIBU}/exports/${r.id}/file`} download={r.filename}>
                        Datei herunterladen
                      </a>
                      {exporter && (
                        <button
                          type="button"
                          className="small"
                          disabled={revert.busy}
                          onClick={() =>
                            window.confirm(
                              `Exportlauf ${r.number} zurücknehmen? Nur tun, wenn die Fibu die Datei nicht eingelesen hat – die Belege werden wieder exportierbar.`,
                            ) && void revert.run(() => api(`${FIBU}/exports/${r.id}`, { method: "DELETE" }), "Exportlauf zurückgenommen.")
                          }
                        >
                          Zurücknehmen
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {revert.feedback}
      </Section>

      {settings && <SettingsForm settings={settings} editable={exporter} onSaved={loadSettings} />}
    </>
  );
}

function PreviewTable({ preview, canExport, busy, onExport }: { preview: Preview; canExport: boolean; busy: boolean; onExport: () => void }) {
  return (
    <div className="spaced">
      <p role="status">
        {preview.ready} Beleg(e) mit {preview.rows} Buchung(en) bereit, Saldo Debitoren {fmtMoney(preview.balance)}.
        {preview.blocked > 0 && ` ${preview.blocked} Beleg(e) mit Problemen werden nicht exportiert.`}
        {preview.already_exported > 0 && ` ${preview.already_exported} Beleg(e) des Zeitraums wurden schon exportiert.`}
      </p>
      {preview.entries.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Beleg</th>
                <th scope="col">Datum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Brutto</th>
                <th scope="col">Buchungen bzw. Probleme</th>
              </tr>
            </thead>
            <tbody>
              {preview.entries.map((e) => (
                <tr key={e.invoice_id} className={e.problems.length ? "row-warn" : ""}>
                  <td>
                    {KINDS[e.kind] ?? e.kind} {e.invoice_number}
                  </td>
                  <td>{formatDate(e.invoice_date)}</td>
                  <td>{e.customer}</td>
                  <td>{fmtMoney(e.gross_total)}</td>
                  <td>
                    {e.problems.length > 0 ? (
                      <ul className="plain-list">
                        {e.problems.map((p) => (
                          <li key={p}>
                            <span className="badge badge--warn">Problem</span> {p}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <ul className="plain-list">
                        {e.bookings.map((b, i) => (
                          <li key={i}>
                            {fmtMoney(b.amount)} {b.side} · Debitor {b.debtor} an {b.contra}
                            {b.bu_key ? ` · BU ${b.bu_key}` : ""}
                            {b.cost_center ? ` · KOST1 ${b.cost_center}` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canExport && (
        <div className="button-row">
          <button type="button" className="primary" disabled={busy || preview.ready === 0 || !preview.settings_complete} onClick={onExport}>
            Exportlauf anlegen
          </button>
        </div>
      )}
    </div>
  );
}

function SettingsForm({ settings, editable, onSaved }: { settings: Settings; editable: boolean; onSaved: () => void }) {
  const [consultant, setConsultant] = useState(settings.consultant_number?.toString() ?? "");
  const [client, setClient] = useState(settings.client_number?.toString() ?? "");
  const [length, setLength] = useState(String(settings.account_length));
  const [start, setStart] = useState(String(settings.fiscal_year_start));
  const save = useSubmit(onSaved);
  const num = (v: string) => (v.trim() ? Number(v.trim()) : null);
  return (
    <Section id="erp-fibu-settings" title="DATEV-Einstellungen">
      <p className="muted">
        Angaben aus der Fibu bzw. von der Steuerberatung. Debitorenkonten haben eine Stelle mehr als die Sachkontenlänge. BU-Schlüssel je
        Steuersatz stehen unter Einheiten & Gruppen → Steuersätze.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void save.run(
            () =>
              api(`${FIBU}/settings`, {
                method: "PUT",
                body: {
                  consultant_number: num(consultant),
                  client_number: num(client),
                  account_length: Number(length),
                  fiscal_year_start: Number(start),
                },
              }),
            "Einstellungen gespeichert.",
          );
        }}
      >
        <label htmlFor="fibu-consultant">Beraternummer</label>
        <input id="fibu-consultant" inputMode="numeric" value={consultant} disabled={!editable} onChange={(e) => setConsultant(e.target.value)} />
        <label htmlFor="fibu-client">Mandantennummer</label>
        <input id="fibu-client" inputMode="numeric" value={client} disabled={!editable} onChange={(e) => setClient(e.target.value)} />
        <label htmlFor="fibu-length">Sachkontenlänge</label>
        <select id="fibu-length" value={length} disabled={!editable} onChange={(e) => setLength(e.target.value)}>
          {[4, 5, 6, 7, 8].map((n) => (
            <option key={n} value={n}>
              {n} Stellen (Debitoren {n + 1})
            </option>
          ))}
        </select>
        <label htmlFor="fibu-start">Beginn des Wirtschaftsjahres</label>
        <select id="fibu-start" value={start} disabled={!editable} onChange={(e) => setStart(e.target.value)}>
          {MONTHS.map((m, i) => (
            <option key={m} value={i + 1}>
              {m}
            </option>
          ))}
        </select>
        {editable && (
          <div>
            <button type="submit" className="primary" disabled={save.busy}>
              Speichern
            </button>
          </div>
        )}
      </form>
      {save.feedback}
    </Section>
  );
}

/** Einstellungen → E-Mail-Texte: Vorlagen für den Versand der Belege (0.5.0, Nr. 86). */
export function MailTexts() {
  return (
    <MailTemplates
      base={`${ERP}/mail-texts`}
      id="erp-mail-texts"
      title="E-Mail-Texte für Belege"
      intro="Vorlage je Belegart. Beim Senden ist der Text damit vorbelegt und lässt sich für den einzelnen Versand noch ändern."
    />
  );
}
