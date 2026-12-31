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
| Files | Supabase Storage, one private bucket, reached with httpx2. Pillow checks photos and removes their location (both approved on 28 December 2026) |
| PDF | Playwright for Python (Chromium prints HTML), embedded Arabic font |
| AI | Claude Haiku 5.5 (`claude-haiku-5-5`) through the official `anthropic` Python SDK 2.25 |
| API types | `openapi-typescript` generates TypeScript types from FastAPI's OpenAPI |
| Quality | Ruff, mypy, pytest, Vitest, Playwright end-to-end |
| Local dev | Supabase CLI (Docker) |
| CI | GitHub Actions, gitleaks, pip-audit, Dependabot |

- **TypeScript stays on `~6.0`:** `latest` is 7.1, but typescript-eslint requires `<6.1.0`. `openapi-typescript` declares support for 5.x only, but works on 6.0 (checked in phase 3).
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

**Replaced by [docs/database.md](docs/database.md)**, approved on 27 December 2026. Where they differ, that file is right.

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
| `utility_accounts` | property_id or name, and an amount with its currency for water, electricity, tax and maintenance |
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
| Property type / status | `APARTMENT`, `CHALET`, `OFFICE`, `RETAIL`, `AGRICULTURE`, `INDUSTRIAL`, `RECREATIONAL`, `SPORT`, `RESTAURANT`, `SHOWROOM`, `WAREHOUSE`, `CAR_DEALER`, `CAR_SERVICE`, `DRIVING_SCHOOL`, `VACANT`, `NOT_FOR_RENT` / `VACANT`, `RENTED`, `UNDER_RENOVATION` |
| Lease status | `DRAFT`, `ACTIVE`, `ENDED`, `TERMINATED`, `CANCELLED` |
| Payment frequency | `MONTHLY`, `QUARTERLY`, `SEMI_ANNUAL`, `ANNUAL` |
| Payment method | `CASH`, `BANK_TRANSFER`, `MONEY_TRANSFER`, `CHEQUE` |
| Expense category | `BUILDING_MAINTENANCE`, `GENERATOR`, `WATER`, `MUNICIPAL_TAX`, `REPAIR`, `OTHER` |
| Ticket category | `PLUMBING`, `ELECTRICAL`, `ELEVATOR`, `GENERATOR`, `OTHER` |
| Ticket status | `OPEN`, `IN_PROGRESS`, `RESOLVED`, `CLOSED` |
| Document type | `TITLE_DEED`, `PROPERTY_PHOTO`, `PROPERTY_MAP`, `ID_CARD`, `PASSPORT`, `LEASE_CONTRACT`, `SIGNED_LEASE`, `RECEIPT`, `INVOICE`, `TICKET_PHOTO`, `OTHER` |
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
- Creating a payment is one transaction: lock the receipt number and the lease, allocate to the oldest charges unless told otherwise, then save the payment, its rate and its receipt. Any failure rolls back everything, including the number.
- Paid, partial and overdue are calculated from allocations. Money left over stays as tenant credit.
- Example: a $500 charge paid with LBP 44,750,000 at 89,500 stores 500.00 USD, 44,750,000 LBP and the rate. Later rate changes don't touch it.

**Lease dates**

- `protected_end_date` = start + 3 years − 1 day; empty for seasonal leases.
- A lease that passes its agreed end is **never closed automatically**, because the tenant may still be protected. It is flagged until the landlord renews or ends it.
- Renewing inside the protected period keeps the original protected end date. Renewing after it starts a new one (to confirm with a lawyer).

## 4. API

**Replaced by [docs/api.md](docs/api.md)**, approved on 27 December 2026. Where they differ, that file is right.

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
| Utilities | `GET, POST /utilities` · `GET, PATCH, DELETE /utilities/:id` |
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
  .github/                     # CI workflows, shared setup, Dependabot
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
        jobs/                  # daily: ended leases, property status, unfinished uploads
        scripts/               # migration checks, API role password, setting up the online version
        seed.py
      migrations/              # Alembic, including RLS policies
      tests/
  packages/api-client/         # generated from OpenAPI, never edited by hand
  supabase/                    # local config
  docs/                        # database.md, api.md
