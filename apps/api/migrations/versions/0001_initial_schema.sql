-- The approved schema: docs/database.md

CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;
CREATE SCHEMA app;
REVOKE ALL ON SCHEMA app FROM PUBLIC;
-- Roles belong to the whole server, so this one may already exist. Its password is set by app.scripts.api_role.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_api') THEN
    CREATE ROLE app_api LOGIN NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
END $$;
GRANT USAGE ON SCHEMA app TO app_api;

-- Who is asking. The API sets these at the start of every transaction.
CREATE FUNCTION app.ctx_user_id() RETURNS uuid LANGUAGE sql STABLE SET search_path = ''
  AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
CREATE FUNCTION app.ctx_organization_id() RETURNS uuid LANGUAGE sql STABLE SET search_path = ''
  AS $$ SELECT nullif(current_setting('app.organization_id', true), '')::uuid $$;
CREATE FUNCTION app.ctx_role() RETURNS text LANGUAGE sql STABLE SET search_path = ''
  AS $$ SELECT nullif(current_setting('app.role', true), '') $$;
CREATE FUNCTION app.set_updated_at() RETURNS trigger LANGUAGE plpgsql SET search_path = ''
  AS $$ BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

CREATE TABLE app.organizations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  name_ar text,
  phone text CHECK (phone ~ '^\+[1-9][0-9]{6,14}$'),
  address text,
  default_locale text NOT NULL DEFAULT 'ar' CHECK (default_locale IN ('ar','fr','en')),
  next_receipt_number integer NOT NULL DEFAULT 1 CHECK (next_receipt_number > 0),
  ai_reading_enabled boolean NOT NULL DEFAULT false,
  ai_monthly_reading_limit integer NOT NULL DEFAULT 100 CHECK (ai_monthly_reading_limit >= 0),
  status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.users (
  id uuid PRIMARY KEY REFERENCES auth.users (id) ON DELETE RESTRICT,
  organization_id uuid REFERENCES app.organizations (id),
  role text NOT NULL CHECK (role IN ('ADMIN','LANDLORD','TENANT')),
  full_name text NOT NULL,
  email text NOT NULL,
  phone text CHECK (phone ~ '^\+[1-9][0-9]{6,14}$'),
  locale text NOT NULL DEFAULT 'ar' CHECK (locale IN ('ar','fr','en')),
  status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT users_organization_matches_role CHECK ((role = 'LANDLORD') = (organization_id IS NOT NULL))
);
CREATE INDEX users_organization_idx ON app.users (organization_id);

CREATE TABLE app.properties (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  type text NOT NULL CHECK (type IN ('APARTMENT','CHALET','OFFICE','RETAIL')),
  status text NOT NULL DEFAULT 'VACANT' CHECK (status IN ('VACANT','RENTED','UNDER_RENOVATION')),
  reference text,
  caza text NOT NULL CHECK (caza IN (
    'BEIRUT','BAABDA','ALEY','CHOUF','METN','KESERWAN','JBEIL','TRIPOLI','ZGHARTA','KOURA','BATROUN',
    'BSHARRI','MINIEH_DANNIEH','AKKAR','ZAHLE','WEST_BEKAA','RACHAYA','BAALBEK','HERMEL','SIDON','TYRE',
    'JEZZINE','NABATIEH','BINT_JBEIL','MARJAYOUN','HASBAYA')),
  city text NOT NULL,
  neighborhood text,
  building text,
  floor text,
  area_m2 numeric(8,2) CHECK (area_m2 > 0),
  parking_spaces smallint NOT NULL DEFAULT 0 CHECK (parking_spaces >= 0),
  has_storage boolean NOT NULL DEFAULT false,
  owner_name text,
  owner_name_ar text,
  owner_phone text CHECK (owner_phone ~ '^\+[1-9][0-9]{6,14}$'),
  cadastral_zone text,
  parcel_number text,
  section_number text,
  notes text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  UNIQUE (organization_id, reference)
);
CREATE INDEX properties_status_idx ON app.properties (organization_id, status);

