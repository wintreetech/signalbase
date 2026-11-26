import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 60000,
  webServer: process.env.SIGNALBASE_TEST_WEB ? undefined : [
    { command: "node tests/start-backend.mjs", url: "http://127.0.0.1:8001/api/v1/health", timeout: 60000 },
    { command: "npm run dev -- --port 3001", url: "http://localhost:3001", timeout: 90000,
      env: { NEXT_PUBLIC_API_BASE_URL: "http://localhost:8001/api/v1", NEXT_TELEMETRY_DISABLED: "1" } },
  ],
  use: {
    actionTimeout: 15000,
    baseURL: process.env.SIGNALBASE_TEST_WEB || "http://localhost:3001",
    launchOptions: process.env.SIGNALBASE_BROWSER_PATH ? { executablePath: process.env.SIGNALBASE_BROWSER_PATH } : undefined,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
});
