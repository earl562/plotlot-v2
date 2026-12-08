import { execFileSync } from "node:child_process"
import { lstatSync } from "node:fs"
import { mkdir, readdir, readFile, writeFile } from "node:fs/promises"
import { basename, dirname, join, relative, resolve, sep } from "node:path"
import { assertProtocolIsolation, protocolOperations } from "./plotlot-openapi-guard.mjs"

const workspace = dirname(import.meta.dirname)
const host = dirname(workspace)
const input = join(host, "artifacts/contracts/plotlot-openapi.json")
const output = join(workspace, "packages/contracts/src/generated")

function checkMode(argv) {
  const args = argv.filter((arg) => arg !== "--")
  if (args.length === 0) return false
  if (args.length === 1 && args[0] === "--check") return true
  // Accept the prior explicit invocation only for these same two checkout-local paths.
  if (
    args.length === 4 &&
    args[0] === "--input" &&
    resolve(args[1]) === input &&
    args[2] === "--output" &&
    resolve(args[3]) === output
  )
    return false
  throw new Error("use no arguments to generate the canonical bindings, or --check")
}

function requireUnlinkedPath(path) {
  let current = host
  for (const segment of relative(host, path).split(sep)) {
    current = join(current, segment)
    const entry = lstatSync(current, { throwIfNoEntry: false })
    if (entry?.isSymbolicLink() || (entry?.isFile() && entry.nlink !== 1)) {
      throw new Error(`linked protocol path is forbidden: ${current}`)
    }
  }
}

function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function literalType(value) {
  if (typeof value === "string") return JSON.stringify(value)
  if (typeof value === "number" || typeof value === "boolean" || value === null) {
    return JSON.stringify(value)
  }
  return "unknown"
}

function typeName(name) {
  const sanitized = name.replaceAll(/[^A-Za-z0-9_$]/g, "_")
  return /^[A-Za-z_$]/.test(sanitized) ? sanitized : `_${sanitized}`
}

function referenceName(reference) {
  return typeName(reference.split("/").at(-1) ?? "unknown")
}

function schemaType(schema) {
  if (!isRecord(schema)) return "unknown"
  if (typeof schema.$ref === "string") return referenceName(schema.$ref)
  if ("const" in schema) return literalType(schema.const)
  if (Array.isArray(schema.enum)) return schema.enum.map(literalType).join(" | ")
  if (Array.isArray(schema.anyOf)) return schema.anyOf.map(schemaType).join(" | ")
  if (Array.isArray(schema.oneOf)) return schema.oneOf.map(schemaType).join(" | ")
  if (Array.isArray(schema.allOf)) {
    const { allOf, ...base } = schema
    // Conditional refinements are checked on the wire; they must not erase the base type.
    return (
      [schemaType(base), ...allOf.map(schemaType)]
        .filter((part) => part !== "unknown")
        .join(" & ") || "unknown"
    )
  }
  if (schema.type === "array") return `readonly (${schemaType(schema.items)})[]`
  if (schema.type === "object" || isRecord(schema.properties)) {
    const properties = isRecord(schema.properties) ? schema.properties : {}
    const required = new Set(Array.isArray(schema.required) ? schema.required : [])
    const members = Object.entries(properties)
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([name, property]) => {
        const optional = required.has(name) ? "" : "?"
        return `  readonly ${JSON.stringify(name)}${optional}: ${schemaType(property)}`
      })
    if (members.length > 0) return `{\n${members.join("\n")}\n}`
    if (isRecord(schema.additionalProperties)) {
      return `Readonly<Record<string, ${schemaType(schema.additionalProperties)}>>`
    }
    return "Readonly<Record<string, never>>"
  }
  if (schema.type === "string") return "string"
  if (schema.type === "integer" || schema.type === "number") return "number"
  if (schema.type === "boolean") return "boolean"
  if (schema.type === "null") return "null"
  return "unknown"
}

function generatedTypes(document) {
  const schemas = document.components.schemas
  const declarations = Object.entries(schemas)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([name, schema]) => `export type ${typeName(name)} = ${schemaType(schema)}`)
  return `${declarations.join("\n\n")}\n`
}

async function sourceFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true })
  const nested = await Promise.all(
    entries.map(async (entry) => {
      const path = join(directory, entry.name)
      if (path === output) return []
      if (entry.isDirectory()) {
        if (entry.name === "node_modules" || entry.name === "dist" || entry.name === ".git")
          return []
        return sourceFiles(path)
      }
      if (!path.endsWith(".ts") && !path.endsWith(".tsx")) return []
      requireUnlinkedPath(path)
      return [path]
    }),
  )
  return nested.flat()
}

