import { BodyTooLarge, InvalidJsonBody, readScreenJson } from "@/lib/identity-screen-body";
import { isUuid, parseReceipt, parseStart } from "@/lib/identity-screen-contract";
import { hostAccess, reject, privateHeaders } from "@/lib/admitted-host-server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type Context = { readonly params: Promise<{ readonly analysisId: string }> };
async function exchange(request: Request, context: Context): Promise<Response> {
  const { analysisId } = await context.params;
  const url = new URL(request.url);
  const workspaceId = url.searchParams.get("workspace_id");
  if (!isUuid(analysisId) || !isUuid(workspaceId) || url.searchParams.size !== 1)
    return reject(400);
  const access = await hostAccess(request);
  if (access instanceof Response) return access;
  const { token, origin } = access;
  let body: string | undefined;
  if (request.method === "POST") {
    try {
      const value = await readScreenJson(
        request,
        1024,
        AbortSignal.any([request.signal, AbortSignal.timeout(5000)]),
      );
      const command = parseStart(value);
      if (!command) return reject(422);
      body = JSON.stringify(command);
    } catch (error) {
      if (error instanceof BodyTooLarge) return reject(413);
      if (error instanceof InvalidJsonBody) return reject(415);
      return reject(400);
    }
  }
  const target = new URL(`/api/v1/analyses/${analysisId}/identity-screen`, origin);
  target.searchParams.set("workspace_id", workspaceId);
  const deadline = AbortSignal.timeout(45_000); // Host allows 35s for the engine child.
  const signal = AbortSignal.any([request.signal, deadline]);
  try {
    const upstream = await fetch(target, {
      method: request.method,
      body,
      headers: {
        authorization: `Bearer ${token}`,
        accept: "application/json",
        ...(body === undefined ? {} : { "content-type": "application/json" }),
      },
      signal,
      cache: "no-store",
      redirect: "error",
      credentials: "omit",
    });
    if (upstream.status !== 200 && upstream.status !== 202) {
      void upstream.body?.cancel().catch(() => undefined);
      return reject(upstream.status);
    }
    const receipt = parseReceipt(
      await readScreenJson(upstream, 4096, signal),
      analysisId,
      upstream.status,
    );
    if (!receipt) return reject(502);
    return Response.json(receipt, { status: upstream.status, headers: privateHeaders });
  } catch {
    return reject(deadline.aborted ? 504 : 502);
  }
}

export const GET = exchange;
export const POST = exchange;
