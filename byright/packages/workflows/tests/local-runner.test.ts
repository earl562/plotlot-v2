import { spawnSync } from "node:child_process"
import { fileURLToPath } from "node:url"
import { expect, it } from "vitest"
import { command } from "./synthetic-opportunity.js"

const entry = fileURLToPath(new URL("../dist/local-runner.js", import.meta.url))
const scope = {
  tenantId: "tenant_test",
  workspaceId: "workspace_test",
  analysisId: "analysis_test",
  runId: "run_test",
}
const read = { version: "ByRightLocalInvocationV1", op: "read", scope, revision: 1 }
const append = {
  ...scope,
  hostRunId: command.host.host_run_id,
  actorId: command.actor.actor_id,
  idempotencyKey: command.host.idempotency_key,
  expectedRevision: 0,
}
const execute = {
  version: read.version,
  op: "execute",
  append,
  command: { ...command, requested_fact_families: ["property-identity"] },
}
function invoke(input: string | Buffer, args: string[] = []) {
  const result = spawnSync(process.execPath, [entry, ...args], {
    input,
    encoding: "utf8",
    env: {},
    timeout: 5000,
  })
  expect(result.status).toBe(0)
  expect(result.stderr).toBe("")
  return JSON.parse(result.stdout)
}

it("validates one bounded UTF-8 invocation before using any server configuration", () => {
  const [before, after] = JSON.stringify(execute).split(command.opportunity.address)
  if (!before || !after) throw new TypeError("Expected synthetic address field")
  for (const input of [
    "",
    "{}",
    JSON.stringify(read) + "{}",
    JSON.stringify(read).padEnd(65537),
    JSON.stringify(read).replace('"op":', '"op":"execute","op":'),
    Buffer.concat([Buffer.from(before + "SYNTHETIC "), Buffer.from([0xff]), Buffer.from(after)]),
    JSON.stringify({ ...read, revision: 0 }),
    JSON.stringify({ ...read, scope: { ...scope, endpoint: "PRIVATE" } }),
    JSON.stringify({ ...execute, append: { ...append, expectedRevision: -1 } }),
    JSON.stringify({ ...execute, command: { ...execute.command, providerUrl: "PRIVATE" } }),
    JSON.stringify({ ...execute, command }),
  ])
    expect(invoke(input)).toEqual({ ok: false, code: "invalid-input" })
  expect(invoke(JSON.stringify(read), ["PRIVATE"])).toEqual({ ok: false, code: "invalid-input" })
  for (const valid of [read, execute])
    expect(invoke(JSON.stringify(valid))).toEqual({ ok: false, code: "engine-unavailable" })
  expect(invoke(JSON.stringify(read).padEnd(65536))).toEqual({
    ok: false,
    code: "engine-unavailable",
  })
})