CREATE TABLE app.tenants (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  user_id uuid REFERENCES app.users (id),
  full_name text NOT NULL,
  full_name_ar text,
  phone text NOT NULL CHECK (phone ~ '^\+[1-9][0-9]{6,14}$'),
  email text,
  nationality text CHECK (nationality ~ '^[A-Z]{2}$'),
  id_document_type text CHECK (id_document_type IN ('ID_CARD','PASSPORT')),
  id_document_number text,
  emergency_contact_name text,
  emergency_contact_phone text CHECK (emergency_contact_phone ~ '^\+[1-9][0-9]{6,14}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  UNIQUE (organization_id, user_id),
  CONSTRAINT tenants_id_document_complete CHECK ((id_document_type IS NULL) = (id_document_number IS NULL))
);
CREATE INDEX tenants_user_idx ON app.tenants (user_id);
CREATE INDEX tenants_name_idx ON app.tenants (organization_id, full_name);

CREATE TABLE app.tenant_invitations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  tenant_id uuid NOT NULL,
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (organization_id, tenant_id) REFERENCES app.tenants (organization_id, id),
  CONSTRAINT tenant_invitations_one_outcome CHECK (num_nonnulls(accepted_at, revoked_at) <= 1)
);
CREATE UNIQUE INDEX tenant_invitations_one_open ON app.tenant_invitations (tenant_id)
  WHERE accepted_at IS NULL AND revoked_at IS NULL;

CREATE TABLE app.leases (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  property_id uuid NOT NULL,
  tenant_id uuid NOT NULL,
  previous_lease_id uuid,
  status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','ACTIVE','ENDED','TERMINATED','CANCELLED')),
  signed_on date,
  start_date date NOT NULL,
  end_date date NOT NULL,
  protected_end_date date,
  terminated_on date,
  is_seasonal boolean NOT NULL DEFAULT false,
  rent_amount numeric(18,2) NOT NULL CHECK (rent_amount > 0),
  currency text NOT NULL CHECK (currency IN ('USD','LBP')),
  payment_frequency text NOT NULL CHECK (payment_frequency IN ('MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL')),
  final_period_amount numeric(18,2) CHECK (final_period_amount > 0),
  template_version text,
  language_pair text CHECK (language_pair IN ('AR_FR','AR_EN')),
  prevailing_language text CHECK (prevailing_language IN ('ar','fr','en')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  UNIQUE (organization_id, id, tenant_id),
  UNIQUE (organization_id, id, property_id, tenant_id),
  FOREIGN KEY (organization_id, property_id) REFERENCES app.properties (organization_id, id),
  FOREIGN KEY (organization_id, tenant_id) REFERENCES app.tenants (organization_id, id),
  FOREIGN KEY (organization_id, previous_lease_id, property_id, tenant_id)
    REFERENCES app.leases (organization_id, id, property_id, tenant_id),
  CONSTRAINT leases_dates_in_order CHECK (end_date >= start_date),
  CONSTRAINT leases_not_old_rent CHECK (start_date > DATE '1992-07-23' AND signed_on > DATE '1992-07-23'),
  CONSTRAINT leases_signed_before_active CHECK (status IN ('DRAFT','CANCELLED') OR signed_on IS NOT NULL),
  CONSTRAINT leases_protection_unless_seasonal CHECK (is_seasonal = (protected_end_date IS NULL)),
  CONSTRAINT leases_termination_date CHECK ((status = 'TERMINATED') = (terminated_on IS NOT NULL)),
  CONSTRAINT leases_termination_in_term CHECK (terminated_on BETWEEN start_date AND end_date),
  CONSTRAINT leases_lbp_whole CHECK (currency <> 'LBP' OR (rent_amount = trunc(rent_amount)
    AND (final_period_amount IS NULL OR final_period_amount = trunc(final_period_amount)))),
  CONSTRAINT leases_contract_languages CHECK (num_nonnulls(template_version, language_pair, prevailing_language) IN (0, 3)),
  CONSTRAINT leases_prevailing_in_pair CHECK (prevailing_language = 'ar'
    OR (language_pair, prevailing_language) IN (('AR_FR','fr'), ('AR_EN','en'))),
  CONSTRAINT leases_no_overlap EXCLUDE USING gist (
    property_id WITH =,
    daterange(start_date, COALESCE(terminated_on, end_date), '[]') WITH &&
  ) WHERE (status IN ('ACTIVE','ENDED','TERMINATED'))
);
CREATE UNIQUE INDEX leases_one_renewal ON app.leases (previous_lease_id) WHERE status <> 'CANCELLED';
CREATE INDEX leases_status_end_idx ON app.leases (organization_id, status, end_date);
CREATE INDEX leases_property_idx ON app.leases (property_id);
CREATE INDEX leases_tenant_idx ON app.leases (tenant_id);

CREATE TABLE app.rent_charges (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  lease_id uuid NOT NULL,
  sequence smallint NOT NULL CHECK (sequence > 0),
  period_start date NOT NULL,
  period_end date NOT NULL,
  due_date date NOT NULL,
  amount numeric(18,2) NOT NULL CHECK (amount > 0),
  currency text NOT NULL CHECK (currency IN ('USD','LBP')),
  voided_at timestamptz,
  void_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  UNIQUE (lease_id, sequence),
  FOREIGN KEY (organization_id, lease_id) REFERENCES app.leases (organization_id, id),
  CONSTRAINT rent_charges_period_in_order CHECK (period_end >= period_start),
  CONSTRAINT rent_charges_lbp_whole CHECK (currency <> 'LBP' OR amount = trunc(amount)),
  CONSTRAINT rent_charges_void_reason CHECK ((voided_at IS NULL) = (void_reason IS NULL))
);
CREATE INDEX rent_charges_due_idx ON app.rent_charges (organization_id, due_date) WHERE voided_at IS NULL;

CREATE TABLE app.payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  tenant_id uuid NOT NULL,
  lease_id uuid NOT NULL,
  amount numeric(18,2) NOT NULL CHECK (amount > 0),
  currency text NOT NULL CHECK (currency IN ('USD','LBP')),
  method text NOT NULL CHECK (method IN ('CASH','BANK_TRANSFER','MONEY_TRANSFER','CHEQUE')),
  received_on date NOT NULL,
  exchange_rate numeric(18,4) CHECK (exchange_rate > 0),
  reference text,
  receipt_number integer NOT NULL CHECK (receipt_number > 0),
  receipt_snapshot jsonb NOT NULL,
  idempotency_key uuid NOT NULL,
  voided_at timestamptz,
  void_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  UNIQUE (organization_id, receipt_number),
  UNIQUE (organization_id, idempotency_key),
  FOREIGN KEY (organization_id, lease_id, tenant_id) REFERENCES app.leases (organization_id, id, tenant_id),
  CONSTRAINT payments_lbp_has_rate CHECK (currency <> 'LBP' OR exchange_rate IS NOT NULL),
  CONSTRAINT payments_lbp_whole CHECK (currency <> 'LBP' OR amount = trunc(amount)),
  CONSTRAINT payments_void_reason CHECK ((voided_at IS NULL) = (void_reason IS NULL))
);
CREATE INDEX payments_received_idx ON app.payments (organization_id, received_on);
CREATE INDEX payments_tenant_idx ON app.payments (tenant_id);
CREATE INDEX payments_lease_idx ON app.payments (lease_id);

