import { defineConfig } from "@playwright/test";
import { lstatSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, sep } from "node:path";
const port = process.env.PLAYWRIGHT_PORT ?? "3303";
const baseURL = "http://127.0.0.1:" + port;
const owned = process.env.PLOTLOT_JOURNEY_REAL_STACK === "1";
const privateFile = process.env.PLOTLOT_TASK8_TOKEN_FILE;
let isolatedOutput: string | undefined;
if (privateFile) {
  const parent = dirname(privateFile),
    info = lstatSync(parent),
    resolved = realpathSync(parent);
  if (
    !isAbsolute(privateFile) ||
    basename(privateFile) !== "tokens.json" ||
    !info.isDirectory() ||
    (info.mode & 0o077) !== 0 ||
    (process.getuid && info.uid !== process.getuid()) ||
    ![tmpdir(), "/tmp"].some((root) => {
      const r = relative(realpathSync(root), resolved);
      return r && r !== ".." && !r.startsWith(".." + sep) && !isAbsolute(r);
    })
  )
    throw Error("Playwright private output requires a temporary owner-only directory");
  isolatedOutput = join(
    resolved,
    process.env.PLOTLOT_JOURNEY_RECOVERY_SHA ? "recovery-results" : "start-results",
  );
}
if (owned && process.env.PLOTLOT_OWNED_JOURNEY_FRONTEND !== "1")
  throw Error("Real stack requires an explicitly owned loopback frontend");
export default defineConfig({
  testDir: "tests",
  ...(isolatedOutput ? { outputDir: isolatedOutput } : {}),
  testMatch: owned
    ? process.env.PLOTLOT_JOURNEY_RECOVERY_SHA
      ? "authorized-analysis-recovery.spec.ts"
      : "authorized-analysis-owned.spec.ts"
    : "authorized-analysis-journey.spec.ts",
  workers: 1,
  retries: 0,
  // The first real-stack case includes cold Next compilation, admission, write,
  // reload and two session changes. Keep individual assertions/routes bounded.
  timeout: owned && !process.env.PLOTLOT_JOURNEY_RECOVERY_SHA ? 120_000 : 60_000,
  expect: { timeout: 15_000 },
  reporter: "list",
  use: {
    baseURL,
    viewport: { width: 1440, height: 900 },
    trace: "off",
    video: "off",
    screenshot: "off",
  },
  webServer:
    process.env.PLOTLOT_OWNED_JOURNEY_FRONTEND === "1"
      ? undefined
      : {
          command: "node tests/task8-local-auth-webserver.mjs",
          gracefulShutdown:{signal:"SIGTERM",timeout:10_000},
          url: baseURL + "/api/local-auth/session",
          reuseExistingServer: false,
          env: {
            PLAYWRIGHT_PORT: port,
            PLOTLOT_APP_ORIGIN: baseURL,
            PLOTLOT_TASK8_BACKEND_URL: "http://127.0.0.1:58766",
            NEXT_TELEMETRY_DISABLED: "1",
          },
        },
});
