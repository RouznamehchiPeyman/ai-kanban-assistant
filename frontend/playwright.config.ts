import { defineConfig, devices } from "@playwright/test";

const baseURL = "http://127.0.0.1:8001";
const composeArgs = "-p kanban-playwright -f ../compose.yaml";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  expect: {
    timeout: 10_000,
  },
  use: {
    baseURL,
    channel: "chrome",
    trace: "retain-on-failure",
  },
  webServer: {
    command: `docker compose ${composeArgs} up --build --force-recreate`,
    url: baseURL,
    reuseExistingServer: false,
    timeout: 180_000,
    env: {
      KANBAN_DATABASE_PATH: "/tmp/kanban-playwright.sqlite3",
      KANBAN_DATA_DIR: "./backend/test-data",
      KANBAN_PORT: "8001",
    },
  },
  globalTeardown: "./playwright.global-teardown.ts",
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
