-- Grundschema von VAMIREO.erp.
--
-- Erzeugt mit pg_dump --schema-only aus einer Datenbank, auf die alle Migrationen von
-- VAMIREO 0.37.5 (Commit 376f6a6) angewendet wurden; enthalten sind nur die Tabellen von
-- VAMIREO.erp (erp_*) und die Kerntabellen (users, user_roles, role_permissions, auth_sessions,
-- departments, audit_events, app_settings). Nicht von Hand ändern: Schemaänderungen gehören in
-- neue Alembic-Migrationen. Der Test test_grundschema.py vergleicht dieses Schema mit dem
-- Ergebnis der Migrationen.

CREATE FUNCTION public.audit_events_append_only() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    RAISE EXCEPTION 'audit_events ist unveraenderlich (nur INSERT erlaubt)';
END;
$$;

CREATE FUNCTION public.erp_journal_append_only() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    RAISE EXCEPTION '% ist unveraenderlich (nur INSERT erlaubt, Korrektur per Storno)',
        TG_TABLE_NAME;
END;
$$;


CREATE TABLE public.app_settings (
    key character varying(50) NOT NULL,
    value text,
    updated_at timestamp with time zone NOT NULL,
    updated_by uuid
);

CREATE TABLE public.audit_events (
    id uuid NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    actor_id uuid,
    action character varying(80) NOT NULL,
    entity character varying(80),
    entity_id character varying(64),
    details json
);

CREATE TABLE public.auth_sessions (
    token_hash character varying(64) NOT NULL,
    user_id uuid NOT NULL,
    csrf_token character varying(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL
);

CREATE TABLE public.departments (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_batch_counters (
    prefix character varying(10) NOT NULL,
    day date NOT NULL,
    next_value integer NOT NULL
);

CREATE TABLE public.erp_batch_events (
    id uuid NOT NULL,
    batch_id uuid NOT NULL,
    kind character varying(10) NOT NULL,
    from_status character varying(12),
    to_status character varying(12),
    changes text,
    reason character varying(300),
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_batch_events_kind CHECK (((kind)::text = ANY ((ARRAY['created'::character varying, 'status'::character varying, 'edited'::character varying])::text[])))
);

CREATE TABLE public.erp_batch_links (
    id uuid NOT NULL,
    parent_batch_id uuid NOT NULL,
    child_batch_id uuid NOT NULL,
    production_order_id uuid NOT NULL,
    report_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    unit_id uuid NOT NULL,
    reversed boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_batch_links_no_self CHECK ((parent_batch_id <> child_batch_id)),
    CONSTRAINT ck_erp_batch_links_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_batch_types (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    prefix character varying(10) NOT NULL,
    initial_status character varying(12) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_batch_types_initial_status CHECK (((initial_status)::text = ANY ((ARRAY['released'::character varying, 'quarantine'::character varying])::text[])))
);

CREATE TABLE public.erp_batches (
    id uuid NOT NULL,
    batch_number character varying(40) NOT NULL,
    item_id uuid NOT NULL,
    batch_type_id uuid NOT NULL,
    supplier_batch_number character varying(60),
    supplier_id uuid,
    origin_country character varying(60),
    received_on date,
    produced_on date,
    best_before date,
    initial_quantity numeric(18,6) NOT NULL,
    quality_status character varying(12) NOT NULL,
    is_legacy boolean NOT NULL,
    goods_receipt_id uuid,
    note text,
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_batches_initial_quantity CHECK ((initial_quantity >= (0)::numeric)),
    CONSTRAINT ck_erp_batches_quality_status CHECK (((quality_status)::text = ANY ((ARRAY['released'::character varying, 'quarantine'::character varying, 'blocked'::character varying, 'recalled'::character varying])::text[])))
);

CREATE TABLE public.erp_bins (
    id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    code character varying(30) NOT NULL,
    name character varying(100),
    is_default boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_bom_lines (
    id uuid NOT NULL,
    bom_id uuid NOT NULL,
    "position" integer NOT NULL,
    component_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    unit_id uuid NOT NULL,
    scrap_percent numeric(7,3) NOT NULL,
    note character varying(300),
    CONSTRAINT ck_erp_bom_lines_quantity CHECK ((quantity > (0)::numeric)),
    CONSTRAINT ck_erp_bom_lines_scrap_percent CHECK (((scrap_percent >= (0)::numeric) AND (scrap_percent < (100)::numeric)))
);

CREATE TABLE public.erp_boms (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    version integer NOT NULL,
    status character varying(10) NOT NULL,
    base_quantity numeric(18,6) NOT NULL,
    valid_from date,
    note character varying(500),
    created_by uuid,
    updated_by uuid,
    released_at timestamp with time zone,
    released_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_boms_base_quantity CHECK ((base_quantity > (0)::numeric)),
    CONSTRAINT ck_erp_boms_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'released'::character varying, 'obsolete'::character varying])::text[])))
);

CREATE TABLE public.erp_delivery_note_lines (
    id uuid NOT NULL,
    delivery_id uuid NOT NULL,
    "position" integer NOT NULL,
    kind character varying(5) NOT NULL,
    item_id uuid,
    item_number character varying(50),
    description text NOT NULL,
    quantity numeric(18,6),
    unit_id uuid,
    unit_code character varying(20),
    order_line_key uuid,
    order_position integer,
    CONSTRAINT ck_erp_delivery_note_lines_item_values CHECK ((((kind)::text = 'text'::text) OR ((item_id IS NOT NULL) AND (quantity IS NOT NULL) AND (quantity >= (0)::numeric)))),
    CONSTRAINT ck_erp_delivery_note_lines_kind CHECK (((kind)::text = ANY ((ARRAY['item'::character varying, 'text'::character varying])::text[])))
);

