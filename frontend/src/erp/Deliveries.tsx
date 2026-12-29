import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  can,
  formatDate,
  formatDateTime,
  type Me,
} from "../api";
import { Section, useSubmit } from "../components/admin/common";
import { ItemPicker } from "./Boms";
import { ItemThumb, useMainPhotos } from "./ItemPhotos";
import { INVOICE_STATUS_CLASS, INVOICES, invoiceLabel } from "./Invoices";
import { RETURN_STATUS_CLASS, ReturnForm } from "./Returns";
import { MailPanel, type Open } from "./SalesLines";
import { FormInfo, FormSelect } from "./Forms";
import {
  ERP,
  numInput,
  toNum,
  type CollectiveGroup,
  type DeliveryDetail,
  type DeliveryLine,
  type DeliveryPlace,
  type DeliverySummary,
  type ItemSummary,
  type Partner,
  type PartnerAddress,
  type PartnerContact,
} from "./types";

export const DELIVERIES = `${ERP}/deliveries`;

const STATUS_CLASS: Record<string, string> = {
  draft: "status-badge--draft",
  posted: "status-badge--final",
  cancelled: "status-badge--corrected",
};

const today = () => {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

// =================================================================== Liste

/** Lieferscheine (0.35.0): Liste mit Status und Suche, „Lieferschein ohne Auftrag“. */
export function Deliveries({
  me,
  initial,
  onOpen,
}: {
  me: Me;
  initial?: string;
  onOpen: Open;
}) {
  const [selected, setSelected] = useState<string | null>(
    initial && /^[0-9a-f-]{36}$/i.test(initial) ? initial : null,
  );
  const [state, setState] = useState("all");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<DeliverySummary[] | null>(null);
  const [creating, setCreating] = useState<"free" | "collective" | null>(null);
  const mayEdit = can(me, "erp.delivery.edit");

  const load = useCallback(() => {
    const params = new URLSearchParams({ status: state });
    if (q.trim()) params.set("q", q.trim());
    api<DeliverySummary[]>(`${DELIVERIES}?${params}`)
      .then((list) => setRows(Array.isArray(list) ? list : []))
      .catch(() => setRows([]));
  }, [state, q]);
  useEffect(load, [load]);

  if (selected) {
    return (
      <DeliveryEditor
        me={me}
        id={selected}
        onOpen={onOpen}
        onBack={() => {
          setSelected(null);
          load();
        }}
      />
    );
  }
  return (
    <Section
      id="erp-deliveries"
      title="Lieferscheine"
      actions={
        mayEdit ? (
          <span className="button-row">
            <button
              type="button"
              className="secondary"
              onClick={() =>
                setCreating(creating === "collective" ? null : "collective")
              }
              aria-expanded={creating === "collective"}
            >
              + Sammellieferschein
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => setCreating(creating === "free" ? null : "free")}
              aria-expanded={creating === "free"}
            >
              + Lieferschein ohne Auftrag
            </button>
          </span>
        ) : undefined
      }
    >
      {creating === "free" && (
        <NewDelivery
          onCreated={(id) => setSelected(id)}
          onCancel={() => setCreating(null)}
        />
      )}
      {creating === "collective" && (
        <NewCollective
          onCreated={(id) => setSelected(id)}
          onCancel={() => setCreating(null)}
        />
      )}
      <p className="muted">
        Lieferscheine zu einem Kundenauftrag erstellen Sie im Auftrag mit
        „Lieferschein erstellen“. Ein Sammellieferschein fasst die offenen
        Aufträge eines Kunden mit derselben Lieferanschrift zusammen. Vorgeschlagen
        wird je Position höchstens der freie Bestand; der Rest bleibt im Auftrag
        offen.
      </p>
      <form
        className="filter-bar"
        role="search"
        onSubmit={(e) => e.preventDefault()}
      >
        <label htmlFor="dn-q" className="sr-only">
          Suche
        </label>
        <input
          id="dn-q"
          type="search"
          placeholder="Lieferschein, Kunde, Auftrag, Ihre Bestellung"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <label htmlFor="dn-state" className="sr-only">
          Status
        </label>
        <select
          id="dn-state"
          value={state}
          onChange={(e) => setState(e.target.value)}
        >
          <option value="all">Alle</option>
          <option value="draft">Entwürfe (noch nicht gebucht)</option>
          <option value="posted">Gebucht</option>
          <option value="cancelled">Storniert</option>
        </select>
      </form>
      {rows && rows.length === 0 && (
        <p className="muted">Keine Lieferscheine für diese Auswahl.</p>
      )}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Lieferschein</th>
                <th scope="col">Lieferdatum</th>
                <th scope="col">Kunde</th>
                <th scope="col">Auftrag</th>
                <th scope="col">Ihre Bestellung</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <button
                      type="button"
                      className="link"
                      onClick={() => setSelected(r.id)}
                    >
                      {r.delivery_number}
                    </button>
                  </td>
                  <td>{formatDate(r.delivery_date)}</td>
                  <td>{r.partner}</td>
                  <td>{orderLabel(r)}</td>
                  <td>{r.customer_order_ref ?? "–"}</td>
                  <td>
                    <span
                      className={`status-badge ${STATUS_CLASS[r.status] ?? ""}`}
                    >
                      {r.status_label}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

/** Auftrag in Liste und Kopf: einer, Sammellieferschein mit mehreren oder ohne Auftrag */
function orderLabel(r: DeliverySummary): string {
  if (r.collective)
    return `Sammellieferschein: ${(r.order_numbers ?? []).join(", ") || "–"}`;
  return r.order_number ?? "ohne Auftrag";
}

/** Sammellieferschein (0.7.0, Nr. 88): Kunde wählen, dann eine Lieferanschrift mit ihren
 *  offenen Aufträgen. */
function NewCollective({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [partner, setPartner] = useState("");
  const [groups, setGroups] = useState<CollectiveGroup[] | null>(null);
  const [group, setGroup] = useState(0);
  const create = useSubmit();
  useEffect(() => {
    api<Partner[]>(`${ERP}/partners?kind=customer`)
      .then((list) => setCustomers(Array.isArray(list) ? list : []))
      .catch(() => setCustomers([]));
  }, []);
  useEffect(() => {
    setGroups(null);
    setGroup(0);
    if (!partner) return;
    api<CollectiveGroup[]>(
      `${DELIVERIES}/collective?partner_id=${encodeURIComponent(partner)}`,
    )
      .then((list) => setGroups(Array.isArray(list) ? list : []))
      .catch(() => setGroups([]));
  }, [partner]);
  const chosen = groups?.[group];
  return (
    <form
      className="form-grid new-quote"
      onSubmit={(e) => {
        e.preventDefault();
        if (!chosen) return;
        void create.run(async () => {
          const note = await api<DeliveryDetail>(`${DELIVERIES}/collective`, {
            method: "POST",
            body: {
              partner_id: partner,
              order_ids: chosen.orders.map((o) => o.id),
            },
          });
          onCreated(note.id);
        }, "Sammellieferschein angelegt.");
      }}
    >
      <label htmlFor="nc-partner">Kunde</label>
      <select
        id="nc-partner"
        required
        value={partner}
        onChange={(e) => setPartner(e.target.value)}
      >
        <option value="">– bitte wählen –</option>
        {customers.map((c) => (
          <option key={c.id} value={c.id}>
            {c.partner_number} {c.name}
            {c.city ? ` · ${c.city}` : ""}
          </option>
        ))}
      </select>
      {groups && groups.length === 0 && (
        <p className="muted">
          Der Kunde hat keine bestätigten Aufträge mit offenen Mengen.
        </p>
      )}
      {groups && groups.length > 0 && (
        <fieldset>
          <legend>Lieferanschrift und offene Aufträge</legend>
          {groups.map((g, i) => (
            <label
              key={g.delivery_address_id ?? "main"}
              className="checkbox"
              htmlFor={`nc-group-${i}`}
            >
              <input
                id={`nc-group-${i}`}
                type="radio"
                name="nc-group"
                checked={group === i}
                onChange={() => setGroup(i)}
              />{" "}
              <strong>
                {g.delivery_address
                  ? g.delivery_address.split("\n").join(", ")
                  : "Anschrift des Kunden"}
              </strong>
              <span className="muted">
                {" "}
                ·{" "}
                {g.orders
                  .map(
                    (o) =>
                      `${o.order_number}${o.customer_order_ref ? ` (Ihre Bestellung ${o.customer_order_ref})` : ""}`,
                  )
                  .join(", ")}
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || !chosen}
        >
          Sammellieferschein anlegen
          {chosen
            ? ` (${chosen.orders.length} ${chosen.orders.length === 1 ? "Auftrag" : "Aufträge"})`
            : ""}
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

function NewDelivery({
  onCreated,
  onCancel,
}: {
  onCreated: (id: string) => void;
  onCancel: () => void;
}) {
  const [customers, setCustomers] = useState<Partner[]>([]);
  const [partner, setPartner] = useState("");
  const create = useSubmit();
  useEffect(() => {
    api<Partner[]>(`${ERP}/partners?kind=customer`)
      .then((list) => setCustomers(Array.isArray(list) ? list : []))
      .catch(() => setCustomers([]));
  }, []);
  return (
    <form
      className="form-grid new-quote"
      onSubmit={(e) => {
        e.preventDefault();
        void create.run(async () => {
          const note = await api<DeliveryDetail>(DELIVERIES, {
            method: "POST",
            body: { partner_id: partner },
          });
          onCreated(note.id);
        }, "Lieferschein angelegt.");
      }}
    >
      <label htmlFor="nd-partner">Kunde</label>
      <select
        id="nd-partner"
        required
        value={partner}
        onChange={(e) => setPartner(e.target.value)}
      >
        <option value="">– bitte wählen –</option>
        {customers.map((c) => (
          <option key={c.id} value={c.id}>
            {c.partner_number} {c.name}
            {c.city ? ` · ${c.city}` : ""}
          </option>
        ))}
      </select>
      <div className="button-row">
        <button
          type="submit"
          className="primary"
          disabled={create.busy || !partner}
        >
          Lieferschein ohne Auftrag anlegen
        </button>
        <button type="button" onClick={onCancel}>
          Abbrechen
        </button>
      </div>
      {create.feedback}
    </form>
  );
}

// =================================================================== Editor

type Head = {
  contact_id: string;
  form_id: string;
  delivery_address_id: string;
  delivery_date: string;
  customer_order_ref: string;
  packages: string;
  weight_kg: string;
  header_text: string;
  footer_text: string;
  note: string;
};

type EditLine = {
  key: string;
  id: string | null;
  kind: "item" | "text";
  item_id: string | null;
  item_number: string | null;
  unit_code: string | null;
  description: string;
  quantity: string;
  order_line_key: string | null;
  order_position: number | null;
  open_quantity: string | null;
};

type PickRow = { key: string; place: string; quantity: string };

let seq = 0;
const nextKey = () => `d${++seq}`;

/** Platz als Auswahlwert: Lagerplatz und Charge */
const placeKey = (bin: string, batch: string | null) => `${bin}|${batch ?? ""}`;

function toHead(n: DeliveryDetail): Head {
  return {
    contact_id: n.contact_id ?? "",
    form_id: n.form_id ?? "",
    delivery_address_id: n.delivery_address_id ?? "",
    delivery_date: n.delivery_date,
    customer_order_ref: n.customer_order_ref ?? "",
    packages: n.packages ? String(n.packages) : "",
    weight_kg: numInput(n.weight_kg),
    header_text: n.header_text ?? "",
    footer_text: n.footer_text ?? "",
    note: n.note ?? "",
  };
}

function toEditLine(l: DeliveryLine): EditLine {
  return {
    key: nextKey(),
    id: l.id,
    kind: l.kind,
    item_id: l.item_id,
    item_number: l.item_number,
    unit_code: l.unit_code,
    description: l.description,
    quantity: numInput(l.quantity),
    order_line_key: l.order_line_key,
    order_position: l.order_position,
    open_quantity: l.open_quantity,
  };
}

function toPickRows(n: DeliveryDetail): Record<string, PickRow[]> {
  const out: Record<string, PickRow[]> = {};
  for (const l of n.lines) {
    if (l.kind !== "item") continue;
    out[l.id] = l.picks.map((p) => ({
      key: nextKey(),
      place: placeKey(p.bin_id, p.batch_id),
      quantity: numInput(p.quantity),
    }));
  }
  return out;
}

function DeliveryEditor({
  me,
  id,
  onBack,
  onOpen,
}: {
  me: Me;
  id: string;
  onBack: () => void;
  onOpen: Open;
}) {
  const [note, setNote] = useState<DeliveryDetail | null>(null);
  const [head, setHead] = useState<Head | null>(null);
  const [lines, setLines] = useState<EditLine[]>([]);
  const [dirty, setDirty] = useState(false);
  const [picks, setPicks] = useState<Record<string, PickRow[]>>({});
  const [picksDirty, setPicksDirty] = useState(false);
  const [places, setPlaces] = useState<Record<string, DeliveryPlace[]>>({});
  const [contacts, setContacts] = useState<PartnerContact[]>([]);
  const [addresses, setAddresses] = useState<PartnerAddress[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [returning, setReturning] = useState(false);
  const action = useSubmit();

  const apply = useCallback((n: DeliveryDetail) => {
    setNote(n);
    setHead(toHead(n));
    setLines(n.lines.map(toEditLine));
    setPicks(toPickRows(n));
    setDirty(false);
    setPicksDirty(false);
  }, []);

  useEffect(() => {
    api<DeliveryDetail>(`${DELIVERIES}/${id}`)
      .then(apply)
      .catch((e) =>
        setError(
          e instanceof ApiError
            ? e.message
            : "Der Lieferschein konnte nicht geladen werden.",
        ),
      );
  }, [id, apply]);

  const editable = !!note?.can_edit;
  const photos = useMainPhotos((editable ? lines : (note?.lines ?? [])).map((l) => l.item_id));
  const pickable = !!note?.can_pick;
  const partnerId = note?.partner_id;
  useEffect(() => {
    if (!partnerId || !editable) return;
    api<PartnerContact[]>(`${ERP}/partners/${partnerId}/contacts`)
      .then((list) => setContacts(Array.isArray(list) ? list : []))
      .catch(() => setContacts([]));
    api<PartnerAddress[]>(`${ERP}/partners/${partnerId}/addresses`)
      .then((list) => setAddresses(Array.isArray(list) ? list : []))
      .catch(() => setAddresses([]));
  }, [partnerId, editable]);

  // Entnahmeplätze je Artikel (sichtbare Lager, FIFO/FEFO)
  const itemIds = note
    ? Array.from(
        new Set(
          note.lines
            .filter((l) => l.kind === "item" && l.stock_managed && l.item_id)
            .map((l) => l.item_id as string),
        ),
      ).join(",")
    : "";
  useEffect(() => {
    if (!pickable || !itemIds) return;
    for (const itemId of itemIds.split(",")) {
      api<DeliveryPlace[]>(`${DELIVERIES}/places?item_id=${itemId}`)
        .then((list) =>
          setPlaces((prev) => ({
            ...prev,
            [itemId]: Array.isArray(list) ? list : [],
          })),
        )
        .catch(() => {});
    }
  }, [pickable, itemIds]);

  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!note || !head) return <p className="muted">Lade …</p>;

  const draft = note.status === "draft";
  const setH = (patch: Partial<Head>) => {
    setHead({ ...head, ...patch });
    setDirty(true);
  };
  const setLine = (key: string, patch: Partial<EditLine>) => {
    setLines(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));
    setDirty(true);
  };
  const opt = (v: string) => (v.trim() ? v.trim() : null);
  const save = async () => {
    const saved = await api<DeliveryDetail>(`${DELIVERIES}/${note.id}`, {
      method: "PUT",
      body: {
        version: note.version,
        contact_id: head.contact_id || null,
        form_id: head.form_id || null,
        delivery_address_id: head.delivery_address_id || null,
        delivery_date: head.delivery_date,
        customer_order_ref: opt(head.customer_order_ref),
        packages: head.packages.trim() ? Number(head.packages) : null,
        weight_kg: toNum(head.weight_kg),
        header_text: opt(head.header_text),
        footer_text: opt(head.footer_text),
        note: opt(head.note),
        lines: lines.map((l) => ({
          id: l.id,
          kind: l.kind,
          description: l.description,
          item_id: l.item_id,
          quantity: l.kind === "item" ? toNum(l.quantity) : null,
          order_line_key: l.order_line_key,
        })),
      },
    });
    apply(saved);
    return saved;
  };
  const savePicks = async () => {
    const saved = await api<DeliveryDetail>(`${DELIVERIES}/${note.id}/picks`, {
      method: "PUT",
      body: {
        version: note.version,
        lines: note.lines
          .filter((l) => l.kind === "item" && l.stock_managed)
          .filter((l) => !l.picks.some((p) => p.foreign))
          .map((l) => ({
            line_id: l.id,
            picks: (picks[l.id] ?? [])
              .filter((p) => p.place && toNum(p.quantity))
              .map((p) => {
                const [bin, batch] = p.place.split("|");
                return {
                  bin_id: bin,
                  batch_id: batch || null,
                  quantity: toNum(p.quantity),
                };
              }),
          })),
      },
    });
    apply(saved);
    return saved;
  };
  const post = (path: string, payload?: unknown) =>
    api<DeliveryDetail>(`${DELIVERIES}/${note.id}/${path}`, {
      method: "POST",
      body: payload ?? { version: note.version },
    });
  const pdf = `/api${DELIVERIES}/${note.id}/pdf`;
  const visibleContacts = contacts.filter(
    (c) => c.is_active || c.id === head.contact_id,
  );
  const visibleAddresses = addresses.filter(
    (a) => a.is_active || a.id === head.delivery_address_id,
  );
  const addItem = (item: ItemSummary) => {
    setLines([
      ...lines,
      {
        key: nextKey(),
        id: null,
        kind: "item",
        item_id: item.id,
        item_number: item.item_number,
        unit_code: item.unit,
        description: [item.name1, item.name2].filter(Boolean).join(" "),
        quantity: "1",
        order_line_key: null,
        order_position: null,
        open_quantity: null,
      },
    ]);
    setDirty(true);
  };
  const addOrderLine = (lineKey: string) => {
    const option = note.order_lines.find((o) => o.line_key === lineKey);
    if (!option) return;
    setLines([
      ...lines,
      {
        key: nextKey(),
        id: null,
        kind: "item",
        item_id: option.item_id,
        item_number: option.item_number,
        unit_code: option.unit_code,
        description: option.description,
        quantity: numInput(option.open_quantity),
        order_line_key: option.line_key,
        order_position: option.position,
        open_quantity: option.open_quantity,
      },
    ]);
    setDirty(true);
  };

  return (
    <Section
      id="erp-delivery"
      title={`Lieferschein ${note.delivery_number}`}
      actions={
        <button
          type="button"
          className="link"
          onClick={() => {
            if (
              (dirty || picksDirty) &&
              !window.confirm("Ungespeicherte Änderungen verwerfen?")
            )
              return;
            onBack();
          }}
        >
          Zurück zur Liste
        </button>
      }
    >
      <p>
        <span className={`status-badge ${STATUS_CLASS[note.status] ?? ""}`}>
          {note.status_label}
        </span>
        <span className="muted">
          {" "}
          · {note.partner}
          {note.order_number && note.sales_order_id ? (
            <>
              {" "}
              · zum Auftrag{" "}
              {can(me, "erp.sales.read") ? (
                <button
                  type="button"
                  className="link"
                  onClick={() =>
                    onOpen("sales-orders", note.sales_order_id ?? undefined)
                  }
                >
                  {note.order_number}
                </button>
              ) : (
                note.order_number
              )}
            </>
          ) : note.collective ? (
            ` · Sammellieferschein zu ${(note.order_numbers ?? []).length === 1 ? "Auftrag" : "Aufträgen"} ${(note.order_numbers ?? []).join(", ")}`
          ) : (
            " · ohne Auftrag"
          )}
        </span>
      </p>
      {note.status === "posted" && (
        <p className="success" role="status">
          Gebucht {formatDateTime(note.posted_at)} von {note.posted_by ?? "–"}{" "}
          (Warenausgang {note.movement_doc}) – der Lieferschein ist
          unveränderlich.
        </p>
      )}
      {note.status === "cancelled" && (
        <p className="error" role="status">
          Storniert {formatDateTime(note.cancelled_at)} von{" "}
          {note.cancelled_by ?? "–"}: {note.cancel_reason} – zurückgebucht mit{" "}
          {note.reversal_doc}.
        </p>
      )}

      {editable ? (
        <div className="form-grid form-grid--two">
          <fieldset>
            <legend>Empfänger</legend>
            <p className="pre-line muted">{note.recipient_address}</p>
            <label htmlFor="de-contact">
              Ansprechpartner <span className="field-hint">optional</span>
            </label>
            <select
              id="de-contact"
              value={head.contact_id}
              onChange={(e) => setH({ contact_id: e.target.value })}
            >
              <option value="">– keiner –</option>
              {visibleContacts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.full_name}
                </option>
              ))}
            </select>
            <label htmlFor="de-address">Lieferanschrift</label>
            <select
              id="de-address"
              value={head.delivery_address_id}
              onChange={(e) => setH({ delivery_address_id: e.target.value })}
            >
              <option value="">– Anschrift des Kunden –</option>
              {visibleAddresses.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label} · {a.name}, {a.city}
                </option>
              ))}
            </select>
            <label htmlFor="de-ref">
              Ihre Bestellung <span className="field-hint">optional</span>
            </label>
            <input
              id="de-ref"
              maxLength={100}
              value={head.customer_order_ref}
              onChange={(e) => setH({ customer_order_ref: e.target.value })}
            />
          </fieldset>
          <fieldset>
            <legend>Lieferung</legend>
            <label htmlFor="de-date">Lieferdatum</label>
            <input
              id="de-date"
              type="date"
              max={today()}
              value={head.delivery_date}
              onChange={(e) => setH({ delivery_date: e.target.value })}
            />
            <label htmlFor="de-packages">
              Packstücke <span className="field-hint">optional</span>
            </label>
            <input
              id="de-packages"
              inputMode="numeric"
              value={head.packages}
              onChange={(e) => setH({ packages: e.target.value })}
            />
            <label htmlFor="de-weight">
              Gewicht in kg <span className="field-hint">optional</span>
            </label>
            <input
              id="de-weight"
              inputMode="decimal"
              value={head.weight_kg}
              onChange={(e) => setH({ weight_kg: e.target.value })}
            />
            {note.shipping_terms && (
              <p className="field-hint">
                Versandart laut Lieferbedingung: {note.shipping_terms}
              </p>
            )}
            <FormSelect
              id="de-form"
              kind="delivery"
              value={head.form_id}
              currentName={note.form_name}
              onChange={(v) => setH({ form_id: v })}
            />
            <label htmlFor="de-note">
              Interne Notiz{" "}
              <span className="field-hint">wird nicht gedruckt</span>
            </label>
            <textarea
              id="de-note"
              rows={2}
              value={head.note}
              onChange={(e) => setH({ note: e.target.value })}
            />
          </fieldset>
        </div>
      ) : (
        <dl className="facts">
          <dt>Empfänger</dt>
          <dd className="pre-line">{note.recipient_address}</dd>
          <dt>Lieferanschrift</dt>
          <dd className="pre-line">
            {note.delivery_address ?? "Anschrift des Kunden"}
          </dd>
          <dt>Lieferdatum</dt>
          <dd>{formatDate(note.delivery_date)}</dd>
          <FormInfo name={note.form_name} />
          {note.customer_order_ref && (
            <>
              <dt>Ihre Bestellung</dt>
              <dd>{note.customer_order_ref}</dd>
            </>
          )}
          {note.shipping_terms && (
            <>
              <dt>Lieferbedingung</dt>
              <dd>{note.shipping_terms}</dd>
            </>
          )}
          {note.packages && (
            <>
              <dt>Packstücke</dt>
              <dd>{note.packages}</dd>
            </>
          )}
          {note.weight_kg && (
            <>
              <dt>Gewicht</dt>
              <dd>{note.weight_kg} kg</dd>
            </>
          )}
          {note.note && (
            <>
              <dt>Interne Notiz</dt>
              <dd className="pre-line">{note.note}</dd>
            </>
          )}
        </dl>
      )}

      {editable && (
        <>
          <label htmlFor="de-header">
            Kopftext <span className="field-hint">optional</span>
          </label>
          <textarea
            id="de-header"
            rows={2}
            value={head.header_text}
            onChange={(e) => setH({ header_text: e.target.value })}
          />
        </>
      )}

      <h3>Positionen</h3>
      <p className="field-hint">
        Der Lieferschein zeigt keine Preise. Die Ware wird erst beim Buchen vom
        Lager genommen – vorher lässt sich der Entwurf als Packzettel drucken.
      </p>
      <div className="table-wrap">
        <table className="delivery-lines">
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col">Artikel</th>
              <th scope="col" className="num">
                Menge
              </th>
              <th scope="col">Einh.</th>
              {draft && note.sales_order_id && (
                <th scope="col" className="num">
                  Offen im Auftrag
                </th>
              )}
              {editable && (
                <th scope="col">
                  <span className="sr-only">Aktion</span>
                </th>
              )}
            </tr>
          </thead>
          {(editable ? lines : note.lines.map(toEditLine)).map((l, index) => {
            const item = l.kind === "item";
            const span = 3 + (draft && note.sales_order_id ? 1 : 0);
            const description = (
              <>
                {editable ? (
                  <textarea
                    aria-label={`Beschreibung Position ${index + 1}`}
                    rows={2}
                    value={l.description}
                    onChange={(e) =>
                      setLine(l.key, { description: e.target.value })
                    }
                  />
                ) : (
                  <span className="pre-line">{l.description}</span>
                )}
                {!editable && item && l.id && (
                  <PickList line={note.lines.find((x) => x.id === l.id)} />
                )}
              </>
            );
            const actions = editable && (
              <td rowSpan={item ? 2 : 1}>
                <button
                  type="button"
                  className="link danger"
                  onClick={() => {
                    setLines(lines.filter((x) => x.key !== l.key));
                    setDirty(true);
                  }}
                >
                  Entfernen
                </button>
              </td>
            );
            return (
              <tbody key={l.key} className="line-group">
                {item ? (
                  <>
                    <tr className="line-main">
                      <td rowSpan={2}>{index + 1}</td>
                      <td className="line-item">
                        {l.item_id && (
                          <ItemThumb item={{ id: l.item_id, item_number: l.item_number ?? "", photo_id: photos[l.item_id] }} />
                        )}
                        {l.item_number}
                        {l.order_position ? (
                          <span className="muted"> · Auftragsposition {l.order_position}</span>
                        ) : null}
                      </td>
                      <td className="num">
                        {editable ? (
                          <input
                            className="num"
                            inputMode="decimal"
                            aria-label={`Menge Position ${index + 1}`}
                            value={l.quantity}
                            onChange={(e) =>
                              setLine(l.key, { quantity: e.target.value })
                            }
                          />
                        ) : (
                          l.quantity
                        )}
                      </td>
                      <td>{l.unit_code ?? ""}</td>
                      {draft && note.sales_order_id && (
                        <td className="num">{l.open_quantity ?? ""}</td>
                      )}
                      {actions}
                    </tr>
                    <tr className="line-desc">
                      <td colSpan={span}>{description}</td>
                    </tr>
                  </>
                ) : (
                  <tr className="text-line">
                    <td />
                    <td colSpan={span}>{description}</td>
                    {actions}
                  </tr>
                )}
              </tbody>
            );
          })}
        </table>
      </div>
      {editable && (
        <div className="add-lines">
          {note.sales_order_id || note.collective ? (
            note.order_lines.length > 0 && (
              <>
                <label htmlFor="de-order-line">
                  Auftragsposition hinzufügen
                </label>
                <select
                  id="de-order-line"
                  value=""
                  onChange={(e) => addOrderLine(e.target.value)}
                >
                  <option value="">– offene Position wählen –</option>
                  {note.order_lines.map((o) => (
                    <option key={o.line_key} value={o.line_key}>
                      {o.order_number ? `${o.order_number} · ` : ""}
                      {o.position}. {o.item_number} {o.description} · offen{" "}
                      {o.open_quantity} {o.unit_code ?? ""}
                    </option>
                  ))}
                </select>
              </>
            )
          ) : (
            <ItemPicker
              id="de-add"
              label="Artikel hinzufügen"
              onPick={addItem}
            />
          )}
          <div className="button-row">
            <button
              type="button"
              onClick={() => {
                setLines([
                  ...lines,
                  {
                    key: nextKey(),
                    id: null,
                    kind: "text",
                    item_id: null,
                    item_number: null,
                    unit_code: null,
                    description: "",
                    quantity: "",
                    order_line_key: null,
                    order_position: null,
                    open_quantity: null,
                  },
                ]);
                setDirty(true);
              }}
            >
              + Freitextzeile
            </button>
          </div>
          <label htmlFor="de-footer">
            Schlusstext <span className="field-hint">optional</span>
          </label>
          <textarea
            id="de-footer"
            rows={2}
            value={head.footer_text}
            onChange={(e) => setH({ footer_text: e.target.value })}
          />
        </div>
      )}
      {editable && (
        <div className="button-row">
          <button
            type="button"
            className="primary"
            disabled={action.busy || !dirty}
            onClick={() => void action.run(save, "Gespeichert.")}
          >
            Speichern
          </button>
        </div>
      )}

      {pickable && (
        <section aria-labelledby="de-picks">
          <h3 id="de-picks">Entnahmen: Lagerplatz und Charge</h3>
          <p className="field-hint">
            Vorschlag nach der Entnahmestrategie des Artikels (FIFO oder FEFO)
            aus Ihren Lagern – nur freigegebene Chargen, ohne Sperrlager und
            ohne für die Fertigung reservierte Mengen. Mehrere Chargen je
            Position sind möglich.
          </p>
          {dirty && (
            <p className="field-hint" role="status">
              Bitte zuerst die Positionen speichern.
            </p>
          )}
          {note.lines
            .filter((l) => l.kind === "item" && l.stock_managed)
            .map((l) => (
              <PickEditor
                key={l.id}
                line={l}
                rows={picks[l.id] ?? []}
                places={(l.item_id && places[l.item_id]) || []}
                disabled={dirty}
                onChange={(rows) => {
                  setPicks({ ...picks, [l.id]: rows });
                  setPicksDirty(true);
                }}
              />
            ))}
          <div className="button-row">
            <button
              type="button"
              className="primary"
              disabled={action.busy || dirty || !picksDirty}
              onClick={() =>
                void action.run(savePicks, "Entnahmen gespeichert.")
              }
            >
              Entnahmen speichern
            </button>
            <button
              type="button"
              disabled={action.busy || dirty}
              onClick={() => {
                if (
                  picksDirty &&
                  !window.confirm(
                    "Eingegebene Entnahmen durch einen neuen Vorschlag ersetzen?",
                  )
                )
                  return;
                void action.run(
                  async () => apply(await post("suggest")),
                  "Entnahmen neu vorgeschlagen.",
                );
              }}
            >
              Neu vorschlagen (FIFO/FEFO)
            </button>
          </div>
        </section>
      )}

      {draft && note.problems.length > 0 && (
        <div className="changes" role="status">
          <strong>Vor dem Buchen zu klären:</strong>
          <ul>
            {note.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}

      {action.feedback}
      <div className="button-row">
        {draft && can(me, "erp.delivery.post") && (
          <button
            type="button"
            className="primary"
            disabled={action.busy || dirty || picksDirty || !note.can_post}
            title={
              note.problems.length ? "Erst die Hinweise klären" : undefined
            }
            onClick={() => {
              if (
                !window.confirm(
                  "Lieferschein buchen? Die Ware wird mit den angegebenen Lagerplätzen und Chargen vom Lager genommen. Danach ist der Lieferschein unveränderlich.",
                )
              )
                return;
              void action.run(
                async () => apply(await post("post")),
                "Lieferschein gebucht – Warenausgang erfasst.",
              );
            }}
          >
            Buchen (Warenausgang)
          </button>
        )}
        {draft && (
          <a
            className="button-link"
            href={`${pdf}?packing=true`}
            target="_blank"
            rel="noopener"
          >
            Packzettel (PDF)
          </a>
        )}
        <a className="button-link" href={pdf} target="_blank" rel="noopener">
          {draft ? "PDF-Vorschau (Entwurf)" : "Lieferschein (PDF)"}
        </a>
        {note.can_invoice && (
          <button
            type="button"
            onClick={() =>
              void action.run(async () => {
                const inv = await api<{ id: string }>(
                  `${INVOICES}/from-deliveries`,
                  { method: "POST", body: { delivery_ids: [note.id] } },
                );
                onOpen("invoices", inv.id);
              }, "Rechnungsentwurf angelegt.")
            }
          >
            Rechnung erstellen
          </button>
        )}
        {note.can_return && !returning && (
          <button type="button" onClick={() => setReturning(true)}>
            Retoure erfassen
          </button>
        )}
        {note.can_cancel && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              const reason = window.prompt(
                "Lieferschein stornieren – die Ware wird auf dieselben Lagerplätze und Chargen zurückgebucht. Bitte einen Grund angeben:",
              );
              if (!reason?.trim()) return;
              void action.run(
                async () => apply(await post("cancel", { reason })),
                "Lieferschein storniert.",
              );
            }}
          >
            Stornieren
          </button>
        )}
        {note.can_delete && (
          <button
            type="button"
            className="danger"
            onClick={() => {
              if (!window.confirm("Diesen Lieferschein-Entwurf löschen?"))
                return;
              void action.run(async () => {
                await api(`${DELIVERIES}/${note.id}`, { method: "DELETE" });
                onBack();
              }, "Entwurf gelöscht.");
            }}
          >
            Entwurf löschen
          </button>
        )}
      </div>
      {returning && (
        <ReturnForm
          deliveryId={note.id}
          onCancel={() => setReturning(false)}
          onCreated={(ret) => {
            setReturning(false);
            void action.run(
              async () =>
                apply(await api<DeliveryDetail>(`${DELIVERIES}/${note.id}`)),
              `Retoure ${ret.return_number} gebucht – die Ware liegt im Sperrlager.`,
            );
          }}
        />
      )}
      {note.returns && note.returns.length > 0 && (
        <section aria-labelledby="de-returns">
          <h3 id="de-returns">Retouren</h3>
          <ul>
            {note.returns.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className="link"
                  onClick={() => onOpen("returns", r.id)}
                >
                  {r.return_number}
                </button>{" "}
                vom {formatDate(r.return_date)}{" "}
                <span
                  className={`status-badge ${RETURN_STATUS_CLASS[r.status] ?? ""}`}
                >
                  {r.status_label}
                </span>
                {r.replacement ? " · Ersatz liefern" : ""}
              </li>
            ))}
          </ul>
        </section>
      )}
      {note.invoice && (
        <p>
          Berechnet mit{" "}
          <button
            type="button"
            className="link"
            onClick={() => note.invoice && onOpen("invoices", note.invoice.id)}
          >
            {invoiceLabel(note.invoice)}
          </button>{" "}
          <span
            className={`status-badge ${INVOICE_STATUS_CLASS[note.invoice.status] ?? ""}`}
          >
            {note.invoice.status_label}
          </span>
        </p>
      )}
      <MailPanel<DeliveryDetail>
        key={`mail-${note.status}`}
        id="de-mail"
        what="Lieferschein"
        defaultTo={note.mail_to}
        mails={note.mails}
        canSend={note.can_send}
        sendUrl={`${DELIVERIES}/${note.id}/send`}
        onSent={apply}
      />
    </Section>
  );
}

