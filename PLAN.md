# Industrium: project plan

Rental management SaaS for Lebanon. Landlords and property managers run properties, leases, rent and building expenses; tenants get a portal for receipts, leases and maintenance requests.

Approved on 27 December 2026. Working rules are in [CLAUDE.md](CLAUDE.md). Once approved, `docs/database.md` and `docs/api.md` replace sections 3 and 4 as the reference.

## 1. Stack

Versions read from PyPI and npm on 27 December 2026. Pin exact versions when scaffolding.

| Area | Choice |
|---|---|
| Web | Next.js 16.5 (App Router), React 19.3, Tailwind CSS 4.3, next-intl 4.17, Zod for form hints |
| API | Python 3.14, FastAPI 0.169, Pydantic 2.14, managed with uv |
| Data | Supabase Postgres, SQLAlchemy 2.1 (async, asyncpg 0.32), Alembic 1.20 |
| Auth | Supabase Auth, `@supabase/ssr` on the web, PyJWT in the API |
| Files | Supabase Storage, private buckets |
| PDF | Playwright for Python (Chromium prints HTML), embedded Arabic font |
| AI | Claude Haiku 5.5 (`claude-haiku-5-5`) through the official `anthropic` Python SDK 2.25 |
| API types | `openapi-typescript` generates TypeScript types from FastAPI's OpenAPI |
| Quality | Ruff, mypy, pytest, Vitest, Playwright end-to-end |
| Local dev | Supabase CLI (Docker) |

- **TypeScript stays on `~6.0`:** `latest` is 7.1, but typescript-eslint requires `<6.1.0`. `openapi-typescript` declares support for 5.x only, so confirm it works on 6.0 in phase 3.
- **Turborepo is dropped:** with one JavaScript app, plain pnpm scripts are enough.

## 2. Architecture

```
Browser ──> Next.js (session in httpOnly cookies) ──Bearer JWT──> FastAPI ──> Supabase Postgres
   └── signed upload/download URLs ──> Supabase Storage (private) <──┘
```

- **FastAPI is the only way to the data.** Tables live in a Postgres schema named `app`, which is not exposed through Supabase's Data API, with access revoked from `anon` and `authenticated`.
- **Login:** Next.js talks to Supabase Auth from the server only, so tokens never reach browser JavaScript. The API verifies the token against Supabase's public keys.
- **Role and organization come from `app.users`, not the token.** Suspending someone takes effect on the next request.
- **Two barriers between organizations:** services filter on `organization_id`, and row-level security enforces it again. The API connects as a role that cannot bypass RLS. Each transaction sets the user, organization and role with `set_config(..., true)`, so nothing leaks between pooled connections.
- **Connection:** Supabase's session pooler (port 5432). Its transaction mode doesn't support prepared statements.
- **Uploads:** the browser uploads to a quarantine path; the API then checks the real content type and size, strips photo location data, and releases the file.

## 3. Database

Shared by every business table: `id` UUID, `organization_id`, `created_at`, `updated_at`. Money is `NUMERIC(18,2)` plus a currency; rates are `NUMERIC(18,4)`, LBP per 1 USD. Enums are text with a check constraint, which is easier to migrate than native Postgres enums.

