import { hostAccess, privateHeaders, reject } from "./admitted-host-server";
import { directoryPage, directoryQuery, pickerPage, pickerQuery } from "./analysis-picker-contract";
import { readScreenJson } from "./identity-screen-body";

/** Two private, fixed GETs; no caller-provided route, credentials or headers are forwarded. */
export async function admittedOptions(request: Request, operation: "directory" | "analyses") {
  const search = new URL(request.url).searchParams;
  const directory = operation === "directory";
  const query = directory ? directoryQuery(search) : pickerQuery(search);
  if (!query || request.method !== "GET") return reject(422);
  const access = await hostAccess(request);
  if (access instanceof Response) return access;
  const url = new URL(
    directory ? "/api/v1/me/workspace-options" : "/api/v1/analyses",
    access.origin,
  );
  url.search = query.toString();
  const deadline = AbortSignal.timeout(10_000);
  const signal = AbortSignal.any([request.signal, deadline]);
  try {
    const result = await fetch(url, {
      headers: { authorization: "Bearer " + access.token, accept: "application/json" },
      signal,
      cache: "no-store",
      redirect: "error",
      credentials: "omit",
    });
    if (result.status !== 200) {
      void result.body?.cancel().catch(() => undefined);
      return reject(result.status);
    }
    const raw = await readScreenJson(result, 64 * 1024, signal);
    const page = directory ? directoryPage(raw, search) : pickerPage(raw, search);
    return page ? Response.json(page, { headers: privateHeaders }) : reject(502);
  } catch {
    return reject(deadline.aborted ? 504 : 502);
  }
}
