# Launch 1: the private test version

How to put the app online, step by step. It is step "Launch 1" of [PLAN.md](../PLAN.md), section 12. Prices and screens were checked on 28 December 2026.

**Rules until Launch 2**

- Fictional data only: no real tenant, ID, lease or payment.
- Never paste a password or key in a chat, an email, a screenshot or git. They belong in two places: the file `apps/api/.env.online` on your computer, and Vercel's settings.

## What runs where

| Part | Where | Cost a month |
|---|---|---|
| Web app | Vercel, Frankfurt | Vercel Pro: $20, which includes $20 of use |
| API, which only the web app can reach | Vercel, Frankfurt, in a container | Included |
| Daily job, between 01:10 and 01:25 in Beirut | Vercel, Frankfurt | Included |
| Database, sign-in, files | Supabase Free, Frankfurt | $0 |
| Confirmation and password emails | Brevo or Resend, free plan | $0 |

A test with a few people should stay far below the $20 of use. On the free plan Supabase makes no backups, and pauses a project after a week without activity. "Restore" on its site brings it back.

**Vercel Pro or Hobby.** Everything here also runs on the free Hobby plan, but Vercel's terms allow it only for "personal or non-commercial use", and Industrium is meant to be sold. Pro also includes a domain name for the first year, which solves the email question in step 5. The domain then renews at the normal price.

**Good to know**

- Three Vercel features this uses are still in beta: several parts in one project (Services), containers, and schedules. Vercel may still change them, so check again before Launch 2.
- After five minutes without visitors, the API goes to sleep. The next page takes longer to open.
- All settings are in [vercel.json](../vercel.json). The API is an ordinary container image, so it can move to another company later.

## 1. Create the Supabase project

1. On your computer, run this twice and keep both results in a password manager. The first is the **database password**, the second the **API password**.

   ```bash
   openssl rand -hex 24
   ```

2. On [supabase.com](https://supabase.com), create an account and a new project. Region: **Central EU (Frankfurt)**. Database password: the first one. If it offers the Data API, switch it off: the app doesn't use it.

## 2. Fill in your settings file

```bash
cp apps/api/.env.online.example apps/api/.env.online
```

Git ignores this file. Open it and fill in:

| Setting | Where to find it in Supabase |
|---|---|
| `SUPABASE_URL` | The project's address, `https://<project>.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | Project Settings, API Keys. Starts with `sb_publishable_` |
| `SUPABASE_SECRET_KEY` | The same page. Starts with `sb_secret_` |
| `DATABASE_URL` | "Connect" at the top, then "Session pooler", gives the address after the `@`. Use the user `app_api.<project>` and the **API password** |
| `MIGRATION_DATABASE_URL` | The same address, with the user `postgres.<project>` and the **database password** |

Both database addresses start with `postgresql+asyncpg://` and end with `?ssl=require`, as in the example.

## 3. Create the tables and the file storage

```bash
pnpm online migrate
pnpm online check
```

`check` tries everything for real and prints one line for each part, without any password or key. If a line says `FAIL`, stop and send me the lines.

## 4. Put the app online

1. Push the code to `main` and wait until `ci-ok` is green.
2. On [vercel.com](https://vercel.com), create an account with GitHub and choose the plan. Give Vercel access to this repository only.
3. Choose **Add New**, **Project**, then this repository. Leave the root directory as it is: Vercel finds `vercel.json`.
4. Before you press **Deploy**, add these five environment variables. Copy the first four from `.env.online`, one by one, never the whole file:

   | Name | Type |
   |---|---|
   | `SUPABASE_URL` | Config |
   | `SUPABASE_PUBLISHABLE_KEY` | Config |
   | `SUPABASE_SECRET_KEY` | Secret |
   | `DATABASE_URL` | Secret |
   | `PORT`, with the value `4000` | Config |

   Never give Vercel `MIGRATION_DATABASE_URL`: it is the owner of the database.
5. Press **Deploy**. When it is ready, copy the address of the site, such as `https://industrium-….vercel.app`.
6. In the project's settings:
   - **Environment Variables**: "Enable access to System Environment Variables" must be on. The app reads its own address from them.
   - **Build and Deployment**, **Deployment Checks**: add the GitHub check `ci-ok`.

From then on, every change on `main` is built by itself and goes online once `ci-ok` is green. If a build fails, the previous version stays online. Other branches are not put online.

Vercel's guide only promises this waiting for your own domain names, not for the `vercel.app` address. Until we have seen it work, merge to `main` only when `ci-ok` is green.

## 5. Connect the emails

1. Create a free account with an email service, and a key for SMTP:

   | | Brevo | Resend |
   |---|---|---|
   | Without your own domain | Sends to anyone, from an address of Brevo's, so check the spam folder | Sends only to your own address |
   | With your own domain | Yes | Yes, 100 a day, without added branding |
   | Server | `smtp-relay.brevo.com` | `smtp.resend.com` |
   | Login | Shown on its SMTP page | `resend` |

   With Vercel Pro, claim the free domain in Vercel first, then use Resend: it gives you the records to add on the domain's page in Vercel.

   **Without a domain, a Gmail account also works for the test:** server `smtp.gmail.com`, login and sender the Gmail address, and as the password an [app password](https://myaccount.google.com/apppasswords), which needs 2-Step Verification. Prefer a separate Gmail account, because Supabase stores a password to it.

   With Brevo, add your own email as a sender first, and switch off link tracking if it is offered: confirmation links must not pass through another site.
2. In Supabase, open your account's [access tokens](https://supabase.com/dashboard/account/tokens) and create one for this project only, with **Read and write** on **Auth config** and **Project settings**, and the shortest expiry.
3. Run this. It asks for the address of the web app, the email details and the token, and saves none of them on your computer:

   ```bash
   pnpm online sign-in
   ```

4. Delete the access token in Supabase. It can change, and even delete, the project.

This also copies the email texts and password rules, and makes Supabase count sign-in attempts per visitor.

## 6. Try it on your phone

1. Open the address, create an account and confirm it from the email.
2. **Stop at "Let's set up your account"** (if you already filled it in, sign up again with `+demo` before the `@` of your address) and fill the account with fictional data instead, from your computer:

   ```bash
   pnpm online demo
   ```

3. Reload the page on your phone. You should see the agency "Cedar Rentals".
4. Record a payment and open its receipt. Upload a photo of anything that isn't private to a property.
5. Run `pnpm online check` again. "Visitor addresses" must show your phone's address: compare it with a "what is my IP" site opened on the phone.
6. In Supabase, under Authentication, Sign In / Providers, switch off **Allow new users to sign up**. Otherwise anyone who finds the address can create an account.

## Later

- **A phase that changes the tables:** run `pnpm online migrate` before the change reaches `main`. I'll say so each time.
- **A changed password or key:** change it in `.env.online` and in Vercel, then redeploy there. For the API password, run `pnpm online migrate` in between.
- **To stop paying:** delete the project in Vercel and leave the Pro plan. The data stays in Supabase.
