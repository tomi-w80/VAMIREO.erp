/** Typen und Hilfen für VAMIREO.erp (Schnittstelle /api/erp/v1). Mengen kommen als Text. */

export const ERP = "/erp/v1";

export const ITEM_TYPES: Record<string, string> = {
  manufactured: "Fertigungsteil",
  semi_finished: "Halbfertigteil",
  purchased: "Einkaufsteil",
  consumable: "Verbrauchsmaterial",
  service: "Dienstleistung",
  supplied: "Beistellung",
};

export const ITEM_TYPE_HINTS: Record<string, string> = {
  manufactured:
    "wird selbst gefertigt – löst später einen Fertigungsauftrag aus",
  semi_finished: "Zwischenprodukt für eigene Fertigung",
  purchased:
    "wird eingekauft – unter Mindestbestand entsteht ein Bestellvorschlag",
  consumable: "Verbrauchsmaterial, z. B. Etiketten, Beutel",
  service: "nicht lagergeführt",
  supplied:
    "Teile des Kunden für die Lohnfertigung – kein Einkauf, kein Verkauf, keine Preise; verkauft wird der gefertigte Artikel",
};

export const WAREHOUSE_KINDS: Record<string, string> = {
  normal: "Lager",
  receiving: "Wareneingang",
  production: "Produktion",
  quarantine: "Sperrlager",
  scrap: "Ausschuss",
};

export const DIMENSIONS: Record<string, string> = {
  count: "Stückzahl",
  mass: "Gewicht",
  volume: "Volumen",
  length: "Länge",
  package: "Verpackung",
};

export type Unit = {
  id: string;
  code: string;
  name: string;
  dimension: string;
  factor: string | null;
  /** UN/ECE Rec. 20/21 für die E-Rechnung (0.37.1) */
  unece_code?: string | null;
  is_active: boolean;
  usage: number;
};

export type CatalogEntry = {
  id: string;
  name: string;
  is_active: boolean;
  kind: string | null;
  /** Standard-Preisgruppe für Kunden ohne eigene Preisgruppe (0.3.2, Nr. 84) */
  is_default?: boolean;
  usage: number;
};

export type ItemSummary = {
  id: string;
  item_number: string;
  name1: string;
  name2: string | null;
  item_type: string;
  unit: string;
  pack_quantity: string | null;
  pack_unit: string | null;
  barcode: string | null;
  group: string | null;
  is_passive: boolean;
  passive_since: string | null;
  passive_now: boolean;
  /** Kundenartikelnummer des gewählten Kunden (nur Suche mit Kunde, 0.7.0) */
  customer_item_number?: string | null;
  /** Chargen (0.30.0) */
  lot_managed?: boolean;
  batch_numbering?: "auto" | "manual";
  best_before_required?: boolean;
  /** Bio-Artikel (0.37.3, Nr. 68): nur ins Biolager einlagern */
  is_organic?: boolean;
  /** Beistellung (0.6.0, Nr. 64): Kunde, dem die Teile gehören */
  owner_partner_id?: string | null;
  owner?: string | null;
  /** Hauptfoto (1.1.0, Nr. 90) für Vorschaubilder */
  photo_id?: string | null;
};

export type Price = {
  id: string;
  kind: "sale" | "purchase";
  price_group_id: string | null;
  price_group: string | null;
  partner_id: string | null;
  partner: string | null;
  price: string;
  currency: string;
  tax_mode: "net" | "gross";
  per_quantity: string;
  min_quantity: string | null;
  valid_from: string;
  valid_until: string | null;
  supplier_item_number: string | null;
  note: string | null;
  /** Material- und Lohnanteil (0.36.0, Nr. 65) – nur Verkaufspreise; share_basis = Eingabe */
  share_basis?: ShareBasis | null;
  material_percent?: string | null;
  labor_percent?: string | null;
  material_amount?: string | null;
  labor_amount?: string | null;
  /** Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84) – nur Verkaufspreise */
  contra_account?: string | null;
  cost_center?: string | null;
  current: boolean;
};

export type ShareBasis =
  | "material_percent"
  | "labor_percent"
  | "material_amount"
  | "labor_amount";

export type CustomerNumber = {
  id: string;
  partner_id: string;
  partner: string;
  customer_item_number: string;
};

export type ItemDetail = ItemSummary & {
  /** Kundenartikelnummern (0.7.0, Nr. 88) */
  customer_numbers?: CustomerNumber[];
  /** nur nach dem Ändern des Bio-Kennzeichens: Bestand liegt in unpassenden Lagern */
  organic_hint?: string | null;
  unit_id: string;
  pack_unit_id: string | null;
  group_id: string | null;
  /** Arbeitsgruppe (0.36.0, Nr. 65) */
  work_group_id?: string | null;
  work_group?: string | null;
  stock_managed: boolean;
  lot_managed: boolean;
  batch_type_id?: string | null;
  batch_type?: string | null;
  batch_numbering?: "auto" | "manual";
  best_before_required?: boolean;
  shelf_life_days?: number | null;
  pick_strategy?: "fifo" | "fefo" | "manual";
  /** Losgröße (0.32.0): Mindestlos und Rundung auf ein Vielfaches */
  min_lot?: string | null;
  lot_rounding?: string | null;
  /** Fertigungsstufe und Einbrand-Richtwert (0.33.0) */
  production_kind?: ProductionKind;
  roast_loss_target?: string | null;
  roast_loss_tolerance?: string | null;
  min_stock: string | null;
  target_stock: string | null;
  tax_rate_id: string | null;
  tax_rate: string | null;
  note: string | null;
  version: number;
  /** null = keine Berechtigung für Preise */
  prices: Price[] | null;
};

export type Partner = {
  id: string;
  partner_number: string;
  name: string;
  name2: string | null;
  name3: string | null;
  is_customer: boolean;
  is_supplier: boolean;
  street: string | null;
  house_number: string | null;
  postal_code: string | null;
  city: string | null;
  district: string | null;
  email: string | null;
  phone: string | null;
  contact: string | null;
  /** abweichende Rechnungsanschrift (0.37.1, Nr. 66 F6) */
  billing_name?: string | null;
  billing_name2?: string | null;
  billing_street?: string | null;
  billing_house_number?: string | null;
  billing_postal_code?: string | null;
  billing_city?: string | null;
  billing_district?: string | null;
  /** öffentliche Auftraggeber: XRechnung (Nr. 60 E2) */
  leitweg_id?: string | null;
  debtor_account?: string | null;
  payment_terms_id: string | null;
  shipping_terms_id: string | null;
  payment_method_id: string | null;
  /** Preisausweis auf Belegen (0.28.0) */
  price_display?: "net" | "gross";
  default_discount_percent?: string | null;
  price_group_id?: string | null;
  note: string | null;
  is_active: boolean;
};

