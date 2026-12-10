import { assertProtocolComponent, ProtocolValidationError } from "@byright/contracts"
import type { OpportunityCommandV1 } from "@byright/contracts"
import openApi from "@byright/contracts/openapi.json" with { type: "json" }
import {
  CandidateStoreError,
  screenAppendSchema,
  screenRevisionSchema,
  screenScopeSchema,
} from "@byright/data/candidate-screen-store"
import { z } from "zod"
import { parseUniqueJson } from "@byright/data"
import { boundScreenOperation } from "./record-candidate-screen.js"

export const localMessageLimit = 65_536
const version = z.literal("ByRightLocalInvocationV1")
const invocation = z.discriminatedUnion("op", [
  z.strictObject({
    version,
    op: z.literal("read"),
    scope: screenScopeSchema,
    revision: screenRevisionSchema,
  }),
  z.strictObject({
    version,
    op: z.literal("execute"),
    append: screenAppendSchema,
    command: z.unknown(),
  }),
])
function assertCommand(input: unknown): asserts input is OpportunityCommandV1 {
  assertProtocolComponent(openApi, "OpportunityCommandV1", input)
}

export function parseLocalInvocation(bytes: Uint8Array) {
  try {
    if (bytes.length > localMessageLimit) throw new CandidateStoreError("invalid-input")
    const input = parseUniqueJson(bytes)
    const envelope = invocation.safeParse(input)
    if (!envelope.success) throw new CandidateStoreError("invalid-input")
    if (envelope.data.op === "read") return envelope.data
    const { command, append } = envelope.data
    assertCommand(command)
    if (
      command.requested_fact_families.length !== 1 ||
      command.requested_fact_families[0] !== "property-identity"
    )
      throw new CandidateStoreError("invalid-input")
    boundScreenOperation({ command, operation: append })
    return { op: "execute", command, append } as const
  } catch (error) {
    if (
      error instanceof ProtocolValidationError ||
      error instanceof SyntaxError ||
      error instanceof TypeError
    )
      throw new CandidateStoreError("invalid-input")
    throw error
  }
}
