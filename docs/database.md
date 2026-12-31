# Database design

Phase 1 of [PLAN.md](../PLAN.md). It replaces section 3 of the plan. Phase 4 turns it into SQLAlchemy models and the first Alembic migration.

**Status:** approved on 27 December 2026. The schema was loaded into Supabase's Postgres 17 image on 27 December 2026 and passed 120 checks, plus a test with 30 simultaneous payments (section 9).

## 1. Changes from the plan

| Change | Why |
|---|---|
| Properties also store the owner's Arabic name, cadastral zone, parcel number and section number, all optional | The contract is bilingual, and these title-deed details identify the unit |
| Bills and signed leases can exist before their expense or lease | AI reads the file first, then the landlord saves the expense or lease. The plan's "exactly one parent" rule made that impossible |
| LBP amounts must be whole liras | LBP is displayed without decimals, so a hidden fraction would make a receipt look wrong |
| Every LBP payment and expense stores a rate, even against LBP rent | The combined USD total needs it |
| Three small database functions run with higher rights | Signing up, accepting an invitation and suspending an organization can't work under the normal isolation rules (section 8) |
| The receipt number is taken just before the payment is saved, not last | The payment row needs it, and payments can't be edited afterwards. A failure still returns the number |
| Two views calculate balances | "Paid", "overdue" and "credit" are defined in one place |
| Added `opened_by_user_id`, `author_role`, `file_name` and `ai_monthly_reading_limit` | Needed to show who opened or wrote something, to list files, and to cap AI use |

**Your answers, applied:** agencies manage several owners (owner fields on the property); costs borne by the tenant are recorded only; there are no security deposits; a building is a text field.

## 2. Relations

```mermaid
erDiagram
  organizations ||--o{ users : "landlords"
  organizations ||--o{ properties : owns
  organizations ||--o{ tenants : has
  organizations ||--o{ exchange_rates : sets
  users |o--o{ tenants : "logs in as"
  tenants ||--o{ tenant_invitations : receives
  properties ||--o{ leases : "rented by"
  tenants ||--o{ leases : signs
  leases |o--o| leases : renews
  leases ||--o{ rent_charges : generates
  leases ||--o{ payments : "paid under"
  payments ||--o{ payment_allocations : "split into"
  rent_charges ||--o{ payment_allocations : "covered by"
  properties |o--o{ expenses : costs
  properties |o--o| utility_accounts : "costs now"
  properties ||--o{ tickets : about
  leases |o--o{ tickets : "opened under"
  tickets ||--o{ ticket_comments : has
  documents |o--o{ document_readings : "read by AI"
```

A document can also belong to a property, tenant, lease, payment, expense or ticket. `audit_logs` can refer to any record.

## 3. Conventions

- **Schema:** everything is in `app`. Supabase's `anon`, `authenticated` and `service_role` roles have no access to it.
- **Shared columns, not repeated below:** `id` (uuid, generated), `organization_id` (required), `created_at` and `updated_at`. `organizations` has no `organization_id`. A trigger maintains `updated_at`.
- **Links between tables include `organization_id`,** so a record can't point to another organization's record. Each parent table has a unique key on `organization_id, id` for this.
- **Money** is `numeric(18,2)` and always above 0, with a currency beside it. **Rates** are `numeric(18,4)`, LBP per 1 USD. LBP amounts must be whole.
- **Enums** are text columns with a check constraint.
- **Voiding** fills in `voided_at` and `void_reason` together. A voided row can no longer be changed, so it can't be un-voided.
- **Phone numbers** must match `^\+[1-9][0-9]{6,14}$`.
- **Text lengths** are limited by the API, not the database.

## 4. Tables

### `organizations`

The customer account: a landlord or an agency.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `name` | text | yes |  |  |
| `name_ar` | text |  |  | For Arabic contracts and receipts |
| `phone` | text |  |  | E.164, e.g. `+96170123456` |
| `address` | text |  |  | Printed on receipts |
| `default_locale` | text | yes | `ar` | `ar`, `fr`, `en` |
| `next_receipt_number` | integer | yes | `1` | Taken and increased inside the payment transaction |
| `ai_reading_enabled` | boolean | yes | `false` | Off until the landlord turns it on |
| `ai_monthly_reading_limit` | integer | yes | `100` | Documents per month. Landlords can't change it. 100 is a starting guess |
| `status` | text | yes | `ACTIVE` | `ACTIVE`, `SUSPENDED`. Changed only through `set_organization_status` |

