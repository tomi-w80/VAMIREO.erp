import { useEffect, useState } from "react";
import { api } from "../api";
import { ERP, type GlAccount, type WorkGroup } from "./types";

/**
 * Auswahl von Gegenkonto (Sachkonten) und Kostenstelle (Arbeitsgruppen) für
 * Verkaufspreise und Rechnungspositionen (0.8.0, Nr. 89). Angeboten werden
 * nur aktive Einträge; ein bereits gespeicherter Wert bleibt wählbar, auch wenn
 * sein Eintrag inzwischen deaktiviert wurde. Der Server prüft dieselbe Regel.
 */
export type FibuLists = { accounts: GlAccount[]; groups: WorkGroup[] };

export function useFibuLists(enabled = true): FibuLists {
  const [accounts, setAccounts] = useState<GlAccount[]>([]);
  const [groups, setGroups] = useState<WorkGroup[]>([]);
  useEffect(() => {
    if (!enabled) return;
    api<GlAccount[]>(`${ERP}/gl-accounts`)
      .then((list) => setAccounts(Array.isArray(list) ? list : []))
      .catch(() => {});
    api<WorkGroup[]>(`${ERP}/work-groups`)
      .then((list) => setGroups(Array.isArray(list) ? list : []))
      .catch(() => {});
  }, [enabled]);
  return { accounts, groups };
}

type Option = { value: string; label: string };

export function contraOptions(lists: FibuLists, current: string): Option[] {
  const opts = lists.accounts
    .filter((a) => a.is_active)
    .map((a) => ({ value: a.number, label: `${a.number} – ${a.name}` }));
  return withCurrent(opts, current, lists.accounts.find((a) => a.number === current)?.name);
}

export function costOptions(lists: FibuLists, current: string): Option[] {
  const names = new Map<string, string[]>();
  for (const g of lists.groups) {
    if (!g.is_active || !g.cost_center) continue;
    names.set(g.cost_center, [...(names.get(g.cost_center) ?? []), g.name]);
  }
  const opts = [...names.entries()]
    .sort(([a], [b]) => a.localeCompare(b, "de", { numeric: true }))
    .map(([cc, n]) => ({ value: cc, label: `${cc} – ${n.join(", ")}` }));
  return withCurrent(opts, current, lists.groups.find((g) => g.cost_center === current)?.name);
}

function withCurrent(opts: Option[], current: string, name?: string): Option[] {
  if (!current || opts.some((o) => o.value === current)) return opts;
  return [
    { value: current, label: `${current}${name ? ` – ${name}` : ""} (nicht mehr aktiv)` },
    ...opts,
  ];
}

export function FibuSelect({
  kind,
  id,
  ariaLabel,
  value,
  onChange,
  lists,
  emptyLabel = "– keines –",
}: {
  kind: "contra" | "cost";
  id?: string;
  ariaLabel?: string;
  value: string;
  onChange: (v: string) => void;
  lists: FibuLists;
  emptyLabel?: string;
}) {
  const opts = kind === "contra" ? contraOptions(lists, value) : costOptions(lists, value);
  return (
    <select id={id} aria-label={ariaLabel} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{emptyLabel}</option>
      {opts.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}
