import { runIsolatedVerification } from "./run-isolated-verification.mjs"

runIsolatedVerification(
  new URL("../packages/data/verification/candidate-storage.test.mjs", import.meta.url),
)