### `users`

Anyone who can log in. `id` is the same as in Supabase's `auth.users`. Users are suspended, never deleted.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `organization_id` | uuid |  |  | Landlords only |
| `role` | text | yes |  | `ADMIN`, `LANDLORD`, `TENANT` |
| `full_name` | text | yes |  |  |
| `email` | text | yes |  | Copy of the login email |
| `phone` | text |  |  | E.164, e.g. `+96170123456` |
| `locale` | text | yes | `ar` | `ar`, `fr`, `en` |
| `status` | text | yes | `ACTIVE` | `ACTIVE`, `SUSPENDED` |

- `LANDLORD` must have an organization; `ADMIN` and `TENANT` must not.
- **Indexes:** `organization_id`.

### `audit_logs`

Who did what. The API can add rows but not read, change or delete them.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `actor_user_id` | uuid |  |  | Empty for scheduled jobs |
| `action` | text | yes |  | e.g. `PAYMENT_VOIDED`, `ID_DOCUMENT_VIEWED` |
| `entity_type` | text | yes |  |  |
| `entity_id` | uuid | yes |  |  |
| `changes` | jsonb |  |  | Before and after. Never ID numbers, tokens or file paths |
| `request_id` | text |  |  |  |

- **Indexes:** `organization_id, entity_type, entity_id, created_at`.

### `properties`

One rentable unit.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `type` | text | yes |  | `APARTMENT`, `CHALET`, `OFFICE`, `RETAIL`, `AGRICULTURE`, `INDUSTRIAL`, `RECREATIONAL`, `SPORT`, `RESTAURANT`, `SHOWROOM`, `WAREHOUSE`, `CAR_DEALER`, `CAR_SERVICE`, `DRIVING_SCHOOL`, `VACANT`, `NOT_FOR_RENT`. All but the first four were added in migration 0006. `VACANT` and `NOT_FOR_RENT` are types here, separate from `status`, and change nothing in the occupancy rate |
| `status` | text | yes | `VACANT` | `VACANT`, `RENTED`, `UNDER_RENOVATION`. Kept in step with leases (section 7) |
| `reference` | text |  |  | The landlord's own code |
| `caza` | text | yes |  | One of the 26 codes in section 10 |
| `city` | text | yes |  |  |
| `neighborhood` | text |  |  |  |
| `building` | text |  |  | Free text, as decided |
| `floor` | text |  |  | Text, so "GF" or "Mezzanine" works |
| `area_m2` | numeric(8,2) |  |  | Above 0 |
| `parking_spaces` | smallint | yes | `0` |  |
| `has_storage` | boolean | yes | `false` |  |
| `owner_name` | text |  |  | Printed as the lessor. Empty means the organization is the lessor |
| `owner_name_ar` | text |  |  | For the Arabic side of the contract |
| `owner_phone` | text |  |  | E.164, e.g. `+96170123456` |
| `cadastral_zone` | text |  |  | المنطقة العقارية, from the title deed |
| `parcel_number` | text |  |  | رقم العقار |
| `section_number` | text |  |  | رقم القسم |
| `notes` | text |  |  | Private to the landlord |

- `reference` is unique per organization.
- Can be deleted only if nothing refers to it (leases, expenses, tickets, checked documents). Its row in `utility_accounts` goes with it.
- **Indexes:** `organization_id, status`.

### `tenants`

A renter's profile, one per organization. It can exist without a login.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `user_id` | uuid |  |  | Filled in when the portal invitation is accepted |
| `full_name` | text | yes |  | Person or company |
| `full_name_ar` | text |  |  |  |
| `phone` | text | yes |  | E.164, e.g. `+96170123456` |
| `email` | text |  |  |  |
| `nationality` | text |  |  | Two-letter country code, e.g. `LB` |
| `id_document_type` | text |  |  | `ID_CARD`, `PASSPORT` |
| `id_document_number` | text |  |  | Masked in lists, never logged |
| `emergency_contact_name` | text |  |  |  |
| `emergency_contact_phone` | text |  |  | E.164, e.g. `+96170123456` |
| `archived_at` | timestamptz |  |  | Hidden from the list since then. Added in migration 0002 |