CREATE TABLE public.erp_delivery_note_picks (
    id uuid NOT NULL,
    line_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    batch_id uuid,
    quantity numeric(18,6) NOT NULL,
    CONSTRAINT ck_erp_delivery_note_picks_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_delivery_notes (
    id uuid NOT NULL,
    delivery_number character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    partner_id uuid NOT NULL,
    sales_order_id uuid,
    contact_id uuid,
    delivery_address_id uuid,
    delivery_date date NOT NULL,
    customer_order_ref character varying(100),
    packages integer,
    weight_kg numeric(12,3),
    header_text text,
    footer_text text,
    note text,
    recipient_address text,
    delivery_address text,
    contact_name character varying(200),
    shipping_terms character varying(200),
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    posted_at timestamp with time zone,
    posted_by uuid,
    movement_id uuid,
    cancelled_at timestamp with time zone,
    cancelled_by uuid,
    cancel_reason character varying(300),
    reversal_movement_id uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    form_id uuid,
    CONSTRAINT ck_erp_delivery_notes_movement CHECK ((((status)::text = 'draft'::text) OR (movement_id IS NOT NULL))),
    CONSTRAINT ck_erp_delivery_notes_packages CHECK (((packages IS NULL) OR (packages > 0))),
    CONSTRAINT ck_erp_delivery_notes_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'posted'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_erp_delivery_notes_weight_kg CHECK (((weight_kg IS NULL) OR (weight_kg > (0)::numeric)))
);

CREATE TABLE public.erp_form_groups (
    id uuid NOT NULL,
    form_id uuid NOT NULL,
    group_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid
);

CREATE TABLE public.erp_form_users (
    id uuid NOT NULL,
    form_id uuid NOT NULL,
    user_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid
);

CREATE TABLE public.erp_form_versions (
    id uuid NOT NULL,
    form_id uuid NOT NULL,
    valid_from date NOT NULL,
    filename character varying(200) NOT NULL,
    content bytea NOT NULL,
    size_bytes integer NOT NULL,
    sha256 character varying(64) NOT NULL,
    page_count integer NOT NULL,
    margin_top_first numeric(5,1) NOT NULL,
    margin_top_later numeric(5,1) NOT NULL,
    margin_bottom numeric(5,1) NOT NULL,
    margin_left numeric(5,1) NOT NULL,
    margin_right numeric(5,1) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_form_versions_page_count CHECK ((page_count = ANY (ARRAY[1, 2])))
);

CREATE TABLE public.erp_forms (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    kinds character varying(100) NOT NULL,
    is_active boolean NOT NULL,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_goods_receipt_lines (
    id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    order_line_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    batch_id uuid,
    CONSTRAINT ck_erp_goods_receipt_lines_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_goods_receipts (
    id uuid NOT NULL,
    receipt_number character varying(20) NOT NULL,
    order_id uuid NOT NULL,
    delivery_date date NOT NULL,
    delivery_note character varying(50) NOT NULL,
    movement_id uuid NOT NULL,
    posted_at timestamp with time zone NOT NULL,
    posted_by uuid NOT NULL,
    idempotency_key character varying(64),
    reversed_at timestamp with time zone,
    reversed_by uuid
);

CREATE TABLE public.erp_group_users (
    id uuid NOT NULL,
    group_id uuid NOT NULL,
    user_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid
);

CREATE TABLE public.erp_group_warehouses (
    id uuid NOT NULL,
    group_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid
);

CREATE TABLE public.erp_invoice_deliveries (
    id uuid NOT NULL,
    invoice_id uuid NOT NULL,
    delivery_id uuid NOT NULL,
    active boolean NOT NULL
);

CREATE TABLE public.erp_invoice_documents (
    id uuid NOT NULL,
    invoice_id uuid NOT NULL,
    kind character varying(10) NOT NULL,
    filename character varying(100) NOT NULL,
    content_type character varying(100) NOT NULL,
    content bytea NOT NULL,
    size_bytes integer NOT NULL,
    sha256 character varying(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_invoice_documents_kind CHECK (((kind)::text = ANY ((ARRAY['pdf'::character varying, 'xml'::character varying, 'xrechnung'::character varying])::text[])))
);

CREATE TABLE public.erp_invoice_lines (
    id uuid NOT NULL,
    invoice_id uuid NOT NULL,
    "position" integer NOT NULL,
    kind character varying(5) NOT NULL,
    item_id uuid,
    item_number character varying(50),
    description text NOT NULL,
    quantity numeric(18,6),
    unit_id uuid,
    unit_code character varying(20),
    unit_price numeric(18,4),
    per_quantity numeric(18,6),
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    tax_rate_id uuid,
    tax_rate numeric(5,2),
    line_total numeric(18,4),
    price_source character varying(50),
    price_fixed boolean NOT NULL,
    labor_percent numeric(5,2),
    delivery_line_id uuid,
    return_line_id uuid,
    source_line_id uuid,
    CONSTRAINT ck_erp_invoice_lines_item_values CHECK ((((kind)::text = 'text'::text) OR (((quantity IS NULL) OR (quantity > (0)::numeric)) AND ((unit_price IS NULL) OR (unit_price >= (0)::numeric)) AND ((per_quantity IS NULL) OR (per_quantity > (0)::numeric))))),
    CONSTRAINT ck_erp_invoice_lines_kind CHECK (((kind)::text = ANY ((ARRAY['item'::character varying, 'text'::character varying])::text[]))),
    CONSTRAINT ck_erp_invoice_lines_labor_percent CHECK (((labor_percent IS NULL) OR ((labor_percent >= (0)::numeric) AND (labor_percent <= (100)::numeric))))
);

CREATE TABLE public.erp_invoices (
    id uuid NOT NULL,
    kind character varying(15) NOT NULL,
    invoice_number character varying(20),
    status character varying(10) NOT NULL,
    partner_id uuid NOT NULL,
    sales_order_id uuid,
    original_id uuid,
    return_id uuid,
    invoice_date date NOT NULL,
    service_date date,
    contact_id uuid,
    customer_order_ref character varying(100),
    price_mode character varying(5) NOT NULL,
    currency character varying(3) NOT NULL,
    header_text text,
    footer_text text,
    note text,
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    labor_template_id uuid,
    net_total numeric(18,4) NOT NULL,
    tax_total numeric(18,4) NOT NULL,
    gross_total numeric(18,4) NOT NULL,
    labor_total numeric(18,4) NOT NULL,
    recipient_address text,
    contact_name character varying(200),
    payment_terms character varying(200),
    labor_text text,
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    issued_at timestamp with time zone,
    issued_by uuid,
    cancelled_at timestamp with time zone,
    cancelled_by uuid,
    cancel_reason character varying(300),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    form_id uuid,
    CONSTRAINT ck_erp_invoices_discount_amount CHECK (((discount_amount IS NULL) OR (discount_amount >= (0)::numeric))),
    CONSTRAINT ck_erp_invoices_discount_percent CHECK (((discount_percent IS NULL) OR ((discount_percent >= (0)::numeric) AND (discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_invoices_kind CHECK (((kind)::text = ANY ((ARRAY['invoice'::character varying, 'credit'::character varying, 'cancellation'::character varying])::text[]))),
    CONSTRAINT ck_erp_invoices_number CHECK ((((status)::text = 'draft'::text) OR (invoice_number IS NOT NULL))),
    CONSTRAINT ck_erp_invoices_original CHECK ((((kind)::text = 'invoice'::text) OR (original_id IS NOT NULL))),
    CONSTRAINT ck_erp_invoices_price_mode CHECK (((price_mode)::text = ANY ((ARRAY['net'::character varying, 'gross'::character varying])::text[]))),
    CONSTRAINT ck_erp_invoices_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'issued'::character varying, 'cancelled'::character varying])::text[])))
);

CREATE TABLE public.erp_item_groups (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_item_prices (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    kind character varying(10) NOT NULL,
    price_group_id uuid,
    partner_id uuid,
    price numeric(18,4) NOT NULL,
    currency character varying(3) NOT NULL,
    tax_mode character varying(5) NOT NULL,
    per_quantity numeric(18,6) NOT NULL,
    min_quantity numeric(18,6),
    valid_from date NOT NULL,
    valid_until date,
    supplier_item_number character varying(50),
    note character varying(300),
    created_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    share_basis character varying(16),
    material_percent numeric(5,2),
    labor_percent numeric(5,2),
    material_amount numeric(18,4),
    labor_amount numeric(18,4),
    CONSTRAINT ck_erp_item_prices_kind CHECK (((kind)::text = ANY ((ARRAY['sale'::character varying, 'purchase'::character varying])::text[]))),
    CONSTRAINT ck_erp_item_prices_per_quantity CHECK ((per_quantity > (0)::numeric)),
    CONSTRAINT ck_erp_item_prices_price CHECK ((price >= (0)::numeric)),
    CONSTRAINT ck_erp_item_prices_share_basis CHECK (((share_basis IS NULL) OR ((share_basis)::text = ANY ((ARRAY['material_percent'::character varying, 'labor_percent'::character varying, 'material_amount'::character varying, 'labor_amount'::character varying])::text[])))),
    CONSTRAINT ck_erp_item_prices_shares_complete CHECK ((((share_basis IS NULL) AND (material_percent IS NULL) AND (labor_percent IS NULL) AND (material_amount IS NULL) AND (labor_amount IS NULL)) OR ((share_basis IS NOT NULL) AND ((kind)::text = 'sale'::text) AND (material_percent IS NOT NULL) AND (labor_percent IS NOT NULL) AND (material_amount IS NOT NULL) AND (labor_amount IS NOT NULL)))),
    CONSTRAINT ck_erp_item_prices_shares_range CHECK (((share_basis IS NULL) OR ((material_percent >= (0)::numeric) AND (material_percent <= (100)::numeric) AND (labor_percent >= (0)::numeric) AND (labor_percent <= (100)::numeric) AND (material_amount >= (0)::numeric) AND (labor_amount >= (0)::numeric)))),
    CONSTRAINT ck_erp_item_prices_tax_mode CHECK (((tax_mode)::text = ANY ((ARRAY['net'::character varying, 'gross'::character varying])::text[]))),
    CONSTRAINT ck_erp_item_prices_valid_range CHECK (((valid_until IS NULL) OR (valid_until >= valid_from)))
);

CREATE TABLE public.erp_item_suppliers (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    partner_id uuid NOT NULL,
    valid_from date NOT NULL,
    valid_until date,
    preferred boolean NOT NULL,
    lead_time_days integer NOT NULL,
    supplier_item_number character varying(50),
    note character varying(300),
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_item_suppliers_lead_time_days CHECK (((lead_time_days >= 0) AND (lead_time_days <= 999))),
    CONSTRAINT ck_erp_item_suppliers_valid_range CHECK (((valid_until IS NULL) OR (valid_until >= valid_from)))
);

CREATE TABLE public.erp_items (
    id uuid NOT NULL,
    item_number character varying(50) NOT NULL,
    name1 character varying(200) NOT NULL,
    name2 character varying(200),
    item_type character varying(15) NOT NULL,
    unit_id uuid NOT NULL,
    pack_quantity numeric(18,6),
    pack_unit_id uuid,
    barcode character varying(64),
    group_id uuid,
    stock_managed boolean NOT NULL,
    lot_managed boolean NOT NULL,
    min_stock numeric(18,6),
    target_stock numeric(18,6),
    is_passive boolean NOT NULL,
    passive_since date,
    note text,
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    tax_rate_id uuid,
    batch_type_id uuid,
    batch_numbering character varying(6) DEFAULT 'auto'::character varying NOT NULL,
    best_before_required boolean DEFAULT false NOT NULL,
    shelf_life_days integer,
    pick_strategy character varying(6) DEFAULT 'fifo'::character varying NOT NULL,
    min_lot numeric(18,6),
    lot_rounding numeric(18,6),
    production_kind character varying(10) DEFAULT 'general'::character varying NOT NULL,
    roast_loss_target numeric(5,2),
    roast_loss_tolerance numeric(5,2),
    work_group_id uuid,
    is_organic boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_erp_items_batch_numbering CHECK (((batch_numbering)::text = ANY ((ARRAY['auto'::character varying, 'manual'::character varying])::text[]))),
    CONSTRAINT ck_erp_items_item_type CHECK (((item_type)::text = ANY ((ARRAY['manufactured'::character varying, 'semi_finished'::character varying, 'purchased'::character varying, 'consumable'::character varying, 'service'::character varying])::text[]))),
    CONSTRAINT ck_erp_items_lot_rounding CHECK (((lot_rounding IS NULL) OR (lot_rounding > (0)::numeric))),
    CONSTRAINT ck_erp_items_min_lot CHECK (((min_lot IS NULL) OR (min_lot > (0)::numeric))),
    CONSTRAINT ck_erp_items_pack_quantity CHECK (((pack_quantity IS NULL) OR (pack_quantity > (0)::numeric))),
    CONSTRAINT ck_erp_items_pick_strategy CHECK (((pick_strategy)::text = ANY ((ARRAY['fifo'::character varying, 'fefo'::character varying, 'manual'::character varying])::text[]))),
    CONSTRAINT ck_erp_items_production_kind CHECK (((production_kind)::text = ANY ((ARRAY['general'::character varying, 'roasting'::character varying, 'blending'::character varying, 'packing'::character varying])::text[]))),
    CONSTRAINT ck_erp_items_roast_loss_target CHECK (((roast_loss_target IS NULL) OR ((roast_loss_target >= (0)::numeric) AND (roast_loss_target < (100)::numeric)))),
    CONSTRAINT ck_erp_items_roast_loss_tolerance CHECK (((roast_loss_tolerance IS NULL) OR ((roast_loss_tolerance >= (0)::numeric) AND (roast_loss_tolerance <= (50)::numeric)))),
    CONSTRAINT ck_erp_items_shelf_life_days CHECK (((shelf_life_days IS NULL) OR ((shelf_life_days > 0) AND (shelf_life_days <= 36500))))
);

CREATE TABLE public.erp_machines (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    kind character varying(10) NOT NULL,
    capacity_kg numeric(18,6) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_machines_capacity_kg CHECK ((capacity_kg > (0)::numeric)),
    CONSTRAINT ck_erp_machines_kind CHECK (((kind)::text = 'roaster'::text))
);

CREATE TABLE public.erp_number_ranges (
    code character varying(10) NOT NULL,
    year integer NOT NULL,
    next_value integer NOT NULL
);

CREATE TABLE public.erp_partner_addresses (
    id uuid NOT NULL,
    partner_id uuid NOT NULL,
    label character varying(100) NOT NULL,
    name character varying(200) NOT NULL,
    name2 character varying(200),
    street character varying(200),
    house_number character varying(20),
    postal_code character varying(10),
    city character varying(100),
    district character varying(100),
    note character varying(300),
    is_default boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_partner_contacts (
    id uuid NOT NULL,
    partner_id uuid NOT NULL,
    salutation character varying(30),
    first_name character varying(100),
    last_name character varying(100) NOT NULL,
    function character varying(100),
    phone character varying(50),
    email character varying(254),
    note character varying(300),
    is_primary boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_partner_terms (
    id uuid NOT NULL,
    kind character varying(20) NOT NULL,
    name character varying(200) NOT NULL,
    code character varying(30),
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_partner_terms_kind CHECK (((kind)::text = ANY ((ARRAY['payment_terms'::character varying, 'shipping_terms'::character varying, 'payment_method'::character varying])::text[])))
);

CREATE TABLE public.erp_partners (
    id uuid NOT NULL,
    partner_number character varying(50) NOT NULL,
    name character varying(200) NOT NULL,
    name2 character varying(200),
    is_customer boolean NOT NULL,
    is_supplier boolean NOT NULL,
    street character varying(200),
    postal_code character varying(10),
    city character varying(100),
    email character varying(254),
    phone character varying(50),
    contact character varying(200),
    note text,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    name3 character varying(200),
    house_number character varying(20),
    district character varying(100),
    payment_terms_id uuid,
    shipping_terms_id uuid,
    payment_method_id uuid,
    price_display character varying(5) DEFAULT 'net'::character varying NOT NULL,
    default_discount_percent numeric(5,2),
    price_group_id uuid,
    billing_name character varying(200),
    billing_name2 character varying(200),
    billing_street character varying(200),
    billing_house_number character varying(20),
    billing_postal_code character varying(10),
    billing_city character varying(100),
    billing_district character varying(100),
    leitweg_id character varying(46),
    CONSTRAINT ck_erp_partners_default_discount CHECK (((default_discount_percent IS NULL) OR ((default_discount_percent >= (0)::numeric) AND (default_discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_partners_price_display CHECK (((price_display)::text = ANY ((ARRAY['net'::character varying, 'gross'::character varying])::text[])))
);

CREATE TABLE public.erp_price_groups (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    kind character varying(10) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_price_groups_kind CHECK (((kind)::text = ANY ((ARRAY['sale'::character varying, 'purchase'::character varying])::text[])))
);

CREATE TABLE public.erp_production_components (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    "position" integer NOT NULL,
    item_id uuid NOT NULL,
    per_unit numeric(18,9) NOT NULL,
    scrap_percent numeric(7,3) NOT NULL,
    planned_quantity numeric(18,6) NOT NULL,
    consumed_quantity numeric(18,6) NOT NULL,
    note character varying(300),
    CONSTRAINT ck_erp_production_components_per_unit CHECK ((per_unit > (0)::numeric)),
    CONSTRAINT ck_erp_production_components_planned_quantity CHECK ((planned_quantity >= (0)::numeric))
);

CREATE TABLE public.erp_production_orders (
    id uuid NOT NULL,
    order_number character varying(20) NOT NULL,
    item_id uuid NOT NULL,
    bom_id uuid NOT NULL,
    bom_version integer NOT NULL,
    quantity numeric(18,6) NOT NULL,
    produced_quantity numeric(18,6) NOT NULL,
    scrap_quantity numeric(18,6) NOT NULL,
    status character varying(12) NOT NULL,
    priority integer NOT NULL,
    start_date date,
    due_date date,
    target_bin_id uuid,
    material_warehouse_id uuid,
    note text,
    cancel_reason character varying(300),
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    released_at timestamp with time zone,
    released_by uuid,
    completed_at timestamp with time zone,
    completed_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    origin text,
    parent_order_id uuid,
    work_group_id uuid,
    CONSTRAINT ck_erp_production_orders_priority CHECK (((priority >= 1) AND (priority <= 3))),
    CONSTRAINT ck_erp_production_orders_produced_quantity CHECK ((produced_quantity >= (0)::numeric)),
    CONSTRAINT ck_erp_production_orders_quantity CHECK ((quantity > (0)::numeric)),
    CONSTRAINT ck_erp_production_orders_scrap_quantity CHECK ((scrap_quantity >= (0)::numeric)),
    CONSTRAINT ck_erp_production_orders_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'planned'::character varying, 'released'::character varying, 'in_progress'::character varying, 'partial'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[])))
);

CREATE TABLE public.erp_production_proposals (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    status character varying(10) NOT NULL,
    stock_qty numeric(18,6) NOT NULL,
    in_production_qty numeric(18,6) NOT NULL,
    demand_qty numeric(18,6) NOT NULL,
    min_stock numeric(18,6),
    target_stock numeric(18,6),
    quantity numeric(18,6),
    manual_quantity numeric(18,6),
    sources text,
    checked_at timestamp with time zone NOT NULL,
    closed_at timestamp with time zone,
    released_at timestamp with time zone,
    released_by uuid,
    production_order_id uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_production_proposals_manual_quantity CHECK (((manual_quantity IS NULL) OR (manual_quantity > (0)::numeric))),
    CONSTRAINT ck_erp_production_proposals_status CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'done'::character varying, 'released'::character varying])::text[])))
);

CREATE TABLE public.erp_production_reports (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    movement_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    scrap_quantity numeric(18,6) NOT NULL,
    batch_id uuid,
    bin_id uuid NOT NULL,
    booking_date date NOT NULL,
    note character varying(500),
    reported_at timestamp with time zone NOT NULL,
    reported_by uuid NOT NULL,
    reversal_movement_id uuid,
    reversed_at timestamp with time zone,
    reversed_by uuid,
    machine_id uuid,
    roasted_at timestamp with time zone,
    input_kg numeric(18,6),
    output_kg numeric(18,6),
    roast_loss_kg numeric(18,6),
    roast_loss_percent numeric(7,3),
    roast_warning character varying(300),
    CONSTRAINT ck_erp_production_reports_quantity CHECK ((quantity >= (0)::numeric)),
    CONSTRAINT ck_erp_production_reports_scrap_quantity CHECK ((scrap_quantity >= (0)::numeric)),
    CONSTRAINT ck_erp_production_reports_something CHECK (((quantity > (0)::numeric) OR (scrap_quantity > (0)::numeric)))
);

CREATE TABLE public.erp_production_reservations (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    component_id uuid NOT NULL,
    item_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    batch_id uuid,
    quantity numeric(18,6) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_production_reservations_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_purchase_order_events (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    kind character varying(10) NOT NULL,
    status character varying(10) NOT NULL,
    error_code character varying(30),
    recipient character varying(254),
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_purchase_order_events_kind CHECK (((kind)::text = ANY ((ARRAY['pdf'::character varying, 'mail'::character varying])::text[]))),
    CONSTRAINT ck_erp_purchase_order_events_status CHECK (((status)::text = ANY ((ARRAY['ok'::character varying, 'error'::character varying])::text[])))
);

CREATE TABLE public.erp_purchase_order_lines (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    "position" integer NOT NULL,
    item_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    unit_id uuid NOT NULL,
    unit_price numeric(18,4),
    per_quantity numeric(18,6),
    currency character varying(3),
    tax_mode character varying(5),
    tax_rate numeric(5,2),
    supplier_item_number character varying(50),
    expected_date date,
    received_qty numeric(18,6) NOT NULL,
    cancelled_qty numeric(18,6) NOT NULL,
    price_source character varying(20),
    CONSTRAINT ck_erp_purchase_order_lines_done_qty CHECK (((received_qty >= (0)::numeric) AND (cancelled_qty >= (0)::numeric))),
    CONSTRAINT ck_erp_purchase_order_lines_open_qty CHECK (((received_qty + cancelled_qty) <= quantity)),
    CONSTRAINT ck_erp_purchase_order_lines_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_purchase_orders (
    id uuid NOT NULL,
    order_number character varying(20) NOT NULL,
    partner_id uuid NOT NULL,
    order_date date NOT NULL,
    status character varying(10) NOT NULL,
    proposal_id uuid,
    supplier_address text NOT NULL,
    supplier_email character varying(254),
    delivery_address text,
    payment_terms character varying(200),
    shipping_terms character varying(200),
    payment_method character varying(200),
    note character varying(500),
    created_by uuid,
    closed_at timestamp with time zone,
    closed_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    released_at timestamp with time zone,
    released_by uuid,
    form_id uuid,
    CONSTRAINT ck_erp_purchase_orders_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'ordered'::character varying, 'partial'::character varying, 'received'::character varying, 'closed'::character varying])::text[])))
);

