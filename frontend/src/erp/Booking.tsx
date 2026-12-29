import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { api, ApiError, can, formatDate, type Me } from "../api";
import { Section } from "../components/admin/common";
import { ItemThumb } from "./ItemPhotos";
import { LabelPanel } from "./Labels";
import { findItemByCode, ScanButton } from "./Scanner";
import {
  ERP,
  fmtNum,
  MOVEMENT_LABELS,
  newKey,
  toNum,
  QUALITY_LABELS,
  type BatchSuggestion,
  type BinStock,
  type ItemSummary,
  type Movement,
  type MovementKind,
  type Reason,
  type Warehouse,
} from "./types";

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

type Draft = {
  item: ItemSummary | null;
  bin: string;
  toBin: string;
  quantity: string;
  unit: "base" | "pack";
  direction: "in" | "out";
  reason: string;
  reference: string;
  note: string;
  date: string;
  /** Chargen (0.30.0): beim Zugang neue oder vorhandene Charge */
  batchMode: "new" | "existing";
  batchId: string;
  batchNumber: string;
  supplierBatch: string;
  origin: string;
  bestBefore: string;
  legacy: boolean;
};

const blank = (): Draft => ({
  item: null,
  bin: "",
  toBin: "",
  quantity: "",
  unit: "base",
  direction: "in",
  reason: "",
  reference: "",
  note: "",
  date: today(),
  batchMode: "new",
  batchId: "",
  batchNumber: "",
  supplierBatch: "",
  origin: "",
  bestBefore: "",
  legacy: false,
});