| Table | Main columns |
|---|---|
| `organizations` | name, name_ar, phone, address, default_locale, next_receipt_number, ai_reading_enabled (off by default), status |
| `users` | id (= `auth.users.id`), organization_id (landlords only), role, full_name, email, phone, locale, status |
| `properties` | type, status, reference, caza, city, neighborhood, building, floor, area_m2, parking_spaces, has_storage, owner_name, owner_phone, notes |
| `tenants` | user_id (null until the portal is accepted), full_name, full_name_ar, phone, email, nationality, id_document_type, id_document_number, emergency_contact_name, emergency_contact_phone |
| `tenant_invitations` | tenant_id, token_hash, expires_at, accepted_at, revoked_at |
| `leases` | property_id, tenant_id, previous_lease_id, status, signed_on, start_date, end_date, protected_end_date, terminated_on, is_seasonal, rent_amount, currency, payment_frequency, final_period_amount, template_version, language_pair, prevailing_language |
| `rent_charges` | lease_id, sequence, period_start, period_end, due_date, amount, currency, voided_at, void_reason |
| `payments` | tenant_id, lease_id, amount, currency, method, received_on, exchange_rate, reference, receipt_number, receipt_snapshot, idempotency_key, voided_at, void_reason |
| `payment_allocations` | payment_id, rent_charge_id, amount_in_charge_currency, amount_in_payment_currency, exchange_rate |
| `expenses` | property_id, building, category, borne_by, amount, currency, exchange_rate, incurred_on, vendor, description, voided_at, void_reason |
| `exchange_rates` | rate, effective_date, set_by_user_id |
| `tickets` | property_id, lease_id, tenant_id, category, title, description, status, resolved_at, closed_at |
| `ticket_comments` | ticket_id, author_user_id, body |
| `documents` | type, status, storage_path, mime_type, size_bytes, sha256, uploaded_by, and exactly one of property / tenant / lease / payment / expense / ticket |
| `document_readings` | document_id, kind, status, extracted (JSON), changed_fields, failure_code, model, prompt_version, input_tokens, output_tokens, requested_by, confirmed_by |
| `audit_logs` | actor_user_id, action, entity_type, entity_id, changes, request_id (insert-only) |

**Enums**

| Name | Values |
|---|---|
| Role | `ADMIN`, `LANDLORD`, `TENANT` |
| Property type / status | `APARTMENT`, `CHALET`, `OFFICE`, `RETAIL` / `VACANT`, `RENTED`, `UNDER_RENOVATION` |
| Lease status | `DRAFT`, `ACTIVE`, `ENDED`, `TERMINATED`, `CANCELLED` |
| Payment frequency | `MONTHLY`, `QUARTERLY`, `SEMI_ANNUAL`, `ANNUAL` |
| Payment method | `CASH`, `BANK_TRANSFER`, `MONEY_TRANSFER`, `CHEQUE` |
| Expense category | `BUILDING_MAINTENANCE`, `GENERATOR`, `WATER`, `MUNICIPAL_TAX`, `REPAIR`, `OTHER` |
| Ticket category | `PLUMBING`, `ELECTRICAL`, `ELEVATOR`, `GENERATOR`, `OTHER` |
| Ticket status | `OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED` |
| Document type | `TITLE_DEED`, `PROPERTY_PHOTO`, `ID_CARD`, `PASSPORT`, `LEASE_CONTRACT`, `SIGNED_LEASE`, `RECEIPT`, `INVOICE`, `TICKET_PHOTO`, `OTHER` |
| Reading kind / status | `EXPENSE_BILL`, `SIGNED_LEASE` / `PROCESSING`, `READY`, `CONFIRMED`, `DISCARDED`, `FAILED` |

**Rules the database enforces**

- No overlapping leases on one property (needs the `btree_gist` extension; confirm on the Supabase project in phase 1):
  ```sql
  EXCLUDE USING gist (
    property_id WITH =,
    daterange(start_date, COALESCE(terminated_on, end_date), '[]') WITH &&
  ) WHERE (status IN ('ACTIVE', 'ENDED', 'TERMINATED'))
  ```
- Foreign keys include `organization_id`, so a lease cannot point to another organization's property.
- Receipt numbers and idempotency keys are unique per organization.
- `LANDLORD` users must have an organization; `ADMIN` and `TENANT` must not. A renter can therefore have leases with several organizations through their `tenants` profiles.
- The API's database role has no `DELETE` on payments, allocations, charges, expenses or audit logs.

**Rent and payments**

- `rent_amount` is the amount due **per payment period**, so nothing is divided or rounded. The screen also shows the yearly total.
- Activating a lease creates one charge per period, due on the period's first day. Dates are counted from the lease start, so a lease starting on the 31st doesn't drift.
- If a seasonal lease ends mid-period, the landlord enters the last amount. The app never prorates by itself.
- Creating a payment is one transaction: lock the charges, save the payment and its rate, allocate to the oldest charges unless told otherwise, then take the next receipt number. Any failure rolls back everything, including the number.
- Paid, partial and overdue are calculated from allocations. Money left over stays as tenant credit.
- Example: a $500 charge paid with LBP 44,750,000 at 89,500 stores 500.00 USD, 44,750,000 LBP and the rate. Later rate changes don't touch it.

