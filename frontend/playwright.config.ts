import { defineConfig } from "@playwright/test";
export default defineConfig({ testDir: "e2e", timeout: 90_000, workers: 1, use: { actionTimeout: 10_000, baseURL: "http://localhost:3900", viewport: { width: 1360, height: 900 } } });
