import { runIsolatedVerification } from "./run-isolated-verification.mjs"

runIsolatedVerification(new URL("../packages/data/verification/host-engine.mjs", import.meta.url))