**Lease dates**

- `protected_end_date` = start + 3 years − 1 day; empty for seasonal leases.
- A lease that passes its agreed end is **never closed automatically**, because the tenant may still be protected. It is flagged until the landlord renews or ends it.
- Renewing inside the protected period keeps the original protected end date. Renewing after it starts a new one (to confirm with a lawyer).

## 4. API

Base path `/api/v1`. Lists are paginated, errors carry a stable `code`, and another organization's record returns 404.

**Landlord** (own organization only)

| Area | Endpoints |
|---|---|
| Organization | `POST /organizations` (sign-up) · `GET, PATCH /organizations/current` |
| Dashboard | `GET /dashboard/summary?from=&to=` · `GET /dashboard/income-by-month` · `GET /dashboard/alerts` |
| Properties | `GET, POST /properties` · `GET, PATCH, DELETE /properties/:id` (delete only if never leased) |
| Tenants | `GET, POST /tenants` · `GET, PATCH /tenants/:id` · `POST, DELETE /tenants/:id/invitation` |
| Leases | `GET, POST /leases` · `GET, PATCH /leases/:id` (edit drafts only) · `GET /leases/:id/schedule-preview` · `POST /leases/:id/activate`, `/renew`, `/end`, `/terminate`, `/cancel` · `POST /leases/:id/contract` (PDF) · `GET /leases/:id/rent-charges` |
| Payments | `GET, POST /payments` (`Idempotency-Key` required) · `GET /payments/:id` · `POST /payments/:id/void` · `GET /payments/:id/receipt` |
| Expenses | `GET, POST /expenses` · `GET, PATCH /expenses/:id` · `POST /expenses/:id/void` |
| Exchange rates | `GET, POST /exchange-rates` · `GET /exchange-rates/current` |
| Tickets | `GET, POST /tickets` · `GET /tickets/:id` · `PATCH /tickets/:id/status` · `GET, POST /tickets/:id/comments` |
| Documents | `POST /documents/upload-url` · `POST /documents/:id/complete` · `GET /documents` · `GET /documents/:id/download-url` · `DELETE /documents/:id` |
| Document reading | `POST /document-readings` (returns 202) · `GET /document-readings/:id` · `POST /document-readings/:id/discard` |

**Tenant portal** uses its own prefix, so landlord routes never have to admit the `TENANT` role.

| Area | Endpoints |
|---|---|
| Leases and money | `GET /portal/leases` · `GET /portal/leases/:id/contract` · `GET /portal/rent-charges` · `GET /portal/payments` · `GET /portal/payments/:id/receipt` |
| Tickets | `GET, POST /portal/tickets` · `GET /portal/tickets/:id` · `GET, POST /portal/tickets/:id/comments` · `POST /portal/tickets/:id/photos` |

**Others**

| Who | Endpoints |
|---|---|
| Any signed-in user | `GET, PATCH /me` · `POST /invitations/accept` |
| Admin | `GET /admin/organizations` · `PATCH /admin/organizations/:id/status` (no access to leases or ID documents) |
| Public | `GET /health` |

Login, logout, password reset, email verification and OAuth are handled by Supabase Auth.

## 5. Folder structure

```
Industrium/
  apps/
    web/
      src/app/[locale]/(auth)/ (landlord)/ (tenant)/ (admin)/
      src/components/          # ui/ = primitives; one folder per feature
      src/lib/                 # api client, Supabase server client, formatting
      messages/                # ar.json, fr.json, en.json
      e2e/
    api/
      app/
        main.py
        core/                  # config, database session, auth, errors, pagination
        models/                # SQLAlchemy models and enums
        modules/<feature>/     # router.py, schemas.py, service.py
        money/                 # conversion, rounding, allocation
        pdf/templates/         # receipts/ and leases/v1/, per language
        ai/                    # Claude client, versioned prompts, output schemas
        jobs/                  # daily property status refresh
        seed.py
      migrations/              # Alembic, including RLS policies
      tests/
  packages/api-client/         # generated from OpenAPI, never edited by hand
  supabase/                    # local config
  docs/                        # database.md, api.md
```

