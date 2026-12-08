import { readScreenJson } from "./identity-screen-body";
import {
  isPublicError, isUuid, parseReceipt, screenError,
  type IdentityScreenResult, type IdentityScreenScope,
} from "./identity-screen-contract";
export type {
  IdentityScreenErrorCode, IdentityScreenResult, IdentityScreenScope, RecordedScreen, UncertainScreen,
} from "./identity-screen-contract";

async function exchange(scope: IdentityScreenScope, key: string | null, signal?: AbortSignal): Promise<IdentityScreenResult> {
  if (!isUuid(scope.analysisId) || !isUuid(scope.workspaceId) || (key !== null && !isUuid(key))) {
    return screenError(400);
  }
  const path = `/api/analyses/${scope.analysisId}/identity-screen?workspace_id=${scope.workspaceId}`;
  const deadline = AbortSignal.timeout(55_000);
  const cancellation = signal ? AbortSignal.any([signal, deadline]) : deadline;
  try {
    const response = await fetch(path, {
      method: key === null ? "GET" : "POST",
      headers: key === null ? undefined : { "content-type": "application/json" },
      body: key === null ? undefined : JSON.stringify({ idempotency_key: key, expected_revision: 0 }),
      cache: "no-store", credentials: "same-origin", mode: "same-origin", redirect: "error", signal: cancellation,
    });
    if (response.status === 401 || response.status === 403) {
      // Authentication middleware may deny access before the JSON route. Never surface its body.
      void response.body?.cancel().catch(() => undefined);
      return screenError(response.status);
    }
    try {
      const value = await readScreenJson(response, 4096, cancellation);
      if (!response.ok) {
        const failure = screenError(response.status);
        return isPublicError(value, failure.code) ? failure : screenError(502);
      }
      const receipt = parseReceipt(value, scope.analysisId, response.status);
      if (!receipt) return screenError(502);
      return receipt.state === "recorded" ? { kind: "recorded", receipt } : { kind: "dispatch-uncertain", receipt };
    } catch {
      return deadline.aborted ? screenError(504) : screenError(502);
    }
  } catch {
    return deadline.aborted ? screenError(504) : { kind: "error", status: 0, code: "unreachable" };
  }
}

export function readIdentityScreen(scope: IdentityScreenScope, signal?: AbortSignal) {
  return exchange(scope, null, signal);
}

/** Caller owns the operation key. A timeout or aborted request never establishes non-dispatch. */
export function startIdentityScreen(scope: IdentityScreenScope, idempotencyKey: string, signal?: AbortSignal) {
  return exchange(scope, idempotencyKey, signal);
}