/** Konditionen für Kunden und Lieferanten – zentral gepflegt (Nr. 45) */
export type TermKind = "payment_terms" | "shipping_terms" | "payment_method";
export const TERM_KINDS: Record<TermKind, string> = {
  payment_terms: "Zahlungsbedingung",
  shipping_terms: "Versandbedingung",
  payment_method: "Zahlungsart",
};
export type PartnerTerm = {
  id: string;
  kind: TermKind;
  name: string;
  code: string | null;
  is_active: boolean;
  usage: number;
};

export type Site = {
  id: string;
  name: string;
  department_id: string | null;
  department: string | null;
  is_active: boolean;
};
export type Bin = {
  id: string;
  code: string;
  name: string | null;
  is_default: boolean;
  is_active: boolean;
};
export type Warehouse = {
  id: string;
  site_id: string;
  site: string;
  code: string;
  name: string;
  kind: string;
  is_active: boolean;
  /** Freilager (Kaffeesteuer, 0.28.0) */
  is_free_warehouse?: boolean;
  free_warehouse_reference?: string | null;
  customs_office?: string | null;
  free_warehouse_since?: string | null;
  /** Biolager (0.37.3, Nr. 68): nur Bio-Artikel, Bio-Artikel nur hierhin */
  is_organic?: boolean;
  /** nur nach dem Ändern des Kennzeichens: Bestand passt nicht mehr */
  organic_hint?: string | null;
  bins: Bin[];
};

export type Assignment = {
  user_id: string;
  display_name: string;
  username: string;
  roles: string[];
  /** direkt zugeordnete Lager */
  warehouse_ids: string[];
  group_ids: string[];
  /** tatsächlich sichtbar (direkt und über aktive Gruppen) */
  effective_warehouse_ids: string[];
  all_warehouses: boolean;
};

export type WarehouseGroup = {
  id: string;
  name: string;
  is_active: boolean;
  user_ids: string[];
  warehouse_ids: string[];
};

export type ErpDashboard = {
  roles: string[];
  items_active: number | null;
  items_passive: number | null;
  items_without_barcode: number | null;
  partners: number | null;
  warehouses: { id: string; code: string; name: string; kind: string }[];
  below_min_stock: number | null;
  low_stock: {
    item_id: string;
    item_number: string;
    name1: string;
    unit: string;
    available: string;
    min_stock: string;
    missing: string;
  }[];
  movements_today: number | null;
  my_movements: {
    id: string;
    doc_number: string;
    type_label: string;
    booking_date: string;
    summary: string;
    can_reverse: boolean;
  }[];
};

export type ImportRow = {
  line: number;
  key: string | null;
  status: "new" | "changed" | "unchanged" | "error";
  errors: string[];
  changes: Record<string, [unknown, unknown]>;
};

export type ImportResult = {
  kind: string;
  checksum: string;
  delimiter: string;
  columns: Record<string, string>;
  counts: Record<"new" | "changed" | "unchanged" | "error", number>;
  file_errors: string[];
  file_warnings: string[];
  rows: ImportRow[];
  executed: boolean;
};

/** Anzeige deutsch: 1234.5 → 1.234,5 */
export function fmtNum(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "–";
  const [int, frac] = value.split(".");
  const sign = int.startsWith("-") ? "-" : "";
  const digits = int.replace("-", "").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return sign + digits + (frac ? `,${frac}` : "");
}

/** Preis mit zwei Nachkommastellen: 6.9 → 6,90 € */
export function fmtMoney(value: string, currency = "EUR"): string {
  const [int, frac = ""] = value.split(".");
  return `${fmtNum(int)},${(frac + "00").slice(0, Math.max(2, frac.length))} ${currency === "EUR" ? "€" : currency}`;
}

/** Eingabe → Zahl als Text für die Schnittstelle; deutsche Schreibweise erlaubt. Leer = null. */
export function toNum(input: string): string | null {
  const text = input.trim().replace(/\s/g, "");
  if (!text) return null;
  return text.includes(",") ? text.replace(/\./g, "").replace(",", ".") : text;
}

/** Text für Formularfelder: 1234.5 → 1234,5 */
export function numInput(value: string | null | undefined): string {
  return value ? value.replace(".", ",") : "";
}

// ------------------------------------------------------------ Buchungen (0.22.0)

export type MovementKind =
  | "initial"
  | "receipt"
  | "issue"
  | "transfer"
  | "correction";

export const MOVEMENT_LABELS: Record<string, string> = {
  initial: "Anfangsbestand",
  receipt: "Einlagern",
  issue: "Auslagern",
  transfer: "Umlagern",
  correction: "Korrektur",
  reversal: "Storno",
  production: "Fertigung",
  delivery: "Warenausgang",
  return: "Retoure",
};

export type Reason = {
  id: string;
  name: string;
  direction: "in" | "out" | "both" | "transfer";
  is_active: boolean;
};

export type MovementLine = {
  item_id: string;
  item_number: string;
  item_name: string;
  unit: string;
  warehouse_id: string;
  warehouse: string;
  bin: string;
  quantity: string;
  entered: string | null;
  batch_id?: string | null;
  batch_number?: string | null;
};

export type Movement = {
  id: string;
  doc_number: string;
  movement_type: string;
  type_label: string;
  reason: string | null;
  reference: string | null;
  note: string | null;
  booking_date: string;
  posted_at: string;
  posted_by: string;
  reversed_by: string | null;
  reverses: string | null;
  can_reverse: boolean;
  lines: MovementLine[];
};

export type StockRow = {
  item_id: string;
  item_number: string;
  name1: string;
  name2: string | null;
  unit: string;
  pack_quantity: string | null;
  pack_unit: string | null;
  total: string;
  available: string;
  min_stock: string | null;
  target_stock: string | null;
  below_min: boolean;
  warehouses: {
    warehouse_id: string;
    code: string;
    name: string;
    kind: string;
    quantity: string;
  }[];
};