CREATE TABLE app.payment_allocations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  payment_id uuid NOT NULL,
  rent_charge_id uuid NOT NULL,
  amount_in_charge_currency numeric(18,2) NOT NULL CHECK (amount_in_charge_currency > 0),
  amount_in_payment_currency numeric(18,2) NOT NULL CHECK (amount_in_payment_currency > 0),
  exchange_rate numeric(18,4) CHECK (exchange_rate > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (organization_id, payment_id) REFERENCES app.payments (organization_id, id),
  FOREIGN KEY (organization_id, rent_charge_id) REFERENCES app.rent_charges (organization_id, id)
);
CREATE INDEX payment_allocations_payment_idx ON app.payment_allocations (payment_id);
CREATE INDEX payment_allocations_charge_idx ON app.payment_allocations (rent_charge_id);

CREATE TABLE app.expenses (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  property_id uuid,
  building text,
  category text NOT NULL CHECK (category IN ('BUILDING_MAINTENANCE','GENERATOR','WATER','MUNICIPAL_TAX','REPAIR','OTHER')),
  borne_by text NOT NULL CHECK (borne_by IN ('LANDLORD','TENANT')),
  amount numeric(18,2) NOT NULL CHECK (amount > 0),
  currency text NOT NULL CHECK (currency IN ('USD','LBP')),
  exchange_rate numeric(18,4) CHECK (exchange_rate > 0),
  incurred_on date NOT NULL,
  vendor text,
  description text,
  voided_at timestamptz,
  void_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  FOREIGN KEY (organization_id, property_id) REFERENCES app.properties (organization_id, id),
  CONSTRAINT expenses_property_or_building CHECK (num_nonnulls(property_id, building) = 1),
  CONSTRAINT expenses_lbp_has_rate CHECK (currency <> 'LBP' OR exchange_rate IS NOT NULL),
  CONSTRAINT expenses_lbp_whole CHECK (currency <> 'LBP' OR amount = trunc(amount)),
  CONSTRAINT expenses_void_reason CHECK ((voided_at IS NULL) = (void_reason IS NULL))
);
CREATE INDEX expenses_incurred_idx ON app.expenses (organization_id, incurred_on);
CREATE INDEX expenses_property_idx ON app.expenses (property_id);