Feature modules: organizations, properties, tenants, leases, payments, expenses, exchange_rates, tickets, documents, document_readings, dashboard, portal, admin.

Root commands: `pnpm dev`, `db:up`, `db:migrate`, `db:seed`, `api:types`, `test`, `test:e2e`, `check`. They call `uv run` for the Python side.

## 6. Landlord dashboard

Server-rendered, designed for a phone first. The API computes every figure.

1. **Header:** period selector and today's exchange rate. If no rate is set, a prompt to add one.
2. **KPI cards:** occupancy, collected vs. expected, outstanding and overdue, open tickets.
3. **Chart:** expected vs. collected by month, one currency at a time.
4. **Action lists:** overdue rent by tenant; leases ending within 90 days or already past their end date, with a badge when the tenant is still protected.

| Figure | Definition |
|---|---|
| Occupancy | rented ÷ (all units − units under renovation) |
| Expected | charges due in the period |
| Collected | amounts allocated to those same charges, so it never exceeds expected |
| Outstanding / overdue | unpaid part of charges already due / due before today in Beirut |
| Combined USD | collected uses the rate saved on each payment; outstanding uses today's rate, shown beside it |

Each block has its own loading, empty and error state.

## 7. AI document reading (Claude Haiku 5.5)

The landlord photographs a bill or uploads a scanned lease, and the app fills in the form for them to check. Everything still works by hand if AI is switched off or fails.

| Use | Decision |
|---|---|
| Bills (generator, water, municipality, repairs) into a draft expense | **In the MVP** |
| Existing signed leases into a draft lease, to move a portfolio into the app | **In the MVP** |
| ID cards, passports, title deeds | Not until a lawyer has answered the Law 81/2018 question |
| Balances, receipts, exchange rates, protected dates, contract wording | **Never AI.** These need exact rules and fixed, approved text |

**Flow**

1. The file goes through the normal upload checks (section 2). Accepted: PDF, JPEG, PNG, WebP; up to 20 pages.
2. `POST /document-readings` answers immediately, and the reading runs in the background while the screen polls for it. This suits slow phone connections. Anything still processing after 5 minutes is marked failed.
3. One Haiku 5.5 call reads the file. The API accepts scans and normal PDFs alike, so no separate OCR service is needed.
4. The API checks the result itself: valid currency, positive amount, plausible dates, no pre-1992 lease.
5. The landlord sees the document beside the filled-in form, with missing or doubtful fields highlighted.
6. Saving uses the normal `POST /expenses` or `POST /leases` with a `reading_id`, so AI values pass the same validation as typed ones. Leases are always saved as drafts.

**The call**

```python
response = await client.messages.parse(
    model="claude-haiku-5-5",
    max_tokens=16000,
    output_config={"effort": "low"},   # "medium" for leases
    system=EXPENSE_BILL_PROMPT_V1,
    messages=[{"role": "user", "content": [
        document_or_image_block,       # base64, sent inline
        {"type": "text", "text": "Extract the fields from this bill."},
    ]}],
    output_format=ExpenseBillReading,  # Pydantic model
)
if response.stop_reason != "end_turn":
    raise ReadingFailed(response.stop_reason)
```

- **Every field may be empty,** and the prompt says to leave it empty rather than guess. The currency is filled in only if it is printed on the document.
- **Amounts come back as text** and are converted to `Decimal` by the API. Arabic digits (٠-٩) become 0-9.
- **Text inside a document is data, not instructions.** The model gets no tools and can only return the form fields.
- **Failures** (timeout, refusal, cut-off or invalid output) open the empty form with the document still attached.

**Privacy**

- Off by default per organization. Turning it on explains that documents are sent to Anthropic; each reading is logged.
- Files are sent inline, not through Anthropic's Files API, which keeps them until they are deleted. By default Anthropic deletes API inputs and outputs within 30 days, with exceptions such as legal or policy enforcement.
- Extracted values are erased once the reading is confirmed or discarded, or after 30 days. The API key exists only on the API server.

