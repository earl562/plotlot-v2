import { identityContract } from "./identity-screen.generated";

export interface IdentityScreenScope {
  readonly analysisId: string;
  readonly workspaceId: string;
}

const { $defs, properties } = identityContract.receipt;
export function isUuid(value: unknown): value is string {
  return typeof value === "string" && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(value);
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function known<T extends string>(choices: readonly T[], value: unknown): value is T {
  return choices.some(choice => choice === value);
}

export function parseStart(value: unknown) {
  if (!isObject(value) || Object.keys(value).length !== identityContract.start.required.length ||
      !isUuid(value.idempotency_key) || value.expected_revision !== 0) return null;
  return { idempotency_key: value.idempotency_key, expected_revision: 0 } as const;
}

// The public schema permits nullable fields. The host additionally binds these fields to
// the HTTP status and the immutable revision; do not promote a structurally valid mixed receipt.
export function parseReceipt(value: unknown, analysisId: string, status: number) {
  if (!isObject(value) || Object.keys(value).some(key => !Object.hasOwn(properties, key)) ||
      value.analysis_id !== analysisId.toLowerCase() || typeof value.run_id !== "string" ||
      !value.run_id.startsWith("engrun_") || !isUuid(value.run_id.slice(7))) return null;
  const subject = { analysis_id: analysisId.toLowerCase(), run_id: value.run_id };
  const { state, code, revision, payload_sha256, pricing_status, release_status } = value;
  if (state === "recorded" && status === 200 && known($defs.ScreenCode.enum, code) &&
      revision === properties.revision.anyOf[0].const &&
      typeof payload_sha256 === "string" && /^[0-9a-f]{64}$/.test(payload_sha256) &&
      pricing_status === properties.pricing_status.anyOf[0].const &&
      release_status === properties.release_status.anyOf[0].const) {
    return { ...subject, state, code, revision, payload_sha256, pricing_status, release_status } as const;
  }
  if (state === "dispatch-uncertain" && status === 202 &&
      (known($defs.FailureCode.enum, code) || code === properties.code.anyOf[2].const) &&
      revision == null && payload_sha256 == null && release_status == null && pricing_status == null) {
    return { ...subject, state, code, revision: null, payload_sha256: null,
      release_status: null, pricing_status: null } as const;
  }
  return null;
}

const errors = {
  400: "invalid-request", 401: "authentication-required", 403: "forbidden", 404: "not-found",
  409: "conflict", 413: "request-too-large", 415: "unsupported-media-type", 422: "invalid-input",
  429: "rate-limited", 502: "invalid-response", 503: "unavailable", 504: "timeout",
} as const;
export type IdentityScreenErrorCode = (typeof errors)[keyof typeof errors] | "unreachable";

export function screenError(status: number) {
  const entry = Object.entries(errors).find(([key]) => Number(key) === status);
  return entry ? { kind: "error", status, code: entry[1] } as const
    : { kind: "error", status: 502, code: errors[502] } as const;
}

export type RecordedScreen = Extract<ReturnType<typeof parseReceipt>, { state: "recorded" }>;
export type UncertainScreen = Extract<ReturnType<typeof parseReceipt>, { state: "dispatch-uncertain" }>;
export type IdentityScreenResult =
  | { readonly kind: "recorded"; readonly receipt: RecordedScreen }
  | { readonly kind: "dispatch-uncertain"; readonly receipt: UncertainScreen }
  | { readonly kind: "error"; readonly status: number; readonly code: IdentityScreenErrorCode };

export function isPublicError(value: unknown, code: IdentityScreenErrorCode) {
  return isObject(value) && value.code === code;
}