CREATE TABLE app.exchange_rates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  rate numeric(18,4) NOT NULL CHECK (rate > 0),
  effective_date date NOT NULL,
  set_by_user_id uuid NOT NULL REFERENCES app.users (id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX exchange_rates_latest_idx ON app.exchange_rates (organization_id, effective_date DESC, created_at DESC);

CREATE TABLE app.tickets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  property_id uuid NOT NULL,
  lease_id uuid,
  tenant_id uuid,
  opened_by_user_id uuid NOT NULL REFERENCES app.users (id),
  category text NOT NULL CHECK (category IN ('PLUMBING','ELECTRICAL','ELEVATOR','GENERATOR','OTHER')),
  title text NOT NULL,
  description text,
  status text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_PROGRESS','RESOLVED','CLOSED')),
  resolved_at timestamptz,
  closed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  FOREIGN KEY (organization_id, property_id) REFERENCES app.properties (organization_id, id),
  FOREIGN KEY (organization_id, lease_id, property_id, tenant_id)
    REFERENCES app.leases (organization_id, id, property_id, tenant_id),
  CONSTRAINT tickets_lease_with_tenant CHECK ((lease_id IS NULL) = (tenant_id IS NULL)),
  CONSTRAINT tickets_resolved_at CHECK ((status IN ('RESOLVED','CLOSED')) = (resolved_at IS NOT NULL)),
  CONSTRAINT tickets_closed_at CHECK ((status = 'CLOSED') = (closed_at IS NOT NULL))
);
CREATE INDEX tickets_status_idx ON app.tickets (organization_id, status);
CREATE INDEX tickets_property_idx ON app.tickets (property_id);
CREATE INDEX tickets_tenant_idx ON app.tickets (tenant_id);

CREATE TABLE app.ticket_comments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  ticket_id uuid NOT NULL,
  author_user_id uuid NOT NULL REFERENCES app.users (id),
  author_role text NOT NULL CHECK (author_role IN ('LANDLORD','TENANT')),
  body text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (organization_id, ticket_id) REFERENCES app.tickets (organization_id, id)
);
CREATE INDEX ticket_comments_ticket_idx ON app.ticket_comments (ticket_id, created_at);

CREATE TABLE app.documents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  type text NOT NULL CHECK (type IN ('TITLE_DEED','PROPERTY_PHOTO','ID_CARD','PASSPORT','LEASE_CONTRACT',
    'SIGNED_LEASE','RECEIPT','INVOICE','TICKET_PHOTO','OTHER')),
  status text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','AVAILABLE','REJECTED')),
  property_id uuid,
  tenant_id uuid,
  lease_id uuid,
  payment_id uuid,
  expense_id uuid,
  ticket_id uuid,
  storage_path text NOT NULL UNIQUE,
  file_name text NOT NULL,
  mime_type text CHECK (mime_type IN ('application/pdf','image/jpeg','image/png','image/webp')),
  size_bytes integer CHECK (size_bytes BETWEEN 1 AND 20971520),
  sha256 text CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  uploaded_by_user_id uuid NOT NULL REFERENCES app.users (id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, id),
  FOREIGN KEY (organization_id, property_id) REFERENCES app.properties (organization_id, id),
  FOREIGN KEY (organization_id, tenant_id) REFERENCES app.tenants (organization_id, id),
  FOREIGN KEY (organization_id, lease_id) REFERENCES app.leases (organization_id, id),
  FOREIGN KEY (organization_id, payment_id) REFERENCES app.payments (organization_id, id),
  FOREIGN KEY (organization_id, expense_id) REFERENCES app.expenses (organization_id, id),
  FOREIGN KEY (organization_id, ticket_id) REFERENCES app.tickets (organization_id, id),
  CONSTRAINT documents_checked_file CHECK (status <> 'AVAILABLE' OR num_nonnulls(mime_type, size_bytes, sha256) = 3),
  CONSTRAINT documents_one_parent CHECK (
    num_nonnulls(property_id, tenant_id, lease_id, payment_id, expense_id, ticket_id) = 1
    OR (type IN ('INVOICE','SIGNED_LEASE')
        AND num_nonnulls(property_id, tenant_id, lease_id, payment_id, expense_id, ticket_id) = 0)),
  CONSTRAINT documents_parent_matches_type CHECK (CASE
    WHEN type IN ('TITLE_DEED','PROPERTY_PHOTO') THEN property_id IS NOT NULL
    WHEN type IN ('ID_CARD','PASSPORT') THEN tenant_id IS NOT NULL
    WHEN type = 'LEASE_CONTRACT' THEN lease_id IS NOT NULL
    WHEN type = 'RECEIPT' THEN payment_id IS NOT NULL
    WHEN type = 'TICKET_PHOTO' THEN ticket_id IS NOT NULL
    WHEN type = 'SIGNED_LEASE' THEN num_nonnulls(property_id, tenant_id, payment_id, expense_id, ticket_id) = 0
    WHEN type = 'INVOICE' THEN num_nonnulls(property_id, tenant_id, lease_id, payment_id, ticket_id) = 0
    ELSE true END)
);
CREATE INDEX documents_property_idx ON app.documents (property_id) WHERE property_id IS NOT NULL;
CREATE INDEX documents_tenant_idx ON app.documents (tenant_id) WHERE tenant_id IS NOT NULL;
CREATE INDEX documents_lease_idx ON app.documents (lease_id) WHERE lease_id IS NOT NULL;
CREATE INDEX documents_payment_idx ON app.documents (payment_id) WHERE payment_id IS NOT NULL;
CREATE INDEX documents_expense_idx ON app.documents (expense_id) WHERE expense_id IS NOT NULL;
CREATE INDEX documents_ticket_idx ON app.documents (ticket_id) WHERE ticket_id IS NOT NULL;

