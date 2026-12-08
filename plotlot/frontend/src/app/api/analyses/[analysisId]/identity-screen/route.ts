import { auth } from "@clerk/nextjs/server";
import { cookies } from "next/headers";
import { BodyTooLarge, InvalidJsonBody, readScreenJson } from "@/lib/identity-screen-body";
import { isUuid, parseReceipt, parseStart, screenError } from "@/lib/identity-screen-contract";
import {
  localIntegrationConfiguration, localIntegrationRequestHasTrustedLoopbackHost,
  localIntegrationSessionCookie, verifyLocalIntegrationToken,
} from "@/lib/local-integration-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type Context = { readonly params: Promise<{ readonly analysisId: string }> };
type LocalConfig = ReturnType<typeof localIntegrationConfiguration>;
const privateHeaders = { "cache-control": "private, no-store", "x-content-type-options": "nosniff" };

function reject(status: number) {
  const error = screenError(status);
  return Response.json({ code: error.code }, { status: error.status, headers: privateHeaders });
}

/** HTTP bearer transport is permitted only on loopback in a nonproduction process. */
function configuredOrigin(value: string | undefined) {
  if (!value || !URL.canParse(value)) return null;
  const url = new URL(value);
  if (url.username || url.password || url.pathname !== "/" || url.search || url.hash) return null;
  if (url.protocol === "https:") return url.origin;
  return process.env.NODE_ENV !== "production" && url.protocol === "http:" &&
    ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname) ? url.origin : null;
}

async function verifiedToken(local: LocalConfig) {
  if (local) {
    const token = (await cookies()).get(localIntegrationSessionCookie())?.value;
    if (!token) return null;
    await verifyLocalIntegrationToken(token);
    return token;
  }
  const session = await auth();
  return session.userId ? session.getToken() : null;
}

async function exchange(request: Request, context: Context): Promise<Response> {
  const { analysisId } = await context.params;
  const url = new URL(request.url);
  const workspaceId = url.searchParams.get("workspace_id");
  if (!isUuid(analysisId) || !isUuid(workspaceId) || url.searchParams.size !== 1) return reject(400);
  let local: LocalConfig;
  try {
    local = localIntegrationConfiguration();
  } catch {
    return reject(503);
  }
  if (local && !localIntegrationRequestHasTrustedLoopbackHost(request)) return reject(403);
  if (request.method === "POST") {
    const origin = configuredOrigin(process.env.PLOTLOT_APP_ORIGIN);
    if (!origin) return reject(503);
    if (request.headers.get("origin") !== origin) return reject(403);
  }
  let token: string | null;
  try {
    token = await verifiedToken(local);
  } catch {
    return reject(401);
  }
  if (!token) return reject(401);
  const origin = configuredOrigin(local?.backendUrl.href ?? process.env.PLOTLOT_BACKEND_ORIGIN);
  if (!origin) return reject(503);
  let body: string | undefined;
  if (request.method === "POST") {
    try {
      const value = await readScreenJson(request, 1024, AbortSignal.any([request.signal, AbortSignal.timeout(5000)]));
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
      method: request.method, body, headers: {
        authorization: `Bearer ${token}`, accept: "application/json",
        ...(body === undefined ? {} : { "content-type": "application/json" }),
      },
      signal, cache: "no-store", redirect: "error", credentials: "omit",
    });
    if (upstream.status !== 200 && upstream.status !== 202) {
      void upstream.body?.cancel().catch(() => undefined);
      return reject(upstream.status);
    }
    const receipt = parseReceipt(await readScreenJson(upstream, 4096, signal), analysisId, upstream.status);
    if (!receipt) return reject(502);
    return Response.json(receipt, { status: upstream.status, headers: privateHeaders });
  } catch {
    return reject(deadline.aborted ? 504 : 502);
  }
}

export const GET = exchange;
export const POST = exchange;
