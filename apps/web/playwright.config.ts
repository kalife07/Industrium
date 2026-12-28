import { defineConfig, devices } from "@playwright/test";

import type { Options } from "./e2e/fixtures";

const isCI = Boolean(process.env.CI);

/** Needs local Supabase with demo data: pnpm db:up, db:migrate and db:seed. */
export default defineConfig<Options>({
  testDir: "e2e",
  forbidOnly: isCI,
  retries: 0, // a test that passes on the second try is a problem to fix
  reporter: isCI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "arabic-phone", use: { ...devices["Pixel 7"], language: "ar" } },
    { name: "english-desktop", use: { ...devices["Desktop Chrome"], language: "en" } },
  ],
  // Locally, `pnpm dev` is used if it is running.
  webServer: [
    {
      command: "uv run --directory ../api uvicorn app.main:app --port 4000",
      url: "http://127.0.0.1:4000/api/v1/health",
      reuseExistingServer: !isCI,
    },
    {
      command: "pnpm build && pnpm start",
      url: "http://localhost:3000/ar",
      reuseExistingServer: !isCI,
      timeout: 180_000,
    },
  ],
});