```

Feature modules: organizations, properties, tenants, leases, payments, expenses, utilities, exchange_rates, tickets, documents, document_readings, dashboard, portal, admin.

Root commands: `pnpm dev`, `build`, `db:up`, `db:migrate`, `db:check`, `db:seed`, `api:types`, `test`, `test:unit`, `test:db`, `test:e2e`, `check`. They call `uv run` for the Python side.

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

## 8. CI pipeline (GitHub Actions)

Every pull request, and every push to `main`, is checked automatically before the code is trusted. CI runs the same root commands as your computer, so a failure can be reproduced locally.

It is built in **phase 3b**, right after the scaffold, because until then there is no code to check. All later phases go through it.

| Job | What it catches | Starts in |
|---|---|---|
| `check` | Lint, format and type errors in both apps; text missing from `ar`, `fr` or `en`; left/right Tailwind classes; outdated generated API types | 3b |
| `test` | Broken unit tests (pytest, Vitest); a web app that doesn't build | 3b |
| `secrets` | Passwords or keys committed anywhere in the git history (gitleaks) | 3b |
| `database` | Migrations that fail going up, down and up again; models that don't match the migrations; broken lease, money or isolation rules, on a real local Supabase | 4 |
| `e2e` | Broken screens, in Arabic and one left-to-right language (Playwright) | 4 |
| `ci-ok` | Passes only if every other job passed. It is the one check GitHub has to require | 3b |

**`.github/workflows/ci.yml`**, as it looks from phase 4. In 3b, `database` and `e2e` are left out.

```yaml
name: CI
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  check:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v7.0.1
        with: { persist-credentials: false }
      - uses: ./.github/actions/setup
      - run: pnpm check
      - run: pnpm api:types
      - name: Generated API types are up to date
        run: test -z "$(git status --porcelain packages/api-client)"

  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v7.0.1
        with: { persist-credentials: false }
      - uses: ./.github/actions/setup
      - run: pnpm test:unit
      - run: pnpm build

  database:                      # added in phase 4
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v7.0.1
        with: { persist-credentials: false }
      - uses: ./.github/actions/setup
      - run: pnpm db:up
      - run: pnpm db:check
      - run: pnpm test:db

  e2e:                           # added in phase 4
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v7.0.1
        with: { persist-credentials: false }
      - uses: ./.github/actions/setup
      - run: pnpm --filter web exec playwright install --with-deps chromium
      - run: pnpm db:up && pnpm db:migrate && pnpm db:seed
      - run: pnpm test:e2e
      - uses: actions/upload-artifact@v7.0.2
        if: failure()
        with:
          name: playwright-report
          path: apps/web/playwright-report
          retention-days: 7

  secrets:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v7.0.1
        with: { fetch-depth: 0, persist-credentials: false }
      - run: docker run --rm -v "$PWD:/repo" ghcr.io/gitleaks/gitleaks:v8.30.1 git --redact /repo

  ci-ok:                         # the only check GitHub has to require
    if: always()
    needs: [check, test, database, e2e, secrets]
    runs-on: ubuntu-24.04
    timeout-minutes: 2
    steps:
      - name: Every job succeeded
        env:
          RESULTS: ${{ join(needs.*.result, ' ') }}
        run: |
          echo "$RESULTS"
          for r in $RESULTS; do test "$r" = success || exit 1; done
```

**`.github/actions/setup/action.yml`**, shared by the jobs:

```yaml
name: Setup
description: Install Node, pnpm, Python and the locked dependencies
runs:
  using: composite
  steps:
    - uses: pnpm/action-setup@v6.1.1          # version comes from package.json
    - uses: actions/setup-node@v7.2.0
      with: { node-version-file: .nvmrc, cache: pnpm }
    - uses: astral-sh/setup-uv@v10.4.2
      with: { enable-cache: true }
    - run: pnpm install --frozen-lockfile
      shell: bash
    - run: uv sync --locked --directory apps/api
      shell: bash
