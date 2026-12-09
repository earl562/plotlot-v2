import { auth } from "@clerk/nextjs/server";
import { cookies } from "next/headers";
import { screenError } from "@/lib/identity-screen-contract";
import {
  localIntegrationConfiguration,
  localIntegrationRequestHasTrustedLoopbackHost,
  localIntegrationSessionCookie,
  verifyLocalIntegrationToken,
} from "@/lib/local-integration-auth";

type LocalConfig = ReturnType<typeof localIntegrationConfiguration>;
export const privateHeaders = {
  "cache-control": "private, no-store",
  "x-content-type-options": "nosniff",
};

export function reject(status: number) {
  const error = screenError(status);
  return Response.json({ code: error.code }, { status: error.status, headers: privateHeaders });
}

/** HTTP bearer transport is permitted only on loopback in a nonproduction process. */
function configuredOrigin(value: string | undefined) {
  if (!value || !URL.canParse(value)) return null;
  const url = new URL(value);
  if (url.username || url.password || url.pathname !== "/" || url.search || url.hash) return null;
  if (url.protocol === "https:") return url.origin;
  return process.env.NODE_ENV !== "production" &&
    url.protocol === "http:" &&
    ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
    ? url.origin
    : null;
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

export async function hostAccess(
  request: Request,
): Promise<Response | { token: string; origin: string }> {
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
  return { token, origin };
}