- ID type and number are both filled in or both empty.
- A login is linked to at most one profile per organization.
- Can be deleted only without a lease. The API deletes the copies of their ID first; invitations go with the tenant.
- **Indexes:** `user_id`; `organization_id, full_name`.

### `tenant_invitations`

Portal invitations. The link's secret is stored only as a SHA-256 hash.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `tenant_id` | uuid | yes |  |  |
| `token_hash` | text | yes |  | Unique |
| `expires_at` | timestamptz | yes |  |  |
| `accepted_at` | timestamptz |  |  |  |
| `revoked_at` | timestamptz |  |  |  |

- Never both accepted and revoked.
- One open invitation per tenant. Sending a new one revokes the old one.

### `leases`

The contract. One property and one tenant per lease.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `property_id` | uuid | yes |  |  |
| `tenant_id` | uuid | yes |  |  |
| `previous_lease_id` | uuid |  |  | The lease this one renews |
| `status` | text | yes | `DRAFT` | `DRAFT`, `ACTIVE`, `ENDED`, `TERMINATED`, `CANCELLED` |
| `signed_on` | date |  |  | Required to activate |
| `start_date` | date | yes |  |  |
| `end_date` | date | yes |  | Last day included |
| `protected_end_date` | date |  |  | Start + 3 years − 1 day. Empty only for seasonal leases |
| `terminated_on` | date |  |  | Last day, when ended early |
| `ended_by_renewal` | boolean | yes | `false` | The start of its renewal ended it, so cancelling that renewal makes it active again. Only for `ENDED`. Added in migration 0003 |
| `is_seasonal` | boolean | yes | `false` | Chosen by the landlord, never guessed from the property type |
| `rent_amount` | numeric(18,2) | yes |  | Due **per payment period**, except in the periods of `lease_custom_rents` |
| `currency` | text | yes |  | `USD`, `LBP` |
| `payment_frequency` | text | yes |  | `MONTHLY`, `QUARTERLY`, `SEMI_ANNUAL`, `ANNUAL` |
| `final_period_amount` | numeric(18,2) |  |  | Entered by the landlord when the last period is shorter |
| `template_version` | text |  |  | Set when the contract is generated |
| `language_pair` | text |  |  | `AR_FR`, `AR_EN` |
| `prevailing_language` | text |  |  | Must be one of the two languages in the pair |
| `notes` | text |  |  | Private to the landlord, and not printed on the contract. Added in migration 0007 |

- **No overlap:** see the SQL below.
- The start and signature dates must be after 23 July 1992.
- A renewal must be for the same property and tenant, and a lease can be renewed only once.
- `terminated_on` is filled in only for `TERMINATED`, and lies between start and end.
- The three contract columns are all filled in or all empty.
- **Indexes:** `organization_id, status, end_date`; `property_id`; `tenant_id`.

```sql
CONSTRAINT leases_no_overlap EXCLUDE USING gist (
  property_id WITH =,
  daterange(start_date, COALESCE(terminated_on, end_date), '[]') WITH &&
) WHERE (status IN ('ACTIVE', 'ENDED', 'TERMINATED'))
```

### `lease_custom_rents`

Another rent for some of a lease's payment periods, such as a season or the second year. Added in migration 0004.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `lease_id` | uuid | yes |  |  |
| `start_date` | date | yes |  | First day of a payment period |
| `end_date` | date | yes |  | Last day of the same or a later payment period |
| `amount` | numeric(18,2) | yes |  | Due **per payment period**, in the lease's currency. Replaces `rent_amount` |

- Two rows of a lease can't cover the same day.
- The API checks that they cover whole payment periods, so no amount is ever divided.
- Rows can be added and removed only while the lease is a draft. They are not copied to a renewal.

### `lease_rent_changes`

Another rent, agreed while the lease was active. Added in migration 0005.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `lease_id` | uuid | yes |  |  |
| `sequence` | smallint | yes |  | 1, 2, 3… within the lease. The latest one counts for a period |
| `start_date` | date | yes |  | First day of a payment period |
| `end_date` | date | yes |  | Last day of the same or a later payment period |
| `amount` | numeric(18,2) | yes |  | Due **per payment period**, in the lease's currency |
| `agreed_on` | date | yes |  | When the tenant agreed |
| `note` | text |  |  |  |