async function assertNoHandwrittenMirrors(componentNames) {
  for (const path of await sourceFiles(workspace)) {
    const source = await readFile(path, "utf8")
    for (const name of componentNames.map(typeName)) {
      const declaration = new RegExp(`\\b(?:type|interface)\\s+${name}\\b`)
      if (declaration.test(source)) throw new Error(`handwritten protocol mirror: ${path}: ${name}`)
    }
  }
}

function assertOperations(document) {
  for (const [, method, path] of protocolOperations) {
    const operation = document.paths[path]?.[method.toLowerCase()]
    if (!isRecord(operation)) throw new Error(`OpenAPI operation missing: ${method} ${path}`)
  }
}

function parameterShape(parameters, location) {
  const selected = parameters.filter((parameter) => parameter.in === location)
  if (selected.length === 0) return null
  const members = selected.map((parameter) => {
    const optional = parameter.required === true ? "" : "?"
    return `readonly ${JSON.stringify(parameter.name)}${optional}: ${schemaType(parameter.schema)}`
  })
  return `Readonly<{ ${members.join("; ")} }>`
}

function operationDefinition(document, operationMetadata) {
  const [name, method, path] = operationMetadata
  const operation = document.paths[path][method.toLowerCase()]
  const parameters = Array.isArray(operation.parameters) ? operation.parameters : []
  const requestSchema = operation.requestBody?.content?.["application/json"]?.schema
  const responseSchema = operation.responses?.["200"]?.content?.["application/json"]?.schema
  return {
    name,
    method,
    path,
    body: requestSchema === undefined ? null : schemaType(requestSchema),
    response: schemaType(responseSchema),
    pathParameters: parameterShape(parameters, "path"),
    query: parameterShape(parameters, "query"),
  }
}

function generatedClient(document) {
  const definitions = protocolOperations.map((operation) =>
    operationDefinition(document, operation),
  )
  const typeNames = [
    ...new Set(definitions.flatMap(({ body, response }) => [body, response]).filter(Boolean)),
  ]
  const imports = `import type { ${typeNames.sort().join(", ")} } from "./types.js"`
  const methods = definitions
    .map(({ name, method, path, body, response, pathParameters, query }) => {
      const parameters = [
        pathParameters === null ? null : `pathParameters: ${pathParameters}`,
        query === null ? null : `query: ${query}`,
        body === null ? null : `body: ${body}`,
      ].filter(Boolean)
      const requestFields = [
        `method: "${method}"`,
        `path: "${path}"`,
        pathParameters === null ? null : "pathParameters",
        query === null ? null : "query",
        body === null ? null : "body",
      ].filter(Boolean)
      return `  ${name}(${parameters.join(", ")}): Promise<${response}> {\n    return this.transport.request<${response}>({ ${requestFields.join(", ")} })\n  }`
    })
    .join("\n\n")
  return `${imports}

export type ProtocolRequest = {
  readonly method: "GET" | "POST"
  readonly path: string
  readonly body?: unknown
  readonly pathParameters?: Readonly<Record<string, string>>
  readonly query?: Readonly<Record<string, string | number>>
}

export interface ProtocolTransport {
  request<TResponse>(request: ProtocolRequest): Promise<TResponse>
}

export class PlotLotProtocolClient {
  constructor(private readonly transport: ProtocolTransport) {}

${methods}
}
`
}

async function main() {
  const check = checkMode(process.argv.slice(2))
  requireUnlinkedPath(input)
  requireUnlinkedPath(output)
  const sourceText = await readFile(input, "utf8")
  const parsed = JSON.parse(sourceText)
  if (!isRecord(parsed) || !isRecord(parsed.components) || !isRecord(parsed.components.schemas)) {
    throw new Error(`${basename(input)} is not an OpenAPI document with component schemas`)
  }
  assertOperations(parsed)
  assertProtocolIsolation(parsed)
  await assertNoHandwrittenMirrors(Object.keys(parsed.components.schemas))
  const files = [
    ["openapi.json", JSON.stringify(parsed)],
    ["types.ts", generatedTypes(parsed)],
    ["client.ts", generatedClient(parsed)],
    ["index.ts", 'export * from "./client.js"\nexport * from "./types.js"\n'],
  ]
  for (const [name] of files) requireUnlinkedPath(join(output, name))
  if (!check) await mkdir(output, { recursive: true })
  const expected = new Set(files.map(([name]) => name))
  for (const name of await readdir(output)) {
    if (!expected.has(name)) throw new Error(`unexpected generated file: ${name}`)
  }
  for (const [name, source] of files) {
    const path = join(output, name)
    const formatted = execFileSync(
      join(workspace, "node_modules/.bin/biome"),
      ["format", `--stdin-file-path=${path}`],
      { input: source, encoding: "utf8", cwd: workspace },
    )
    if (!check) await writeFile(path, formatted)
    else if (formatted !== (await readFile(path, "utf8")))
      throw new Error(`stale generated binding: ${name}`)
  }
}

await main()