export type BinStock = {
  warehouse_id: string;
  warehouse: string;
  kind: string;
  bin_id: string;
  bin: string;
  quantity: string;
  /** Charge (0.30.0) */
  batch_id?: string | null;
  batch_number?: string | null;
  quality_status?: string | null;
  best_before?: string | null;
};

/** Zufälliger Schlüssel gegen Doppelbuchungen (LAG-009) */
export function newKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto)
    return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}

// ------------------------------------------------------------ Stücklisten (0.23.0)

export const BOM_STATUS: Record<string, string> = {
  draft: "Entwurf",
  released: "Freigegeben",
  obsolete: "Veraltet",
};

export type BomSummary = {
  id: string;
  item_id: string;
  item_number: string;
  name1: string;
  name2: string | null;
  item_unit: string;
  version: number;
  status: "draft" | "released" | "obsolete";
  status_label: string;
  base_quantity: string;
  valid_from: string | null;
  line_count: number;
  released_at: string | null;
};

export type BomLine = {
  id: string;
  position: number;
  component_id: string;
  item_number: string;
  name1: string;
  name2: string | null;
  item_type: string;
  quantity: string;
  unit_id: string;
  unit: string;
  item_unit: string;
  scrap_percent: string;
  note: string | null;
  has_bom: boolean;
};

export type BomDetail = BomSummary & {
  note: string | null;
  lines: BomLine[];
  versions: BomSummary[];
  can_edit: boolean;
  can_approve: boolean;
};

export type Explosion = {
  item_id: string;
  item_number: string;
  name1: string;
  quantity: string;
  bom_version: number;
  use_stock: boolean;
  stock_known: boolean;
  tree: {
    level: number;
    item_id: string;
    item_number: string;
    name1: string;
    unit: string;
    item_type: string;
    required: string;
    from_stock: string;
    to_make: string;
    has_bom: boolean;
    bom_version: number | null;
  }[];
  summary: {
    item_id: string;
    item_number: string;
    name1: string;
    unit: string;
    item_type: string;
    required: string;
    available: string | null;
    from_stock: string;
    shortage: string | null;
    action: "buy" | "make" | "supply" | "none";
    has_bom: boolean;
  }[];
  warnings: string[];
};

// ------------------------------------------------------------ Einkauf (0.27.0)

export type ItemSupplier = {
  id: string;
  partner_id: string;
  partner: string;
  partner_active: boolean;
  valid_from: string;
  valid_until: string | null;
  preferred: boolean;
  lead_time_days: number;
  supplier_item_number: string | null;
  note: string | null;
  current: boolean;
};

export type ItemRef = {
  id: string;
  item_number: string;
  name1: string;
  name2: string | null;
  unit: string;
  /** Chargen (0.30.0) */
  lot_managed?: boolean;
  batch_numbering?: "auto" | "manual";
  best_before_required?: boolean;
  pack_quantity?: string | null;
};

export type ProposalIssue = { code: string; text: string };

export type Proposal = {
  id: string;
  status: "open" | "done" | "released";
  item: ItemRef;
  stock: string;
  on_order: string;
  /** Bedarf aus Kundenaufträgen, Fertigungsaufträgen und Stücklistenauflösung (0.32.0) */
  demand?: string;
  effective: string;
  min_stock: string;
  target_stock: string | null;
  min_lot?: string | null;
  lot_rounding?: string | null;
  sources?: DemandSource[];
  /** Bestellmenge: von Hand eingetragen, sonst berechnet */
  quantity: string | null;
  calculated_quantity?: string | null;
  manual_quantity?: string | null;
  partner_id: string | null;
  partner: string | null;
  manual_partner_id: string | null;
  candidates: {
    partner_id: string;
    partner: string;
    preferred: boolean;
    lead_time_days: number;
  }[];
  lead_time_days: number | null;
  expected_date: string | null;
  price: {
    unit_price: string;
    per_quantity: string;
    currency: string;
    tax_mode: string;
    min_quantity: string | null;
  } | null;
  issues: ProposalIssue[];
  can_release: boolean;
  snapshot: Record<string, string | null>;
  checked_at: string;
  closed_at: string | null;
  released_at: string | null;
  order_id: string | null;
  order_number: string | null;
};

export type ProposalChange = {
  field: string;
  label: string;
  before: string | null;
  after: string | null;
};

export type OrderStatus =
  | "draft"
  | "ordered"
  | "partial"
  | "received"
  | "closed";

export type OrderSummary = {
  id: string;
  order_number: string;
  order_date: string;
  partner_id: string;
  partner: string;
  status: OrderStatus;
  status_label: string;
  mail_status: "none" | "sent" | "error";
  mail_at: string | null;
  pdf_count: number;
  items: string;
  next_expected: string | null;
};

export type OrderLine = {
  id: string;
  position: number;
  item: ItemRef;
  supplier_item_number: string | null;
  quantity: string;
  received: string;
  cancelled: string;
  open: string;
  unit: string;
  unit_price: string | null;
  per_quantity: string | null;
  currency: string | null;
  tax_mode: string | null;
  /** Umsatzsteuersatz in Prozent, bei der Freigabe festgeschrieben (Entwurf: ggf. leer) */
  tax_rate: string | null;
  expected_date: string | null;
  price_source?: string | null;
  /** nur Entwurf */
  manual_expected_date?: string | null;
  problems?: string[];
  hints?: string[];
};

export type ReceiptDocument = {
  id: string;
  kind: string;
  kind_label: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
  uploaded_by: string | null;
};

export type GoodsReceipt = {
  id: string;
  receipt_number: string;
  order_id: string;
  order_number: string;
  delivery_date: string;
  delivery_note: string;
  movement_number: string;
  posted_at: string;
  posted_by: string | null;
  reversed_at: string | null;
  can_reverse: boolean;
  lines: {
    order_line_id: string;
    position: number;
    item_number: string;
    quantity: string;
    unit: string;
    warehouse: string;
    bin: string;
    batch_id?: string | null;
    batch_number?: string | null;
    supplier_batch_number?: string | null;
    quality_status?: string | null;
  }[];
  documents: ReceiptDocument[];
};

export type OrderEvent = {
  kind: "pdf" | "mail";
  status: "ok" | "error";
  error: string | null;
  recipient: string | null;
  created_at: string;
  created_by: string | null;
};

