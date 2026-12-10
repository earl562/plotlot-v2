"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { readAnalysisOptions, readWorkspaceOptions } from "@/lib/analysis-picker";
import type { WorkspaceOption } from "@/lib/analysis-picker-contract";
import { control, quiet, ReadFailure, subheading } from "./HostScope";

function AnalysisList({ workspace }: { workspace: WorkspaceOption }) {
  const [after, setAfter] = useState<string | null>(null);
  const [count, retry] = useState(0);
  const [result, setResult] = useState<Awaited<ReturnType<typeof readAnalysisOptions>> | null>(
    null,
  );
  useEffect(() => {
    const c = new AbortController();
    void readAnalysisOptions(workspace.workspace_id, after ? { after } : undefined, c.signal).then(
      (v) => {
        if (!c.signal.aborted) setResult(v);
      },
    );
    return () => c.abort();
  }, [workspace.workspace_id, after, count]);
  const load = (cursor: string | null) => {
    setResult(null);
    setAfter(cursor);
    retry((x) => x + 1);
  };
  return (
    <section aria-label="Workspace analyses">
      <h2 className={subheading}>Analyses in {workspace.name}</h2>
      {!result ? (
        <p role="status">Loading analyses…</p>
      ) : !result.ok ? (
        <ReadFailure status={result.status} retry={() => load(after)} />
      ) : (
        <>
          {!result.page.items.length && (
            <p>
              No linked analyses in this workspace. Ask the workspace owner to add an eligible site
              and analysis.
            </p>
          )}
          <ul className="divide-y divide-[var(--border-soft)]">
            {result.page.items.map((r) => (
              <li key={r.analysis_id}>
                <Link
                  prefetch={false}
                  className={control}
                  href={`/projects/${r.project_id}/sites/${r.site_id}/analyses/${r.analysis_id}?workspace_id=${r.workspace_id}`}
                >
                  {r.name}
                </Link>
              </li>
            ))}
          </ul>
          {result.page.next_cursor && (
            <button type="button" className={control} onClick={() => load(result.page.next_cursor)}>
              Next analyses
            </button>
          )}
          {after && (
            <button type="button" className={control} onClick={() => load(null)}>
              First analyses
            </button>
          )}
        </>
      )}
    </section>
  );
}
export function HostDirectory() {
  const [after, setAfter] = useState<string | null>(null);
  const [count, retry] = useState(0);
  const [result, setResult] = useState<Awaited<ReturnType<typeof readWorkspaceOptions>> | null>(
    null,
  );
  const [selected, select] = useState<WorkspaceOption | null>(null);
  useEffect(() => {
    const c = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const v = await readWorkspaceOptions(after, c.signal);
      if (c.signal.aborted) return;
      setResult(v);
      select((old) =>
        old && v.ok
          ? (v.page.items.find((r) => r.workspace_id === old.workspace_id) ?? null)
          : null,
      );
      timer = setTimeout(() => void refresh(), 60_000);
    }
    void refresh();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [after, count]);
  const load = (cursor: string | null) => {
    select(null);
    setResult(null);
    setAfter(cursor);
    retry((x) => x + 1);
  };
  return (
    <div className="space-y-9">
      <section aria-label="Host workspaces">
        <h2 className={subheading}>Host workspaces</h2>
        {!result ? (
          <p role="status">Checking your workspaces…</p>
        ) : !result.ok ? (
          <ReadFailure status={result.status} retry={() => load(after)} />
        ) : (
          <>
            {!result.page.items.length ? (
              <p>
                No host workspaces are assigned to you in this organization. Ask a workspace owner
                for access.
              </p>
            ) : (
              <>
                <label htmlFor="host-workspace" className={quiet}>
                  Choose a workspace to see its linked analyses.
                </label>
                <select
                  id="host-workspace"
                  className="mt-2 block min-h-11 w-full rounded border border-[var(--border)] bg-[var(--bg-surface)] px-3 sm:max-w-md"
                  value={selected?.workspace_id ?? ""}
                  onChange={(e) =>
                    select(result.page.items.find((r) => r.workspace_id === e.target.value) ?? null)
                  }
                >
                  <option value="">Select a host workspace</option>
                  {result.page.items.map((w) => (
                    <option key={w.workspace_id} value={w.workspace_id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </>
            )}
            {result.page.next_cursor && (
              <button
                type="button"
                className={control}
                onClick={() => load(result.page.next_cursor)}
              >
                Next workspaces
              </button>
            )}
            {after && (
              <button type="button" className={control} onClick={() => load(null)}>
                First workspaces
              </button>
            )}
          </>
        )}
      </section>
      {selected && <AnalysisList key={selected.workspace_id} workspace={selected} />}
    </div>
  );
}
