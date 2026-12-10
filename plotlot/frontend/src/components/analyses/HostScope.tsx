"use client";
import { useAuth } from "@clerk/nextjs";
import { Fragment, useEffect, useState, type ReactNode } from "react";

export function AnalysisFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-8 text-[var(--text-primary)] sm:px-8 sm:py-12">
      <h1 className="mb-7 text-3xl font-semibold tracking-tight">{title}</h1>
      <HostScope>{children}</HostScope>
    </main>
  );
}
export const subheading = "mb-3 text-xl font-semibold";
export const quiet = "text-[var(--text-secondary)]";
export const control =
  "inline-flex min-h-11 items-center rounded px-3 font-medium underline underline-offset-4 hover:bg-[var(--bg-inset)] focus-visible:outline-2 focus-visible:outline-offset-2";
export const primary =
  "inline-flex min-h-11 items-center rounded bg-[var(--text-primary)] px-4 font-semibold text-[var(--bg-primary)] focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";

function ClerkScope({ children }: { children: ReactNode }) {
  const { isLoaded, userId, orgId, sessionId } = useAuth();
  if (!isLoaded) return <p role="status">Checking your session…</p>;
  if (!userId || !sessionId) return <p role="status">Sign in to see host workspaces.</p>;
  if (!orgId) return <p role="status">Select an organization to see its host workspaces.</p>;
  return <Fragment key={JSON.stringify([sessionId, userId, orgId])}>{children}</Fragment>;
}
// The no-Clerk path still goes through the BFF's mandatory server authentication.
// Discard page-local private data on session change, return from background or BFCache restore.
export function HostScope({ children }: { children: ReactNode }) {
  const [lease, setLease] = useState(0);
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const renew = () => setLease((x) => x + 1);
    const visibility = () => {
      setVisible(!document.hidden);
      renew();
    };
    const show = (e: PageTransitionEvent) => {
      if (e.persisted) visibility();
    };
    const hide = () => setVisible(false);
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("pageshow", show);
    window.addEventListener("pagehide", hide);
    window.addEventListener("focus", renew);
    return () => {
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("pageshow", show);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("focus", renew);
    };
  }, []);
  if (!visible) return <p role="status">Checking access…</p>;
  const current = <Fragment key={lease}>{children}</Fragment>;
  return process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ? (
    <ClerkScope>{current}</ClerkScope>
  ) : (
    current
  );
}
export function ReadFailure({ status, retry }: { status: number; retry: () => void }) {
  return (
    <div role="status">
      <p>
        {status === 401
          ? "Sign in to see this workspace."
          : status === 403
            ? "You don’t have access to this workspace."
            : status === 422
              ? "This selection is invalid."
              : "Couldn’t check host access."}
      </p>
      <button type="button" className={control} onClick={retry}>
        Check access again
      </button>
    </div>
  );
}
