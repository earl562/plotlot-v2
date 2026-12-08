import { runIsolatedVerification } from "./run-isolated-verification.mjs"

runIsolatedVerification(
  new URL("../packages/data/verification/local-runner.test.mjs", import.meta.url),
)
