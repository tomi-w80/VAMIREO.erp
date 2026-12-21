import { useCallback, useEffect, useState } from "react";
import { api, can, formatDateTime, type Me } from "../api";
import { Section, useSubmit } from "../components/admin/common";
import type { ErpPage } from "./ErpHome";
import {
  ERP,
  fmtNum,
  numInput,
  type DemandSource,
  type MakeProposal,
} from "./types";

type Open = (page: ErpPage, extra?: string) => void;
const BASE = `${ERP}/production-proposals`;

const KIND_LABELS: Record<string, string> = {
  sales_order: "Kundenauftrag",
  production_order: "Fertigungsauftrag",
  proposal: "Stückliste von",
  min_stock: "Mindestbestand",
};

/** Menge für die Anzeige: höchstens drei Nachkommastellen (40.103572 → 40,104) */
export function qty(value: string | null | undefined): string {
  if (!value) return fmtNum(value);
  const n = Number(value);
  if (!Number.isFinite(n)) return fmtNum(value);
  return fmtNum(String(Math.round(n * 1000) / 1000));
}

/** Herkunft eines Bedarfs (VOR-007): Kundenauftrag, Fertigungsauftrag, übergeordneter Artikel. */
export function SourceList({
  sources,
  unit,
  onOpen,
}: {
  sources: DemandSource[] | undefined;
  unit: string;
  onOpen?: Open;
}) {
  if (!sources?.length) return null;
  return (
    <span className="source-list">
      Bedarf aus:{" "}
      {sources.map((s, i) => (
        <span key={`${s.kind}-${s.label}-${i}`}>
          {i > 0 && " · "}
          {s.kind === "min_stock" ? (
            <>
              Mindestbestand {qty(s.quantity)} {unit}
            </>
          ) : (
            <>
              {KIND_LABELS[s.kind] ?? s.kind}{" "}
              {onOpen &&
              s.id &&
              (s.kind === "sales_order" || s.kind === "production_order") ? (
                <button
                  type="button"
                  className="link"
                  onClick={() =>
                    onOpen(
                      s.kind === "sales_order" ? "sales-orders" : "production",
                      s.id ?? undefined,
                    )
                  }
                >
                  {s.label}
                </button>
              ) : (
                s.label
              )}{" "}
              ({qty(s.quantity)} {unit})
            </>
          )}
        </span>
      ))}
    </span>
  );
}

/** Eingabe „1,5“ → „1.5“; leer → null */
function toNum(value: string): string | null {
  const v = value.trim().replace(/\./g, "").replace(",", ".");
  return v ? v : null;
}

function QuantityCell({
  proposal,
  busy,
  onSave,
}: {
  proposal: MakeProposal;
  busy: boolean;
  onSave: (value: string | null) => void;
}) {
  const manual = proposal.manual_quantity ?? null;
  const [value, setValue] = useState(numInput(manual));
  // Nur nachziehen, wenn sich die gespeicherte Menge ändert – ein Effekt beim
  // ersten Anzeigen konnte eine schnelle Eingabe wieder überschreiben.
  const [synced, setSynced] = useState(manual);
  if (manual !== synced) {
    setSynced(manual);
    setValue(numInput(manual));
  }
  const commit = () => {
    const next = toNum(value);
    if ((next ?? null) === (manual ?? null)) return;
    onSave(next);
  };
  return (
    <span className="qty-cell">
      <input
        className="qty-input"
        inputMode="decimal"
        aria-label={`Fertigungsmenge ${proposal.item_number}`}
        placeholder={fmtNum(proposal.calculated_quantity)}
        value={value}
        disabled={busy}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit();
          }
        }}
      />{" "}
      {proposal.unit}
      <span className="field-hint block">
        {manual !== null ? (
          <>
            von Hand · berechnet {fmtNum(proposal.calculated_quantity)}{" "}
            <button
              type="button"
              className="link"
              disabled={busy}
              onClick={() => onSave(null)}
            >
              zurücksetzen
            </button>
          </>
        ) : (
          "berechnet"
        )}
      </span>
    </span>
  );
}

/** Fertigungsvorschläge (0.32.0, VOR-003/007, Nr. 54): Bedarf aus Mindestbestand, Kundenaufträgen
 * und übergeordneten Stücklisten; Freigabe erzeugt einen geplanten Fertigungsauftrag. */