/** Handbuchung: Einlagern, Auslagern, Umlagern, Anfangsbestand, Korrektur (LAG-003, UI-ERP-005). */
export function Booking({ me, initial }: { me: Me; initial?: string }) {
  const kinds: MovementKind[] = can(me, "erp.stock.post") ? ["receipt", "issue", "transfer"] : [];
  if (can(me, "erp.stock.correct")) kinds.push("initial", "correction");
  const [kind, setKind] = useState<MovementKind>(
    kinds.includes(initial as MovementKind) ? (initial as MovementKind) : (kinds[0] ?? "receipt"),
  );
  const [draft, setDraft] = useState<Draft>(blank);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [reasons, setReasons] = useState<Reason[]>([]);
  const [stock, setStock] = useState<BinStock[]>([]);
  const [search, setSearch] = useState("");
  const [hits, setHits] = useState<ItemSummary[]>([]);
  const [step, setStep] = useState<"edit" | "confirm" | "done">("edit");
  const [result, setResult] = useState<Movement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [labels, setLabels] = useState(false);
  const [batches, setBatches] = useState<BatchSuggestion[]>([]);
  const key = useRef<string>(newKey());

  useEffect(() => {
    api<Warehouse[]>(`${ERP}/warehouses`).then(setWarehouses).catch(() => {});
    api<Reason[]>(`${ERP}/stock/reasons`).then(setReasons).catch(() => {});
  }, []);
  useEffect(() => {
    if (!search.trim() || draft.item) {
      setHits([]);
      return;
    }
    const t = window.setTimeout(() => {
      api<{ items: ItemSummary[] }>(`${ERP}/items?limit=8&q=${encodeURIComponent(search.trim())}`)
        .then((page) => setHits(page.items))
        .catch(() => setHits([]));
    }, 200);
    return () => window.clearTimeout(t);
  }, [search, draft.item]);
  useEffect(() => {
    if (!draft.item) return setStock([]);
    api<BinStock[]>(`${ERP}/stock/items/${draft.item.id}`).then(setStock).catch(() => setStock([]));
  }, [draft.item, result]);

  const lot = !!draft.item?.lot_managed;
  // Chargen des Artikels (auf dem gewählten Platz) in der Reihenfolge FIFO/FEFO
  useEffect(() => {
    if (!draft.item?.lot_managed) return setBatches([]);
    const params = new URLSearchParams({ item_id: draft.item.id });
    api<BatchSuggestion[]>(`${ERP}/batches-suggest?${params}`)
      .then((list) => setBatches(Array.isArray(list) ? list : []))
      .catch(() => setBatches([]));
  }, [draft.item, result]);
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  /** QR-Code/Barcode: Artikel direkt übernehmen, sonst als Suchtext stehen lassen */
  const scanned = async (code: string) => {
    setError(null);
    const item = await findItemByCode(code).catch(() => null);
    if (item) {
      set({ item });
      setSearch("");
    } else {
      setSearch(code);
      setError(`Kein Artikel mit der Nummer oder dem Barcode „${code}“ gefunden.`);
    }
  };
  const outgoing = kind === "issue" || kind === "transfer" || (kind === "correction" && draft.direction === "out");
  const direction = kind === "transfer" ? "transfer" : kind === "issue" ? "out" : kind === "correction" ? draft.direction : "in";
  const reasonChoices = reasons.filter((r) => r.is_active && (r.direction === direction || (direction !== "transfer" && r.direction === "both")));
  const active = warehouses.filter((w) => w.is_active);
  const qtyOn = (binId: string) => {
    const rows = stock.filter((s) => s.bin_id === binId);
    return rows.length ? String(rows.reduce((sum, s) => sum + Number(s.quantity), 0)) : undefined;
  };
  const incoming = kind === "initial" || kind === "receipt" || (kind === "correction" && draft.direction === "in");
  const onBin = batches.filter((b) => b.bin_id === draft.bin);
  const chosenBatch = batches.find((b) => b.batch_id === draft.batchId && (!outgoing || b.bin_id === draft.bin));
  // Vorschlag: erste freigegebene Charge auf dem Platz (Entnahmestrategie des Artikels)
  useEffect(() => {
    if (!lot || incoming || !draft.bin) return;
    if (onBin.some((b) => b.batch_id === draft.batchId)) return;
    const first = onBin.find((b) => b.usable) ?? onBin[0];
    const next = first?.batch_id ?? "";
    if (next !== draft.batchId) setDraft((d) => ({ ...d, batchId: next }));
  }, [lot, incoming, draft.bin, draft.batchId, onBin]);
  const bins = useMemo(
    () => active.flatMap((w) => w.bins.filter((b) => b.is_active).map((b) => ({ id: b.id, label: `${w.code} ${w.name} – ${b.code}`, warehouse: w }))),
    [active],
  );
  const binLabel = (id: string) => bins.find((b) => b.id === id)?.label ?? "–";
  const quantity = toNum(draft.quantity);
  const converted =
    draft.unit === "pack" && draft.item?.pack_quantity && quantity
      ? String(Number(quantity) * Number(draft.item.pack_quantity))
      : quantity;

  const chooseKind = (k: MovementKind) => {
    setKind(k);
    setDraft((d) => ({ ...d, reason: "", toBin: "" }));
    setStep("edit");
    setError(null);
  };
  const review = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!draft.item) return setError("Bitte einen Artikel wählen.");
    if (!draft.bin) return setError("Bitte einen Lagerplatz wählen.");
    if (kind === "transfer" && (!draft.toBin || draft.toBin === draft.bin)) return setError("Bitte einen anderen Ziel-Lagerplatz wählen.");
    if (!quantity || Number(quantity) <= 0) return setError("Bitte eine Menge größer als 0 eingeben.");
    if (kind !== "transfer" && kind !== "initial" && !draft.reason) return setError("Bitte einen Grund wählen.");
    if (lot) {
      if ((!incoming || draft.batchMode === "existing") && !draft.batchId) return setError("Bitte eine Charge wählen.");
      if (incoming && draft.batchMode === "new" && draft.item?.batch_numbering === "manual" && !draft.batchNumber.trim())
        return setError("Bitte die Chargennummer eintragen (Vergabe von Hand).");
    }
    key.current = newKey(); // neuer Vorgang – Wiederholungen dieses Vorgangs nutzen denselben Schlüssel
    setStep("confirm");
  };
  const submit = async () => {
    if (!draft.item) return;
    setBusy(true);
    setError(null);
    try {
      const movement = await api<Movement>(`${ERP}/stock/movements`, {
        method: "POST",
        body: {
          kind,
          item_id: draft.item.id,
          quantity,
          unit: draft.unit,
          bin_id: draft.bin,
          to_bin_id: kind === "transfer" ? draft.toBin : null,
          direction: kind === "correction" ? draft.direction : null,
          reason_id: draft.reason || null,
          reference: draft.reference.trim() || null,
          note: draft.note.trim() || null,
          booking_date: draft.date,
          idempotency_key: key.current,
          ...batchBody(),
        },
      });
      setResult(movement);
      setStep("done");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Die Buchung ist fehlgeschlagen.");
      if (!(e instanceof ApiError) || e.status === 0) {
        // keine Antwort: mit demselben Schlüssel erneut senden ist sicher
      } else {
        setStep("edit");
      }
    } finally {
      setBusy(false);
    }
  };
  const batchBody = () => {
    if (!lot) return {};
    if (!incoming || draft.batchMode === "existing") return { batch_id: draft.batchId };
    return {
      new_batch: {
        batch_number: draft.batchNumber.trim() || null,
        supplier_batch_number: draft.legacy ? null : draft.supplierBatch.trim() || null,
        origin_country: draft.origin.trim() || null,
        best_before: draft.bestBefore || null,
        legacy: kind === "initial" && draft.legacy,
      },
    };
  };
  const reverse = async () => {
    if (!result || !window.confirm(`Beleg ${result.doc_number} stornieren?`)) return;
    setBusy(true);
    try {
      const storno = await api<Movement>(`${ERP}/stock/movements/${result.id}/reverse`, { method: "POST" });
      setResult({ ...result, reversed_by: storno.doc_number, can_reverse: false });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Storno fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  };
  const next = (keepItem: boolean) => {
    setDraft((d) => ({
      ...blank(),
      item: keepItem ? d.item : null,
      bin: keepItem ? d.bin : "",
      reason: d.reason,
      batchMode: d.batchMode,
    }));
    if (!keepItem) setSearch("");
    setResult(null);
    setLabels(false);
    setStep("edit");
  };

  if (kinds.length === 0) {
    return (
      <Section id="erp-book" title="Buchen">
        <p className="muted">Sie dürfen Bestände ansehen, aber nicht buchen.</p>
      </Section>
    );
  }

  return (
    <Section id="erp-book" title="Buchen">
      <div className="akte-tabs" role="tablist" aria-label="Buchungsart">
        {kinds.map((k) => (
          <button key={k} type="button" role="tab" aria-selected={kind === k} className="akte-tab" onClick={() => chooseKind(k)}>
            {MOVEMENT_LABELS[k]}
          </button>
        ))}
      </div>

      {step === "done" && result && (
        <div className="booking-done" role="status">
          <p className="success">
            Gebucht: Beleg <strong>{result.doc_number}</strong>
            {result.reversed_by && ` – storniert durch ${result.reversed_by}`}
          </p>
          <ul className="plain-list">
            {result.lines.map((l, i) => (
              <li key={i}>
                {l.item_number} {l.item_name}: {Number(l.quantity) > 0 ? "+" : ""}
                {fmtNum(l.quantity)} {l.unit}
                {l.entered && ` (${l.entered})`} · {l.warehouse} / {l.bin}
                {l.batch_number && <> · Charge <strong>{l.batch_number}</strong></>}
              </li>
            ))}
          </ul>
          <div className="button-row">
            <button type="button" className="primary" onClick={() => next(true)}>
              Weitere Buchung mit diesem Artikel
            </button>
            <button type="button" onClick={() => next(false)}>
              Neue Buchung
            </button>
            {kind !== "issue" && !result.reversed_by && (
              <button type="button" aria-expanded={labels} onClick={() => setLabels(!labels)}>
                Etiketten drucken
              </button>
            )}
            {result.can_reverse && !result.reversed_by && (
              <button type="button" className="danger" disabled={busy} onClick={() => void reverse()}>
                Stornieren
              </button>
            )}
          </div>
          {labels && draft.item && lot && result.lines[0]?.batch_id && (
            <p>
              <a
                className="button-link"
                target="_blank"
                rel="noopener"
                href={`/api${ERP}/labels/batches.pdf?batches=${result.lines[result.lines.length - 1].batch_id}:${
                  draft.unit === "pack" && quantity ? Math.max(1, Math.ceil(Number(quantity))) : 1
                }`}
              >
                Chargenetiketten öffnen (PDF)
              </a>
            </p>
          )}
          {labels && draft.item && !lot && (
            <LabelPanel
              items={[
                {
                  ...draft.item,
                  // je Karton/Sack ein Etikett, sonst eines
                  copies: draft.unit === "pack" && quantity ? Math.max(1, Math.ceil(Number(quantity))) : 1,
                },
              ]}
              onClose={() => setLabels(false)}
            />
          )}
        </div>
      )}

      {step !== "done" && (
        <form className="form-grid booking" onSubmit={review}>
          <label htmlFor="bk-item">Artikel</label>
          {draft.item ? (
            <div className="chosen">
              <ItemThumb item={draft.item} size="medium" />
              <strong>{draft.item.item_number}</strong> {draft.item.name1}
              {draft.item.name2 && <span className="muted"> · {draft.item.name2}</span>}
              <button type="button" className="link" disabled={step === "confirm"} onClick={() => set({ item: null, bin: "", toBin: "", unit: "base", batchId: "" })}>
                ändern
              </button>
            </div>
          ) : (
            <>
              <div className="scan-field">
                <input
                  id="bk-item"
                  type="search"
                  autoComplete="off"
                  placeholder="Artikelnummer, Bezeichnung oder Barcode"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={(e) => {
                    // Scanner schickt Enter: bei genau einem Treffer direkt übernehmen
                    if (e.key === "Enter" && hits.length === 1) {
                      e.preventDefault();
                      set({ item: hits[0] });
                    }
                  }}
                />
                <ScanButton label="Artikel mit Kamera scannen" onScan={(code) => void scanned(code)} />
              </div>
              {hits.length > 0 && (
                <ul className="pick-list" aria-label="Treffer">
                  {hits.map((h) => (
                    <li key={h.id}>
                      <button type="button" onClick={() => set({ item: h })}>
                        <ItemThumb item={h} />
                        <strong>{h.item_number}</strong> {h.name1} <span className="muted">{h.unit}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          {draft.item && stock.length > 0 && (
            <p className="muted">
              Bestand:{" "}
              {stock
                .map(
                  (s) =>
                    `${s.warehouse} / ${s.bin}${s.batch_number ? ` (${s.batch_number})` : ""}: ${fmtNum(s.quantity)} ${draft.item?.unit}`,
                )
                .join(" · ")}
            </p>
          )}
          {lot && (
            <p className="field-hint">
              Chargenpflichtig – {incoming ? "der Zugang bekommt eine Charge." : "bitte die Charge auf dem Lagerplatz wählen."}
            </p>
          )}

          {kind === "correction" && (
            <fieldset className="segmented" disabled={step === "confirm"}>
              <legend>Korrektur als</legend>
              {(["in", "out"] as const).map((d) => (
                <label key={d} className="checkbox" htmlFor={`bk-dir-${d}`}>
                  <input id={`bk-dir-${d}`} type="radio" name="bk-dir" checked={draft.direction === d} onChange={() => set({ direction: d, reason: "" })} />
                  {d === "in" ? "Zugang (+)" : "Abgang (−)"}
                </label>
              ))}
            </fieldset>
          )}

          <label htmlFor="bk-bin">{kind === "transfer" ? "Von Lagerplatz" : outgoing ? "Aus Lagerplatz" : "In Lagerplatz"}</label>
          <select id="bk-bin" value={draft.bin} disabled={step === "confirm"} onChange={(e) => set({ bin: e.target.value, batchId: incoming ? draft.batchId : "" })} required>
            <option value="">– bitte wählen –</option>
            {active.map((w) => (
              <optgroup key={w.id} label={`${w.code} ${w.name}`}>
                {w.bins
                  .filter((b) => b.is_active)
                  .map((b) => {
                    const q = qtyOn(b.id);
                    return (
                      <option key={b.id} value={b.id} disabled={outgoing && !q}>
                        {b.code}
                        {b.is_default ? " (Standard)" : ""}
                        {q ? ` – ${fmtNum(q)} ${draft.item?.unit ?? ""}` : ""}
                      </option>
                    );
                  })}
              </optgroup>
            ))}
          </select>
          {active.length === 0 && <p className="error">Ihnen ist kein Lager zugeordnet.</p>}

          {lot && !incoming && (
            <>
              <label htmlFor="bk-batch">Charge</label>
              <select
                id="bk-batch"
                value={draft.batchId}
                disabled={step === "confirm" || !draft.bin}
                onChange={(e) => set({ batchId: e.target.value })}
                required
              >
                <option value="">{draft.bin ? "– bitte wählen –" : "– erst Lagerplatz wählen –"}</option>
                {onBin.map((b) => (
                  <option key={b.batch_id} value={b.batch_id} disabled={kind === "issue" && !b.usable}>
                    {b.batch_number} – {fmtNum(b.quantity)} {draft.item?.unit}
                    {b.best_before ? ` · MHD ${formatDate(b.best_before)}` : ""}
                    {b.usable ? "" : ` · ${QUALITY_LABELS[b.quality_status]}`}
                  </option>
                ))}
              </select>
              {draft.bin && onBin.length === 0 && <p className="error">Auf diesem Platz liegt keine Charge des Artikels.</p>}
            </>
          )}
          {lot && incoming && (
            <fieldset className="batch-new" disabled={step === "confirm"}>
              <legend>Charge</legend>
              <label className="checkbox" htmlFor="bk-bm-new">
                <input id="bk-bm-new" type="radio" name="bk-bm" checked={draft.batchMode === "new"} onChange={() => set({ batchMode: "new" })} />
                Neue Charge
              </label>
              <label className="checkbox" htmlFor="bk-bm-old">
                <input id="bk-bm-old" type="radio" name="bk-bm" checked={draft.batchMode === "existing"} onChange={() => set({ batchMode: "existing" })} />
                Vorhandene Charge ergänzen
              </label>
              {draft.batchMode === "existing" ? (
                <>
                  <label htmlFor="bk-batch-old">Charge</label>
                  <select id="bk-batch-old" value={draft.batchId} onChange={(e) => set({ batchId: e.target.value })} required>
                    <option value="">– bitte wählen –</option>
                    {[...new Map(batches.map((b) => [b.batch_id, b])).values()].map((b) => (
                      <option key={b.batch_id} value={b.batch_id}>
                        {b.batch_number}
                        {b.supplier_batch_number ? ` (Lieferant ${b.supplier_batch_number})` : ""}
                      </option>
                    ))}
                  </select>
                </>
              ) : (
                <>
                  {draft.item?.batch_numbering === "manual" ? (
                    <>
                      <label htmlFor="bk-bnr">Chargennummer</label>
                      <input id="bk-bnr" maxLength={40} value={draft.batchNumber} onChange={(e) => set({ batchNumber: e.target.value })} />
                    </>
                  ) : (
                    <p className="field-hint">Die Chargennummer vergibt VAMIREO (z. B. RM-JJJJMMTT-0001).</p>
                  )}
                  {kind === "initial" && (
                    <label className="checkbox" htmlFor="bk-legacy">
                      <input id="bk-legacy" type="checkbox" checked={draft.legacy} onChange={(e) => set({ legacy: e.target.checked, supplierBatch: "" })} />
                      Altbestand – Lieferantencharge unbekannt
                    </label>
                  )}
                  {!draft.legacy && (
                    <>
                      <label htmlFor="bk-sbatch">
                        Lieferantencharge <span className="field-hint">optional, wie auf dem Sack/Karton</span>
                      </label>
                      <input id="bk-sbatch" maxLength={60} value={draft.supplierBatch} onChange={(e) => set({ supplierBatch: e.target.value })} />
                    </>
                  )}
                  <label htmlFor="bk-origin">
                    Ursprungsland <span className="field-hint">optional</span>
                  </label>
                  <input id="bk-origin" maxLength={60} value={draft.origin} onChange={(e) => set({ origin: e.target.value })} />
                  <label htmlFor="bk-mhd">
                    Mindesthaltbarkeit{" "}
                    <span className="field-hint">
                      {draft.item?.best_before_required ? "Pflicht, sofern keine Standardhaltbarkeit hinterlegt ist" : "optional"}
                    </span>
                  </label>
                  <input id="bk-mhd" type="date" value={draft.bestBefore} onChange={(e) => set({ bestBefore: e.target.value })} />
                </>
              )}
            </fieldset>
          )}

          {kind === "transfer" && (
            <>
              <label htmlFor="bk-to">Nach Lagerplatz</label>
              <select id="bk-to" value={draft.toBin} disabled={step === "confirm"} onChange={(e) => set({ toBin: e.target.value })} required>
                <option value="">– bitte wählen –</option>
                {active.map((w) => (
                  <optgroup key={w.id} label={`${w.code} ${w.name}`}>
                    {w.bins
                      .filter((b) => b.is_active && b.id !== draft.bin)
                      .map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.code}
                          {b.is_default ? " (Standard)" : ""}
                        </option>
                      ))}
                  </optgroup>
                ))}
              </select>
            </>
          )}

          <label htmlFor="bk-qty">Menge</label>
          <div className="qty-row">
            <input
              id="bk-qty"
              inputMode="decimal"
              autoComplete="off"
              value={draft.quantity}
              disabled={step === "confirm"}
              onChange={(e) => set({ quantity: e.target.value })}
              required
            />
            {draft.item?.pack_unit ? (
              <select aria-label="Einheit" value={draft.unit} disabled={step === "confirm"} onChange={(e) => set({ unit: e.target.value as "base" | "pack" })}>
                <option value="base">{draft.item.unit}</option>
                <option value="pack">
                  {draft.item.pack_unit} (je {fmtNum(draft.item.pack_quantity)} {draft.item.unit})
                </option>
              </select>
            ) : (
              <span>{draft.item?.unit}</span>
            )}
          </div>

          {kind !== "transfer" && (
            <>
              <label htmlFor="bk-reason">Grund{kind === "initial" && <span className="field-hint"> optional</span>}</label>
              <select id="bk-reason" value={draft.reason} disabled={step === "confirm"} onChange={(e) => set({ reason: e.target.value })} required={kind !== "initial"}>
                <option value="">– bitte wählen –</option>
                {reasonChoices.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </>
          )}

          <label htmlFor="bk-ref">
            Referenz <span className="field-hint">optional, z. B. Lieferschein- oder Auftragsnummer</span>
          </label>
          <input id="bk-ref" value={draft.reference} maxLength={100} disabled={step === "confirm"} onChange={(e) => set({ reference: e.target.value })} />
          <label htmlFor="bk-note">
            Bemerkung <span className="field-hint">optional</span>
          </label>
          <input id="bk-note" value={draft.note} maxLength={500} disabled={step === "confirm"} onChange={(e) => set({ note: e.target.value })} />
          {can(me, "erp.stock.backdate") && (
            <>
              <label htmlFor="bk-date">
                Buchungsdatum <span className="field-hint">rückwirkend möglich</span>
              </label>
              <input id="bk-date" type="date" max={today()} value={draft.date} disabled={step === "confirm"} onChange={(e) => set({ date: e.target.value })} required />
            </>
          )}

          {error && step === "edit" && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          {step === "edit" && (
            <div>
              <button type="submit" className="primary">
                Weiter
              </button>
            </div>
          )}
        </form>
      )}

      {step === "confirm" && draft.item && (
        <div className="booking-summary" aria-labelledby="bk-sum">
          <h3 id="bk-sum">Bitte prüfen</h3>
          <dl className="facts">
            <dt>Vorgang</dt>
            <dd>
              {MOVEMENT_LABELS[kind]}
              {kind === "correction" && (draft.direction === "in" ? " (Zugang)" : " (Abgang)")}
            </dd>
            <dt>Artikel</dt>
            <dd>
              {draft.item.item_number} {draft.item.name1}
            </dd>
            <dt>Menge</dt>
            <dd>
              <strong>
                {outgoing ? "−" : "+"}
                {fmtNum(converted)} {draft.item.unit}
              </strong>
              {draft.unit === "pack" && ` (${fmtNum(quantity)} ${draft.item.pack_unit})`}
            </dd>
            <dt>{kind === "transfer" ? "Von" : outgoing ? "Aus" : "In"}</dt>
            <dd>{binLabel(draft.bin)}</dd>
            {kind === "transfer" && (
              <>
                <dt>Nach</dt>
                <dd>{binLabel(draft.toBin)}</dd>
              </>
            )}
            {lot && (
              <>
                <dt>Charge</dt>
                <dd>
                  {!incoming || draft.batchMode === "existing"
                    ? (chosenBatch?.batch_number ?? batches.find((b) => b.batch_id === draft.batchId)?.batch_number ?? "–")
                    : draft.batchNumber.trim() || "neu, Nummer vergibt VAMIREO"}
                  {incoming && draft.batchMode === "new" && draft.legacy && " (Altbestand, Lieferantencharge unbekannt)"}
                  {incoming && draft.batchMode === "new" && draft.supplierBatch.trim() && ` · Lieferant ${draft.supplierBatch.trim()}`}
                </dd>
              </>
            )}
            <dt>Grund</dt>
            <dd>{reasons.find((r) => r.id === draft.reason)?.name ?? (kind === "transfer" ? "Umlagerung" : kind === "initial" ? "Anfangsbestand" : "–")}</dd>
            {draft.reference.trim() && (
              <>
                <dt>Referenz</dt>
                <dd>{draft.reference}</dd>
              </>
            )}
            <dt>Buchungsdatum</dt>
            <dd>
              {formatDate(draft.date)}
              {draft.date < today() && <span className="badge"> rückwirkend</span>}
            </dd>
          </dl>
          <div className="button-row">
            <button type="button" className="primary" disabled={busy} onClick={() => void submit()}>
              {busy ? "Wird gebucht …" : "Jetzt buchen"}
            </button>
            <button type="button" disabled={busy} onClick={() => setStep("edit")}>
              Ändern
            </button>
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </Section>
  );
}
