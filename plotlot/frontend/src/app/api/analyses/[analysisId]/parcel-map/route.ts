import { hostAccess, privateHeaders, reject } from "@/lib/admitted-host-server";
import { canonicalId } from "@/lib/analysis-picker-contract";
import { readScreenJson } from "@/lib/identity-screen-body";
import { readParcelMapBody } from "@/lib/parcel-map";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: Request, context: {params: Promise<{analysisId: string}>}) {
  const {analysisId} = await context.params;
  const query = new URL(request.url).searchParams;
  const workspace = query.get("workspace_id");
  if (query.size !== 1 || !canonicalId(analysisId) || !canonicalId(workspace)) return reject(400);
  const access = await hostAccess(request);
  if (access instanceof Response) return access;
  const url = new URL(`/api/v1/analyses/${analysisId}/parcel-map`, access.origin);
  url.searchParams.set("workspace_id", workspace);
  const deadline = AbortSignal.timeout(15_000);
  const signal = AbortSignal.any([request.signal, deadline]);
  try {
    const response = await fetch(url, {
      headers: {authorization: "Bearer " + access.token, accept: "application/json"},
      cache: "no-store", credentials: "omit", redirect: "error", signal,
    });
    if (response.status === 404) {
      const body = await readScreenJson(response, 4096, signal);
      return reject(body && typeof body === "object" && "detail" in body &&
        body.detail === "Parcel map evidence unavailable" ? 404 : 502);
    }
    if (response.status !== 200) {
      void response.body?.cancel().catch(() => undefined);
      return reject(response.status);
    }
    const row = await readParcelMapBody(response, signal);
    return row ? Response.json(row, {headers: privateHeaders}) : reject(502);
  } catch {
    return reject(deadline.aborted ? 504 : 502);
  }
}