**Cost:** Haiku 5.5 costs $0.10 per million input tokens and $0.50 per million output tokens for prompts up to 100,000 tokens; the 20-page limit keeps requests under that. My estimate is about $0.001 per bill and under $0.01 for a 10-page lease. A configurable monthly limit per organization prevents surprises.

**Quality:** accuracy on Lebanese bills, especially handwritten Arabic, is unknown until measured. Before launch, test at least 50 real bills and 10 leases, used with permission and kept outside the repository. Proposed bar: amount and currency both right on 95% of bills. If it falls short, raise the effort level first, then decide together whether to use a larger model. After launch, `changed_fields` shows which fields landlords keep correcting.

## 8. Phases

Stop for approval after each one.

| Phase | Deliverable | Done when |
|---|---|---|
| 1. Database | `docs/database.md`: every column, index, constraint and RLS policy, plus the caza list | You approve it |
| 2. API | `docs/api.md`: inputs, outputs, error codes and roles | You approve it |
| 3. Scaffold | Monorepo, local Supabase, CI | `pnpm dev` and `pnpm check` work on a clean clone |
| 4. First code | Models, first migration, RLS, seed, login, then the dashboard | Migration runs up and down; isolation tests pass; dashboard checked in Arabic and English |
| 5a. Properties | Includes document upload for title deeds and photos | Tests pass and screens are checked, for this and every step below |
| 5b. Tenants | Profiles, ID documents with access logging | |
| 5c. Leases | Schedules, protected dates, bilingual contract PDF | Arabic PDF checked by eye |
| 5d. Payments | Exchange rates, allocation, receipts | 20 simultaneous payments give 20 consecutive receipt numbers |
| 5e. Expenses | Categories, who bears the cost | |
| 5f. Tickets | Landlord side, photos, status flow | |
| 5g. Tenant portal | Invitations, receipts, leases, tickets | A tenant is refused on every landlord endpoint |
| 5h. AI document reading | Bills, then leases | Quality bar in section 7 is met; every form still works with AI off |

Not in the MVP: online card payments, native apps, accounting exports, pre-1992 leases.

**Tests always kept:** schedules for all four frequencies (month ends, leap years), conversions and rounding, partial and over-payments, protected dates, organization isolation on every module, tenant restrictions, AI failures (with a fake client, so tests cost nothing).

## 9. Main risks

| Risk | Response |
|---|---|
| Wrong receipt or balance | Decimal arithmetic in the API only, rate saved per record, void instead of delete |
| Data leaking between organizations | RLS plus service filters, tested on every module |
| Broken Arabic in PDFs | Build a sample bilingual page at the start of 5c, before the full templates |
| Contract wording | Templates stay marked "draft" until a Lebanese lawyer approves them |
| ID copies | Private bucket, short-lived links, every access logged |
| AI misreads an amount | A person confirms every value next to the original document; nothing is saved automatically |

## 10. Open questions

**For you.** The default applies unless you say otherwise.

| Question | Default | Needed by |
|---|---|---|
| Hosting? | Supabase in Frankfurt or Paris, API container in the same region | Phase 3 |
| Do tenants need phone login instead of email? | Email login; the invitation link can be sent by WhatsApp | Phase 5g |

**Decided on 27 December 2026**

- Agencies manage properties for several owners. Each property stores its owner, who is printed as the lessor.
- Costs borne by the tenant (generator, water) are recorded only, not billed.
- Security deposits are not tracked.
- Buildings are a text field, and shared costs are not split across units.

**For a Lebanese lawyer, before launch**

- Does the three-year minimum apply to offices and retail in the same way?
- Does renewing a one-year lease continue the original three years or start a new period?
- When can a tenant leave early, and with what notice?
- Stamp duty and municipal registration: rates, deadlines, and who pays?
- Can a landlord refuse LBP for rent set in USD, and which rate applies?
- What does Law 81/2018 require for storing ID and passport copies?
- Does it allow sending bills, leases or IDs to an AI provider abroad, and is the tenant's consent needed?