export type OrderDetail = OrderSummary & {
  supplier_address: string;
  supplier_email: string | null;
  current_email: string | null;
  delivery_address: string | null;
  payment_terms: string | null;
  shipping_terms: string | null;
  payment_method: string | null;
  note: string | null;
  lines: OrderLine[];
  events: OrderEvent[];
  receipts: GoodsReceipt[];
  can_send: boolean;
  can_receive: boolean;
  can_cancel: boolean;
  can_edit_dates: boolean;
  /** Bestellung ohne Vorschlag (0.29.1) */
  version?: number;
  from_proposal?: boolean;
  can_edit?: boolean;
  can_release?: boolean;
  can_delete?: boolean;
  problems?: string[];
  /** eigenes Formular (0.37.5, Nr. 70 B2); leer = Briefkopf aus den Firmendaten */
  form_id?: string | null;
  form_name?: string | null;
  can_choose_form?: boolean;
};

export const PURCHASE = `${ERP}/purchase`;

export type TaxRate = {
  id: string;
  name: string;
  rate: string;
  code: string | null;
  /** DATEV-BU-Schlüssel für den Fibu-Export (0.5.0, Nr. 86) */
  datev_bu_key?: string | null;
  is_active: boolean;
  usage: number;
};

/** Belegarten am Wareneingang */
export const RECEIPT_DOCUMENT_KINDS: Record<string, string> = {
  delivery_note: "Lieferschein",
  customs: "Zollpapier",
  certificate: "Zeugnis/Zertifikat",
  invoice: "Rechnung",
  other: "Sonstiges Begleitpapier",
};

// ------------------------------------------------------------ Auftragsbearbeitung (0.28.0)

export const SALES = `${ERP}/sales`;

export type PartnerContact = {
  id: string;
  partner_id: string;
  salutation: string | null;
  first_name: string | null;
  last_name: string;
  function: string | null;
  phone: string | null;
  email: string | null;
  note: string | null;
  is_primary: boolean;
  is_active: boolean;
  full_name: string;
};

export type CompanyData = {
  name: string | null;
  name2: string | null;
  street: string | null;
  postal_code: string | null;
  city: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  bank_name: string | null;
  iban: string | null;
  bic: string | null;
  vat_id: string | null;
  tax_number: string | null;
  register_court: string | null;
  register_number: string | null;
  managing_directors: string | null;
  footer_note: string | null;
  /** XRechnung BT-41 (0.37.1) */
  invoice_contact?: string | null;
  quote_validity_days: number;
};

export type TextTemplate = {
  id: string;
  kind: "header" | "footer" | "line" | "labor";
  kind_label: string;
  name: string;
  text: string;
  is_active: boolean;
  /** nur „Hinweis Lohnanteil“ (0.37.0): Vorschlag für neue Rechnungen */
  is_default?: boolean;
};

export const TEXT_KINDS: Record<string, string> = {
  header: "Kopftext",
  footer: "Schlusstext",
  line: "Freitextzeile",
  labor: "Hinweis Lohnanteil",
};

export type QuoteLine = {
  id: string | null;
  position: number;
  kind: "item" | "text";
  description: string;
  item_id: string | null;
  item_number: string | null;
  /** Kundenartikelnummer (0.7.0, Nr. 88) */
  customer_item_number?: string | null;
  quantity: string | null;
  unit_code: string | null;
  unit_price: string | null;
  per_quantity: string | null;
  discount_percent: string | null;
  discount_amount: string | null;
  tax_rate_id: string | null;
  tax_rate: string | null;
  line_total: string | null;
  price_source: string | null;
  problems: string[];
  /** nur Aufträge (0.29.0) */
  delivery_date?: string | null;
  stock?: string | null;
  shortage?: boolean;
  /** Lieferstand (0.35.0): fester Positionsschlüssel, geliefert, gestrichen, offen */
  line_key?: string | null;
  delivered?: string | null;
  closed?: string | null;
  closed_reason?: string | null;
  open_quantity?: string | null;
  /** Retouren (0.36.1): zurückgegeben gesamt, davon mit „Ersatz liefern“ wieder offen */
  returned?: string | null;
  replaced?: string | null;
};

export type QuoteTotals = {
  subtotal: string;
  discount_total: string;
  net_total: string;
  tax_total: string;
  gross_total: string;
  taxes: { rate: string; net: string; tax: string; gross: string }[];
  problems: string[];
  /** Lohnanteil netto und Hinweistext (Angebot und Auftrag, 1.1.0, Nr. 91) */
  labor_total?: string;
  labor_text?: string | null;
};

export type QuoteSummary = {
  id: string;
  quote_number: string;
  status: "draft" | "issued" | "accepted" | "rejected" | "expired";
  status_label: string;
  partner_id: string;
  partner: string;
  quote_date: string;
  valid_until: string;
  price_mode: "net" | "gross";
  net_total: string;
  gross_total: string;
  currency: string;
};

export type QuoteDetail = QuoteSummary & {
  /** eigenes Formular (Nr. 66); leer = Briefkopf aus den Firmendaten */
  form_id: string | null;
  form_name: string | null;
  contact_id: string | null;
  contact_name: string | null;
  customer_reference: string | null;
  header_text: string | null;
  footer_text: string | null;
  discount_percent: string | null;
  discount_amount: string | null;
  labor_template_id?: string | null;
  recipient_address: string;
  payment_terms: string | null;
  shipping_terms: string | null;
  note: string | null;
  version: number;
  created_by: string | null;
  issued_at: string | null;
  issued_by: string | null;
  decided_at: string | null;
  decided_by: string | null;
  decision_note: string | null;
  totals: QuoteTotals;
  lines: QuoteLine[];
  can_edit: boolean;
  can_issue: boolean;
  can_decide: boolean;
  /** Auftrag, in den das Angebot übernommen wurde (0.29.0) */
  order_id?: string | null;
  order_number?: string | null;
  order_cancelled?: boolean;
  can_order?: boolean;
  mail_to?: string | null;
  mails?: SalesMail[];
  can_send?: boolean;
};

/** Versandprotokoll eines Verkaufsbelegs (0.29.0) */
export type SalesMail = {
  sent_at: string;
  status: "ok" | "error";
  error: string | null;
  recipient: string | null;
  revision: number | null;
  sent_by: string | null;
};

export type QuoteCalc = QuoteTotals & { lines: QuoteLine[] };

// ------------------------------------------------------------ Kundenaufträge (0.29.0)

