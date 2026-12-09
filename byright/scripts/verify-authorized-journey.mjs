import { runIsolatedVerification } from "./run-isolated-verification.mjs"

runIsolatedVerification(
  new URL("../packages/data/verification/authorized-journey.mjs", import.meta.url),
)