export function ProductionProposals({ me, onOpen }: { me: Me; onOpen: Open }) {
  const [state, setState] = useState<"open" | "closed">("open");
  const [rows, setRows] = useState<MakeProposal[] | null>(null);
  const action = useSubmit();
  const manage = can(me, "erp.production.manage");

  const load = useCallback(() => {
    api<MakeProposal[]>(`${BASE}?state=${state}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state]);
  useEffect(load, [load]);

  const check = () =>
    void action.run(async () => {
      const r = await api<{ open: number; created: number; closed: number }>(
        `${BASE}/check`,
        { method: "POST" },
      );
      load();
      return r;
    }, "Bedarf geprüft.");
  const setQuantity = (p: MakeProposal, value: string | null) =>
    void action.run(
      async () => {
        await api(`${BASE}/${p.id}/quantity`, {
          method: "PUT",
          body: { quantity: value },
        });
        load();
      },
      value === null
        ? "Wieder die berechnete Menge."
        : "Fertigungsmenge geändert – die Stückliste wird mit dieser Menge aufgelöst.",
    );
  const release = (p: MakeProposal) =>
    void action.run(async () => {
      const r = await api<{ order_id: string; order_number: string }>(
        `${BASE}/${p.id}/release`,
        { method: "POST" },
      );
      onOpen("production", r.order_id);
    }, "Fertigungsauftrag angelegt.");

  return (
    <Section
      id="erp-production-proposals"
      title="Fertigungsvorschläge"
      actions={
        manage ? (
          <button type="button" disabled={action.busy} onClick={check}>
            Bedarf prüfen
          </button>
        ) : undefined
      }
    >
      <p className="field-hint">
        Ermittelt = Lagerbestand + in Fertigung − Bedarf. Bedarf entsteht aus
        bestätigten, nicht gelieferten Kundenaufträgen, aus dem Material offener
        Fertigungsaufträge und aus übergeordneten Stücklisten. Liegt der
        ermittelte Bestand unter dem Mindestbestand oder unter 0, schlägt
        VAMIREO die Menge bis zum Sollbestand vor – mit Mindestlos und Rundung.
        Einkaufsteile und Verbrauchsmaterial erscheinen unter Bestellvorschläge.
      </p>
      <form className="filter-bar" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="pp-state" className="sr-only">
          Anzeigen
        </label>
        <select
          id="pp-state"
          value={state}
          onChange={(e) => setState(e.target.value as "open" | "closed")}
        >
          <option value="open">Offene Vorschläge</option>
          <option value="closed">Erledigte und freigegebene</option>
        </select>
      </form>
      {action.feedback}
      {rows && rows.length === 0 && (
        <p className="muted">
          {state === "open"
            ? "Keine offenen Fertigungsvorschläge – kein Bedarf."
            : "Noch keine erledigten Vorschläge."}
        </p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table className="proposal-table">
            <thead>
              <tr>
                <th scope="col">Artikel</th>
                <th scope="col" className="num">
                  Lager&shy;bestand
                </th>
                <th scope="col" className="num">
                  in Fertigung
                </th>
                <th scope="col" className="num">
                  Bedarf
                </th>
                <th scope="col" className="num">
                  ermittelt
                </th>
                <th scope="col" className="num">
                  Mindest / Soll
                </th>
                <th scope="col" className="num">
                  Vorschlag
                </th>
                <th scope="col">Aktion</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <ProposalRows
                  key={p.id}
                  p={p}
                  manage={manage}
                  busy={action.busy}
                  onQuantity={setQuantity}
                  onRelease={release}
                  onOpen={onOpen}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function ProposalRows({
  p,
  manage,
  busy,
  onQuantity,
  onRelease,
  onOpen,
}: {
  p: MakeProposal;
  manage: boolean;
  busy: boolean;
  onQuantity: (p: MakeProposal, value: string | null) => void;
  onRelease: (p: MakeProposal) => void;
  onOpen: Open;
}) {
  const lot = [
    p.min_lot && `Mindestlos ${fmtNum(p.min_lot)}`,
    p.lot_rounding && `Rundung ${fmtNum(p.lot_rounding)}`,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <>
      <tr className="proposal-main">
        <td>
          <button
            type="button"
            className="link"
            onClick={() => onOpen("items", p.item_id)}
          >
            {p.item_number}
          </button>{" "}
          {p.item_name}
        </td>
        <td className="num">{qty(p.stock)}</td>
        <td className="num">{qty(p.in_production)}</td>
        <td className="num">{qty(p.demand)}</td>
        <td className="num">
          <strong>{qty(p.effective)}</strong>
        </td>
        <td className="num">
          {fmtNum(p.min_stock)} / {fmtNum(p.target_stock)}
        </td>
        <td className="num">
          {p.status === "open" && manage ? (
            <QuantityCell
              proposal={p}
              busy={busy}
              onSave={(v) => onQuantity(p, v)}
            />
          ) : (
            <strong>
              {fmtNum(p.quantity)} {p.quantity ? p.unit : ""}
            </strong>
          )}
        </td>
        <td>
          {p.status === "open" && manage && (
            <button
              type="button"
              className="primary small"
              disabled={busy || !p.can_release}
              onClick={() => onRelease(p)}
            >
              Freigeben
            </button>
          )}
          {p.status === "open" && p.without_bom && (
            <span className="field-hint"> ohne Stückliste</span>
          )}
          {p.status === "released" && p.order_id && (
            <button
              type="button"
              className="link"
              onClick={() => onOpen("production", p.order_id ?? undefined)}
            >
              {p.order_number}
            </button>
          )}
          {p.status === "done" && <span className="muted">erledigt</span>}
        </td>
      </tr>
      <tr className="proposal-sub">
        <td colSpan={8}>
          <SourceList sources={p.sources} unit={p.unit} onOpen={onOpen} />
          {lot && <span className="field-hint block">{lot}</span>}
          {p.issues.map((i) => (
            <span key={i.code} className="error block">
              {i.text}
            </span>
          ))}
          {p.status !== "open" && (
            <span className="field-hint block">
              {p.status === "released" ? "freigegeben" : "erledigt"}{" "}
              {formatDateTime(p.released_at ?? p.closed_at)}
            </span>
          )}
        </td>
      </tr>
    </>
  );
}