CREATE TABLE app.document_readings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  document_id uuid,
  kind text NOT NULL CHECK (kind IN ('EXPENSE_BILL','SIGNED_LEASE')),
  status text NOT NULL DEFAULT 'PROCESSING' CHECK (status IN ('PROCESSING','READY','CONFIRMED','DISCARDED','FAILED')),
  extracted jsonb,
  changed_fields text[],
  failure_code text,
  model text NOT NULL,
  prompt_version text NOT NULL,
  input_tokens integer CHECK (input_tokens >= 0),
  output_tokens integer CHECK (output_tokens >= 0),
  requested_by_user_id uuid NOT NULL REFERENCES app.users (id),
  confirmed_by_user_id uuid REFERENCES app.users (id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (organization_id, document_id) REFERENCES app.documents (organization_id, id)
    ON DELETE SET NULL (document_id),
  CONSTRAINT document_readings_extracted_only_ready CHECK ((status = 'READY') = (extracted IS NOT NULL)),
  CONSTRAINT document_readings_confirmed_by CHECK ((status = 'CONFIRMED') = (confirmed_by_user_id IS NOT NULL)),
  CONSTRAINT document_readings_failure_code CHECK ((status = 'FAILED') = (failure_code IS NOT NULL))
);
CREATE UNIQUE INDEX document_readings_one_running ON app.document_readings (document_id) WHERE status = 'PROCESSING';
CREATE INDEX document_readings_month_idx ON app.document_readings (organization_id, created_at);
CREATE INDEX document_readings_document_idx ON app.document_readings (document_id);

CREATE TABLE app.audit_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES app.organizations (id),
  actor_user_id uuid REFERENCES app.users (id),
  action text NOT NULL,
  entity_type text NOT NULL,
  entity_id uuid NOT NULL,
  changes jsonb,
  request_id text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_logs_entity_idx ON app.audit_logs (organization_id, entity_type, entity_id, created_at);

-- updated_at and row-level security on every table
DO $$ DECLARE t text; BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'app' LOOP
    EXECUTE format('CREATE TRIGGER set_updated_at BEFORE UPDATE ON app.%I FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()', t);
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;

-- Last barrier against a wrong receipt: see docs/database.md, section 6.
CREATE FUNCTION app.check_allocation() RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
DECLARE
  p record; c record; lbp numeric; usd numeric; used numeric;
BEGIN
  SELECT amount, currency, tenant_id INTO p FROM app.payments
    WHERE id = NEW.payment_id AND voided_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'ALLOCATION_PAYMENT_UNAVAILABLE'; END IF;

  SELECT rc.amount, rc.currency, l.tenant_id INTO c
    FROM app.rent_charges rc JOIN app.leases l ON l.id = rc.lease_id
    WHERE rc.id = NEW.rent_charge_id AND rc.voided_at IS NULL FOR UPDATE OF rc;
  IF NOT FOUND THEN RAISE EXCEPTION 'ALLOCATION_CHARGE_UNAVAILABLE'; END IF;

  IF p.tenant_id <> c.tenant_id THEN RAISE EXCEPTION 'ALLOCATION_OTHER_TENANT'; END IF;

  IF p.currency = c.currency THEN
    IF NEW.amount_in_charge_currency <> NEW.amount_in_payment_currency OR NEW.exchange_rate IS NOT NULL THEN
      RAISE EXCEPTION 'ALLOCATION_SAME_CURRENCY_MISMATCH';
    END IF;
  ELSE
    IF NEW.exchange_rate IS NULL THEN RAISE EXCEPTION 'ALLOCATION_RATE_REQUIRED'; END IF;
    IF p.currency = 'LBP' THEN lbp := NEW.amount_in_payment_currency; usd := NEW.amount_in_charge_currency;
    ELSE lbp := NEW.amount_in_charge_currency; usd := NEW.amount_in_payment_currency; END IF;
    IF abs(lbp - usd * NEW.exchange_rate) > greatest(NEW.exchange_rate * 0.01, 1) THEN
      RAISE EXCEPTION 'ALLOCATION_RATE_MISMATCH';
    END IF;
  END IF;

  SELECT COALESCE(sum(a.amount_in_payment_currency), 0) INTO used
    FROM app.payment_allocations a JOIN app.rent_charges rc ON rc.id = a.rent_charge_id
    WHERE a.payment_id = NEW.payment_id AND rc.voided_at IS NULL;
  IF used + NEW.amount_in_payment_currency > p.amount THEN RAISE EXCEPTION 'ALLOCATION_EXCEEDS_PAYMENT'; END IF;

  SELECT COALESCE(sum(a.amount_in_charge_currency), 0) INTO used
    FROM app.payment_allocations a JOIN app.payments pay ON pay.id = a.payment_id
    WHERE a.rent_charge_id = NEW.rent_charge_id AND pay.voided_at IS NULL;
  IF used + NEW.amount_in_charge_currency > c.amount THEN RAISE EXCEPTION 'ALLOCATION_EXCEEDS_CHARGE'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER check_allocation BEFORE INSERT ON app.payment_allocations
  FOR EACH ROW EXECUTE FUNCTION app.check_allocation();

