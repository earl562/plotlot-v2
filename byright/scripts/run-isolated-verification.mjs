import { spawn } from "node:child_process"
import { fileURLToPath } from "node:url"

// Fixed entry supplied by the calling launcher, not by environment, argv or a request.
export function runIsolatedVerification(entry, { verifyPinnedGis = false } = {}) {
  if (process.argv.length !== 2) throw new TypeError("Verification accepts no arguments")
  const child = spawn(process.execPath, [fileURLToPath(entry)], {
    stdio: "inherit",
    env: {
      PATH: process.env.PATH,
      HOME: process.env.HOME,
      CI: "true",
      BYRIGHT_ENABLE_NETWORK: "false",
      BYRIGHT_ENABLE_LIVE_SOURCE_SMOKE: "false",
      BYRIGHT_ENABLE_LIVE_WEB_SEARCH: "false",
      ...(verifyPinnedGis ? { BYRIGHT_VERIFY_PINNED_GIS: "1" } : {}),
    },
  })
  for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal))
  child.on("exit", (code) => {
    process.exitCode = code ?? 1
  })
}
