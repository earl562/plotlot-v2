import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { randomUUID } from "node:crypto"
import { existsSync, lstatSync, mkdtempSync, readFileSync, realpathSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { supervise } from "./journey-watchdog.mjs"
import { withRestrictedEngine } from "./owned-host-engine.mjs"

const root = fileURLToPath(new URL("../../../../plotlot/", import.meta.url))
const python = join(root, ".venv/bin/python")
await withRestrictedEngine(async (dsn) => {
  const owner = randomUUID()
  const base = { HOME: process.env.HOME, PATH: process.env.PATH }
  const temp = realpathSync(tmpdir())
  const scratch = mkdtempSync(join(temp, "plotlot-authorized-"))
  const created = lstatSync(scratch)
  try {
    await supervise(python, root, {
      ...base,
      PLOTLOT_JOURNEY_OWNER: owner,
      PLOTLOT_JOURNEY_SCRATCH: scratch,
      BYRIGHT_ENGINE_DATABASE_URL: dsn,
      MLFLOW_TRACKING_URI: "sqlite:///:memory:",
      PLOTLOT_ENVIRONMENT: "test",
      ...(process.env.BYRIGHT_VERIFY_PINNED_GIS === "1" ? { BYRIGHT_VERIFY_PINNED_GIS: "1" } : {}),
    })
    assert.equal(
      readFileSync(join(scratch, "verified"), "utf8"),
      owner,
      "Missing full browser verification",
    )
  } finally {
    try {
      // Recheck and recover even if a wedged Python process required SIGKILL.
      const cleanup = spawnSync(
        python,
        [
          "-c",
          "import os; from uuid import UUID; from tests.security.owned_workspace_postgres import recover_owned_postgres; recover_owned_postgres(UUID(os.environ['PLOTLOT_JOURNEY_OWNER']))",
        ],
        {
          cwd: root,
          env: { ...base, PLOTLOT_JOURNEY_OWNER: owner },
          stdio: "inherit",
          timeout: 60_000,
          killSignal: "SIGKILL",
        },
      )
      assert.equal(cleanup.status, 0, "Owned host DB cleanup not verified")
    } finally {
      const target = lstatSync(scratch)
      assert(
        dirname(scratch) === temp &&
          realpathSync(scratch) === scratch &&
          target.isDirectory() &&
          target.dev === created.dev &&
          target.ino === created.ino &&
          target.uid === process.getuid() &&
          (target.mode & 0o077) === 0,
        "Private scratch ownership changed",
      )
      rmSync(scratch, { recursive: true })
      assert(!existsSync(scratch), "Private scratch remains")
    }
  }
})
console.log("Verified cleanup of private scratch, host DB and owned R6 container/volume")
