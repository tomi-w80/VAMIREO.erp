/// <reference types="vitest" />
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// VERSION und CHANGELOG.md liegen im Wurzelverzeichnis des Repositories (im Container unter /).
// Sie sind die einzige Quelle für Versionsnummer und Versionshistorie (TA-V01, HL-003).
const root = fileURLToPath(new URL("..", import.meta.url));
const version = readFileSync(`${root}/VERSION`, "utf-8").trim();
const changelog = readFileSync(`${root}/CHANGELOG.md`, "utf-8");

// In der Entwicklung leitet Vite /api an das Backend weiter.
const apiTarget = process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __APP_CHANGELOG__: JSON.stringify(changelog),
  },
  server: {
    port: 5173,
    proxy: { "/api": { target: apiTarget, changeOrigin: false } },
    fs: { allow: [root] },
  },
  build: { sourcemap: false },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
  },
});
