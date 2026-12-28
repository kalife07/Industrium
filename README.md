# Industrium

Rental management for Lebanon: properties, leases, rent and maintenance, with a portal for tenants.

- [PLAN.md](PLAN.md): the project plan and its phases
- [docs/database.md](docs/database.md) and [docs/api.md](docs/api.md): the approved designs
- [CLAUDE.md](CLAUDE.md): the rules this code follows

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

## Online

[docs/launch.md](docs/launch.md) explains how the test version is put online. Vercel deploys `main`.

## Before opening a pull request

```bash
pnpm check
pnpm test         # needs pnpm db:up
pnpm db:check     # if you changed the database
pnpm --filter web exec playwright install --only-shell chromium   # once
pnpm test:e2e     # needs the demo data
```

CI runs the same commands. If you change the API, run `pnpm api:types` and commit the result.
