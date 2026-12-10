import { parseUniqueJson } from "@byright/data"
import { CandidateStoreError, openCandidateScreenStore } from "@byright/data/candidate-screen-store"
import { dealInvocationVersion, invokeDealDecision } from "./decision-invocation.js"
import { runLocalEngine } from "./local-engine.js"
import { localMessageLimit, parseLocalInvocation } from "./local-invocation.js"

async function main() {
  if (process.argv.length !== 2) throw new CandidateStoreError("invalid-input")
  const chunks: Buffer[] = []
  let length = 0
  for await (const chunk of process.stdin) {
    if (!Buffer.isBuffer(chunk)) throw new CandidateStoreError("invalid-input")
    length += chunk.length
    if (length > localMessageLimit) throw new CandidateStoreError("invalid-input")
    chunks.push(chunk)
  }
  const bytes = Buffer.concat(chunks, length)
  let wire: unknown
  try {
    wire = parseUniqueJson(bytes)
  } catch {
    throw new CandidateStoreError("invalid-input")
  }
  if (
    wire &&
    typeof wire === "object" &&
    "version" in wire &&
    wire.version === dealInvocationVersion
  )
    return invokeDealDecision(wire)
  const input = parseLocalInvocation(bytes)
  const dsn = process.env["BYRIGHT_ENGINE_DATABASE_URL"]
  const dbUrl = dsn ? URL.parse(dsn) : null
  if (
    !dbUrl ||
    !["postgres:", "postgresql:"].includes(dbUrl.protocol) ||
    !dbUrl.hostname ||
    !dbUrl.username ||
    !dbUrl.password ||
    !/^\/[A-Za-z0-9_-]+$/.test(dbUrl.pathname) ||
    dbUrl.search ||
    dbUrl.hash
  )
    return { ok: false, code: "engine-unavailable" }
  const db = openCandidateScreenStore(dbUrl.href)
  try {
    return await runLocalEngine(input, db.store, {
      mode: process.env["BYRIGHT_PBC_PARCEL_LIVE"] === "1" ? "live" : "disabled",
    })
  } finally {
    await db.close()
  }
}

const result = await main().catch((error: unknown) => ({
  ok: false,
  code: error instanceof CandidateStoreError ? error.code : "engine-unavailable",
}))
const output = JSON.stringify(result) + "\n"
process.stdout.write(
  Buffer.byteLength(output) <= localMessageLimit
    ? output
    : '{"ok":false,"code":"engine-unavailable"}\n',
)
