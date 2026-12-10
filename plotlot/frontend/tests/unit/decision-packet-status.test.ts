import { expect, it } from "vitest";
import { parsePacketStatus } from "../../src/lib/decision-packet-status";

it("shows packet approval only for the matching analysis and run, without promoting a price", () => {
  const analysis = "40000000-0000-4000-8000-000000000004";
  const run = "engrun_10000000-0000-4000-8000-000000000001";
  const packet = { analysis_id: analysis, run_id: run, revision: 3,
    revision_sha256: "a".repeat(64), parent_sha256: "b".repeat(64), packet_sha256: "c".repeat(64),
    stage: "packet-approved", release_status: "blocked" };
  expect(parsePacketStatus(packet, analysis, run)).toEqual({
    stage: "packet-approved", revision: 3, release_status: "blocked" });
  for (const change of [{run_id: run.replace(/1$/, "2")}, {analysis_id: run.slice(7)},
    {release_status: "released"}, {price: 250000}, {parent_sha256: ""}]) {
    expect(parsePacketStatus({...packet, ...change}, analysis, run)).toBeNull();
  }
});
