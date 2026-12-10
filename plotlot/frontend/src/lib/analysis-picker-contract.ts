import { isUuid } from "./identity-screen-contract";

export type WorkspaceOption = { workspace_id: string; name: string; can_start_identity: boolean };
export type AnalysisOption = {
  workspace_id: string;
  analysis_id: string;
  project_id: string;
  site_id: string;
  name: string;
};
export type Options<T> = { items: T[]; next_cursor: string | null };
export type AnalysisOptions = Options<AnalysisOption> & { can_start_identity: boolean };
export const canonicalId = (v: unknown): v is string => isUuid(v) && v === v.toLowerCase();
const object = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const keys = (v: unknown, ...fields: string[]): v is Record<string, unknown> =>
  object(v) && Object.keys(v).length === fields.length && fields.every((k) => Object.hasOwn(v, k));
const name = (v: unknown): v is string =>
  typeof v === "string" && v.length > 0 && [...v].length <= 200;
function allowed(q: URLSearchParams, fields: string[]) {
  return [...q].every(([k, v]) => fields.includes(k) && q.getAll(k).length === 1 && canonicalId(v));
}
export function directoryQuery(q: URLSearchParams) {
  return allowed(q, ["after"]) ? new URLSearchParams(q) : null;
}
export function pickerQuery(q: URLSearchParams) {
  if (
    !allowed(q, ["workspace_id", "analysis_id", "after"]) ||
    !q.has("workspace_id") ||
    (q.has("analysis_id") && q.has("after"))
  )
    return null;
  const upstream = new URLSearchParams(q);
  upstream.set("view", "identity-picker");
  return upstream;
}
function validRows(ids: string[], cursor: unknown, after: string | null) {
  return (
    ids.length <= 25 &&
    ids.every((id, i) => id > (ids[i - 1] ?? after ?? "")) &&
    (cursor === null || (ids.length > 0 && canonicalId(cursor) && cursor === ids[ids.length - 1]))
  );
}
export function directoryPage(
  v: unknown,
  q = new URLSearchParams(),
): Options<WorkspaceOption> | null {
  if (!keys(v, "items", "next_cursor") || !Array.isArray(v.items) || v.items.length > 25)
    return null;
  const items: WorkspaceOption[] = [];
  for (const r of v.items) {
    if (
      !keys(r, "workspace_id", "name", "can_start_identity") ||
      !canonicalId(r.workspace_id) ||
      !name(r.name) ||
      typeof r.can_start_identity !== "boolean"
    )
      return null;
    items.push({
      workspace_id: r.workspace_id,
      name: r.name,
      can_start_identity: r.can_start_identity,
    });
  }
  const c = v.next_cursor;
  return (c === null || canonicalId(c)) &&
    validRows(
      items.map((r) => r.workspace_id),
      c,
      q.get("after"),
    )
    ? { items, next_cursor: c }
    : null;
}
export function pickerPage(v: unknown, q: URLSearchParams): AnalysisOptions | null {
  if (
    !keys(v, "items", "next_cursor", "can_start_identity") ||
    typeof v.can_start_identity !== "boolean" ||
    !Array.isArray(v.items) ||
    v.items.length > 25
  )
    return null;
  const items: AnalysisOption[] = [];
  const exact = q.get("analysis_id");
  if (exact && (v.items.length > 1 || v.next_cursor !== null)) return null;
  for (const r of v.items) {
    if (
      !keys(r, "workspace_id", "analysis_id", "project_id", "site_id", "name") ||
      !canonicalId(r.workspace_id) ||
      r.workspace_id !== q.get("workspace_id") ||
      !canonicalId(r.analysis_id) ||
      (exact && r.analysis_id !== exact) ||
      !canonicalId(r.project_id) ||
      !canonicalId(r.site_id) ||
      !name(r.name)
    )
      return null;
    items.push({
      workspace_id: r.workspace_id,
      analysis_id: r.analysis_id,
      project_id: r.project_id,
      site_id: r.site_id,
      name: r.name,
    });
  }
  const c = v.next_cursor;
  return (c === null || canonicalId(c)) &&
    validRows(
      items.map((r) => r.analysis_id),
      c,
      q.get("after"),
    )
    ? { items, next_cursor: c, can_start_identity: v.can_start_identity }
    : null;
}
