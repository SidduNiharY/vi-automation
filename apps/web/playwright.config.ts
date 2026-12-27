import { defineConfig, devices } from "@playwright/test";

const BASE_URL = process.env.VI_E2E_BASE_URL ?? "http://127.0.0.1:18300";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: process.env.VI_E2E_SKIP_WEBSERVER
    ? undefined
    : {
        command: "npm run start",
        url: "http://127.0.0.1:18300/api/health",
        reuseExistingServer: !process.env.CI,
        timeout: 60_000,
        env: {
          VI_OWNER_LOGIN: "owner@tailnet.example",
          VI_DEV_ALLOW_LOCAL_AUTH: "false",
          VI_MAC_API_TOKEN: "e2e-mac-service-token-0123456789abcdef",
          VI_WEB_SERVICE_TOKEN: "e2e-web-bff-token-0123456789abcdef",
          VI_BFF_STANDALONE_FALLBACK: "true",
        },
      },
});
