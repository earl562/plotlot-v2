export const protocolOperations = [
  ["createOpportunity", "POST", "/api/v1/engine/opportunities"],
  ["getRun", "GET", "/api/v1/engine/runs/{engine_run_id}"],
  ["getRevision", "GET", "/api/v1/engine/runs/{engine_run_id}/revisions/{engine_revision_id}"],
  ["listEvents", "GET", "/api/v1/engine/runs/{engine_run_id}/events"],
  ["listEvidence", "GET", "/api/v1/engine/runs/{engine_run_id}/evidence"],
  ["getReport", "GET", "/api/v1/engine/runs/{engine_run_id}/report"],
  ["cancelRun", "POST", "/api/v1/engine/runs/{engine_run_id}/cancel"],
  ["replayRun", "POST", "/api/v1/engine/runs/{engine_run_id}/replay"],
]

function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function visit(value, visitor) {
  if (Array.isArray(value)) {
    for (const item of value) visit(item, visitor)
    return
  }
  if (!isRecord(value)) return
  visitor(value)
  for (const child of Object.values(value)) visit(child, visitor)
}

function referencedSchemas(value) {
  const names = new Set()
  visit(value, (node) => {
    if (typeof node.$ref !== "string") return
    const prefix = "#/components/schemas/"
    if (!node.$ref.startsWith(prefix)) {
      throw new Error(`external or non-schema reference is forbidden: ${node.$ref}`)
    }
    names.add(node.$ref.slice(prefix.length))
  })
  return names
}

export function assertProtocolIsolation(document) {
  const expectedPaths = new Set(protocolOperations.map(([, , path]) => path))
  const actualPaths = Object.keys(document.paths)
  const unexpectedPaths = actualPaths.filter((path) => !expectedPaths.has(path))
  const missingPaths = [...expectedPaths].filter((path) => !(path in document.paths))
  if (unexpectedPaths.length > 0 || missingPaths.length > 0) {
    throw new Error(
      `protocol path isolation failed; unexpected=${unexpectedPaths.join(",")}; missing=${missingPaths.join(",")}`,
    )
  }
  for (const [, method, path] of protocolOperations) {
    const keys = Object.keys(document.paths[path])
    if (keys.length !== 1 || keys[0] !== method.toLowerCase()) {
      throw new Error(`protocol operation isolation failed: ${path}`)
    }
  }

  visit(document, (node) => {
    if ("example" in node || "examples" in node) {
      throw new Error("example fields are forbidden in the protocol document")
    }
  })

  const schemas = document.components.schemas
  const reachable = referencedSchemas(document.paths)
  const pending = [...reachable]
  for (let index = 0; index < pending.length; index += 1) {
    const name = pending[index]
    const schema = schemas[name]
    if (!isRecord(schema)) throw new Error(`referenced protocol schema missing: ${name}`)
    for (const dependency of referencedSchemas(schema)) {
      if (reachable.has(dependency)) continue
      reachable.add(dependency)
      pending.push(dependency)
    }
  }

  const unreachable = Object.keys(schemas).filter((name) => !reachable.has(name))
  if (unreachable.length > 0) {
    throw new Error(`unreachable protocol schemas are forbidden: ${unreachable.join(",")}`)
  }
}
