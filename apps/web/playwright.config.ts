import fs from "node:fs";
import { defineConfig, devices } from "@playwright/test";

const BASE_URL =
  process.env.PLAYWRIGHT_BASE_URL ??
  process.env.VI_E2E_BASE_URL ??
  "https://jarvis.tail3f5210.ts.net:8443";

const IS_LOCAL_TARGET =
  BASE_URL.startsWith("http://127.0.0.1") ||
  BASE_URL.startsWith("http://localhost");

function detectLocalChromeExecutable(): string | undefined {
  if (process.env.PLAYWRIGHT_CHROME_PATH) {
    return process.env.PLAYWRIGHT_CHROME_PATH;
  }
  const candidates = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return undefined;
}

const localChrome = detectLocalChromeExecutable();

const sharedLaunchOptions = localChrome
  ? { executablePath: localChrome }
  : undefined;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  timeout: 45_000,
  reporter: "list",
  use: {
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    trace: "on-first-retry",
    launchOptions: sharedLaunchOptions,
  },
  projects: [
    {
      name: "desktop-chrome",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
        launchOptions: sharedLaunchOptions,
      },
    },
    {
      name: "mobile-chrome",
      use: {
        ...devices["Pixel 5"],
        viewport: { width: 390, height: 844 },
        launchOptions: sharedLaunchOptions,
      },
    },
  ],
  webServer:
    IS_LOCAL_TARGET && !process.env.VI_E2E_SKIP_WEBSERVER
      ? {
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
        }
      : undefined,
});