- Rows can only be added, and only while the lease is active. They are never changed or deleted.
- The charges it replaces are voided and new ones are added with the next sequence numbers, so what was owed before stays on record.

### `rent_charges`

One amount due for one period of a lease. Created when the lease is activated.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `lease_id` | uuid | yes |  |  |
| `sequence` | smallint | yes |  | 1, 2, 3… within the lease |
| `period_start` | date | yes |  |  |
| `period_end` | date | yes |  |  |
| `due_date` | date | yes |  | First day of the period |
| `amount` | numeric(18,2) | yes |  |  |
| `currency` | text | yes |  | Same as the lease |
| `voided_at` | timestamptz |  |  |  |
| `void_reason` | text |  |  |  |

- `lease_id, sequence` is unique.
- A period of a lease has at most one charge that isn't voided.
- The API can change only the two void columns.
- **Indexes:** `organization_id, due_date`, without voided charges.

### `payments`

Money received. One payment is one receipt.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `tenant_id` | uuid | yes |  |  |
| `lease_id` | uuid | yes |  | The lease printed on the receipt. The database checks that it belongs to the tenant |
| `amount` | numeric(18,2) | yes |  | What was actually received |
| `currency` | text | yes |  | `USD`, `LBP` |
| `method` | text | yes |  | `CASH`, `BANK_TRANSFER`, `MONEY_TRANSFER`, `CHEQUE` |
| `received_on` | date | yes |  |  |
| `exchange_rate` | numeric(18,4) |  |  | LBP per 1 USD. Required for every LBP payment |
| `reference` | text |  |  | Cheque or transfer number |
| `receipt_number` | integer | yes |  | No gaps |
| `receipt_snapshot` | jsonb | yes |  | `receipt`: everything printed on it, with the template version, so a reprint is identical. `sent`: the request, to recognize the same payment sent again |
| `idempotency_key` | uuid | yes |  | Stops a retry from recording a payment twice |
| `voided_at` | timestamptz |  |  |  |
| `void_reason` | text |  |  |  |

- `receipt_number` and `idempotency_key` are unique per organization.
- The API can change only the two void columns. A voided payment keeps its number.
- **Indexes:** `organization_id, received_on`; `tenant_id`; `lease_id`.

### `payment_allocations`

Which payment paid which charge. Insert-only.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `payment_id` | uuid | yes |  |  |
| `rent_charge_id` | uuid | yes |  |  |
| `amount_in_charge_currency` | numeric(18,2) | yes |  |  |
| `amount_in_payment_currency` | numeric(18,2) | yes |  |  |
| `exchange_rate` | numeric(18,4) |  |  | Filled in only when the currencies differ |

- Checked on insert by the `check_allocation` trigger (section 6).
- **Indexes:** `payment_id`; `rent_charge_id`.

### `expenses`

A cost for one property or for a whole building.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `property_id` | uuid |  |  |  |
| `building` | text |  |  | Building name, when the cost is for the whole building |
| `category` | text | yes |  | `BUILDING_MAINTENANCE`, `GENERATOR`, `WATER`, `MUNICIPAL_TAX`, `REPAIR`, `OTHER` |
| `borne_by` | text | yes |  | `LANDLORD`, `TENANT`. Recorded only, never billed |
| `amount` | numeric(18,2) | yes |  |  |
| `currency` | text | yes |  | `USD`, `LBP` |
| `exchange_rate` | numeric(18,4) |  |  | Required for every LBP expense |
| `incurred_on` | date | yes |  |  |
| `vendor` | text |  |  |  |
| `description` | text |  |  |  |
| `voided_at` | timestamptz |  |  |  |
| `void_reason` | text |  |  |  |

- Either a property or a building, not both. A building cost is not split across units.
- **Indexes:** `organization_id, incurred_on`; `property_id`.

### `utility_accounts`