CREATE TABLE public.erp_purchase_proposals (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    status character varying(10) NOT NULL,
    stock_qty numeric(18,6) NOT NULL,
    on_order_qty numeric(18,6) NOT NULL,
    min_stock numeric(18,6) NOT NULL,
    target_stock numeric(18,6),
    quantity numeric(18,6),
    manual_partner_id uuid,
    partner_id uuid,
    checked_at timestamp with time zone NOT NULL,
    closed_at timestamp with time zone,
    released_at timestamp with time zone,
    released_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    manual_quantity numeric(18,6),
    demand_qty numeric(18,6) DEFAULT '0'::numeric NOT NULL,
    sources text,
    CONSTRAINT ck_erp_purchase_proposals_manual_quantity CHECK (((manual_quantity IS NULL) OR (manual_quantity > (0)::numeric))),
    CONSTRAINT ck_erp_purchase_proposals_status CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'done'::character varying, 'released'::character varying])::text[])))
);

CREATE TABLE public.erp_quote_lines (
    id uuid NOT NULL,
    quote_id uuid NOT NULL,
    "position" integer NOT NULL,
    kind character varying(5) NOT NULL,
    item_id uuid,
    item_number character varying(50),
    description text NOT NULL,
    quantity numeric(18,6),
    unit_id uuid,
    unit_code character varying(20),
    unit_price numeric(18,4),
    per_quantity numeric(18,6),
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    tax_rate_id uuid,
    tax_rate numeric(5,2),
    line_total numeric(18,4),
    price_source character varying(50),
    CONSTRAINT ck_erp_quote_lines_discount_amount CHECK (((discount_amount IS NULL) OR (discount_amount >= (0)::numeric))),
    CONSTRAINT ck_erp_quote_lines_discount_percent CHECK (((discount_percent IS NULL) OR ((discount_percent >= (0)::numeric) AND (discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_quote_lines_item_values CHECK ((((kind)::text = 'text'::text) OR (((quantity IS NULL) OR (quantity > (0)::numeric)) AND ((unit_price IS NULL) OR (unit_price >= (0)::numeric)) AND ((per_quantity IS NULL) OR (per_quantity > (0)::numeric))))),
    CONSTRAINT ck_erp_quote_lines_kind CHECK (((kind)::text = ANY ((ARRAY['item'::character varying, 'text'::character varying])::text[])))
);

CREATE TABLE public.erp_quotes (
    id uuid NOT NULL,
    quote_number character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    partner_id uuid NOT NULL,
    contact_id uuid,
    quote_date date NOT NULL,
    valid_until date NOT NULL,
    price_mode character varying(5) NOT NULL,
    currency character varying(3) NOT NULL,
    customer_reference character varying(100),
    header_text text,
    footer_text text,
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    net_total numeric(18,4) NOT NULL,
    tax_total numeric(18,4) NOT NULL,
    gross_total numeric(18,4) NOT NULL,
    recipient_address text,
    contact_name character varying(200),
    payment_terms character varying(200),
    shipping_terms character varying(200),
    note text,
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    issued_at timestamp with time zone,
    issued_by uuid,
    decided_at timestamp with time zone,
    decided_by uuid,
    decision_note character varying(300),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    form_id uuid,
    CONSTRAINT ck_erp_quotes_discount_amount CHECK (((discount_amount IS NULL) OR (discount_amount >= (0)::numeric))),
    CONSTRAINT ck_erp_quotes_discount_percent CHECK (((discount_percent IS NULL) OR ((discount_percent >= (0)::numeric) AND (discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_quotes_price_mode CHECK (((price_mode)::text = ANY ((ARRAY['net'::character varying, 'gross'::character varying])::text[]))),
    CONSTRAINT ck_erp_quotes_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'issued'::character varying, 'accepted'::character varying, 'rejected'::character varying])::text[]))),
    CONSTRAINT ck_erp_quotes_valid_range CHECK ((valid_until >= quote_date))
);

CREATE TABLE public.erp_receipt_documents (
    id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    kind character varying(20) NOT NULL,
    filename character varying(200) NOT NULL,
    content_type character varying(100) NOT NULL,
    size_bytes integer NOT NULL,
    sha256 character varying(64) NOT NULL,
    storage_name character varying(64) NOT NULL,
    scan_status character varying(20) NOT NULL,
    uploaded_by uuid NOT NULL,
    uploaded_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_receipt_documents_kind CHECK (((kind)::text = ANY ((ARRAY['delivery_note'::character varying, 'customs'::character varying, 'certificate'::character varying, 'invoice'::character varying, 'other'::character varying])::text[])))
);

CREATE TABLE public.erp_return_checks (
    id uuid NOT NULL,
    line_id uuid NOT NULL,
    decision character varying(10) NOT NULL,
    quantity numeric(18,6) NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    movement_id uuid NOT NULL,
    checked_at timestamp with time zone NOT NULL,
    checked_by uuid,
    CONSTRAINT ck_erp_return_checks_decision CHECK (((decision)::text = ANY ((ARRAY['release'::character varying, 'scrap'::character varying])::text[]))),
    CONSTRAINT ck_erp_return_checks_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_return_lines (
    id uuid NOT NULL,
    return_id uuid NOT NULL,
    "position" integer NOT NULL,
    delivery_line_id uuid NOT NULL,
    pick_id uuid NOT NULL,
    item_id uuid NOT NULL,
    item_number character varying(50),
    description text NOT NULL,
    unit_code character varying(20),
    batch_id uuid,
    order_line_key uuid,
    quantity numeric(18,6) NOT NULL,
    CONSTRAINT ck_erp_return_lines_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_returns (
    id uuid NOT NULL,
    return_number character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    delivery_id uuid NOT NULL,
    partner_id uuid NOT NULL,
    sales_order_id uuid,
    return_date date NOT NULL,
    reason character varying(300) NOT NULL,
    replacement boolean NOT NULL,
    note text,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    movement_id uuid NOT NULL,
    version integer NOT NULL,
    created_by uuid,
    cancelled_at timestamp with time zone,
    cancelled_by uuid,
    cancel_reason character varying(300),
    reversal_movement_id uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_returns_reversal CHECK ((((status)::text <> 'cancelled'::text) OR (reversal_movement_id IS NOT NULL))),
    CONSTRAINT ck_erp_returns_status CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'checked'::character varying, 'cancelled'::character varying])::text[])))
);

