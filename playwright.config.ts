import { defineConfig } from "@playwright/test";

// Grafted from candidate B: a Playwright smoke run that also refreshes docs/screenshots/.
// Uses a system Chrome when CHROME_PATH is set (e.g. CHROME_PATH=/usr/bin/google-chrome),
// otherwise Playwright's own Chromium (npx playwright install chromium).
export default defineConfig({
  testDir: "e2e",
  timeout: 240_000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:4173",
    viewport: { width: 1440, height: 900 },
    launchOptions: {
      executablePath: process.env.CHROME_PATH || undefined,
      args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
  },
  webServer: {
    command: "npm run build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort",
    port: 4173,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