What a place costs now: one amount per bill, without history. A new amount replaces the old one, and the audit log keeps both. Added in migration 0009. How it relates to `expenses` is to be decided before phase 5e.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `property_id` | uuid |  |  | Empty for a place added by hand |
| `name` | text |  |  | Only for a place added by hand. It exists nowhere else: no leases, not in the occupancy |
| `water_amount`, `water_currency` | numeric(18,2), text |  |  | Empty means there is no such bill |
| `electricity_amount`, `electricity_currency` | numeric(18,2), text |  |  | The same |
| `tax_amount`, `tax_currency` | numeric(18,2), text |  |  | The same |
| `maintenance_amount`, `maintenance_currency` | numeric(18,2), text |  |  | The same |

- Exactly one of `property_id` and `name` is filled in, and a property has one row at most.
- The `add_utility_account` trigger on `properties` adds the row, so every property has one however it was created.
- **Indexes:** `organization_id`; `property_id` (unique).

### `exchange_rates`

The organization's own rates. Insert-only: a correction is a new row.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `rate` | numeric(18,4) | yes |  | LBP per 1 USD |
| `effective_date` | date | yes |  |  |
| `set_by_user_id` | uuid | yes |  |  |

- Current rate = latest `effective_date` up to today in Beirut, then the latest `created_at`.
- **Indexes:** `organization_id, effective_date DESC, created_at DESC`.

### `tickets`

A maintenance request, opened by a tenant or a landlord.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `property_id` | uuid | yes |  |  |
| `lease_id` | uuid |  |  | Empty when no tenant is involved |
| `tenant_id` | uuid |  |  |  |
| `opened_by_user_id` | uuid | yes |  |  |
| `category` | text | yes |  | `PLUMBING`, `ELECTRICAL`, `ELEVATOR`, `GENERATOR`, `OTHER` |
| `title` | text | yes |  |  |
| `description` | text |  |  |  |
| `status` | text | yes | `OPEN` | `OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED` |
| `resolved_at` | timestamptz |  |  | Filled in from `RESOLVED` on |
| `closed_at` | timestamptz |  |  | Filled in when `CLOSED` |

- Lease and tenant are both filled in or both empty, and must match the property.
- Tenants see only tickets that carry their own tenant profile.
- **Indexes:** `organization_id, status`; `property_id`; `tenant_id`.

### `ticket_comments`

The conversation on a ticket. Insert-only, visible to both sides.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `ticket_id` | uuid | yes |  |  |
| `author_user_id` | uuid | yes |  |  |
| `author_role` | text | yes |  | `LANDLORD`, `TENANT`. Lets the portal show the organization's name, since tenants can't read landlord accounts |
| `body` | text | yes |  |  |

- **Indexes:** `ticket_id, created_at`.

### `documents`

One row per file. The files themselves are in one private Supabase Storage bucket, `documents`, created by `pnpm db:migrate`.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `type` | text | yes |  | See the table below |
| `status` | text | yes | `PENDING` | `PENDING` (uploading), `AVAILABLE` (checked), `REJECTED` |
| `property_id` | uuid |  |  |  |
| `tenant_id` | uuid |  |  |  |
| `lease_id` | uuid |  |  |  |
| `payment_id` | uuid |  |  |  |
| `expense_id` | uuid |  |  |  |
| `ticket_id` | uuid |  |  |  |
| `storage_path` | text | yes |  | Unique, never logged |
| `file_name` | text | yes |  | Shown to the user |
| `mime_type` | text |  |  | PDF, JPEG, PNG or WebP |
| `size_bytes` | integer |  |  | Up to 20 MB |
| `sha256` | text |  |  |  |
| `uploaded_by_user_id` | uuid | yes |  |  |

- The file's type, size and hash must be filled in before it becomes `AVAILABLE`.
- Receipts and generated contracts can't be deleted.
- **Indexes:** One index per parent column.

| Type | Belongs to |
|---|---|
| `TITLE_DEED`, `PROPERTY_PHOTO`, `PROPERTY_MAP` (added in migration 0008) | Property |
| `ID_CARD`, `PASSPORT` | Tenant |
| `LEASE_CONTRACT` (generated) | Lease |
| `SIGNED_LEASE` | Lease, or nothing yet while AI reads it |
| `RECEIPT` (generated) | Payment |
| `INVOICE` | Expense, or nothing yet while AI reads it |
| `TICKET_PHOTO` | Ticket |
| `OTHER` | Any one of them |

### `document_readings`

One AI reading of a bill or signed lease.