export type PartnerAddress = {
  id: string;
  partner_id: string;
  label: string;
  name: string;
  name2: string | null;
  street: string | null;
  house_number: string | null;
  postal_code: string | null;
  city: string | null;
  district: string | null;
  note: string | null;
  is_default: boolean;
  is_active: boolean;
};

export type SalesOrderSummary = {
  id: string;
  order_number: string;
  status: "draft" | "changing" | "confirmed" | "delivered" | "cancelled";
  status_label: string;
  revision: number;
  partner_id: string;
  partner: string;
  order_date: string;
  requested_date: string | null;
  customer_order_ref: string | null;
  quote_id: string | null;
  quote_number: string | null;
  net_total: string;
  gross_total: string;
  currency: string;
  price_mode: "net" | "gross";
};

export type SalesOrderRevision = {
  revision: number;
  confirmed_at: string;
  confirmed_by: string | null;
};

export type SalesOrderDetail = SalesOrderSummary & {
  /** eigenes Formular (Nr. 66); leer = Briefkopf aus den Firmendaten */
  form_id: string | null;
  form_name: string | null;
  contact_id: string | null;
  contact_name: string | null;
  delivery_address_id: string | null;
  delivery_address: string | null;
  header_text: string | null;
  footer_text: string | null;
  discount_percent: string | null;
  discount_amount: string | null;
  labor_template_id?: string | null;
  recipient_address: string;
  payment_terms: string | null;
  shipping_terms: string | null;
  note: string | null;
  version: number;
  created_by: string | null;
  confirmed_at: string | null;
  confirmed_by: string | null;
  cancelled_at: string | null;
  cancelled_by: string | null;
  cancel_reason: string | null;
  /** „Als geliefert gekennzeichnet“ (0.32.0) */
  delivered_on?: string | null;
  delivered_at?: string | null;
  delivered_by?: string | null;
  delivered_reason?: string | null;
  can_deliver?: boolean;
  can_undeliver?: boolean;
  /** Lieferscheine (0.35.0) */
  delivery_status?: "none" | "partial" | "complete";
  deliveries?: OrderDelivery[];
  returns?: OrderReturn[];
  /** Rechnungen, Gutschriften, Stornos zum Auftrag (0.37.0) */
  invoices?: InvoiceRef[];
  can_create_delivery?: boolean;
  can_close_rest?: boolean;
  totals: QuoteTotals;
  lines: QuoteLine[];
  revisions: SalesOrderRevision[];
  can_edit: boolean;
  can_confirm: boolean;
  can_reopen: boolean;
  can_discard: boolean;
  can_cancel: boolean;
  can_delete: boolean;
  mail_to?: string | null;
  mails?: SalesMail[];
  can_send?: boolean;
};

// ------------------------------------------------------------ Chargen (0.30.0)

export type QualityStatus = "released" | "quarantine" | "blocked" | "recalled";

export const QUALITY_LABELS: Record<QualityStatus, string> = {
  released: "Freigegeben",
  quarantine: "In Quarantäne",
  blocked: "Gesperrt",
  recalled: "Zurückgerufen",
};

export type BatchType = {
  id: string;
  name: string;
  prefix: string;
  initial_status: "released" | "quarantine";
  is_active: boolean;
  usage: number;
};

export type BatchSummary = {
  id: string;
  batch_number: string;
  supplier_batch_number: string | null;
  item_id: string;
  item_number: string;
  item_name: string;
  unit: string;
  batch_type: string;
  batch_type_prefix: string;
  supplier: string | null;
  origin_country: string | null;
  received_on: string | null;
  produced_on: string | null;
  best_before: string | null;
  quality_status: QualityStatus;
  quality_label: string;
  stock: string;
  stock_state: "available" | "reserved" | "empty";
  stock_label: string;
  is_legacy: boolean;
};

export type BatchDetail = BatchSummary & {
  batch_type_id: string;
  supplier_id: string | null;
  initial_quantity: string;
  note: string | null;
  version: number;
  goods_receipt_id: string | null;
  goods_receipt_number: string | null;
  order_number: string | null;
  created_at: string;
  created_by: string | null;
  best_before_required: boolean;
  stocks: {
    warehouse_id: string;
    warehouse: string;
    warehouse_kind: string;
    bin_id: string;
    bin: string;
    quantity: string;
  }[];
  movements: {
    movement_id: string;
    doc_number: string;
    movement_type: string;
    type_label: string;
    booking_date: string;
    posted_at: string;
    posted_by: string | null;
    reference: string | null;
    warehouse: string;
    bin: string;
    quantity: string;
  }[];
  events: {
    kind: "created" | "status" | "edited";
    created_at: string;
    created_by: string | null;
    from_status: QualityStatus | null;
    to_status: QualityStatus | null;
    changes: Record<string, [string | null, string | null]> | null;
    reason: string | null;
  }[];
  documents: {
    id: string;
    receipt_id: string;
    kind: string;
    filename: string;
    uploaded_at: string;
  }[];
  /** für Fertigungsaufträge reserviert (0.31.0) */
  reserved?: string;
  /** Herkunft (verbrauchte Vorgängerchargen) und Verwendung (Folgechargen), 0.31.0 */
  parents?: BatchRelation[];
  children?: BatchRelation[];
  can_edit: boolean;
  can_release: boolean;
  can_block: boolean;
};

export type BatchRelation = {
  batch_id: string;
  batch_number: string;
  item_number: string;
  item_name: string;
  quantity: string;
  unit: string;
  order_id: string;
  order_number: string;
  reversed: boolean;
};

// ------------------------------------------------------------ Fertigungsaufträge (0.31.0)

export type ProductionStatus =
  | "draft"
  | "planned"
  | "released"
  | "in_progress"
  | "partial"
  | "completed"
  | "cancelled";

export const PRODUCTION_STATUS_LABELS: Record<ProductionStatus, string> = {
  draft: "Entwurf",
  planned: "Geplant",
  released: "Freigegeben",
  in_progress: "In Produktion",
  partial: "Teilfertig",
  completed: "Abgeschlossen",
  cancelled: "Storniert",
};

export const PRIORITY_LABELS: Record<number, string> = {
  1: "hoch",
  2: "normal",
  3: "niedrig",
};

export type ProductionSummary = {
  id: string;
  order_number: string;
  item_id: string;
  item_number: string;
  item_name: string;
  unit: string;
  quantity: string;
  produced_quantity: string;
  status: ProductionStatus;
  status_label: string;
  priority: number;
  start_date: string | null;
  due_date: string | null;
  /** Arbeitsgruppe (0.36.0, Nr. 65) */
  work_group_id?: string | null;
  work_group?: string | null;
};

