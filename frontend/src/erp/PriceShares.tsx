import {
  fmtMoney,
  numInput,
  toNum,
  type Price,
  type ShareBasis,
} from "./types";

/** Eingabe zum Material- und Lohnanteil: welches der vier Felder zuletzt eingegeben wurde. */
export type ShareInput = { basis: ShareBasis | null; value: string };

export const NO_SHARE: ShareInput = { basis: null, value: "" };

const FIELDS: { key: ShareBasis; label: string; unit: string }[] = [
  { key: "material_percent", label: "Materialanteil", unit: "%" },
  { key: "labor_percent", label: "Lohnanteil", unit: "%" },
  { key: "material_amount", label: "Materialanteil absolut", unit: "€" },
  { key: "labor_amount", label: "Lohnanteil absolut", unit: "€" },
];

function round(value: number, places: number): number {
  const f = 10 ** places;
  return Math.round((value + Number.EPSILON) * f) / f;
}

function plain(value: number, places: number): string {
  return String(round(value, places));
}

/**
 * Vorschau wie im Server (Nr. 65): Material % + Lohn % = 100, Material + Lohn absolut = Preis.
 * Prozent auf 2, Beträge auf 4 Nachkommastellen. Maßgeblich ist die Berechnung im Server.
 */
export function computeShares(
  price: string,
  input: ShareInput,
): Record<ShareBasis, string> | null {
  const p = Number(toNum(price) ?? NaN);
  const v = Number(toNum(input.value) ?? NaN);
  if (!input.basis || !Number.isFinite(p) || !Number.isFinite(v) || v < 0)
    return null;
  let laborPct: number;
  let laborAmt: number;
  if (input.basis.endsWith("_percent")) {
    if (v > 100) return null;
    const given = round(v, 2);
    laborPct = input.basis === "labor_percent" ? given : 100 - given;
    laborAmt = round((p * laborPct) / 100, 4);
  } else {
    if (p <= 0 || v > p) return null;
    const given = round(v, 4);
    laborAmt = input.basis === "labor_amount" ? given : p - given;
    laborPct = round((laborAmt * 100) / p, 2);
  }
  return {
    labor_percent: plain(laborPct, 2),
    material_percent: plain(100 - laborPct, 2),
    labor_amount: plain(laborAmt, 4),
    material_amount: plain(p - laborAmt, 4),
  };
}

/** Werte für die Schnittstelle: share_basis und share_value (oder beides null). */
export function shareBody(input: ShareInput) {
  const value = toNum(input.value);
  return input.basis && value !== null
    ? { share_basis: input.basis, share_value: value }
    : { share_basis: null, share_value: null };
}

export function shareFromPrice(p: Price): ShareInput {
  if (!p.share_basis) return NO_SHARE;
  return { basis: p.share_basis, value: numInput(p[p.share_basis] ?? "") };
}

/** Anzeige in der Preistabelle: „Material 40 % · 2,00 € / Lohn 60 % · 3,00 €“ */
export function ShareCell({ p }: { p: Price }) {
  if (!p.share_basis || p.labor_percent == null) return <>–</>;
  const pct = (v: string | null | undefined) => `${numInput(v)} %`;
  return (
    <>
      Material {pct(p.material_percent)} ·{" "}
      {fmtMoney(p.material_amount ?? "0", p.currency)}
      <br />
      Lohn {pct(p.labor_percent)} ·{" "}
      {fmtMoney(p.labor_amount ?? "0", p.currency)}
    </>
  );
}

/**
 * Vier Felder; eingegeben wird eines, die übrigen drei rechnet VAMIREO aus. Leeren aller Felder
 * entfernt die Anteile.
 */
export function ShareFields({
  idPrefix,
  price,
  value,
  onChange,
}: {
  idPrefix: string;
  price: string;
  value: ShareInput;
  onChange: (next: ShareInput) => void;
}) {
  const computed = computeShares(price, value);
  const invalid =
    value.basis !== null && value.value.trim() !== "" && computed === null;
  return (
    <fieldset className="share-fields">
      <legend>
        Material- und Lohnanteil{" "}
        <span className="field-hint">
          optional · ein Feld eingeben, die übrigen werden gerechnet (Ausweis
          des Lohnanteils nach § 223 SGB IX)
        </span>
      </legend>
      <div className="share-grid">
        {FIELDS.map((f) => {
          const id = `${idPrefix}-${f.key}`;
          const shown =
            value.basis === f.key
              ? value.value
              : computed
                ? numInput(computed[f.key])
                : "";
          return (
            <div key={f.key}>
              <label htmlFor={id}>
                {f.label} <span className="field-hint">{f.unit}</span>
              </label>
              <input
                id={id}
                inputMode="decimal"
                value={shown}
                aria-invalid={
                  invalid && value.basis === f.key ? true : undefined
                }
                aria-describedby={
                  invalid ? `${idPrefix}-share-error` : undefined
                }
                onChange={(e) =>
                  onChange(
                    e.target.value.trim() === ""
                      ? NO_SHARE
                      : { basis: f.key, value: e.target.value },
                  )
                }
              />
            </div>
          );
        })}
      </div>
      {invalid && (
        <p id={`${idPrefix}-share-error`} className="error" role="alert">
          Prozent zwischen 0 und 100; ein Betrag höchstens so hoch wie der Preis
          (bei Preis 0 bitte in Prozent).
        </p>
      )}
    </fieldset>
  );
}