| Column | Type | Required | Default | Notes |
|---|---|---|---|---|
| `document_id` | uuid |  |  | Emptied if the document is deleted, so usage still counts |
| `kind` | text | yes |  | `EXPENSE_BILL`, `SIGNED_LEASE` |
| `status` | text | yes | `PROCESSING` | `PROCESSING`, `READY`, `CONFIRMED`, `DISCARDED`, `FAILED` |
| `extracted` | jsonb |  |  | Exists only while `READY` |
| `changed_fields` | text[] |  |  | Names of the fields the landlord corrected, not their values |
| `failure_code` | text |  |  | Only when `FAILED` |
| `model` | text | yes |  |  |
| `prompt_version` | text | yes |  |  |
| `input_tokens` | integer |  |  |  |
| `output_tokens` | integer |  |  |  |
| `requested_by_user_id` | uuid | yes |  |  |
| `confirmed_by_user_id` | uuid |  |  | Only when `CONFIRMED` |

- Confirming, discarding or failing must erase `extracted`; the database refuses otherwise.
- Only one reading at a time per document.
- **Indexes:** `organization_id, created_at`; `document_id`.

## 5. Views

Both follow the row-level security of whoever is asking.

| View | Gives |
|---|---|
| `rent_charge_balances` | For each charge that isn't voided: `paid_amount`, `outstanding_amount`, `payment_status` (`UNPAID`, `PARTIAL`, `PAID`), `is_overdue` |
| `payment_balances` | For each payment that isn't voided: `allocated_amount`, `credit_amount` |

- An allocation counts only while neither its payment nor its charge is voided. Voiding a charge therefore turns the money into credit, and voiding a payment makes its charges unpaid again.
- Overdue means that something is still unpaid and the due date is before today in Beirut.

## 6. Payments and currencies

**Recording a payment** is one transaction:

1. Read the next receipt number from `organizations` and lock that row, so payments in one organization are recorded one after the other. If the idempotency key was already used, stop here and return that payment.
2. Lock the lease, or the leases of the chosen charges, so their rent can't change meanwhile. Using credit and voiding take the same locks in the same order.
3. Work out the allocations in the API, with `Decimal`: the lease's unpaid charges, oldest first, or those the landlord chose.
4. Save the next number, the payment and its receipt snapshot, then the allocations.

If any step fails, everything is undone and the number is reused.

**Conversion**

- USD = LBP ÷ rate, rounded half up to the cent. LBP = USD × rate, rounded half up to the lira.
- When a charge is paid in full, its amount is exact and the payment side is calculated. When the payment runs out first, the payment side is exact and the charge side is calculated.
- The rate is suggested from the current one. The landlord can change it to the rate agreed with the tenant.
- Credit used later keeps the rate of the original payment.

**Example:** LBP 100,000,000 received at 89,500, with rent of $500 a month.

| Charge | USD | LBP |
|---|---|---|
| January, paid in full | 500.00 | 44,750,000 |
| February, paid in full | 500.00 | 44,750,000 |
| March, partly paid | 117.32 | 10,500,000 |
| **Total** | **1,117.32** | **100,000,000** |

**The `check_allocation` trigger** is a last barrier in case the API has a bug. It refuses an allocation if:

- the payment or charge is voided, or they belong to different tenants;
- the total would exceed the payment or the charge;
- the currencies are the same but the two amounts differ, or a rate is given;
- the currencies differ and the rate is missing, or the amounts disagree with the rate by more than one cent.

Allocations may cover any of the same tenant's leases, so credit from an old lease can pay for its renewal.

## 7. Lease lifecycle

```
DRAFT ──activate──> ACTIVE ──end────────> ENDED
  │                   ├─────terminate───> TERMINATED
  └──cancel──────> CANCELLED <──cancel────┘  (only without a valid payment)
```

| Step | What happens |
|---|---|
| Activate | Creates the rent charges, from a chosen date if the lease started before the landlord used the app. Fails if the dates overlap another lease on that property |
| Renew | Creates a new lease linked by `previous_lease_id`. The old one becomes `ENDED` when the new one starts, and `ended_by_renewal` records why |
| Change the rent | For later, unpaid periods of an active lease, once the tenant agreed. Replaces their charges |
| End | At or after the agreed end. The app never does this by itself unless a renewal has started |
| Terminate | Before the agreed end. Voids charges for periods that start after `terminated_on`; the current period stays due in full |
| Cancel | For a lease entered by mistake, or one that never took effect. Voids all charges. Refused while the lease has a valid payment or an active renewal |

