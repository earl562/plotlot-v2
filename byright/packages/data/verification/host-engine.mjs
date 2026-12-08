import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { randomBytes } from "node:crypto"
import { fileURLToPath } from "node:url"
import { Pool } from "pg"
import { migrateCandidateScreenStore } from "@byright/data/candidate-screen-store"
import { withOwnedPostgres } from "./owned-postgres.mjs"

const hostRoot = fileURLToPath(new URL("../../../../plotlot/", import.meta.url))
await withOwnedPostgres(async (config) => {
  const password = randomBytes(32).toString("hex")
  const admin = new Pool(config)
  try {
    await migrateCandidateScreenStore(admin)
    await admin.query(
      `CREATE ROLE r8_host_engine LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '${password}' IN ROLE byright_engine`,
    )
  } finally {
    await admin.end()
  }
  const dsn = `postgresql://r8_host_engine:${password}@127.0.0.1:${config.port}/byright_verify`
  const child = spawnSync(
    hostRoot + ".venv/bin/python",
    ["-m", "pytest", "-qs", "tests/security/identity_screen_composition.py"],
    {
      cwd: hostRoot,
      encoding: "utf8",
      timeout: 240000,
      killSignal: "SIGINT",
      maxBuffer: 1024 * 1024,
      env: {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        MLFLOW_TRACKING_URI: "sqlite:///:memory:",
        PLOTLOT_ENVIRONMENT: "test",
        PLOTLOT_BYRIGHT_LOCAL_RUNNER: "1",
        BYRIGHT_ENGINE_DATABASE_URL: dsn,
        BYRIGHT_PBC_PARCEL_LIVE: "0",
      },
    },
  )
  // Upstream diagnostics may include both connection DSNs. Print only bounded pytest statistics.
  const summary = child.stdout
    ?.split("\n")
    .flatMap((line) => line.match(/\b\d+ (?:passed|failed|errors?|skipped)\b/g) ?? [])
    .slice(-8)
  console.log("Host-engine pytest:", summary?.join(", ") || "no pytest summary")
  if (child.status !== 0) {
    const phases = [
      "passed",
      "test failure",
      "interrupted",
      "internal error",
      "usage/collection error",
      "no tests collected",
    ]
    const diagnostics = (child.stdout + "\n" + child.stderr).split("\n").flatMap((line) => {
      const node = /^(?:FAILED|ERROR) (tests\/[a-zA-Z0-9_/.]+\.py(?:::[a-zA-Z0-9_]+)*)/.exec(line)
      const location = /^(tests\/[a-zA-Z0-9_/.]+\.py:[0-9]+):/.exec(line)
      const kind = /^E\s+([A-Za-z_.]+(?:Error|Exception))\b/.exec(line)
      return node?.[1] ?? location?.[1] ?? kind?.[1] ?? []
    })
    console.error(
      "Host-engine pytest failure:",
      phases[child.status] ?? "launch/timeout",
      [...new Set(diagnostics)].slice(-10),
    )
  }
  assert.equal(child.status, 0, "Host-engine Python scenario failed")
  assert(
    summary?.some((s) => /^[1-9]\d* passed$/.test(s)) && !summary.some((s) => /skipped/.test(s)),
    "Host-engine scenario must execute",
  )
})
