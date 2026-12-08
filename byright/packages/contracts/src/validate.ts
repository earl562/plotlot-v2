import { z } from "zod"

const wireDateTime = z.iso.datetime({ offset: true })

type JsonRecord = {
  readonly [key: string]: unknown
  readonly $ref?: unknown
  readonly additionalProperties?: unknown
  readonly allOf?: unknown
  readonly anyOf?: unknown
  readonly components?: unknown
  readonly const?: unknown
  readonly enum?: unknown
  readonly exclusiveMinimum?: unknown
  readonly format?: unknown
  readonly if?: unknown
  readonly items?: unknown
  readonly maximum?: unknown
  readonly maxItems?: unknown
  readonly maxLength?: unknown
  readonly minimum?: unknown
  readonly minItems?: unknown
  readonly minLength?: unknown
  readonly pattern?: unknown
  readonly properties?: unknown
  readonly required?: unknown
  readonly schemas?: unknown
  readonly then?: unknown
  readonly type?: unknown
}

export class ProtocolValidationError extends Error {
  override readonly name = "ProtocolValidationError"

  constructor(
    readonly component: string,
    readonly path: string,
    readonly reason: string,
  ) {
    super(`${component}${path}: ${reason}`)
  }
}

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function fail(component: string, path: string, reason: string): never {
  throw new ProtocolValidationError(component, path, reason)
}

function schemaRecord(component: string, path: string, value: unknown): JsonRecord {
  if (!isRecord(value)) fail(component, path, "schema is not an object")
  return value
}

function validateString(component: string, path: string, schema: JsonRecord, value: unknown): void {
  if (typeof value !== "string") fail(component, path, "expected string")
  if (typeof schema.pattern === "string" && !new RegExp(schema.pattern).test(value)) {
    fail(component, path, "string does not match pattern")
  }
  const length = [...value].length
  if (typeof schema.minLength === "number" && length < schema.minLength) {
    fail(component, path, "string is shorter than minLength")
  }
  if (typeof schema.maxLength === "number" && length > schema.maxLength) {
    fail(component, path, "string exceeds maxLength")
  }
  if (schema.format === "date-time" && !wireDateTime.safeParse(value.toUpperCase()).success) {
    fail(component, path, "expected zoned date-time")
  }
}

function validateNumber(component: string, path: string, schema: JsonRecord, value: unknown): void {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    fail(component, path, "expected finite number")
  }
  if (schema.type === "integer" && !Number.isInteger(value)) {
    fail(component, path, "expected integer")
  }
  if (typeof schema.minimum === "number" && value < schema.minimum) {
    fail(component, path, "number is below minimum")
  }
  if (typeof schema.exclusiveMinimum === "number" && value <= schema.exclusiveMinimum) {
    fail(component, path, "number must exceed exclusiveMinimum")
  }
  if (typeof schema.maximum === "number" && value > schema.maximum) {
    fail(component, path, "number exceeds maximum")
  }
}

function validateObject(
  document: JsonRecord,
  component: string,
  path: string,
  schema: JsonRecord,
  value: unknown,
): void {
  if (!isRecord(value)) fail(component, path, "expected object")
  const properties = isRecord(schema.properties) ? schema.properties : {}
  const required = Array.isArray(schema.required) ? schema.required : []
  for (const name of required) {
    if (typeof name === "string" && !Object.hasOwn(value, name)) {
      fail(component, `${path}.${name}`, "required property is missing")
    }
  }
  if (schema.additionalProperties === false) {
    for (const name of Object.keys(value)) {
      if (!Object.hasOwn(properties, name)) {
        fail(component, `${path}.${name}`, "additional property is forbidden")
      }
    }
  }
  for (const [name, propertySchema] of Object.entries(properties)) {
    if (Object.hasOwn(value, name)) {
      validateValue(document, component, `${path}.${name}`, propertySchema, value[name])
    }
  }
}

function validateValue(
  document: JsonRecord,
  component: string,
  path: string,
  schemaValue: unknown,
  value: unknown,
): void {
  const schema = schemaRecord(component, path, schemaValue)
  if (typeof schema.$ref === "string") {
    const referenceName = schema.$ref.split("/").at(-1)
    if (referenceName === undefined) fail(component, path, "invalid schema reference")
    validateComponent(document, referenceName, value, path)
    return
  }
  if ("const" in schema && !Object.is(value, schema.const)) {
    fail(component, path, "value differs from const")
  }
  if (Array.isArray(schema.enum) && !schema.enum.some((entry) => Object.is(entry, value))) {
    fail(component, path, "value is outside enum")
  }
  if (Array.isArray(schema.anyOf)) {
    const accepted = schema.anyOf.some((candidate) => {
      try {
        validateValue(document, component, path, candidate, value)
        return true
      } catch (error) {
        if (error instanceof ProtocolValidationError) return false
        throw error
      }
    })
    if (!accepted) fail(component, path, "value matches no anyOf branch")
    return
  }
  if (Array.isArray(schema.allOf)) {
    for (const candidate of schema.allOf) {
      validateValue(document, component, path, candidate, value)
    }
  }
  if (isRecord(schema.if) && isRecord(schema.then)) {
    let conditionMatches = true
    try {
      validateValue(document, component, path, schema.if, value)
    } catch (error) {
      if (error instanceof ProtocolValidationError) {
        conditionMatches = false
      } else {
        throw error
      }
    }
    if (conditionMatches) validateValue(document, component, path, schema.then, value)
  }
  // Conditional refinements can apply array bounds without repeating the type.
  if (Array.isArray(value)) {
    if (typeof schema.minItems === "number" && value.length < schema.minItems) {
      fail(component, path, "array is shorter than minItems")
    }
    if (typeof schema.maxItems === "number" && value.length > schema.maxItems) {
      fail(component, path, "array exceeds maxItems")
    }
  }
  switch (schema.type) {
    case "object":
      validateObject(document, component, path, schema, value)
      return
    case "array":
      if (!Array.isArray(value)) fail(component, path, "expected array")
      value.forEach((entry, index) => {
        validateValue(document, component, `${path}[${index}]`, schema.items, entry)
      })
      return
    case "string":
      validateString(component, path, schema, value)
      return
    case "integer":
    case "number":
      validateNumber(component, path, schema, value)
      return
    case "boolean":
      if (typeof value !== "boolean") fail(component, path, "expected boolean")
      return
    case "null":
      if (value !== null) fail(component, path, "expected null")
      return
    case undefined:
      return
    default:
      fail(component, path, "unsupported schema type")
  }
}

function validateComponent(
  document: JsonRecord,
  component: string,
  value: unknown,
  path = "",
): void {
  const components = schemaRecord(component, path, document.components)
  const schemas = schemaRecord(component, path, components.schemas)
  if (!Object.hasOwn(schemas, component)) fail(component, path, "component is missing")
  validateValue(document, component, path, schemas[component], value)
}

export function assertProtocolComponent(
  document: unknown,
  component: string,
  value: unknown,
): void {
  validateComponent(schemaRecord(component, "", document), component, value)
}

export function assertCurrentRevision(expected: number, current: number): void {
  if (expected !== current) {
    fail("CancelRunCommandV1", ".expected_revision_number", "stale revision")
  }
}