function PickList({ line }: { line: DeliveryLine | undefined }) {
  if (!line || line.picks.length === 0) return null;
  return (
    <ul className="plain-list field-hint">
      {line.picks.map((p) => (
        <li key={p.id ?? `${p.bin_id}${p.batch_id}`}>
          {p.batch_number ? `Charge ${p.batch_number}` : "ohne Charge"}
          {p.best_before ? ` · MHD ${formatDate(p.best_before)}` : ""} ·{" "}
          {p.quantity} {line.unit_code ?? ""} aus {p.warehouse} / {p.bin}
          {p.free_warehouse ? " (Freilager)" : ""}
        </li>
      ))}
    </ul>
  );
}

function PickEditor({
  line,
  rows,
  places,
  disabled,
  onChange,
}: {
  line: DeliveryLine;
  rows: PickRow[];
  places: DeliveryPlace[];
  disabled: boolean;
  onChange: (rows: PickRow[]) => void;
}) {
  const foreign = line.picks.some((p) => p.foreign);
  const sum = rows.reduce((s, r) => s + (Number(toNum(r.quantity)) || 0), 0);
  const label = `${line.position}. ${line.item_number ?? ""} ${line.description}`;
  // bereits zugeordnete Plätze bleiben wählbar, auch wenn dort nichts mehr frei ist
  const known = new Map<string, string>();
  for (const p of line.picks)
    known.set(
      placeKey(p.bin_id, p.batch_id),
      `${p.warehouse} / ${p.bin}${p.batch_number ? ` · ${p.batch_number}` : ""}`,
    );
  for (const p of places)
    known.set(
      placeKey(p.bin_id, p.batch_id),
      `${p.warehouse} / ${p.bin}${p.batch_number ? ` · ${p.batch_number}` : ""}${p.best_before ? ` · MHD ${formatDate(p.best_before)}` : ""} · frei ${p.free}${p.free_warehouse ? " · Freilager" : ""}`,
    );
  return (
    <fieldset className="pick-editor">
      <legend>
        {label} – {line.quantity} {line.unit_code ?? ""}
        <span className={sum === Number(line.quantity) ? "muted" : "error"}>
          {" "}
          (zugeordnet {String(sum).replace(".", ",")})
        </span>
      </legend>
      {foreign ? (
        <>
          <PickList line={line} />
          <p className="field-hint">
            Entnahmen aus Lagern, die Sie nicht sehen – nur dort änderbar.
          </p>
        </>
      ) : (
        <>
          {rows.map((r, i) => (
            <div className="button-row" key={r.key}>
              <label htmlFor={`pk-${r.key}`} className="sr-only">
                Lagerplatz und Charge {i + 1} für {label}
              </label>
              <select
                id={`pk-${r.key}`}
                value={r.place}
                disabled={disabled}
                onChange={(e) =>
                  onChange(
                    rows.map((x) =>
                      x.key === r.key ? { ...x, place: e.target.value } : x,
                    ),
                  )
                }
              >
                <option value="">
                  – Lagerplatz{line.lot_managed ? " und Charge" : ""} –
                </option>
                {Array.from(known.entries()).map(([value, text]) => (
                  <option key={value} value={value}>
                    {text}
                  </option>
                ))}
              </select>
              <label htmlFor={`pq-${r.key}`} className="sr-only">
                Menge {i + 1} für {label}
              </label>
              <input
                id={`pq-${r.key}`}
                className="num"
                inputMode="decimal"
                value={r.quantity}
                disabled={disabled}
                onChange={(e) =>
                  onChange(
                    rows.map((x) =>
                      x.key === r.key ? { ...x, quantity: e.target.value } : x,
                    ),
                  )
                }
              />
              <button
                type="button"
                className="link danger"
                disabled={disabled}
                onClick={() => onChange(rows.filter((x) => x.key !== r.key))}
              >
                Entfernen
              </button>
            </div>
          ))}
          {places.length === 0 && line.picks.length === 0 && (
            <p className="field-hint">
              Kein freier, lieferbarer Bestand in Ihren Lagern.
            </p>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={() =>
              onChange([...rows, { key: nextKey(), place: "", quantity: "" }])
            }
          >
            + Entnahme
          </button>
        </>
      )}
    </fieldset>
  );
}
