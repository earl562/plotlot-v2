// Do not pass inherited pg settings, customer/provider environment or a caller-selected DSN
// into the verification harness (including transitive pg client defaults).
import { spawn } from "node:child_process"
import { fileURLToPath } from "node:url"

if (process.argv.length !== 2) throw new Error("Storage verification accepts no arguments")
const child = spawn(
  process.execPath,
  [
    fileURLToPath(
      new URL("../packages/data/verification/candidate-storage.test.mjs", import.meta.url),
    ),
  ],
  {
    stdio: "inherit",
    env: {
      PATH: process.env.PATH,
      HOME: process.env.HOME,
      CI: "true",
      BYRIGHT_ENABLE_NETWORK: "false",
      BYRIGHT_ENABLE_LIVE_SOURCE_SMOKE: "false",
      BYRIGHT_ENABLE_LIVE_WEB_SEARCH: "false",
    },
  },
)
// Allow the child to finish bounded operations and its exact-resource cleanup on interruption.
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal))
child.on("exit", (code) => {
  process.exitCode = code ?? 1
})