export type ProductionReservation = {
  id: string;
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  batch_id: string | null;
  batch_number: string | null;
  quality_status: QualityStatus | null;
  best_before: string | null;
  quantity: string;
};

export type ProductionComponent = {
  id: string;
  position: number;
  item_id: string;
  item_number: string;
  item_name: string;
  unit: string;
  lot_managed: boolean;
  stock_managed: boolean;
  per_unit: string;
  scrap_percent: string;
  planned_quantity: string;
  consumed_quantity: string;
  target_for_produced: string;
  difference: string;
  reserved: string;
  open_need: string;
  note: string | null;
  reservations: ProductionReservation[];
  /** Unterstufen, die dieses Material fertigen (0.32.0) */
  supplied_by?: ProductionLink[];
};

export type ProductionReport = {
  id: string;
  doc_number: string;
  booking_date: string;
  quantity: string;
  scrap_quantity: string;
  batch_id: string | null;
  batch_number: string | null;
  bin: string;
  note: string | null;
  reported_at: string;
  reported_by: string | null;
  reversed: boolean;
  reversal_doc: string | null;
  can_reverse: boolean;
  consumptions: {
    item_number: string;
    item_name: string;
    unit: string;
    batch_number: string | null;
    batch_id: string | null;
    bin: string;
    quantity: string;
  }[];
  /** Arbeitsgruppe der Rückmeldung (0.8.0, Nr. 89) */
  work_group_id?: string | null;
  work_group?: string | null;
  /** Röstmeldung (0.33.0) */
  machine?: string | null;
  roasted_at?: string | null;
  input_kg?: string | null;
  output_kg?: string | null;
  roast_loss_kg?: string | null;
  roast_loss_percent?: string | null;
  roast_warning?: string | null;
};

export type Shortage = {
  item_number: string;
  name1: string;
  needed: string;
  reserved: string;
  missing: string;
};

export type ProductionDetail = ProductionSummary & {
  version: number;
  /** leer = Fertigungsauftrag ohne Stückliste (0.7.0, Nr. 88) */
  bom_id: string | null;
  bom_version: number | null;
  scrap_quantity: string;
  lot_managed: boolean;
  target_bin_id: string | null;
  target_bin: string | null;
  material_warehouse_id: string | null;
  material_warehouse: string | null;
  note: string | null;
  cancel_reason: string | null;
  created_at: string;
  created_by: string | null;
  released_at: string | null;
  released_by: string | null;
  completed_at: string | null;
  completed_by: string | null;
  components: ProductionComponent[];
  reports: ProductionReport[];
  shortages: Shortage[];
  /** aus einem Fertigungsvorschlag (0.32.0) */
  origin?: DemandSource[];
  /** Hinweise bei gesunkenem Bedarf (Nr. 54 f) */
  notices?: string[];
  /** verknüpfte Stufen (0.32.0) */
  parent?: ProductionLink | null;
  children?: ProductionLink[];
  created_children?: string[];
  can_create_children?: boolean;
  /** Röstauftrag (0.33.0) */
  production_kind?: ProductionKind;
  roast_loss_target?: string | null;
  roast_loss_tolerance?: string | null;
  planned_roasts?: number | null;
  roast_summary?: {
    count: number;
    input_kg: string;
    output_kg: string;
    loss_kg: string;
    loss_percent: string | null;
  } | null;
  closing: {
    released_reservations: string;
    open_components: {
      item_number: string;
      target: string;
      consumed: string;
      difference: string;
    }[];
  } | null;
  can_manage: boolean;
  can_report: boolean;
  can_overproduce: boolean;
};

export type ProductionPlace = {
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  batch_id: string | null;
  batch_number: string | null;
  best_before: string | null;
  free: string;
};

export type ProductionProposal = {
  component_id: string;
  rows: {
    bin_id: string;
    bin: string;
    warehouse: string;
    batch_id: string | null;
    batch_number: string | null;
    quantity: string;
    reserved: string;
  }[];
  missing: string;
};

export type BatchSuggestion = {
  batch_id: string;
  batch_number: string;
  supplier_batch_number: string | null;
  quality_status: QualityStatus;
  quality_label: string;
  received_on: string | null;
  best_before: string | null;
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  quantity: string;
  usable: boolean;
};

// ------------------------------------------------------------ Bedarfsauflösung (0.32.0)

/** Herkunft eines Bedarfs: Kundenauftrag, Fertigungsauftrag, Fertigungsvorschlag, Mindestbestand */
export type DemandSource = {
  kind: "sales_order" | "production_order" | "proposal" | "min_stock" | string;
  label: string;
  quantity?: string | null;
  id?: string | null;
};

export type MakeProposal = {
  id: string;
  status: "open" | "done" | "released";
  item_id: string;
  item_number: string;
  item_name: string;
  item_type: string;
  unit: string;
  stock: string;
  in_production: string;
  demand: string;
  effective: string;
  min_stock: string | null;
  target_stock: string | null;
  min_lot: string | null;
  lot_rounding: string | null;
  quantity: string | null;
  calculated_quantity: string | null;
  manual_quantity: string | null;
  sources: DemandSource[];
  issues: { code: string; text: string }[];
  checked_at: string;
  closed_at: string | null;
  released_at: string | null;
  order_id: string | null;
  order_number: string | null;
  can_release: boolean;
  /** keine freigegebene Stückliste: Freigabe legt einen Auftrag ohne Stückliste an (0.7.0) */
  without_bom?: boolean;
};

/** Verknüpfter Fertigungsauftrag (übergeordnet oder Unterstufe) */
export type ProductionLink = {
  id: string;
  order_number: string;
  item_number: string;
  item_name: string;
  quantity: string;
  produced_quantity: string;
  status: ProductionStatus;
  status_label: string;
};

// ------------------------------------------------------------ Rösten (0.33.0)

export type ProductionKind = "general" | "roasting" | "blending" | "packing";

export const PRODUCTION_KIND_LABELS: Record<ProductionKind, string> = {
  general: "allgemein",
  roasting: "Röstung",
  blending: "Mischung",
  packing: "Verpackung",
};

export type Machine = {
  id: string;
  name: string;
  kind: "roaster";
  capacity_kg: string;
  is_active: boolean;
};

