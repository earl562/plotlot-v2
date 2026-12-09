import { directoryPage, pickerPage } from "./analysis-picker-contract";
import { readScreenJson } from "./identity-screen-body";

async function readPage<T>(
  path: string,
  q: URLSearchParams,
  parse: (value: unknown, q: URLSearchParams) => T | null,
  signal: AbortSignal,
) {
  const active = AbortSignal.any([signal, AbortSignal.timeout(16_000)]);
  try {
    const response = await fetch(path + "?" + q, {
      signal: active,
      cache: "no-store",
      credentials: "same-origin",
      mode: "same-origin",
      redirect: "error",
    });
    if (response.status !== 200) {
      void response.body?.cancel().catch(() => undefined);
      return { ok: false as const, status: response.status };
    }
    const page = parse(await readScreenJson(response, 64 * 1024, active), q);
    return page ? { ok: true as const, page } : { ok: false as const, status: 502 };
  } catch {
    return { ok: false as const, status: 503 };
  }
}
export function readWorkspaceOptions(after: string | null, signal: AbortSignal) {
  return readPage(
    "/api/me/workspace-options",
    new URLSearchParams(after ? { after } : {}),
    directoryPage,
    signal,
  );
}
export function readAnalysisOptions(
  workspace_id: string,
  filter: { after: string } | { analysis_id: string } | undefined,
  signal: AbortSignal,
) {
  return readPage(
    "/api/analyses",
    new URLSearchParams({ workspace_id, ...filter }),
    pickerPage,
    signal,
  );
}