CREATE TABLE public.erp_sales_document_mails (
    id uuid NOT NULL,
    document_kind character varying(10) NOT NULL,
    document_id uuid NOT NULL,
    revision integer,
    status character varying(10) NOT NULL,
    error_code character varying(30),
    recipient character varying(254),
    created_at timestamp with time zone NOT NULL,
    created_by uuid,
    CONSTRAINT ck_erp_sales_document_mails_document_kind CHECK (((document_kind)::text = ANY ((ARRAY['quote'::character varying, 'order'::character varying, 'delivery'::character varying, 'invoice'::character varying])::text[]))),
    CONSTRAINT ck_erp_sales_document_mails_status CHECK (((status)::text = ANY ((ARRAY['ok'::character varying, 'error'::character varying])::text[])))
);

CREATE TABLE public.erp_sales_order_line_closures (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    line_key uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    reason character varying(300) NOT NULL,
    closed_at timestamp with time zone NOT NULL,
    closed_by uuid,
    CONSTRAINT ck_erp_sales_order_line_closures_quantity CHECK ((quantity > (0)::numeric))
);

CREATE TABLE public.erp_sales_order_lines (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    "position" integer NOT NULL,
    kind character varying(5) NOT NULL,
    item_id uuid,
    item_number character varying(50),
    description text NOT NULL,
    quantity numeric(18,6),
    unit_id uuid,
    unit_code character varying(20),
    unit_price numeric(18,4),
    per_quantity numeric(18,6),
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    tax_rate_id uuid,
    tax_rate numeric(5,2),
    line_total numeric(18,4),
    price_source character varying(50),
    delivery_date date,
    line_key uuid NOT NULL,
    CONSTRAINT ck_erp_sales_order_lines_discount_amount CHECK (((discount_amount IS NULL) OR (discount_amount >= (0)::numeric))),
    CONSTRAINT ck_erp_sales_order_lines_discount_percent CHECK (((discount_percent IS NULL) OR ((discount_percent >= (0)::numeric) AND (discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_sales_order_lines_item_values CHECK ((((kind)::text = 'text'::text) OR (((quantity IS NULL) OR (quantity > (0)::numeric)) AND ((unit_price IS NULL) OR (unit_price >= (0)::numeric)) AND ((per_quantity IS NULL) OR (per_quantity > (0)::numeric))))),
    CONSTRAINT ck_erp_sales_order_lines_kind CHECK (((kind)::text = ANY ((ARRAY['item'::character varying, 'text'::character varying])::text[])))
);

CREATE TABLE public.erp_sales_order_revisions (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    revision integer NOT NULL,
    confirmed_at timestamp with time zone NOT NULL,
    confirmed_by uuid,
    data text NOT NULL
);

CREATE TABLE public.erp_sales_orders (
    id uuid NOT NULL,
    order_number character varying(20) NOT NULL,
    status character varying(10) NOT NULL,
    revision integer NOT NULL,
    partner_id uuid NOT NULL,
    contact_id uuid,
    quote_id uuid,
    order_date date NOT NULL,
    requested_date date,
    customer_order_ref character varying(100),
    delivery_address_id uuid,
    price_mode character varying(5) NOT NULL,
    currency character varying(3) NOT NULL,
    header_text text,
    footer_text text,
    discount_percent numeric(5,2),
    discount_amount numeric(18,4),
    net_total numeric(18,4) NOT NULL,
    tax_total numeric(18,4) NOT NULL,
    gross_total numeric(18,4) NOT NULL,
    recipient_address text,
    delivery_address text,
    contact_name character varying(200),
    payment_terms character varying(200),
    shipping_terms character varying(200),
    note text,
    version integer NOT NULL,
    created_by uuid,
    updated_by uuid,
    confirmed_at timestamp with time zone,
    confirmed_by uuid,
    cancelled_at timestamp with time zone,
    cancelled_by uuid,
    cancel_reason character varying(300),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    delivered_on date,
    delivered_at timestamp with time zone,
    delivered_by uuid,
    delivered_reason character varying(300),
    form_id uuid,
    CONSTRAINT ck_erp_sales_orders_discount_amount CHECK (((discount_amount IS NULL) OR (discount_amount >= (0)::numeric))),
    CONSTRAINT ck_erp_sales_orders_discount_percent CHECK (((discount_percent IS NULL) OR ((discount_percent >= (0)::numeric) AND (discount_percent <= (100)::numeric)))),
    CONSTRAINT ck_erp_sales_orders_price_mode CHECK (((price_mode)::text = ANY ((ARRAY['net'::character varying, 'gross'::character varying])::text[]))),
    CONSTRAINT ck_erp_sales_orders_revision CHECK ((revision >= 0)),
    CONSTRAINT ck_erp_sales_orders_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'confirmed'::character varying, 'cancelled'::character varying])::text[])))
);

