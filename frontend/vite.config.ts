import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Recall frontend (web + Electron renderer share this build).
// Dev server runs on :5173; backend on :8000 (see SHARED CONTRACT).
// `base: "./"` keeps asset paths relative so the same build loads from
// Electron's file:// origin as well as the web host.
// `envDir: ".."` loads the repo-root .env (the single source of truth the
// backend also reads); only VITE_*-prefixed keys are exposed to client code.
// On Railway the build context is frontend/ with no .env present, so Vite
// falls back to process.env build args — this change is dev-only in effect.
export default defineConfig({
  base: "./",
  envDir: "..",
  plugins: [react()],
  server: {
    port: 5173,
  },
  test: {
    globals: true,
    environment: "node",
    // Tests must not depend on a developer's local repo-root .env (now loaded via envDir
    // above): pin the analytics key empty so the no-op-default path is deterministic. CI has
    // no .env, so this only matters locally — but determinism beats environment-coupling.
    env: { VITE_POSTHOG_KEY: "" },
  },
});