**Charge dates** are always counted from the lease start. A monthly lease starting on 31 August 2027 is due on 31/08, 30/09, 31/10, 30/11, 31/12, 31/01, 29/02 and 31/03.

| Frequency | Months per period | Charges in a one-year lease |
|---|---|---|
| `MONTHLY` | 1 | 12 |
| `QUARTERLY` | 3 | 4 |
| `SEMI_ANNUAL` | 6 | 2 |
| `ANNUAL` | 12 | 1 |

**Protected end date**

- Set to start + 3 years − 1 day, for example 01/01/2026 to 31/12/2028.
- A renewal that starts inside the protected period keeps the original date. A later one starts a new period. **A lawyer must confirm this.**
- It currently applies to offices and shops too, which is also a question for the lawyer.

**Property status:** `RENTED` while an active lease has started, including one past its agreed end that nobody has closed. Otherwise it is `VACANT`, unless the landlord set `UNDER_RENOVATION`. It is updated with each lease change and once a day.

**The daily job** (`pnpm jobs:daily`) runs shortly after midnight in Beirut. It ends leases whose renewal has started, updates the property status, and deletes uploads that were not finished within a day. Running it twice changes nothing.

**Checked by the API, not the database**

- Only drafts can be edited.
- A property can't go to a new tenant while an earlier lease is past its end but still `ACTIVE`. The overlap rule alone doesn't catch this.
- `final_period_amount` is required when the dates don't fit a whole number of periods.

## 8. Access and row-level security

The API connects as `app_api`, which can't bypass row-level security. Every table has it enabled, so a query without a signed-in user returns nothing. Each transaction starts with:

```sql
SELECT set_config('app.user_id', :user_id, true),
       set_config('app.organization_id', :organization_id, true),
       set_config('app.role', :role, true);
```

Policies read these through `app.ctx_user_id()`, `app.ctx_organization_id()` and `app.ctx_role()`. The landlord condition, called **own** below, is:

```sql
(SELECT app.ctx_role()) = 'LANDLORD'
AND organization_id = (SELECT app.ctx_organization_id())
```

"—" means no access.

| Table | Landlord | Tenant |
|---|---|---|
| `organizations` | Read and update own | Read those they rent from |
| `users` | Read own organization's users; update self | Read and update self |
| `properties` | Read, add, update, delete own | Read those on their leases |
| `tenants` | Read, add, update, delete own | Read own profiles |
| `tenant_invitations` | Read, add, update own | — |
| `leases` | Read, add, update own | Read own, except `DRAFT` and `CANCELLED` |
| `lease_custom_rents` | Read own; add and delete those of a draft | Read those of the leases they can see |
| `lease_rent_changes` | Read own; add to an active lease | Read those of the leases they can see |
| `rent_charges` | Read, add, void own | Read those of visible leases |
| `payments` | Read, add, void own | Read own |
| `payment_allocations` | Read, add own | Read those of own payments |
| `expenses` | Read, add, update own until voided | — |
| `utility_accounts` | Read, add, update own; delete those added by hand | — |
| `exchange_rates` | Read, add own | — |
| `tickets` | Read, add, update own | Read own; add on an active lease |
| `ticket_comments` | Read, add own | Read and add on own tickets |
| `documents` | Read, add, update own; delete all but receipts and generated contracts | Read own contracts, receipts and ticket photos; upload ticket photos |
| `document_readings` | Read, add, update own | — |
| `audit_logs` | Add only | Add only, as themselves |

**Admins** can read `organizations` and their own user row, and add audit logs. They can't see properties, tenants, leases, payments or documents.

**Column limits:** nobody can change their own role, organization or status through the API's database role. On `organizations`, `status` and `ai_monthly_reading_limit` are also closed. The API can't delete leases or financial records.

Row-level security hides rows, not columns. The portal endpoints must leave out landlord-only fields such as `properties.notes`, `leases.notes`, `owner_phone` and `next_receipt_number`. Phase 2 lists the exact fields.

**Functions with higher rights**

