"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { readAnalysisOptions } from "@/lib/analysis-picker";
import { canonicalId } from "@/lib/analysis-picker-contract";
import {
  readIdentityScreen,
  startIdentityScreen,
  type IdentityScreenResult,
} from "@/lib/identity-screen";
import { control, primary, quiet, ReadFailure, subheading } from "./HostScope";
import { ParcelMapEvidence } from "./ParcelMapEvidence";

export type AnalysisPath = {
  workspaceId: string;
  projectId: string;
  siteId: string;
  analysisId: string;
};
const outcomes = {
  "identity-unavailable": "Parcel identity was unavailable from the configured sources.",
  "identity-conflict": "The sources disagree on parcel identity.",
  "identity-ambiguous": "The screen found more than one possible parcel.",
  "unsupported-scope": "This location is outside the supported identity scope.",
  "requested-scope-complete": "The requested identity check finished.",
  "run-window-invalid": "The evidence time window was not valid.",
};
function Receipt({ result }: { result: Extract<IdentityScreenResult, { kind: "recorded" }> }) {
  const r = result.receipt;
  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-lg font-semibold">Historical identity screen</h3>
        <p className={quiet}>
          Revision {r.revision} records the initial check. Later edits to the site do not change it.
        </p>
      </div>
      <p>{outcomes[r.code]}</p>
      <dl className="space-y-3">
        <div>
          <dt className="font-medium">Pricing and release</dt>
          <dd>Unpriced · Release blocked</dd>
        </div>
        <div>
          <dt className="font-medium">Revision fingerprint (SHA-256)</dt>
          <dd className="break-all font-mono text-sm">{r.payload_sha256}</dd>
        </div>
      </dl>
    </div>
  );
}
function PacketReview({scope, run, denied}: {
  scope: AnalysisPath; run: string; denied: (status: number) => void;
}) {
  const [label, setLabel] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function checkPacket() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLabel("Checking comp review…");
    try {
      const query = new URLSearchParams({workspace_id: scope.workspaceId, run_id: run});
      const res = await fetch(`/api/analyses/${scope.analysisId}/packet-status?${query}`, {
        cache: "no-store", signal: controller.signal, redirect: "error",
      });
      if (controller.signal.aborted) return;
      if (res.status === 401 || res.status === 403) return denied(res.status);
      if (res.status === 404) {
        const unavailable = await res.json();
        if (controller.signal.aborted) return;
        if (unavailable?.code !== "not-found") throw new Error();
        return setLabel("No comp review is available for this run.");
      }
      if (!res.ok) throw new Error();
      const row = await res.json();
      if (controller.signal.aborted) return;
      if (row?.release_status !== "blocked" || !Number.isSafeInteger(row.revision) ||
          row.revision < 2 || !["packet-recorded", "packet-approved"].includes(row.stage)) throw new Error();
      setLabel(row.stage === "packet-approved"
        ? "Comp packet approved. No acquisition price has been released."
        : "Comp packet recorded. Approval is pending; no acquisition price has been released.");
    } catch {
      if (!controller.signal.aborted) setLabel("Comp review could not be checked.");
    }
  }
  return <div><button type="button" className={control} onClick={checkPacket}>Check comp review</button>
    {label && <p>{label}</p>}</div>;
}
function Screen({
  scope,
  canStart,
  denied,
}: {
  scope: AnalysisPath;
  canStart: boolean;
  denied: (status: number) => void;
}) {
  const [state, setState] = useState<IdentityScreenResult | null>(null);
  const [phase, setPhase] = useState<"read" | "start" | null>("read");
  const active = useRef<AbortController | null>(null);
  const key = useRef<string | null>(null);
  const readonlyAfterAttempt = useRef(false);
  const deniedRef = useRef(denied);
  useEffect(() => {
    deniedRef.current = denied;
  }, [denied]);
  function finish(value: IdentityScreenResult, c: AbortController) {
    if (c.signal.aborted || active.current !== c) return;
    active.current = null;
    if (value.kind === "error" && (value.status === 401 || value.status === 403)) {
      deniedRef.current(value.status);
      return;
    }
    if (value.kind === "dispatch-uncertain" || (value.kind === "error" && value.status === 409))
      readonlyAfterAttempt.current = true;
    setState(value);
    setPhase(null);
  }
  const { workspaceId, analysisId } = scope;
  useEffect(() => {
    const c = new AbortController();
    active.current = c;
    void readIdentityScreen({ workspaceId, analysisId }, c.signal).then((v) => finish(v, c));
    return () => {
      active.current?.abort();
      c.abort();
    };
  }, [workspaceId, analysisId]);
  function check() {
    if (active.current) return;
    const c = new AbortController();
    active.current = c;
    setPhase("read");
    setState(null);
    void readIdentityScreen(scope, c.signal).then((v) => finish(v, c));
  }
  function start() {
    if (
      active.current ||
      !canStart ||
      readonlyAfterAttempt.current ||
      state?.kind !== "error" ||
      state.status !== 404
    )
      return;
    key.current ??= crypto.randomUUID();
    const c = new AbortController();
    active.current = c;
    setPhase("start");
    setState(null);
    void startIdentityScreen(scope, key.current, c.signal).then((v) => {
      if (!c.signal.aborted && v.kind === "error" && (v.status === 0 || v.status >= 500))
        readonlyAfterAttempt.current = true;
      finish(v, c);
    });
  }
  const missing = state?.kind === "error" && state.status === 404;
  return (
    <section
      aria-label="Initial identity screen"
      className="mt-7 border-t border-[var(--border-soft)] pt-5"
    >
      <h2 className={subheading}>Initial identity screen</h2>
      <div role="status" className="space-y-3">
        {phase ? (
          <p>
            {phase === "start" ? "Starting the initial check…" : "Checking for a stored screen…"}
          </p>
        ) : state?.kind === "recorded" ? (
          <>
            <Receipt result={state} />
            <PacketReview key={state.receipt.run_id} scope={scope} run={state.receipt.run_id} denied={denied} />
          </>
        ) : state?.kind === "dispatch-uncertain" ? (
          <p>Dispatch is uncertain. Check for the stored screen before taking further action.</p>
        ) : missing ? (
          <p>
            {readonlyAfterAttempt.current
              ? "No recorded result yet. The earlier start may still be processing."
              : "No initial screen has been recorded."}
          </p>
        ) : state?.kind === "error" ? (
          <p>
            {state.status === 422
              ? "Required site or acquisition inputs are missing or invalid. Ask the workspace owner to correct them."
              : state.status === 409
                ? "The start conflicts with an existing operation. Check the stored screen."
                : readonlyAfterAttempt.current
                  ? "The start could not be confirmed. It may already have run; check the stored screen."
                  : "The stored screen could not be read. Check again when the connection is available."}
          </p>
        ) : null}
      </div>
      {!phase && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {missing && canStart && !readonlyAfterAttempt.current && (
            <button type="button" className={primary} onClick={start}>
              Start identity screen
            </button>
          )}
          {missing && !canStart && (
            <p className={quiet}>Read-only access. A workspace analyst can start the screen.</p>
          )}
          <button type="button" className={control} onClick={check}>
            Check stored screen
          </button>
        </div>
      )}
    </section>
  );
}
export function HostAnalysis({ scope }: { scope: AnalysisPath }) {
  const [result, setResult] = useState<Awaited<ReturnType<typeof readAnalysisOptions>> | null>(
    null,
  );
  const [generation, retry] = useState(0);
  const valid = Object.values(scope).every(canonicalId);
  const { workspaceId, analysisId, projectId, siteId } = scope;
  useEffect(() => {
    if (!valid) return;
    const c = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const v = await readAnalysisOptions(workspaceId, { analysis_id: analysisId }, c.signal);
      if (c.signal.aborted) return;
      setResult(v);
      timer = setTimeout(() => void refresh(), 60_000);
    }
    void refresh();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [workspaceId, analysisId, valid, generation]);
  const item = result?.ok ? result.page.items[0] : null;
  const mismatch =
    !valid || (result?.ok && (!item || item.site_id !== siteId || item.project_id !== projectId));
  return (
    <>
      {mismatch ? (
        <p role="status">This link does not match an admitted workspace analysis.</p>
      ) : !result ? (
        <p role="status">Checking workspace access…</p>
      ) : !result.ok ? (
        <ReadFailure
          status={result.status}
          retry={() => {
            setResult(null);
            retry((x) => x + 1);
          }}
        />
      ) : item ? (
        <>
          <p className="text-xl font-medium">{item.name}</p>
          <Screen
            scope={scope}
            canStart={result.page.can_start_identity}
            denied={(status) => setResult({ ok: false, status })}
          />
          <ParcelMapEvidence workspaceId={workspaceId} analysisId={analysisId}
            denied={(status) => setResult({ok: false, status})} />
        </>
      ) : null}
      <Link href="/analyses" prefetch={false} className={control + " mt-7"}>
        Back to analyses
      </Link>
    </>
  );
}