-- Balances. security_invoker keeps row-level security in force.
CREATE VIEW app.rent_charge_balances WITH (security_invoker = true) AS
SELECT rc.id AS rent_charge_id, rc.organization_id, rc.lease_id, rc.due_date, rc.currency, rc.amount,
       COALESCE(a.paid, 0)::numeric(18,2) AS paid_amount,
       (rc.amount - COALESCE(a.paid, 0))::numeric(18,2) AS outstanding_amount,
       CASE WHEN COALESCE(a.paid, 0) = 0 THEN 'UNPAID'
            WHEN a.paid < rc.amount THEN 'PARTIAL' ELSE 'PAID' END AS payment_status,
       (COALESCE(a.paid, 0) < rc.amount AND rc.due_date < (now() AT TIME ZONE 'Asia/Beirut')::date) AS is_overdue
FROM app.rent_charges rc
LEFT JOIN LATERAL (
  SELECT sum(pa.amount_in_charge_currency) AS paid
  FROM app.payment_allocations pa JOIN app.payments p ON p.id = pa.payment_id
  WHERE pa.rent_charge_id = rc.id AND p.voided_at IS NULL
) a ON true
WHERE rc.voided_at IS NULL;

CREATE VIEW app.payment_balances WITH (security_invoker = true) AS
SELECT p.id AS payment_id, p.organization_id, p.tenant_id, p.lease_id, p.currency, p.amount,
       COALESCE(a.used, 0)::numeric(18,2) AS allocated_amount,
       (p.amount - COALESCE(a.used, 0))::numeric(18,2) AS credit_amount
FROM app.payments p
LEFT JOIN LATERAL (
  SELECT sum(pa.amount_in_payment_currency) AS used
  FROM app.payment_allocations pa JOIN app.rent_charges rc ON rc.id = pa.rent_charge_id
  WHERE pa.payment_id = p.id AND rc.voided_at IS NULL
) a ON true
WHERE p.voided_at IS NULL;

