import { hostAccess, privateHeaders, reject } from "@/lib/admitted-host-server";
import { parsePacketStatus } from "@/lib/decision-packet-status";
import { readScreenJson } from "@/lib/identity-screen-body";
import { isUuid } from "@/lib/identity-screen-contract";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request, context: {params: Promise<{analysisId: string}>}) {
  const {analysisId} = await context.params;
  const search = new URL(request.url).searchParams;
  const workspace = search.get("workspace_id"), run = search.get("run_id");
  if (!isUuid(analysisId) || !isUuid(workspace) || search.size !== 2 ||
      !run?.startsWith("engrun_") || !isUuid(run.slice(7))) return reject(400);
  const access = await hostAccess(request);
  if (access instanceof Response) return access;
  const url = new URL(`/api/v1/analyses/${analysisId}/deal-decisions`, access.origin);
  url.searchParams.set("workspace_id", workspace);
  const deadline = AbortSignal.timeout(10_000);
  const signal = AbortSignal.any([request.signal, deadline]);
  try {
    const response = await fetch(url, {
      headers: {authorization: "Bearer " + access.token, accept: "application/json"},
      signal, cache: "no-store", credentials: "omit", redirect: "error",
    });
    if (response.status === 404) {
      const body = await readScreenJson(response, 4096, signal);
      const unavailable = body && typeof body === "object" && "detail" in body &&
        body.detail === "Governed decision evidence unavailable";
      return reject(unavailable ? 404 : 502);
    }
    if (response.status !== 200) {
      void response.body?.cancel().catch(() => undefined);
      return reject(response.status);
    }
    const status = parsePacketStatus(await readScreenJson(response, 4096, signal), analysisId, run);
    return status ? Response.json(status, {headers: privateHeaders}) : reject(502);
  } catch {
    return reject(deadline.aborted ? 504 : 502);
  }
}