```

**New root commands:** `pnpm test:unit` (no database), `pnpm test:db` (needs `db:up`), `pnpm db:check` (migrations up, down and up again, then `alembic check`) and `pnpm build`. `pnpm test` runs both test groups.

The `database` and `e2e` jobs also copy the two `.env.example` files, which hold only local values.

**Rules**

- **No real secrets in CI.** Tests use the local Supabase and a fake Claude client, so CI never calls the Anthropic API and costs nothing there. The AI quality test in section 7 is run by hand.
- **Read-only access,** and never the `pull_request_target` trigger, which would expose the repository to code from outside pull requests.
- **Pinned versions.** The real file pins each action to its full commit ID, with the version in a comment.
- **Never skip or retry a failing test to get a green result.** Fix it or remove it openly.
- **Only fictional data,** because failed browser tests upload screenshots, kept for 7 days.

**Dependency updates:** Dependabot opens grouped weekly pull requests for npm, Python and GitHub Actions, with TypeScript held below 6.1 (section 1). A separate `security.yml` runs `pnpm audit` and `pnpm audit:api` (pip-audit) weekly and when a lockfile changes. It is not a required check, so a new advisory never blocks unrelated work.

**Cost:** the repository is private. GitHub Free includes $12 of Actions use a month for private repositories (checked 27 December 2026). A new push cancels the previous run of the same pull request, and every job has a time limit. If usage gets close to the limit, skip the heavy jobs for documentation-only changes.

**Your part on GitHub:** after the first green run, require `ci-ok` and a pull request before merging to `main`. Enforcing this on a private repository may need a paid plan; check in phase 3b. Without it, the rule is a habit rather than a lock.

**Deployment:** Vercel builds `main` by itself and puts it online once `ci-ok` is green, so GitHub holds no key to it. CI doesn't build the API's container image. If a build fails, the previous version stays online.

## 9. Phases

Stop for approval after each one.

| Phase | Deliverable | Done when |
|---|---|---|
| 1. Database | `docs/database.md`: every column, index, constraint and RLS policy, plus the caza list | Approved on 27 December 2026 |
| 2. API | `docs/api.md`: inputs, outputs, error codes and roles | Approved on 27 December 2026 |
| 3a. Scaffold | Monorepo, local Supabase, `.gitignore` | Approved on 28 December 2026 |
| 3b. CI pipeline | `ci.yml` with `check`, `test`, `secrets` and `ci-ok`; `security.yml`; Dependabot (section 8) | Approved on 28 December 2026 |
| 4. First code | Models, first migration, RLS, seed, login, then the dashboard. Adds the `database` and `e2e` CI jobs | Approved on 28 December 2026 |
| 5a. Properties | Includes document upload for title deeds and photos. The list shows a building with several units as one entry, which opens its units | Approved on 28 December 2026 |
| 5b. Tenants | Profiles, ID documents with access logging. A tenant who never had a lease can be deleted; one who has can be archived, which hides them from the list and keeps their leases and receipts | Approved on 28 December 2026 |
| 5c. Leases | Schedules, another rent for some periods, rent changes on an active lease, protected dates, bilingual contract PDF. The daily job, which also deletes uploads that were never finished. An archived tenant is restored before getting a new lease | Approved on 28 December 2026 |
| 5d. Payments | Exchange rates, allocation, receipts, and a settings page for the rate and the agency's details | Approved on 28 December 2026 |
| Launch 1. Private test version | The app online with fictional data only (section 12) | You can sign in and record a payment from your phone |
| 5e. Expenses | Categories, who bears the cost. Before starting, decide how it relates to the Utilities tab, which already holds the current water, electricity, tax and maintenance amounts | CI is green and screens are checked, for this and every step below |
| 5f. Tickets | Landlord side, photos, status flow | |
| 5g. Tenant portal | Invitations, receipts, leases, tickets | A tenant is refused on every landlord endpoint |
| 5h. AI document reading | Bills, then leases | Quality bar in section 7 is met; every form still works with AI off |
| Launch 2. Real launch | The app open to real landlords (section 12) | The checklist in section 12 is complete |

Not in the MVP: online card payments, native apps, accounting exports, pre-1992 leases.

**Tests always kept:** schedules for all four frequencies (month ends, leap years), conversions and rounding, partial and over-payments, protected dates, organization isolation on every module, tenant restrictions, AI failures (with a fake client, so tests cost nothing).

## 10. Main risks

| Risk | Response |
|---|---|
| Wrong receipt or balance | Decimal arithmetic in the API only, rate saved per record, void instead of delete |
| Data leaking between organizations | RLS plus service filters, tested on every module |
| Broken Arabic in PDFs | Build a sample bilingual page at the start of 5c, before the full templates |
| Contract wording | Templates stay marked "draft" until a Lebanese lawyer approves them |
| Pillow has a known weakness without a fix yet (CVE-2026-137940) | It is in an image-arithmetic feature the app never uses, reached through TIFF files, which are refused. The weekly security check stays red until Pillow is updated, on purpose |
| ID copies | Private bucket, short-lived links, every access logged |
| One busy network blocks everyone's sign-in: Supabase limits attempts per IP address, and all of ours come from the web server | The web server passes on each visitor's address with Supabase's secret key, which it uses for sign-in only. `pnpm online sign-in` turns this on and connects the email sender |
| AI misreads an amount | A person confirms every value next to the original document; nothing is saved automatically |

## 11. Open questions

**For you.** The default applies unless you say otherwise.

| Question | Default | Needed by |
|---|---|---|
| Hosting and email sender? | Hosting: Vercel in Frankfurt (you chose it, 28 December 2026), next to a free Supabase project. For the test: Vercel's free Hobby plan, and a Gmail account that sends the emails. Launch 2 needs a paid plan and an own domain. See [docs/launch.md](docs/launch.md) | Launch 1 |
| Should tenants see their three-year protected end date in the portal? | No, until a lawyer confirms how it applies | Phase 5g |
| Do tenants need phone login instead of email? | Email login; the invitation link can be sent by WhatsApp | Phase 5g |

**Decided on 27 December 2026**

- Agencies manage properties for several owners. Each property stores its owner, who is printed as the lessor.
- Costs borne by the tenant (generator, water) are recorded only, not billed.
- Security deposits are not tracked.
- Buildings are a text field, and shared costs are not split across units.
- Each agency has one login. There are no employee accounts.
- A lease has one main tenant (default kept when phase 1 was approved).
- Refunds of tenant credit are not recorded (default kept when phase 1 was approved).

**For a Lebanese lawyer, before launch**

- Does the three-year minimum apply in the same way to offices, shops and the other property types, such as agricultural land, warehouses and restaurants?
- Does renewing a one-year lease continue the original three years or start a new period?
- Can a lease fix higher rents for later periods inside the three protected years, if the tenant signs it?
- When can a tenant leave early, and with what notice?
- Must a rent receipt contain particular details, or carry a fiscal stamp?
- Stamp duty and municipal registration: rates, deadlines, and who pays?
- Can a landlord refuse LBP for rent set in USD, and which rate applies?
- What does Law 81/2018 require for storing ID and passport copies?
- Does it allow sending bills, leases or IDs to an AI provider abroad, and is the tenant's consent needed?

## 12. Launch

Until Launch 1, everything runs on your computer and nothing is online.

**Launch 1: private test version, after phase 5d.** Fictional data only. The steps are in [docs/launch.md](docs/launch.md).

| Step | Who |
|---|---|
| Create the Supabase project in Frankfurt or Paris and choose its database password | You |
| Choose where the web app and the API run, in or near the same region | You chose Vercel |
| Put the keys and passwords in the hosting settings, never in the chat or in git | You, from a list I prepare |
| Create the tables with `pnpm online migrate`, never by hand in Supabase's SQL editor | You run it, I prepare it |
| Create the private file storage and copy the sign-in settings and email texts | You run it, I prepare it |
| Connect an email sender, for confirmation and password emails | You create the account, I connect it |
| Pass on each visitor's own address at sign-in, so Supabase's limits apply per person | Me |
| Deploy from `main` once `ci-ok` is green | Me |

Tried online on 28 December 2026: the `app_api` role through the connection pooler, file storage, sign-up with its email, visitor addresses, and recording a payment with its receipt from a phone. `pnpm online check` repeats the technical part.

**Launch 2: real launch, after phase 5h.** Real people's data goes in only when all of this is done:

- A lawyer has answered the questions in section 11 and approved the contract templates.
- Real accounts use a new Supabase project, so no test data is mixed in.
- Backups run every day, including uploaded files, and restoring one has been tried.
- A security check of the whole app is done, and what it found is fixed.
- Someone is told when the app is down or returns errors.
- A native reader has checked the Arabic and French texts.
- The app is on a paid Vercel plan. Its free plan doesn't allow commercial use.
- Emails come from an address on our own domain, through an email service instead of Gmail.
- Vercel's Services, containers and schedules, in beta in December 2026, have been checked again.
- The API has at least 1 GB of memory (Vercel gives 2 GB), so two large scans at the same time can't stop it.
- The API's container image gets regular security updates.