| Function | Does | Refuses |
|---|---|---|
| `create_organization` | Creates an organization and its first landlord | Anyone who already has an account |
| `accept_invitation` | Links the login to the tenant profile and uses up the invitation | Expired, used or revoked links; landlord and admin accounts |
| `set_organization_status` | Suspends or reactivates an organization | Anyone who isn't an active admin in `users`, whatever the session claims |

The first admin is created by hand on the database. **Scheduled jobs** list the organizations as an admin, then work through them one at a time with that organization's own context.

## 9. What was tested

The tests ran on a throwaway container with Supabase's Postgres 17.11 image. The `btree_gist` extension needed for the overlap rule is available there. Creating the `app_api` role and signing in through the hosted connection pooler also work on the real Supabase project (`pnpm online check`, 28 December 2026).

| Area | Checked |
|---|---|
| Leases | Overlaps, renewals, pre-1992 dates, seasonal rules, contract languages |
| Money | LBP to USD conversion, partial payment, overpayment, wrong arithmetic, voiding, amounts that can't be edited |
| Isolation | Organization B sees no rows of organization A in any table it can read, and can't write to A |
| Tenant | Sees only own data; can't record payments, close tickets or see ID documents |
| Simultaneous payments | 30 payments of $100 at once against one $500 charge: 5 accepted, 25 refused, receipt numbers consecutive |

The API's own tests now cover the rules in sections 6 and 7, including 20 payments recorded at once.

## 10. Cazas

26 values: 25 districts plus Beirut, which is a governorate without districts. The Arabic names come from Arabic Wikipedia, except Minieh-Danniyeh, which it lists only as الضنية. The French spellings are the common ones. Have a native reader check both before launch.

| Governorate | Code | Arabic | French | English |
|---|---|---|---|---|
| Beirut | `BEIRUT` | بيروت | Beyrouth | Beirut |
| Mount Lebanon | `BAABDA` | بعبدا | Baabda | Baabda |
| | `ALEY` | عاليه | Aley | Aley |
| | `CHOUF` | الشوف | Chouf | Chouf |
| | `METN` | المتن | Metn | Metn |
| Keserwan-Jbeil | `KESERWAN` | كسروان | Kesrouan | Keserwan |
| | `JBEIL` | جبيل | Jbeil | Jbeil (Byblos) |
| North | `TRIPOLI` | طرابلس | Tripoli | Tripoli |
| | `ZGHARTA` | زغرتا | Zghorta | Zgharta |
| | `KOURA` | الكورة | Koura | Koura |
| | `BATROUN` | البترون | Batroun | Batroun |
| | `BSHARRI` | بشري | Bcharré | Bsharri |
| | `MINIEH_DANNIEH` | المنية - الضنية | Minié-Danniyé | Minieh-Danniyeh |
| Akkar | `AKKAR` | عكار | Akkar | Akkar |
| Bekaa | `ZAHLE` | زحلة | Zahlé | Zahle |
| | `WEST_BEKAA` | البقاع الغربي | Békaa-Ouest | West Bekaa |
| | `RACHAYA` | راشيا | Rachaya | Rashaya |
| Baalbek-Hermel | `BAALBEK` | بعلبك | Baalbek | Baalbek |
| | `HERMEL` | الهرمل | Hermel | Hermel |
| South | `SIDON` | صيدا | Saïda | Sidon |
| | `TYRE` | صور | Tyr | Tyre |
| | `JEZZINE` | جزين | Jezzine | Jezzine |
| Nabatieh | `NABATIEH` | النبطية | Nabatiyé | Nabatieh |
| | `BINT_JBEIL` | بنت جبيل | Bint Jbeil | Bint Jbeil |
| | `MARJAYOUN` | مرجعيون | Marjayoun | Marjayoun |
| | `HASBAYA` | حاصبيا | Hasbaya | Hasbaya |

## 11. Defaults kept at approval

| Question | Decision |
|---|---|
| Can a lease have several tenants, such as a couple or flatmates? | No, one main tenant per lease |
| If a tenant leaves with credit, should the refund be recorded? | No, the credit stays visible but the refund happens outside the app |

The legal questions are in section 11 of the plan. Two affect this schema: whether the three-year minimum covers offices and shops, and what a renewal does to the protected period.