-- The only code that runs with higher rights than the API: see docs/database.md, section 8.
CREATE FUNCTION app.create_organization(p_name text, p_full_name text, p_email text, p_phone text, p_locale text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_org uuid;
BEGIN
  IF app.ctx_user_id() IS NULL THEN RAISE EXCEPTION 'NOT_AUTHENTICATED'; END IF;
  IF EXISTS (SELECT 1 FROM app.users WHERE id = app.ctx_user_id()) THEN RAISE EXCEPTION 'ACCOUNT_ALREADY_EXISTS'; END IF;
  INSERT INTO app.organizations (name, phone, default_locale) VALUES (p_name, p_phone, p_locale) RETURNING id INTO v_org;
  INSERT INTO app.users (id, organization_id, role, full_name, email, phone, locale)
    VALUES (app.ctx_user_id(), v_org, 'LANDLORD', p_full_name, p_email, p_phone, p_locale);
  RETURN v_org;
END $$;

CREATE FUNCTION app.accept_invitation(p_token_hash text, p_email text, p_locale text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE v_inv app.tenant_invitations; v_tenant app.tenants; v_role text;
BEGIN
  IF app.ctx_user_id() IS NULL THEN RAISE EXCEPTION 'NOT_AUTHENTICATED'; END IF;
  SELECT * INTO v_inv FROM app.tenant_invitations
    WHERE token_hash = p_token_hash AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now() FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'INVITATION_INVALID'; END IF;
  SELECT * INTO v_tenant FROM app.tenants WHERE id = v_inv.tenant_id FOR UPDATE;
  IF v_tenant.user_id IS NOT NULL THEN RAISE EXCEPTION 'INVITATION_INVALID'; END IF;
  SELECT role INTO v_role FROM app.users WHERE id = app.ctx_user_id();
  IF v_role IS NULL THEN
    INSERT INTO app.users (id, role, full_name, email, phone, locale)
      VALUES (app.ctx_user_id(), 'TENANT', v_tenant.full_name, p_email, v_tenant.phone, p_locale);
  ELSIF v_role <> 'TENANT' THEN RAISE EXCEPTION 'ACCOUNT_NOT_A_TENANT';
  END IF;
  UPDATE app.tenants SET user_id = app.ctx_user_id() WHERE id = v_tenant.id;
  UPDATE app.tenant_invitations SET accepted_at = now() WHERE id = v_inv.id;
  RETURN v_tenant.id;
END $$;

CREATE FUNCTION app.set_organization_status(p_organization_id uuid, p_status text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app.users WHERE id = app.ctx_user_id() AND role = 'ADMIN' AND status = 'ACTIVE')
    THEN RAISE EXCEPTION 'ADMIN_ONLY'; END IF;
  UPDATE app.organizations SET status = p_status WHERE id = p_organization_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'ORGANIZATION_NOT_FOUND'; END IF;
END $$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.ctx_user_id(), app.ctx_organization_id(), app.ctx_role(),
  app.create_organization(text,text,text,text,text), app.accept_invitation(text,text,text),
  app.set_organization_status(uuid,text) TO app_api;

-- What the API may do at all. Row-level security then limits it to the right rows.
GRANT SELECT ON app.rent_charge_balances, app.payment_balances TO app_api;
GRANT SELECT ON app.organizations, app.users TO app_api;
GRANT UPDATE (name, name_ar, phone, address, default_locale, next_receipt_number, ai_reading_enabled) ON app.organizations TO app_api;
GRANT UPDATE (full_name, email, phone, locale) ON app.users TO app_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON app.properties, app.documents TO app_api;
GRANT SELECT, INSERT, UPDATE ON app.tenants, app.tenant_invitations, app.leases, app.expenses, app.document_readings TO app_api;
GRANT SELECT, INSERT ON app.rent_charges, app.payments, app.payment_allocations, app.exchange_rates, app.tickets, app.ticket_comments TO app_api;
GRANT UPDATE (voided_at, void_reason) ON app.rent_charges, app.payments TO app_api;
GRANT UPDATE (category, title, description, status, resolved_at, closed_at) ON app.tickets TO app_api;
GRANT INSERT ON app.audit_logs TO app_api;

-- Landlord, admin and self policies
CREATE POLICY organizations_landlord_select ON app.organizations FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'LANDLORD' AND id = (SELECT app.ctx_organization_id()));
CREATE POLICY organizations_landlord_update ON app.organizations FOR UPDATE TO app_api
  USING ((SELECT app.ctx_role()) = 'LANDLORD' AND id = (SELECT app.ctx_organization_id()));
CREATE POLICY organizations_admin_select ON app.organizations FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'ADMIN');
CREATE POLICY users_self_select ON app.users FOR SELECT TO app_api USING (id = (SELECT app.ctx_user_id()));
CREATE POLICY users_self_update ON app.users FOR UPDATE TO app_api USING (id = (SELECT app.ctx_user_id()));
CREATE POLICY users_landlord_select ON app.users FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'LANDLORD' AND organization_id = (SELECT app.ctx_organization_id()));

DO $$ DECLARE t text; own text := '(SELECT app.ctx_role()) = ''LANDLORD'' AND organization_id = (SELECT app.ctx_organization_id())'; BEGIN
  FOREACH t IN ARRAY ARRAY['properties','tenants','tenant_invitations','leases','payment_allocations','exchange_rates',
      'tickets','ticket_comments','document_readings'] LOOP
    EXECUTE format('CREATE POLICY %I ON app.%I FOR ALL TO app_api USING (%s) WITH CHECK (%s)', t||'_landlord', t, own, own);
  END LOOP;
  FOREACH t IN ARRAY ARRAY['rent_charges','payments','expenses'] LOOP
    EXECUTE format('CREATE POLICY %I ON app.%I FOR SELECT TO app_api USING (%s)', t||'_landlord_select', t, own);
    EXECUTE format('CREATE POLICY %I ON app.%I FOR INSERT TO app_api WITH CHECK (%s)', t||'_landlord_insert', t, own);
    EXECUTE format('CREATE POLICY %I ON app.%I FOR UPDATE TO app_api USING (%s AND voided_at IS NULL) WITH CHECK (%s)', t||'_landlord_update', t, own, own);
  END LOOP;
  EXECUTE format('CREATE POLICY documents_landlord_select ON app.documents FOR SELECT TO app_api USING (%s)', own);
  EXECUTE format('CREATE POLICY documents_landlord_insert ON app.documents FOR INSERT TO app_api WITH CHECK (%s)', own);
  EXECUTE format('CREATE POLICY documents_landlord_update ON app.documents FOR UPDATE TO app_api USING (%s) WITH CHECK (%s)', own, own);
  EXECUTE format('CREATE POLICY documents_landlord_delete ON app.documents FOR DELETE TO app_api USING (%s AND type NOT IN (''RECEIPT'',''LEASE_CONTRACT''))', own);
  EXECUTE format('CREATE POLICY audit_logs_landlord_insert ON app.audit_logs FOR INSERT TO app_api WITH CHECK (%s)', own);
