import { defineConfig, devices } from "@playwright/test";

const isCI = !!process.env.CI;
const port = Number(process.env.WEB_PORT ?? 3000);
// In environments with a preinstalled Chromium, point Playwright at it.
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: isCI,
  retries: isCI ? 1 : 0,
  reporter: isCI
    ? [["html", { open: "never" }], ["list"]]
    : [["list"], ["html", { open: "never" }]],
  timeout: 60_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL: `http://localhost:${port}`,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    launchOptions: { executablePath },
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    {
      name: "mobile",
      use: { ...devices["Pixel 7"] },
      testMatch: /(smoke|matches|digest)\.spec\.ts/,
    },
  ],
  webServer: {
    command: process.env.E2E_WEB_COMMAND ?? `pnpm build && pnpm start -p ${port}`,
    url: `http://localhost:${port}/sign-in`,
    reuseExistingServer: !isCI,
    timeout: 240_000,
    env: { BACKEND_URL: process.env.BACKEND_URL ?? "http://localhost:8000" },
  },
});
