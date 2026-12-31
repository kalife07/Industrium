# Industrium

Rental management for Lebanon: properties, tenants, leases and rent, and later maintenance and a tenant portal. In Arabic, French and English.

- [PLAN.md](PLAN.md): the project plan and its phases
- [docs/database.md](docs/database.md) and [docs/api.md](docs/api.md): the approved designs
- [CLAUDE.md](CLAUDE.md): the rules this code follows
- [docs/launch.md](docs/launch.md): how the test version is put online

## Status

A private test version is online, with fictional data only. It must not hold real people's data until everything listed under "Launch 2" in [PLAN.md](PLAN.md), section 12, is done.

| Area | What works |
|---|---|
| Accounts | Sign-up with email confirmation, password reset, one login per agency |
| Dashboard | Occupancy, expected and collected rent by month, overdue rent, leases ending soon |
| Properties | Units grouped by building, photos, maps, title deeds |
| Tenants | Profiles, ID copies with every access logged, archive |
| Leases | Rent schedules, a different rent for some periods, rent changes, renewal, three-year protected dates, contracts as PDF in Arabic with French or English |
| Payments | USD and LBP, dated exchange rates, partial payments, numbered receipts as PDF, voiding with a reason |
| Utilities | The current water, electricity, tax and maintenance amounts of every property, and of places added by hand |

Contract templates are drafts until a Lebanese lawyer has approved them.

Still to come, in this order: expenses, maintenance tickets, the tenant portal, and AI reading of bills and signed leases.

## How it is built

| Folder | Contents |
|---|---|
| `apps/web` | The web app: Next.js, React, Tailwind CSS |
| `apps/api` | The API: Python, FastAPI, SQLAlchemy. It also makes the PDFs and runs the daily job |
| `packages/api-client` | TypeScript types generated from the API. Never edit them by hand |
| `supabase` | Settings for the local database, sign-in and file storage |
| `vercel.json` | What runs online |

The browser talks to the web app, and only the web app talks to the API. Photos and documents go straight to private file storage, through short-lived links. The API calculates every amount.

## Set up

You need Node 24, Docker, and:

- pnpm 12: `npm install -g pnpm@12.31.0`
- uv 0.14: `python3 -m pip install uv`

```bash
pnpm install
uv sync --directory apps/api
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env.local
uv run --directory apps/api playwright install --only-shell chromium   # prints the PDFs
pnpm db:up        # the first run downloads the Supabase images
pnpm db:migrate
pnpm db:seed      # demo data; it prints the demo login
pnpm dev
```

The web app runs on http://localhost:3000, and the API documentation on http://localhost:4000/api/docs. Emails sent locally, such as sign-up confirmations, arrive at http://localhost:54324.

Running `pnpm db:seed` again replaces everything in the demo organization. Other accounts are left alone.

`pnpm jobs:daily` runs the daily job by hand: it ends renewed leases, updates property statuses and deletes unfinished uploads. `pnpm db:down` stops the local database and keeps its data.

## Online

Vercel runs the web app, the API and the daily job in Frankfurt, next to a Supabase project. It deploys only `main`, so merge once `ci-ok` is green.

These commands act on the online project. They read `apps/api/.env.online`, which git ignores:

```bash
pnpm online migrate   # before a change to the tables reaches main
pnpm online check     # tests each part and prints no passwords or keys
pnpm online sign-in   # copies the sign-in settings and email texts
pnpm online demo      # fills a new account with fictional data
```

[docs/launch.md](docs/launch.md) has the full steps.

## Before opening a pull request

```bash
pnpm check
pnpm test         # needs pnpm db:up
pnpm db:check     # if you changed the database
pnpm --filter web exec playwright install --only-shell chromium   # once
pnpm test:e2e     # needs the demo data
```

CI runs the same commands, and also searches the git history for secrets. `ci-ok` is green when every job has passed.

If you change the API, run `pnpm api:types` and commit the result. New interface text goes into all three files in `apps/web/messages`.