CREATE TABLE public.erp_sites (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    department_id uuid,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_stock_balances (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    batch_id uuid,
    CONSTRAINT ck_erp_stock_balances_quantity CHECK ((quantity >= (0)::numeric))
);

CREATE TABLE public.erp_stock_movement_lines (
    id uuid NOT NULL,
    movement_id uuid NOT NULL,
    item_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    bin_id uuid NOT NULL,
    quantity numeric(18,6) NOT NULL,
    entered_quantity numeric(18,6),
    entered_unit_id uuid,
    batch_id uuid,
    CONSTRAINT ck_erp_stock_movement_lines_quantity CHECK ((quantity <> (0)::numeric))
);

CREATE TABLE public.erp_stock_movements (
    id uuid NOT NULL,
    doc_number character varying(20) NOT NULL,
    movement_type character varying(12) NOT NULL,
    reason_id uuid,
    reference character varying(100),
    note character varying(500),
    booking_date date NOT NULL,
    posted_at timestamp with time zone NOT NULL,
    posted_by uuid NOT NULL,
    reverses_id uuid,
    idempotency_key character varying(64),
    CONSTRAINT ck_erp_stock_movements_movement_type CHECK (((movement_type)::text = ANY ((ARRAY['initial'::character varying, 'receipt'::character varying, 'issue'::character varying, 'transfer'::character varying, 'correction'::character varying, 'reversal'::character varying, 'production'::character varying, 'delivery'::character varying, 'return'::character varying])::text[])))
);

CREATE TABLE public.erp_stock_reasons (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    direction character varying(10) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_stock_reasons_direction CHECK (((direction)::text = ANY ((ARRAY['in'::character varying, 'out'::character varying, 'both'::character varying, 'transfer'::character varying])::text[])))
);

CREATE TABLE public.erp_tax_rates (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    rate numeric(5,2) NOT NULL,
    code character varying(30),
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_erp_tax_rates_rate CHECK (((rate >= (0)::numeric) AND (rate < (100)::numeric)))
);

CREATE TABLE public.erp_text_templates (
    id uuid NOT NULL,
    kind character varying(10) NOT NULL,
    name character varying(100) NOT NULL,
    text text NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_erp_text_templates_default_labor CHECK ((((kind)::text = 'labor'::text) OR (NOT is_default))),
    CONSTRAINT ck_erp_text_templates_kind CHECK (((kind)::text = ANY ((ARRAY['header'::character varying, 'footer'::character varying, 'line'::character varying, 'labor'::character varying])::text[])))
);

CREATE TABLE public.erp_units (
    id uuid NOT NULL,
    code character varying(20) NOT NULL,
    name character varying(100) NOT NULL,
    dimension character varying(10) NOT NULL,
    factor numeric(18,6),
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    unece_code character varying(3),
    CONSTRAINT ck_erp_units_dimension CHECK (((dimension)::text = ANY ((ARRAY['count'::character varying, 'mass'::character varying, 'volume'::character varying, 'length'::character varying, 'package'::character varying])::text[])))
);

CREATE TABLE public.erp_user_warehouses (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by uuid
);

CREATE TABLE public.erp_warehouse_groups (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.erp_warehouses (
    id uuid NOT NULL,
    site_id uuid NOT NULL,
    code character varying(20) NOT NULL,
    name character varying(100) NOT NULL,
    kind character varying(12) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    is_free_warehouse boolean DEFAULT false NOT NULL,
    free_warehouse_reference character varying(100),
    customs_office character varying(200),
    free_warehouse_since date,
    is_organic boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_erp_warehouses_kind CHECK (((kind)::text = ANY ((ARRAY['normal'::character varying, 'receiving'::character varying, 'production'::character varying, 'quarantine'::character varying, 'scrap'::character varying])::text[])))
);

CREATE TABLE public.erp_work_groups (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    cost_center character varying(20),
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.role_permissions (
    role character varying(30) NOT NULL,
    permission character varying(64) NOT NULL,
    granted_at timestamp with time zone NOT NULL,
    granted_by uuid
);

CREATE TABLE public.user_roles (
    user_id uuid NOT NULL,
    role character varying(30) NOT NULL,
    granted_at timestamp with time zone NOT NULL,
    granted_by uuid
);

CREATE TABLE public.users (
    id uuid NOT NULL,
    username character varying(150) NOT NULL,
    display_name character varying(200) NOT NULL,
    auth_source character varying(10) NOT NULL,
    directory_id character varying(64),
    password_hash character varying(255),
    is_active boolean NOT NULL,
    last_login_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    email character varying(254),
    avatar_file character varying(40),
    avatar_updated_at timestamp with time zone,
    must_change_password boolean NOT NULL,
    directory_checked_at timestamp with time zone,
    directory_missing_since timestamp with time zone,
    CONSTRAINT ck_users_auth_source CHECK (((auth_source)::text = ANY ((ARRAY['local'::character varying, 'ldap'::character varying])::text[]))),
    CONSTRAINT ck_users_directory_id_only_ldap CHECK ((((auth_source)::text = 'ldap'::text) OR (directory_id IS NULL)))
);

ALTER TABLE ONLY public.app_settings
    ADD CONSTRAINT pk_app_settings PRIMARY KEY (key);

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT pk_audit_events PRIMARY KEY (id);

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT pk_auth_sessions PRIMARY KEY (token_hash);

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT pk_departments PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_batch_counters
    ADD CONSTRAINT pk_erp_batch_counters PRIMARY KEY (prefix, day);

ALTER TABLE ONLY public.erp_batch_events
    ADD CONSTRAINT pk_erp_batch_events PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT pk_erp_batch_links PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_batch_types
    ADD CONSTRAINT pk_erp_batch_types PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT pk_erp_batches PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_bins
    ADD CONSTRAINT pk_erp_bins PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_bom_lines
    ADD CONSTRAINT pk_erp_bom_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT pk_erp_boms PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_delivery_note_lines
    ADD CONSTRAINT pk_erp_delivery_note_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_delivery_note_picks
    ADD CONSTRAINT pk_erp_delivery_note_picks PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT pk_erp_delivery_notes PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_form_groups
    ADD CONSTRAINT pk_erp_form_groups PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_form_users
    ADD CONSTRAINT pk_erp_form_users PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_form_versions
    ADD CONSTRAINT pk_erp_form_versions PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_forms
    ADD CONSTRAINT pk_erp_forms PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT pk_erp_goods_receipt_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT pk_erp_goods_receipts PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_group_users
    ADD CONSTRAINT pk_erp_group_users PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_group_warehouses
    ADD CONSTRAINT pk_erp_group_warehouses PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_invoice_deliveries
    ADD CONSTRAINT pk_erp_invoice_deliveries PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_invoice_documents
    ADD CONSTRAINT pk_erp_invoice_documents PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT pk_erp_invoice_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT pk_erp_invoices PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_item_groups
    ADD CONSTRAINT pk_erp_item_groups PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_item_prices
    ADD CONSTRAINT pk_erp_item_prices PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_item_suppliers
    ADD CONSTRAINT pk_erp_item_suppliers PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT pk_erp_items PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_machines
    ADD CONSTRAINT pk_erp_machines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_number_ranges
    ADD CONSTRAINT pk_erp_number_ranges PRIMARY KEY (code, year);

ALTER TABLE ONLY public.erp_partner_addresses
    ADD CONSTRAINT pk_erp_partner_addresses PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_partner_contacts
    ADD CONSTRAINT pk_erp_partner_contacts PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_partner_terms
    ADD CONSTRAINT pk_erp_partner_terms PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT pk_erp_partners PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_price_groups
    ADD CONSTRAINT pk_erp_price_groups PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_production_components
    ADD CONSTRAINT pk_erp_production_components PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT pk_erp_production_orders PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_production_proposals
    ADD CONSTRAINT pk_erp_production_proposals PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT pk_erp_production_reports PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT pk_erp_production_reservations PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_purchase_order_events
    ADD CONSTRAINT pk_erp_purchase_order_events PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_purchase_order_lines
    ADD CONSTRAINT pk_erp_purchase_order_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT pk_erp_purchase_orders PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_purchase_proposals
    ADD CONSTRAINT pk_erp_purchase_proposals PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT pk_erp_quote_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT pk_erp_quotes PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_receipt_documents
    ADD CONSTRAINT pk_erp_receipt_documents PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT pk_erp_return_checks PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT pk_erp_return_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT pk_erp_returns PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sales_document_mails
    ADD CONSTRAINT pk_erp_sales_document_mails PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sales_order_line_closures
    ADD CONSTRAINT pk_erp_sales_order_line_closures PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT pk_erp_sales_order_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sales_order_revisions
    ADD CONSTRAINT pk_erp_sales_order_revisions PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT pk_erp_sales_orders PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_sites
    ADD CONSTRAINT pk_erp_sites PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_stock_balances
    ADD CONSTRAINT pk_erp_stock_balances PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT pk_erp_stock_movement_lines PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT pk_erp_stock_movements PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_stock_reasons
    ADD CONSTRAINT pk_erp_stock_reasons PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_tax_rates
    ADD CONSTRAINT pk_erp_tax_rates PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_text_templates
    ADD CONSTRAINT pk_erp_text_templates PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_units
    ADD CONSTRAINT pk_erp_units PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_user_warehouses
    ADD CONSTRAINT pk_erp_user_warehouses PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_warehouse_groups
    ADD CONSTRAINT pk_erp_warehouse_groups PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_warehouses
    ADD CONSTRAINT pk_erp_warehouses PRIMARY KEY (id);

ALTER TABLE ONLY public.erp_work_groups
    ADD CONSTRAINT pk_erp_work_groups PRIMARY KEY (id);

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT pk_role_permissions PRIMARY KEY (role, permission);

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT pk_users PRIMARY KEY (id);

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT uq_departments_name UNIQUE (name);

ALTER TABLE ONLY public.erp_batch_types
    ADD CONSTRAINT uq_erp_batch_types_name UNIQUE (name);

ALTER TABLE ONLY public.erp_batch_types
    ADD CONSTRAINT uq_erp_batch_types_prefix UNIQUE (prefix);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT uq_erp_batches_batch_number UNIQUE (batch_number);

ALTER TABLE ONLY public.erp_bins
    ADD CONSTRAINT uq_erp_bins_warehouse_code UNIQUE (warehouse_id, code);

ALTER TABLE ONLY public.erp_bom_lines
    ADD CONSTRAINT uq_erp_bom_lines_position UNIQUE (bom_id, "position");

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT uq_erp_boms_item_version UNIQUE (item_id, version);

ALTER TABLE ONLY public.erp_delivery_note_lines
    ADD CONSTRAINT uq_erp_delivery_note_lines_position UNIQUE (delivery_id, "position");

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT uq_erp_delivery_notes_delivery_number UNIQUE (delivery_number);

ALTER TABLE ONLY public.erp_form_groups
    ADD CONSTRAINT uq_erp_form_groups UNIQUE (form_id, group_id);

ALTER TABLE ONLY public.erp_form_users
    ADD CONSTRAINT uq_erp_form_users UNIQUE (form_id, user_id);

ALTER TABLE ONLY public.erp_form_versions
    ADD CONSTRAINT uq_erp_form_versions_valid_from UNIQUE (form_id, valid_from);

ALTER TABLE ONLY public.erp_forms
    ADD CONSTRAINT uq_erp_forms_name UNIQUE (name);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT uq_erp_goods_receipts_idempotency UNIQUE (posted_by, idempotency_key);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT uq_erp_goods_receipts_movement_id UNIQUE (movement_id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT uq_erp_goods_receipts_receipt_number UNIQUE (receipt_number);

ALTER TABLE ONLY public.erp_group_users
    ADD CONSTRAINT uq_erp_group_users UNIQUE (group_id, user_id);

ALTER TABLE ONLY public.erp_group_warehouses
    ADD CONSTRAINT uq_erp_group_warehouses UNIQUE (group_id, warehouse_id);

ALTER TABLE ONLY public.erp_invoice_deliveries
    ADD CONSTRAINT uq_erp_invoice_deliveries UNIQUE (invoice_id, delivery_id);

ALTER TABLE ONLY public.erp_invoice_documents
    ADD CONSTRAINT uq_erp_invoice_documents_kind UNIQUE (invoice_id, kind);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT uq_erp_invoice_lines_position UNIQUE (invoice_id, "position");

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT uq_erp_invoices_invoice_number UNIQUE (invoice_number);

ALTER TABLE ONLY public.erp_item_groups
    ADD CONSTRAINT uq_erp_item_groups_name UNIQUE (name);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT uq_erp_items_barcode UNIQUE (barcode);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT uq_erp_items_item_number UNIQUE (item_number);

ALTER TABLE ONLY public.erp_machines
    ADD CONSTRAINT uq_erp_machines_name UNIQUE (name);

ALTER TABLE ONLY public.erp_partner_terms
    ADD CONSTRAINT uq_erp_partner_terms_code UNIQUE (kind, code);

ALTER TABLE ONLY public.erp_partner_terms
    ADD CONSTRAINT uq_erp_partner_terms_name UNIQUE (kind, name);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT uq_erp_partners_partner_number UNIQUE (partner_number);

ALTER TABLE ONLY public.erp_price_groups
    ADD CONSTRAINT uq_erp_price_groups_name UNIQUE (name);

ALTER TABLE ONLY public.erp_production_components
    ADD CONSTRAINT uq_erp_production_components_position UNIQUE (order_id, "position");

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT uq_erp_production_orders_order_number UNIQUE (order_number);

ALTER TABLE ONLY public.erp_production_proposals
    ADD CONSTRAINT uq_erp_production_proposals_production_order_id UNIQUE (production_order_id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT uq_erp_production_reports_movement_id UNIQUE (movement_id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT uq_erp_production_reports_reversal_movement_id UNIQUE (reversal_movement_id);

ALTER TABLE ONLY public.erp_purchase_order_lines
    ADD CONSTRAINT uq_erp_purchase_order_lines_position UNIQUE (order_id, "position");

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT uq_erp_purchase_orders_order_number UNIQUE (order_number);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT uq_erp_purchase_orders_proposal_id UNIQUE (proposal_id);

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT uq_erp_quote_lines_position UNIQUE (quote_id, "position");

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT uq_erp_quotes_quote_number UNIQUE (quote_number);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT uq_erp_return_lines_position UNIQUE (return_id, "position");

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT uq_erp_returns_return_number UNIQUE (return_number);

ALTER TABLE ONLY public.erp_sales_order_line_closures
    ADD CONSTRAINT uq_erp_sales_order_line_closures UNIQUE (order_id, line_key);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT uq_erp_sales_order_lines_key UNIQUE (order_id, line_key);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT uq_erp_sales_order_lines_position UNIQUE (order_id, "position");

ALTER TABLE ONLY public.erp_sales_order_revisions
    ADD CONSTRAINT uq_erp_sales_order_revisions UNIQUE (order_id, revision);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT uq_erp_sales_orders_order_number UNIQUE (order_number);

ALTER TABLE ONLY public.erp_sites
    ADD CONSTRAINT uq_erp_sites_name UNIQUE (name);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT uq_erp_stock_movements_doc_number UNIQUE (doc_number);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT uq_erp_stock_movements_idempotency UNIQUE (posted_by, idempotency_key);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT uq_erp_stock_movements_reverses_id UNIQUE (reverses_id);

ALTER TABLE ONLY public.erp_stock_reasons
    ADD CONSTRAINT uq_erp_stock_reasons_name UNIQUE (name);

ALTER TABLE ONLY public.erp_tax_rates
    ADD CONSTRAINT uq_erp_tax_rates_code UNIQUE (code);

ALTER TABLE ONLY public.erp_tax_rates
    ADD CONSTRAINT uq_erp_tax_rates_name UNIQUE (name);

ALTER TABLE ONLY public.erp_text_templates
    ADD CONSTRAINT uq_erp_text_templates_name UNIQUE (kind, name);

ALTER TABLE ONLY public.erp_units
    ADD CONSTRAINT uq_erp_units_code UNIQUE (code);

ALTER TABLE ONLY public.erp_user_warehouses
    ADD CONSTRAINT uq_erp_user_warehouses UNIQUE (user_id, warehouse_id);

ALTER TABLE ONLY public.erp_warehouse_groups
    ADD CONSTRAINT uq_erp_warehouse_groups_name UNIQUE (name);

ALTER TABLE ONLY public.erp_warehouses
    ADD CONSTRAINT uq_erp_warehouses_code UNIQUE (code);

ALTER TABLE ONLY public.erp_work_groups
    ADD CONSTRAINT uq_erp_work_groups_name UNIQUE (name);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_directory_id UNIQUE (directory_id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_username UNIQUE (username);

CREATE INDEX ix_audit_events_entity ON public.audit_events USING btree (entity, entity_id);

CREATE INDEX ix_audit_events_occurred_at ON public.audit_events USING btree (occurred_at);

CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions USING btree (user_id);

CREATE INDEX ix_erp_batch_events_batch ON public.erp_batch_events USING btree (batch_id);

CREATE INDEX ix_erp_batch_links_child ON public.erp_batch_links USING btree (child_batch_id);

CREATE INDEX ix_erp_batch_links_parent ON public.erp_batch_links USING btree (parent_batch_id);

CREATE INDEX ix_erp_batches_item ON public.erp_batches USING btree (item_id);

CREATE INDEX ix_erp_batches_status ON public.erp_batches USING btree (quality_status);

CREATE INDEX ix_erp_batches_supplier_batch ON public.erp_batches USING btree (supplier_batch_number);

CREATE INDEX ix_erp_bom_lines_component ON public.erp_bom_lines USING btree (component_id);

CREATE INDEX ix_erp_delivery_note_lines_item ON public.erp_delivery_note_lines USING btree (item_id);

CREATE INDEX ix_erp_delivery_note_lines_order_line ON public.erp_delivery_note_lines USING btree (order_line_key);

CREATE INDEX ix_erp_delivery_note_picks_batch ON public.erp_delivery_note_picks USING btree (batch_id);

CREATE INDEX ix_erp_delivery_note_picks_line ON public.erp_delivery_note_picks USING btree (line_id);

CREATE INDEX ix_erp_delivery_notes_order ON public.erp_delivery_notes USING btree (sales_order_id);

CREATE INDEX ix_erp_delivery_notes_partner ON public.erp_delivery_notes USING btree (partner_id);

CREATE INDEX ix_erp_delivery_notes_status ON public.erp_delivery_notes USING btree (status);

CREATE INDEX ix_erp_goods_receipt_lines_receipt ON public.erp_goods_receipt_lines USING btree (receipt_id);

CREATE INDEX ix_erp_goods_receipts_order ON public.erp_goods_receipts USING btree (order_id);

CREATE INDEX ix_erp_invoice_lines_delivery_line ON public.erp_invoice_lines USING btree (delivery_line_id);

CREATE INDEX ix_erp_invoice_lines_source ON public.erp_invoice_lines USING btree (source_line_id);

CREATE INDEX ix_erp_invoices_order ON public.erp_invoices USING btree (sales_order_id);

CREATE INDEX ix_erp_invoices_original ON public.erp_invoices USING btree (original_id);

CREATE INDEX ix_erp_invoices_partner ON public.erp_invoices USING btree (partner_id);

CREATE INDEX ix_erp_invoices_status ON public.erp_invoices USING btree (status);

CREATE INDEX ix_erp_item_prices_item ON public.erp_item_prices USING btree (item_id, kind);

CREATE INDEX ix_erp_item_suppliers_item ON public.erp_item_suppliers USING btree (item_id);

CREATE INDEX ix_erp_items_name1 ON public.erp_items USING btree (name1);

CREATE INDEX ix_erp_partner_addresses_partner ON public.erp_partner_addresses USING btree (partner_id);

CREATE INDEX ix_erp_partner_contacts_partner ON public.erp_partner_contacts USING btree (partner_id);

CREATE INDEX ix_erp_production_components_item ON public.erp_production_components USING btree (item_id);

CREATE INDEX ix_erp_production_orders_item ON public.erp_production_orders USING btree (item_id);

CREATE INDEX ix_erp_production_orders_parent ON public.erp_production_orders USING btree (parent_order_id);

CREATE INDEX ix_erp_production_orders_status ON public.erp_production_orders USING btree (status);

CREATE INDEX ix_erp_production_proposals_status ON public.erp_production_proposals USING btree (status);

CREATE INDEX ix_erp_production_reports_order ON public.erp_production_reports USING btree (order_id);

CREATE INDEX ix_erp_production_reservations_order ON public.erp_production_reservations USING btree (order_id);

CREATE INDEX ix_erp_production_reservations_place ON public.erp_production_reservations USING btree (item_id, bin_id, batch_id);

CREATE INDEX ix_erp_purchase_order_events_order ON public.erp_purchase_order_events USING btree (order_id);

CREATE INDEX ix_erp_purchase_order_lines_item ON public.erp_purchase_order_lines USING btree (item_id);

CREATE INDEX ix_erp_purchase_orders_status ON public.erp_purchase_orders USING btree (status);

CREATE INDEX ix_erp_purchase_proposals_status ON public.erp_purchase_proposals USING btree (status);

CREATE INDEX ix_erp_quotes_partner ON public.erp_quotes USING btree (partner_id);

CREATE INDEX ix_erp_quotes_status ON public.erp_quotes USING btree (status);

CREATE INDEX ix_erp_receipt_documents_receipt ON public.erp_receipt_documents USING btree (receipt_id);

CREATE INDEX ix_erp_return_checks_line ON public.erp_return_checks USING btree (line_id);

CREATE INDEX ix_erp_return_lines_order_line ON public.erp_return_lines USING btree (order_line_key);

CREATE INDEX ix_erp_return_lines_pick ON public.erp_return_lines USING btree (pick_id);

CREATE INDEX ix_erp_returns_delivery ON public.erp_returns USING btree (delivery_id);

CREATE INDEX ix_erp_returns_order ON public.erp_returns USING btree (sales_order_id);

CREATE INDEX ix_erp_returns_status ON public.erp_returns USING btree (status);

CREATE INDEX ix_erp_sales_document_mails_document ON public.erp_sales_document_mails USING btree (document_kind, document_id);

CREATE INDEX ix_erp_sales_order_lines_item ON public.erp_sales_order_lines USING btree (item_id);

CREATE INDEX ix_erp_sales_orders_partner ON public.erp_sales_orders USING btree (partner_id);

CREATE INDEX ix_erp_sales_orders_status ON public.erp_sales_orders USING btree (status);

CREATE INDEX ix_erp_stock_balances_warehouse ON public.erp_stock_balances USING btree (warehouse_id);

CREATE INDEX ix_erp_stock_lines_batch ON public.erp_stock_movement_lines USING btree (batch_id);

CREATE INDEX ix_erp_stock_lines_item ON public.erp_stock_movement_lines USING btree (item_id, warehouse_id);

CREATE INDEX ix_erp_stock_lines_movement ON public.erp_stock_movement_lines USING btree (movement_id);

CREATE INDEX ix_erp_stock_movements_booking_date ON public.erp_stock_movements USING btree (booking_date);

CREATE UNIQUE INDEX uq_erp_boms_released ON public.erp_boms USING btree (item_id) WHERE ((status)::text = 'released'::text);

CREATE UNIQUE INDEX uq_erp_invoice_deliveries_active ON public.erp_invoice_deliveries USING btree (delivery_id) WHERE active;

CREATE UNIQUE INDEX uq_erp_invoices_cancellation ON public.erp_invoices USING btree (original_id) WHERE ((kind)::text = 'cancellation'::text);

CREATE UNIQUE INDEX uq_erp_invoices_return ON public.erp_invoices USING btree (return_id) WHERE ((status)::text <> 'cancelled'::text);

CREATE UNIQUE INDEX uq_erp_production_proposals_open ON public.erp_production_proposals USING btree (item_id) WHERE ((status)::text = 'open'::text);

CREATE UNIQUE INDEX uq_erp_purchase_proposals_open ON public.erp_purchase_proposals USING btree (item_id) WHERE ((status)::text = 'open'::text);

CREATE UNIQUE INDEX uq_erp_sales_orders_active_quote ON public.erp_sales_orders USING btree (quote_id) WHERE ((status)::text <> 'cancelled'::text);

CREATE UNIQUE INDEX uq_erp_stock_balances_batch_bin ON public.erp_stock_balances USING btree (batch_id, bin_id) WHERE (batch_id IS NOT NULL);

CREATE UNIQUE INDEX uq_erp_stock_balances_item_bin ON public.erp_stock_balances USING btree (item_id, bin_id) WHERE (batch_id IS NULL);

CREATE UNIQUE INDEX uq_erp_text_templates_default ON public.erp_text_templates USING btree (kind) WHERE is_default;

CREATE TRIGGER audit_events_append_only BEFORE DELETE OR UPDATE ON public.audit_events FOR EACH ROW EXECUTE FUNCTION public.audit_events_append_only();

CREATE TRIGGER erp_sales_order_revisions_append_only BEFORE DELETE OR UPDATE ON public.erp_sales_order_revisions FOR EACH ROW EXECUTE FUNCTION public.erp_journal_append_only();

CREATE TRIGGER erp_stock_movement_lines_append_only BEFORE DELETE OR UPDATE ON public.erp_stock_movement_lines FOR EACH ROW EXECUTE FUNCTION public.erp_journal_append_only();

CREATE TRIGGER erp_stock_movements_append_only BEFORE DELETE OR UPDATE ON public.erp_stock_movements FOR EACH ROW EXECUTE FUNCTION public.erp_journal_append_only();

ALTER TABLE ONLY public.app_settings
    ADD CONSTRAINT fk_app_settings_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT fk_auth_sessions_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_batch_events
    ADD CONSTRAINT fk_erp_batch_events_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_batch_events
    ADD CONSTRAINT fk_erp_batch_events_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT fk_erp_batch_links_child_batch_id_erp_batches FOREIGN KEY (child_batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT fk_erp_batch_links_parent_batch_id_erp_batches FOREIGN KEY (parent_batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT fk_erp_batch_links_production_order_id_erp_production_orders FOREIGN KEY (production_order_id) REFERENCES public.erp_production_orders(id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT fk_erp_batch_links_report_id_erp_production_reports FOREIGN KEY (report_id) REFERENCES public.erp_production_reports(id);

ALTER TABLE ONLY public.erp_batch_links
    ADD CONSTRAINT fk_erp_batch_links_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_batch_type_id_erp_batch_types FOREIGN KEY (batch_type_id) REFERENCES public.erp_batch_types(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_goods_receipt_id_erp_goods_receipts FOREIGN KEY (goods_receipt_id) REFERENCES public.erp_goods_receipts(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_supplier_id_erp_partners FOREIGN KEY (supplier_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_batches
    ADD CONSTRAINT fk_erp_batches_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_bins
    ADD CONSTRAINT fk_erp_bins_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_bom_lines
    ADD CONSTRAINT fk_erp_bom_lines_bom_id_erp_boms FOREIGN KEY (bom_id) REFERENCES public.erp_boms(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_bom_lines
    ADD CONSTRAINT fk_erp_bom_lines_component_id_erp_items FOREIGN KEY (component_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_bom_lines
    ADD CONSTRAINT fk_erp_bom_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT fk_erp_boms_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT fk_erp_boms_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT fk_erp_boms_released_by_users FOREIGN KEY (released_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_boms
    ADD CONSTRAINT fk_erp_boms_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_delivery_note_lines
    ADD CONSTRAINT fk_erp_delivery_note_lines_delivery_id_erp_delivery_notes FOREIGN KEY (delivery_id) REFERENCES public.erp_delivery_notes(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_delivery_note_lines
    ADD CONSTRAINT fk_erp_delivery_note_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_delivery_note_lines
    ADD CONSTRAINT fk_erp_delivery_note_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_delivery_note_picks
    ADD CONSTRAINT fk_erp_delivery_note_picks_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_delivery_note_picks
    ADD CONSTRAINT fk_erp_delivery_note_picks_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_delivery_note_picks
    ADD CONSTRAINT fk_erp_delivery_note_picks_line_id_erp_delivery_note_lines FOREIGN KEY (line_id) REFERENCES public.erp_delivery_note_lines(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_delivery_note_picks
    ADD CONSTRAINT fk_erp_delivery_note_picks_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_cancelled_by_users FOREIGN KEY (cancelled_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_contact_id_erp_partner_contacts FOREIGN KEY (contact_id) REFERENCES public.erp_partner_contacts(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_delivery_address_id_erp_partner_addresses FOREIGN KEY (delivery_address_id) REFERENCES public.erp_partner_addresses(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_posted_by_users FOREIGN KEY (posted_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_reversal_movement_id_erp_stock_movements FOREIGN KEY (reversal_movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_sales_order_id_erp_sales_orders FOREIGN KEY (sales_order_id) REFERENCES public.erp_sales_orders(id);

ALTER TABLE ONLY public.erp_delivery_notes
    ADD CONSTRAINT fk_erp_delivery_notes_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_form_groups
    ADD CONSTRAINT fk_erp_form_groups_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_form_groups
    ADD CONSTRAINT fk_erp_form_groups_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_form_groups
    ADD CONSTRAINT fk_erp_form_groups_group_id_erp_warehouse_groups FOREIGN KEY (group_id) REFERENCES public.erp_warehouse_groups(id);

ALTER TABLE ONLY public.erp_form_users
    ADD CONSTRAINT fk_erp_form_users_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_form_users
    ADD CONSTRAINT fk_erp_form_users_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_form_users
    ADD CONSTRAINT fk_erp_form_users_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_form_versions
    ADD CONSTRAINT fk_erp_form_versions_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_form_versions
    ADD CONSTRAINT fk_erp_form_versions_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_forms
    ADD CONSTRAINT fk_erp_forms_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_forms
    ADD CONSTRAINT fk_erp_forms_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT fk_erp_goods_receipt_lines_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT fk_erp_goods_receipt_lines_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT fk_erp_goods_receipt_lines_order_line_id_erp_purchase_o_89c0 FOREIGN KEY (order_line_id) REFERENCES public.erp_purchase_order_lines(id);

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT fk_erp_goods_receipt_lines_receipt_id_erp_goods_receipts FOREIGN KEY (receipt_id) REFERENCES public.erp_goods_receipts(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_goods_receipt_lines
    ADD CONSTRAINT fk_erp_goods_receipt_lines_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT fk_erp_goods_receipts_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT fk_erp_goods_receipts_order_id_erp_purchase_orders FOREIGN KEY (order_id) REFERENCES public.erp_purchase_orders(id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT fk_erp_goods_receipts_posted_by_users FOREIGN KEY (posted_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_goods_receipts
    ADD CONSTRAINT fk_erp_goods_receipts_reversed_by_users FOREIGN KEY (reversed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_group_users
    ADD CONSTRAINT fk_erp_group_users_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_group_users
    ADD CONSTRAINT fk_erp_group_users_group_id_erp_warehouse_groups FOREIGN KEY (group_id) REFERENCES public.erp_warehouse_groups(id);

ALTER TABLE ONLY public.erp_group_users
    ADD CONSTRAINT fk_erp_group_users_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_group_warehouses
    ADD CONSTRAINT fk_erp_group_warehouses_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_group_warehouses
    ADD CONSTRAINT fk_erp_group_warehouses_group_id_erp_warehouse_groups FOREIGN KEY (group_id) REFERENCES public.erp_warehouse_groups(id);

ALTER TABLE ONLY public.erp_group_warehouses
    ADD CONSTRAINT fk_erp_group_warehouses_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_invoice_deliveries
    ADD CONSTRAINT fk_erp_invoice_deliveries_delivery_id_erp_delivery_notes FOREIGN KEY (delivery_id) REFERENCES public.erp_delivery_notes(id);

ALTER TABLE ONLY public.erp_invoice_deliveries
    ADD CONSTRAINT fk_erp_invoice_deliveries_invoice_id_erp_invoices FOREIGN KEY (invoice_id) REFERENCES public.erp_invoices(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_invoice_documents
    ADD CONSTRAINT fk_erp_invoice_documents_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_invoice_documents
    ADD CONSTRAINT fk_erp_invoice_documents_invoice_id_erp_invoices FOREIGN KEY (invoice_id) REFERENCES public.erp_invoices(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_delivery_line_id_erp_delivery_note_lines FOREIGN KEY (delivery_line_id) REFERENCES public.erp_delivery_note_lines(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_invoice_id_erp_invoices FOREIGN KEY (invoice_id) REFERENCES public.erp_invoices(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_return_line_id_erp_return_lines FOREIGN KEY (return_line_id) REFERENCES public.erp_return_lines(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_source_line_id_erp_invoice_lines FOREIGN KEY (source_line_id) REFERENCES public.erp_invoice_lines(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_tax_rate_id_erp_tax_rates FOREIGN KEY (tax_rate_id) REFERENCES public.erp_tax_rates(id);

ALTER TABLE ONLY public.erp_invoice_lines
    ADD CONSTRAINT fk_erp_invoice_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_cancelled_by_users FOREIGN KEY (cancelled_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_contact_id_erp_partner_contacts FOREIGN KEY (contact_id) REFERENCES public.erp_partner_contacts(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_issued_by_users FOREIGN KEY (issued_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_labor_template_id_erp_text_templates FOREIGN KEY (labor_template_id) REFERENCES public.erp_text_templates(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_original_id_erp_invoices FOREIGN KEY (original_id) REFERENCES public.erp_invoices(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_return_id_erp_returns FOREIGN KEY (return_id) REFERENCES public.erp_returns(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_sales_order_id_erp_sales_orders FOREIGN KEY (sales_order_id) REFERENCES public.erp_sales_orders(id);

ALTER TABLE ONLY public.erp_invoices
    ADD CONSTRAINT fk_erp_invoices_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_item_prices
    ADD CONSTRAINT fk_erp_item_prices_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_item_prices
    ADD CONSTRAINT fk_erp_item_prices_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_item_prices
    ADD CONSTRAINT fk_erp_item_prices_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_item_prices
    ADD CONSTRAINT fk_erp_item_prices_price_group_id_erp_price_groups FOREIGN KEY (price_group_id) REFERENCES public.erp_price_groups(id);

ALTER TABLE ONLY public.erp_item_suppliers
    ADD CONSTRAINT fk_erp_item_suppliers_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_item_suppliers
    ADD CONSTRAINT fk_erp_item_suppliers_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_item_suppliers
    ADD CONSTRAINT fk_erp_item_suppliers_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_item_suppliers
    ADD CONSTRAINT fk_erp_item_suppliers_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_batch_type_id_erp_batch_types FOREIGN KEY (batch_type_id) REFERENCES public.erp_batch_types(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_group_id_erp_item_groups FOREIGN KEY (group_id) REFERENCES public.erp_item_groups(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_pack_unit_id_erp_units FOREIGN KEY (pack_unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_tax_rate_id_erp_tax_rates FOREIGN KEY (tax_rate_id) REFERENCES public.erp_tax_rates(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_items
    ADD CONSTRAINT fk_erp_items_work_group_id_erp_work_groups FOREIGN KEY (work_group_id) REFERENCES public.erp_work_groups(id);

ALTER TABLE ONLY public.erp_partner_addresses
    ADD CONSTRAINT fk_erp_partner_addresses_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_partner_contacts
    ADD CONSTRAINT fk_erp_partner_contacts_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT fk_erp_partners_payment_method_id_erp_partner_terms FOREIGN KEY (payment_method_id) REFERENCES public.erp_partner_terms(id);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT fk_erp_partners_payment_terms_id_erp_partner_terms FOREIGN KEY (payment_terms_id) REFERENCES public.erp_partner_terms(id);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT fk_erp_partners_price_group_id_erp_price_groups FOREIGN KEY (price_group_id) REFERENCES public.erp_price_groups(id);

ALTER TABLE ONLY public.erp_partners
    ADD CONSTRAINT fk_erp_partners_shipping_terms_id_erp_partner_terms FOREIGN KEY (shipping_terms_id) REFERENCES public.erp_partner_terms(id);

ALTER TABLE ONLY public.erp_production_components
    ADD CONSTRAINT fk_erp_production_components_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_production_components
    ADD CONSTRAINT fk_erp_production_components_order_id_erp_production_orders FOREIGN KEY (order_id) REFERENCES public.erp_production_orders(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_bom_id_erp_boms FOREIGN KEY (bom_id) REFERENCES public.erp_boms(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_completed_by_users FOREIGN KEY (completed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_material_warehouse_id_erp_warehouses FOREIGN KEY (material_warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_parent_order_id_erp_production_orders FOREIGN KEY (parent_order_id) REFERENCES public.erp_production_orders(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_released_by_users FOREIGN KEY (released_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_target_bin_id_erp_bins FOREIGN KEY (target_bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_orders
    ADD CONSTRAINT fk_erp_production_orders_work_group_id_erp_work_groups FOREIGN KEY (work_group_id) REFERENCES public.erp_work_groups(id);

ALTER TABLE ONLY public.erp_production_proposals
    ADD CONSTRAINT fk_erp_production_proposals_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_production_proposals
    ADD CONSTRAINT fk_erp_production_proposals_production_order_id_erp_pro_2464 FOREIGN KEY (production_order_id) REFERENCES public.erp_production_orders(id);

ALTER TABLE ONLY public.erp_production_proposals
    ADD CONSTRAINT fk_erp_production_proposals_released_by_users FOREIGN KEY (released_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_machine_id_erp_machines FOREIGN KEY (machine_id) REFERENCES public.erp_machines(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_order_id_erp_production_orders FOREIGN KEY (order_id) REFERENCES public.erp_production_orders(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_reported_by_users FOREIGN KEY (reported_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_reversal_movement_id_erp_stoc_b377 FOREIGN KEY (reversal_movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_production_reports
    ADD CONSTRAINT fk_erp_production_reports_reversed_by_users FOREIGN KEY (reversed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_component_id_erp_product_04d1 FOREIGN KEY (component_id) REFERENCES public.erp_production_components(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_order_id_erp_production_orders FOREIGN KEY (order_id) REFERENCES public.erp_production_orders(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_production_reservations
    ADD CONSTRAINT fk_erp_production_reservations_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_purchase_order_events
    ADD CONSTRAINT fk_erp_purchase_order_events_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_purchase_order_events
    ADD CONSTRAINT fk_erp_purchase_order_events_order_id_erp_purchase_orders FOREIGN KEY (order_id) REFERENCES public.erp_purchase_orders(id);

ALTER TABLE ONLY public.erp_purchase_order_lines
    ADD CONSTRAINT fk_erp_purchase_order_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_purchase_order_lines
    ADD CONSTRAINT fk_erp_purchase_order_lines_order_id_erp_purchase_orders FOREIGN KEY (order_id) REFERENCES public.erp_purchase_orders(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_purchase_order_lines
    ADD CONSTRAINT fk_erp_purchase_order_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_closed_by_users FOREIGN KEY (closed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_proposal_id_erp_purchase_proposals FOREIGN KEY (proposal_id) REFERENCES public.erp_purchase_proposals(id);

ALTER TABLE ONLY public.erp_purchase_orders
    ADD CONSTRAINT fk_erp_purchase_orders_released_by_users FOREIGN KEY (released_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_purchase_proposals
    ADD CONSTRAINT fk_erp_purchase_proposals_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_purchase_proposals
    ADD CONSTRAINT fk_erp_purchase_proposals_manual_partner_id_erp_partners FOREIGN KEY (manual_partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_purchase_proposals
    ADD CONSTRAINT fk_erp_purchase_proposals_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_purchase_proposals
    ADD CONSTRAINT fk_erp_purchase_proposals_released_by_users FOREIGN KEY (released_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT fk_erp_quote_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT fk_erp_quote_lines_quote_id_erp_quotes FOREIGN KEY (quote_id) REFERENCES public.erp_quotes(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT fk_erp_quote_lines_tax_rate_id_erp_tax_rates FOREIGN KEY (tax_rate_id) REFERENCES public.erp_tax_rates(id);

ALTER TABLE ONLY public.erp_quote_lines
    ADD CONSTRAINT fk_erp_quote_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_contact_id_erp_partner_contacts FOREIGN KEY (contact_id) REFERENCES public.erp_partner_contacts(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_decided_by_users FOREIGN KEY (decided_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_issued_by_users FOREIGN KEY (issued_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_quotes
    ADD CONSTRAINT fk_erp_quotes_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_receipt_documents
    ADD CONSTRAINT fk_erp_receipt_documents_receipt_id_erp_goods_receipts FOREIGN KEY (receipt_id) REFERENCES public.erp_goods_receipts(id);

ALTER TABLE ONLY public.erp_receipt_documents
    ADD CONSTRAINT fk_erp_receipt_documents_uploaded_by_users FOREIGN KEY (uploaded_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT fk_erp_return_checks_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT fk_erp_return_checks_checked_by_users FOREIGN KEY (checked_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT fk_erp_return_checks_line_id_erp_return_lines FOREIGN KEY (line_id) REFERENCES public.erp_return_lines(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT fk_erp_return_checks_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_return_checks
    ADD CONSTRAINT fk_erp_return_checks_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT fk_erp_return_lines_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT fk_erp_return_lines_delivery_line_id_erp_delivery_note_lines FOREIGN KEY (delivery_line_id) REFERENCES public.erp_delivery_note_lines(id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT fk_erp_return_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT fk_erp_return_lines_pick_id_erp_delivery_note_picks FOREIGN KEY (pick_id) REFERENCES public.erp_delivery_note_picks(id);

ALTER TABLE ONLY public.erp_return_lines
    ADD CONSTRAINT fk_erp_return_lines_return_id_erp_returns FOREIGN KEY (return_id) REFERENCES public.erp_returns(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_cancelled_by_users FOREIGN KEY (cancelled_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_delivery_id_erp_delivery_notes FOREIGN KEY (delivery_id) REFERENCES public.erp_delivery_notes(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_reversal_movement_id_erp_stock_movements FOREIGN KEY (reversal_movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_sales_order_id_erp_sales_orders FOREIGN KEY (sales_order_id) REFERENCES public.erp_sales_orders(id);

ALTER TABLE ONLY public.erp_returns
    ADD CONSTRAINT fk_erp_returns_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_sales_document_mails
    ADD CONSTRAINT fk_erp_sales_document_mails_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_order_line_closures
    ADD CONSTRAINT fk_erp_sales_order_line_closures_closed_by_users FOREIGN KEY (closed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_order_line_closures
    ADD CONSTRAINT fk_erp_sales_order_line_closures_order_id_erp_sales_orders FOREIGN KEY (order_id) REFERENCES public.erp_sales_orders(id);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT fk_erp_sales_order_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT fk_erp_sales_order_lines_order_id_erp_sales_orders FOREIGN KEY (order_id) REFERENCES public.erp_sales_orders(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT fk_erp_sales_order_lines_tax_rate_id_erp_tax_rates FOREIGN KEY (tax_rate_id) REFERENCES public.erp_tax_rates(id);

ALTER TABLE ONLY public.erp_sales_order_lines
    ADD CONSTRAINT fk_erp_sales_order_lines_unit_id_erp_units FOREIGN KEY (unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_sales_order_revisions
    ADD CONSTRAINT fk_erp_sales_order_revisions_confirmed_by_users FOREIGN KEY (confirmed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_order_revisions
    ADD CONSTRAINT fk_erp_sales_order_revisions_order_id_erp_sales_orders FOREIGN KEY (order_id) REFERENCES public.erp_sales_orders(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_cancelled_by_users FOREIGN KEY (cancelled_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_confirmed_by_users FOREIGN KEY (confirmed_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_contact_id_erp_partner_contacts FOREIGN KEY (contact_id) REFERENCES public.erp_partner_contacts(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_delivered_by_users FOREIGN KEY (delivered_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_delivery_address_id_erp_partner_addresses FOREIGN KEY (delivery_address_id) REFERENCES public.erp_partner_addresses(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_form_id_erp_forms FOREIGN KEY (form_id) REFERENCES public.erp_forms(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_partner_id_erp_partners FOREIGN KEY (partner_id) REFERENCES public.erp_partners(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_quote_id_erp_quotes FOREIGN KEY (quote_id) REFERENCES public.erp_quotes(id);

ALTER TABLE ONLY public.erp_sales_orders
    ADD CONSTRAINT fk_erp_sales_orders_updated_by_users FOREIGN KEY (updated_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_sites
    ADD CONSTRAINT fk_erp_sites_department_id_departments FOREIGN KEY (department_id) REFERENCES public.departments(id);

ALTER TABLE ONLY public.erp_stock_balances
    ADD CONSTRAINT fk_erp_stock_balances_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_stock_balances
    ADD CONSTRAINT fk_erp_stock_balances_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_stock_balances
    ADD CONSTRAINT fk_erp_stock_balances_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_stock_balances
    ADD CONSTRAINT fk_erp_stock_balances_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_batch_id_erp_batches FOREIGN KEY (batch_id) REFERENCES public.erp_batches(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_bin_id_erp_bins FOREIGN KEY (bin_id) REFERENCES public.erp_bins(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_entered_unit_id_erp_units FOREIGN KEY (entered_unit_id) REFERENCES public.erp_units(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_item_id_erp_items FOREIGN KEY (item_id) REFERENCES public.erp_items(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_movement_id_erp_stock_movements FOREIGN KEY (movement_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_stock_movement_lines
    ADD CONSTRAINT fk_erp_stock_movement_lines_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT fk_erp_stock_movements_posted_by_users FOREIGN KEY (posted_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT fk_erp_stock_movements_reason_id_erp_stock_reasons FOREIGN KEY (reason_id) REFERENCES public.erp_stock_reasons(id);

ALTER TABLE ONLY public.erp_stock_movements
    ADD CONSTRAINT fk_erp_stock_movements_reverses_id_erp_stock_movements FOREIGN KEY (reverses_id) REFERENCES public.erp_stock_movements(id);

ALTER TABLE ONLY public.erp_user_warehouses
    ADD CONSTRAINT fk_erp_user_warehouses_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_user_warehouses
    ADD CONSTRAINT fk_erp_user_warehouses_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.erp_user_warehouses
    ADD CONSTRAINT fk_erp_user_warehouses_warehouse_id_erp_warehouses FOREIGN KEY (warehouse_id) REFERENCES public.erp_warehouses(id);

ALTER TABLE ONLY public.erp_warehouses
    ADD CONSTRAINT fk_erp_warehouses_site_id_erp_sites FOREIGN KEY (site_id) REFERENCES public.erp_sites(id);

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT fk_role_permissions_granted_by_users FOREIGN KEY (granted_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT fk_user_roles_granted_by_users FOREIGN KEY (granted_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT fk_user_roles_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

