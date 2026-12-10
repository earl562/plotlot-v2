"use client";
import { useEffect, useRef, useState } from "react";
import { readParcelMapBody, type ParcelMap } from "@/lib/parcel-map";
import { readScreenJson } from "@/lib/identity-screen-body";
import { control, quiet, subheading } from "./HostScope";

const percent = new Intl.NumberFormat("en-US", {style: "percent", maximumFractionDigits: 2});
function areaShare(value: number) {
  const formatted = percent.format(value);
  if (formatted === "0%") return "<0.01%";
  if (formatted === "100%" && value < 1) return ">99.99%";
  return formatted;
}
function MapFacts({row}: {row: ParcelMap}) {
  return <div className="space-y-3">
    <dl className="space-y-2">
      <div><dt className="font-medium">Parcel ID</dt><dd>{row.parcel_id}</dd></div>
      <div><dt className="font-medium">Snapshot captured</dt><dd><time dateTime={row.snapshot_date}>{row.snapshot_date}</time></dd></div>
      <div><dt className="font-medium">Mapped lot area</dt><dd>{row.lot_area_sqft.toLocaleString("en-US", {maximumFractionDigits: 2})} sq ft</dd></div>
    </dl>
    <p>{row.jurisdiction_source_sha256 === null ? "Jurisdiction map unavailable."
      : row.single_mapped_label !== null ? "Single mapped area: " + row.single_mapped_label
      : "No single mapped area is established for this parcel."}</p>
    {row.mapped_areas.length > 0 ? <div>
      <p className="font-medium">Approximate share of parcel area by mapped label</p>
      <ul className="list-inside list-disc">{row.mapped_areas.map(area =>
        <li key={area.name}>{area.name}: {areaShare(area.fraction)}</li>)}</ul>
    </div> : row.jurisdiction_source_sha256 !== null && <p>No mapped label intersects the parcel by positive area.</p>}
    <p>Map labels do not establish legal planning authority. Zoning and capacity are withheld from this map check until the governing authority and applicable rules are verified. This map alone cannot establish an acquisition price.</p>
    <p className={quiet}>Source: <a className="underline" href="https://maps.mecklenburgcountync.gov/openmapping/data.html" referrerPolicy="no-referrer">Mecklenburg County GIS</a>.</p>
    <details>
      <summary className="w-fit cursor-pointer py-2">Source files and fingerprints</summary>
      <dl className="space-y-3">
        <div><dt><a className="underline" href="https://maps.mecklenburgcountync.gov/opendata/ParcelBoundary.zip" referrerPolicy="no-referrer">Parcel boundaries (ZIP)</a> · SHA-256</dt>
          <dd className="break-all font-mono text-sm">{row.parcel_source_sha256}</dd></div>
        {row.jurisdiction_source_sha256 !== null &&
          <div><dt><a className="underline" href="https://maps.mecklenburgcountync.gov/opendata/Administrative.zip" referrerPolicy="no-referrer">Jurisdictions (ZIP)</a> · SHA-256</dt>
            <dd className="break-all font-mono text-sm">{row.jurisdiction_source_sha256}</dd></div>}
      </dl>
    </details>
  </div>;
}
type MapState = {kind: "ready"; row: ParcelMap} | {kind: "idle" | "loading" | "missing" | "error"};
export function ParcelMapEvidence({workspaceId, analysisId, denied}: {
  workspaceId: string; analysisId: string; denied: (status: number) => void;
}) {
  const [state, setState] = useState<MapState>({kind: "idle"});
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function check() {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(17_000)]);
    setState({kind: "loading"});
    try {
      const q = new URLSearchParams({workspace_id: workspaceId});
      const res = await fetch(`/api/analyses/${analysisId}/parcel-map?${q}`, {
        signal, cache: "no-store", credentials: "same-origin", mode: "same-origin", redirect: "error",
      });
      signal.throwIfAborted();
      if (res.status === 401 || res.status === 403) return denied(res.status);
      if (res.status === 404) {
        const error = await readScreenJson(res, 4096, signal);
        signal.throwIfAborted();
        if (error && typeof error === "object" && "code" in error && error.code === "not-found")
          return setState({kind: "missing"});
      }
      if (res.status !== 200) throw Error();
      const row = await readParcelMapBody(res, signal);
      signal.throwIfAborted();
      setState(row ? {kind: "ready", row} : {kind: "error"});
    } catch {
      if (!controller.signal.aborted) setState({kind: "error"});
    }
  }
  return <section aria-label="Parcel map evidence" className="mt-7 border-t border-[var(--border-soft)] pt-5">
    <h2 className={subheading}>Parcel map evidence</h2>
    <button type="button" className={control} onClick={check} disabled={state.kind === "loading"}>Check parcel map</button>
    <div role="status" className="mt-2">
      {state.kind === "loading" ? "Checking dated map evidence…"
        : state.kind === "missing" ? "No dated map evidence is available for this analysis."
        : state.kind === "error" ? "Parcel map evidence could not be checked."
        : state.kind === "ready" ? <MapFacts row={state.row} /> : null}
    </div>
  </section>;
}