END $$;
CREATE POLICY audit_logs_admin_insert ON app.audit_logs FOR INSERT TO app_api
  WITH CHECK ((SELECT app.ctx_role()) = 'ADMIN');

-- Tenant portal policies. Subqueries are themselves filtered by row-level security.
CREATE POLICY tenants_portal_select ON app.tenants FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND user_id = (SELECT app.ctx_user_id()));
CREATE POLICY organizations_portal_select ON app.organizations FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND id IN (SELECT organization_id FROM app.tenants));
CREATE POLICY leases_portal_select ON app.leases FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND status NOT IN ('DRAFT','CANCELLED') AND tenant_id IN (SELECT id FROM app.tenants));
CREATE POLICY properties_portal_select ON app.properties FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND id IN (SELECT property_id FROM app.leases));
CREATE POLICY rent_charges_portal_select ON app.rent_charges FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND lease_id IN (SELECT id FROM app.leases));
CREATE POLICY payments_portal_select ON app.payments FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND tenant_id IN (SELECT id FROM app.tenants));
CREATE POLICY payment_allocations_portal_select ON app.payment_allocations FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND payment_id IN (SELECT id FROM app.payments));
CREATE POLICY tickets_portal_select ON app.tickets FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND tenant_id IN (SELECT id FROM app.tenants));
CREATE POLICY tickets_portal_insert ON app.tickets FOR INSERT TO app_api
  WITH CHECK ((SELECT app.ctx_role()) = 'TENANT' AND status = 'OPEN' AND opened_by_user_id = (SELECT app.ctx_user_id())
    AND lease_id IN (SELECT id FROM app.leases WHERE status = 'ACTIVE'));
CREATE POLICY ticket_comments_portal_select ON app.ticket_comments FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND ticket_id IN (SELECT id FROM app.tickets));
CREATE POLICY ticket_comments_portal_insert ON app.ticket_comments FOR INSERT TO app_api
  WITH CHECK ((SELECT app.ctx_role()) = 'TENANT' AND author_role = 'TENANT' AND author_user_id = (SELECT app.ctx_user_id())
    AND ticket_id IN (SELECT id FROM app.tickets));
CREATE POLICY documents_portal_select ON app.documents FOR SELECT TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND (
    (type IN ('LEASE_CONTRACT','SIGNED_LEASE') AND lease_id IN (SELECT id FROM app.leases))
    OR (type = 'RECEIPT' AND payment_id IN (SELECT id FROM app.payments))
    OR (type = 'TICKET_PHOTO' AND ticket_id IN (SELECT id FROM app.tickets))));
CREATE POLICY documents_portal_insert ON app.documents FOR INSERT TO app_api
  WITH CHECK ((SELECT app.ctx_role()) = 'TENANT' AND type = 'TICKET_PHOTO' AND uploaded_by_user_id = (SELECT app.ctx_user_id())
    AND ticket_id IN (SELECT id FROM app.tickets));
CREATE POLICY documents_portal_update ON app.documents FOR UPDATE TO app_api
  USING ((SELECT app.ctx_role()) = 'TENANT' AND type = 'TICKET_PHOTO' AND status = 'PENDING' AND uploaded_by_user_id = (SELECT app.ctx_user_id()))
  WITH CHECK ((SELECT app.ctx_role()) = 'TENANT' AND type = 'TICKET_PHOTO' AND uploaded_by_user_id = (SELECT app.ctx_user_id())
    AND ticket_id IN (SELECT id FROM app.tickets));
CREATE POLICY audit_logs_portal_insert ON app.audit_logs FOR INSERT TO app_api
  WITH CHECK ((SELECT app.ctx_role()) = 'TENANT' AND actor_user_id = (SELECT app.ctx_user_id())
    AND organization_id IN (SELECT organization_id FROM app.tenants));