export type RoastRow = {
  report_id: string;
  roasted_at: string;
  order_id: string;
  order_number: string;
  item_number: string;
  item_name: string;
  machine: string | null;
  raw_batches: string[];
  batch_id: string | null;
  batch_number: string | null;
  input_kg: string;
  output_kg: string;
  scrap_kg: string;
  roast_loss_kg: string;
  roast_loss_percent: string;
  target_percent: string | null;
  warning: string | null;
  reported_by: string | null;
};

export type RoastLog = {
  rows: RoastRow[];
  count: number;
  input_kg: string;
  output_kg: string;
  loss_kg: string;
  loss_percent: string | null;
  warnings: number;
};

// ------------------------------------------------------------ Lieferscheine (0.35.0)

export type OrderDelivery = {
  id: string;
  delivery_number: string;
  status: DeliveryStatus;
  status_label: string;
  delivery_date: string;
};

export type DeliveryStatus = "draft" | "posted" | "cancelled";

export type DeliverySummary = {
  id: string;
  delivery_number: string;
  status: DeliveryStatus;
  status_label: string;
  partner_id: string;
  partner: string;
  sales_order_id: string | null;
  order_number: string | null;
  /** Sammellieferschein (0.7.0, Nr. 88) und Aufträge seiner Positionen */
  collective?: boolean;
  order_numbers?: string[];
  delivery_date: string;
  customer_order_ref: string | null;
  posted_at: string | null;
};

export type CollectiveGroup = {
  delivery_address_id: string | null;
  delivery_address: string | null;
  orders: {
    id: string;
    order_number: string;
    order_date: string;
    customer_order_ref: string | null;
    open_lines: number;
  }[];
};

export type DeliveryPick = {
  id: string | null;
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  batch_id: string | null;
  batch_number: string | null;
  best_before: string | null;
  quantity: string;
  free_warehouse: boolean;
  foreign: boolean;
};

export type DeliveryLine = {
  id: string;
  position: number;
  kind: "item" | "text";
  item_id: string | null;
  item_number: string | null;
  customer_item_number?: string | null;
  description: string;
  quantity: string | null;
  unit_code: string | null;
  order_line_key: string | null;
  order_position: number | null;
  open_quantity: string | null;
  lot_managed: boolean;
  stock_managed: boolean;
  picked: string | null;
  picks: DeliveryPick[];
};

export type DeliveryOrderLine = {
  line_key: string;
  /** nur Sammellieferschein */
  order_number?: string | null;
  position: number;
  item_id: string;
  item_number: string | null;
  description: string;
  unit_code: string | null;
  open_quantity: string;
};

export type DeliveryDetail = DeliverySummary & {
  /** eigenes Formular (Nr. 66); leer = Briefkopf aus den Firmendaten */
  form_id: string | null;
  form_name: string | null;
  contact_id: string | null;
  contact_name: string | null;
  delivery_address_id: string | null;
  delivery_address: string | null;
  recipient_address: string;
  shipping_terms: string | null;
  packages: number | null;
  weight_kg: string | null;
  header_text: string | null;
  footer_text: string | null;
  note: string | null;
  version: number;
  created_by: string | null;
  posted_by: string | null;
  movement_doc: string | null;
  cancelled_at: string | null;
  cancelled_by: string | null;
  cancel_reason: string | null;
  reversal_doc: string | null;
  lines: DeliveryLine[];
  order_lines: DeliveryOrderLine[];
  problems: string[];
  can_edit: boolean;
  can_pick: boolean;
  can_post: boolean;
  can_cancel: boolean;
  can_delete: boolean;
  can_send: boolean;
  mail_to?: string | null;
  mails?: SalesMail[];
  returns?: DeliveryReturn[];
  can_return?: boolean;
  /** Rechnung zum Lieferschein (0.37.0) */
  invoice?: InvoiceRef | null;
  can_invoice?: boolean;
};

/** Retouren (0.36.1, Nr. 60 L6) */
export type ReturnStatus = "open" | "checked" | "cancelled";

export type DeliveryReturn = {
  id: string;
  return_number: string;
  status: ReturnStatus;
  status_label: string;
  return_date: string;
  replacement: boolean;
};

export type OrderReturn = DeliveryReturn & { delivery_number: string };

export type ReturnBin = {
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
};

export type ReturnOption = {
  pick_id: string;
  position: number;
  item_number: string | null;
  description: string;
  unit_code: string | null;
  warehouse: string;
  bin: string;
  batch_id: string | null;
  batch_number: string | null;
  best_before: string | null;
  delivered: string;
  returned: string;
  returnable: string;
};

export type ReturnOptions = {
  delivery_id: string;
  delivery_number: string;
  version: number;
  order_number: string | null;
  can_replace: boolean;
  options: ReturnOption[];
  bins: ReturnBin[];
};

export type ReturnCheck = {
  id: string;
  decision: "release" | "scrap";
  decision_label: string;
  quantity: string;
  warehouse: string;
  bin: string;
  movement_doc: string | null;
  checked_at: string;
  checked_by: string | null;
};

export type ReturnLine = {
  id: string;
  position: number;
  item_number: string | null;
  description: string;
  unit_code: string | null;
  batch_number: string | null;
  quantity: string;
  checked: string;
  open_quantity: string;
  suggested_bin_id: string | null;
  source: string | null;
  checks: ReturnCheck[];
};

export type ReturnSummary = {
  id: string;
  return_number: string;
  status: ReturnStatus;
  status_label: string;
  return_date: string;
  partner_id: string;
  partner: string;
  delivery_id: string;
  delivery_number: string;
  sales_order_id: string | null;
  order_number: string | null;
  replacement: boolean;
  reason: string;
};

export type ReturnDetail = ReturnSummary & {
  note: string | null;
  warehouse: string;
  bin: string;
  version: number;
  created_by: string | null;
  created_at: string;
  movement_doc: string | null;
  cancelled_at: string | null;
  cancelled_by: string | null;
  cancel_reason: string | null;
  reversal_doc: string | null;
  lines: ReturnLine[];
  can_check: boolean;
  can_cancel: boolean;
  release_bins: ReturnBin[];
  scrap_bins: ReturnBin[];
  /** Gutschrift zur Retoure und Rechnung zum Lieferschein (0.37.0) */
  credit?: InvoiceRef | null;
  invoice?: InvoiceRef | null;
  can_credit?: boolean;
};

export type DeliveryPlace = {
  warehouse_id: string;
  warehouse: string;
  bin_id: string;
  bin: string;
  batch_id: string | null;
  batch_number: string | null;
  best_before: string | null;
  free: string;
  free_warehouse: boolean;
};

/** Arbeitsgruppe mit Kostenstelle (0.36.0, Nr. 65); Kostenstelle ist Text. */
export type WorkGroup = {
  id: string;
  name: string;
  cost_center: string | null;
  is_active: boolean;
  items: number;
  production_orders: number;
};

/** Anzeige wie im Server: „Name (Kostenstelle 0815)“. */
export function workGroupLabel(g: WorkGroup): string {
  return g.cost_center ? `${g.name} (Kostenstelle ${g.cost_center})` : g.name;
}

// ------------------------------------------------------------------ Rechnungen (0.37.0)

export type InvoiceKind = "invoice" | "credit" | "cancellation";

/** Bezug auf Rechnung, Gutschrift, Stornorechnung (auch Lieferschein, Retoure im Detail). */
export type InvoiceRef = {
  id: string;
  number: string | null;
  kind: string;
  kind_label: string;
  status: string;
  status_label: string;
  date: string;
  gross_total?: string | null;
};

export type InvoiceLine = QuoteLine & {
  id: string;
  price_fixed: boolean;
  labor_percent: string | null;
  /** Gegenkonto und Kostenstelle für die Fibu (0.3.2, Nr. 84) */
  contra_account?: string | null;
  cost_center?: string | null;
  delivery_number: string | null;
  delivery_line_id: string | null;
  return_line_id: string | null;
  source_line_id: string | null;
};

export type InvoiceTotals = {
  subtotal: string;
  discount_total: string;
  net_total: string;
  tax_total: string;
  gross_total: string;
  labor_total: string;
  taxes: { rate: string; net: string; tax: string; gross: string }[];
};

export type InvoiceSummary = {
  id: string;
  kind: InvoiceKind;
  kind_label: string;
  invoice_number: string | null;
  status: "draft" | "issued" | "cancelled";
  status_label: string;
  partner_id: string;
  partner: string;
  invoice_date: string;
  service_date: string | null;
  price_mode: "net" | "gross";
  net_total: string;
  gross_total: string;
  labor_total: string;
  currency: string;
  original_number: string | null;
  deliveries: string[];
};

export type InvoiceDetail = InvoiceSummary & {
  /** eigenes Formular (Nr. 66); leer = Briefkopf aus den Firmendaten */
  form_id: string | null;
  form_name: string | null;
  contact_id: string | null;
  contact_name: string | null;
  customer_order_ref: string | null;
  header_text: string | null;
  footer_text: string | null;
  note: string | null;
  discount_percent: string | null;
  discount_amount: string | null;
  labor_template_id: string | null;
  labor_text: string | null;
  recipient_address: string;
  payment_terms: string | null;
  sales_order_id: string | null;
  order_number: string | null;
  version: number;
  created_by: string | null;
  issued_at: string | null;
  issued_by: string | null;
  cancelled_at: string | null;
  cancelled_by: string | null;
  cancel_reason: string | null;
  totals: InvoiceTotals;
  lines: InvoiceLine[];
  problems: string[];
  hints: string[];
  delivery_refs: InvoiceRef[];
  original: InvoiceRef | null;
  corrections: InvoiceRef[];
  return_ref: InvoiceRef | null;
  archive_sha256: string | null;
  archive_size: number | null;
  /** Archiv: PDF, eingebettete XML (ZUGFeRD) und ggf. XRechnung (0.37.1) */
  documents: InvoiceDocument[];
  can_edit: boolean;
  can_issue: boolean;
  can_delete: boolean;
  can_cancel: boolean;
  can_credit: boolean;
  can_send: boolean;
  mail_to: string | null;
  mails: SalesMail[];
  /** Begleitpapiere (0.3.0, Nr. 82): nur im Entwurf änderbar */
  attachments: InvoiceAttachment[];
  attachment_limits: InvoiceAttachmentLimits | null;
  can_attach: boolean;
};

export type InvoiceAttachment = {
  id: string;
  position: number;
  filename: string;
  content_type: string;
  size: number;
  sha256: string;
  created_at: string;
  created_by: string | null;
  /** Kennung in der E-Rechnung (BG-24), erst nach dem Ausgeben */
  reference: string | null;
};

export type InvoiceAttachmentLimits = {
  max_files: number;
  max_file_bytes: number;
  max_total_bytes: number;
};

export type OpenDelivery = {
  id: string;
  delivery_number: string;
  delivery_date: string;
  partner_id: string;
  partner: string;
  order_number: string | null;
  customer_order_ref: string | null;
};

export type LaborTemplate = {
  id: string;
  name: string;
  text: string;
  is_default: boolean;
};

// ============================================================ Formulare (0.37.1, Nr. 66)

export type FormKind =
  | "quote"
  | "order"
  | "delivery"
  | "invoice"
  | "credit"
  | "cancellation"
  | "purchase";

export const FORM_KIND_LABELS: Record<FormKind, string> = {
  quote: "Angebot",
  order: "Auftragsbestätigung",
  delivery: "Lieferschein",
  invoice: "Rechnung",
  credit: "Gutschrift",
  cancellation: "Stornorechnung",
  purchase: "Bestellung",
};

export type InvoiceDocument = {
  kind: "pdf" | "xml" | "xrechnung";
  filename: string;
  size: number;
  sha256: string;
};

export type FormChoice = { id: string; name: string };

export type FormVersion = {
  id: string;
  valid_from: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  page_count: number;
  margin_top_first: string;
  margin_top_later: string;
  margin_bottom: string;
  margin_left: string;
  margin_right: string;
  deletable: boolean;
};

export type ErpForm = {
  id: string;
  name: string;
  kinds: FormKind[];
  kind_labels: string[];
  is_active: boolean;
  user_ids: string[];
  group_ids: string[];
  versions: FormVersion[];
  current_version_id: string | null;
  in_use: boolean;
};

export type FormAssignable = {
  users: FormChoice[];
  groups: (FormChoice & { is_active: boolean })[];
};

/** Sachkonto (0.8.0, Nr. 89): Gegenkonto am Verkaufspreis und in der Rechnungsposition. */
export type GlAccount = {
  id: string;
  number: string;
  name: string;
  is_active: boolean;
  usage: number;
  number_locked: boolean;
};
