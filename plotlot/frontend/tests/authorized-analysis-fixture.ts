// Synthetic, controlled upstream only. It never contacts a real customer, provider or database.
import { createServer } from "node:http";
import { once } from "node:events";
import { createLocalJWKSet, jwtVerify } from "jose";
export const ids = {
  workspace: "10000000-0000-4000-8000-000000000001",
  project: "20000000-0000-4000-8000-000000000002",
  site: "30000000-0000-4000-8000-000000000003",
  analysis: "40000000-0000-4000-8000-000000000004",
  other: "50000000-0000-4000-8000-000000000005",
};
export const analysisPath = `/projects/${ids.project}/sites/${ids.site}/analyses/${ids.analysis}?workspace_id=${ids.workspace}`;
export const fingerprint = "7".repeat(64);
export type FixtureMode =
  | "normal"
  | "uncertain"
  | "conflict"
  | "input"
  | "invalid-receipt"
  | "directory-race";
export async function startControlledHost() {
  const issuer = "http://127.0.0.1:" + (process.env.PLOTLOT_TASK8_JWKS_PORT ?? "58765");
  const jwks = createLocalJWKSet(await (await fetch(issuer + "/jwks.json")).json());
  const state = {
    mode: "normal" as FixtureMode,
    revoked: false,
    recorded: false,
    packetApproved: false,
    mapMode: "split" as "split" | "missing" | "parcel-only" | "unavailable",
    mapReads: 0,
    posts: [] as string[],
    reads: 0,
  };
  const server = createServer(async (req, res) => {
    const reply = (status: number, body: unknown) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(body));
    };
    try {
      const token = req.headers.authorization?.match(/^Bearer (\S+)$/)?.[1];
      if (!token) return reply(401, {});
      const { payload } = await jwtVerify(token, jwks, {
        issuer,
        audience: "plotlot-local",
        algorithms: ["RS256"],
      });
      const member =
        !state.revoked &&
        payload.org_id === "tenant-a" &&
        ["tenant-a-viewer", "tenant-a-analyst"].includes(payload.sub ?? "");
      const start = member && payload.sub === "tenant-a-analyst";
      const url = new URL(req.url ?? "/", "http://127.0.0.1");
      if (url.pathname === "/api/v1/me/workspace-options") {
        if (state.mode === "directory-race") return reply(409, {});
        return reply(200, {
          items: member
            ? [{ workspace_id: ids.workspace, name: "Field office", can_start_identity: start }]
            : [],
          next_cursor: null,
        });
      }
      if (!member || url.searchParams.get("workspace_id") !== ids.workspace) return reply(403, {});
      if (
        url.pathname === "/api/v1/analyses" &&
        url.searchParams.get("view") === "identity-picker"
      ) {
        const id = url.searchParams.get("analysis_id");
        const row = {
          workspace_id: ids.workspace,
          project_id: ids.project,
          site_id: ids.site,
          analysis_id: ids.analysis,
          name: "Cypress test parcel",
        };
        return reply(200, {
          items: !id || id === ids.analysis ? [row] : [],
          next_cursor: null,
          can_start_identity: start,
        });
      }
      if (req.method === "GET" && url.pathname === `/api/v1/analyses/${ids.analysis}/parcel-map`) {
        state.mapReads++;
        if (state.mapMode === "unavailable") return reply(503, {detail: "upstream test diagnostic"});
        if (state.mapMode === "missing") return reply(404, {detail: "Parcel map evidence unavailable"});
        const noBoundary = state.mapMode === "parcel-only";
        return reply(200, {
          parcel_id: "00504406", snapshot_date: "2026-12-08", lot_area_sqft: 10000.25,
          parcel_source_sha256: "a".repeat(64), jurisdiction_source_sha256: noBoundary ? null : "b".repeat(64),
          mapped_areas: noBoundary ? [] : [{name: "Cornelius", fraction: 0.73919}, {name: "Huntersville", fraction: 0.25873},
            {name: "Mecklenburg", fraction: 0.00208}], single_mapped_label: null,
        });
      }
      if (req.method === "GET" && url.pathname === `/api/v1/analyses/${ids.analysis}/deal-decisions`)
        return reply(200, { analysis_id: ids.analysis, run_id: "engrun_" + ids.analysis,
          revision: state.packetApproved ? 3 : 2, parent_sha256: fingerprint,
          revision_sha256: "a".repeat(64), packet_sha256: "b".repeat(64),
          stage: state.packetApproved ? "packet-approved" : "packet-recorded", release_status: "blocked" });
      if (url.pathname !== `/api/v1/analyses/${ids.analysis}/identity-screen`)
        return reply(404, {});
      if (req.method === "POST") {
        if (!start) return reply(403, {});
        let raw = "";
        for await (const chunk of req) raw += chunk;
        const command = JSON.parse(raw);
        state.posts.push(command.idempotency_key);
        if (state.mode === "input") return reply(422, {});
        if (state.mode === "conflict") return reply(409, {});
        if (state.mode === "invalid-receipt") return reply(200, { price: 999 });
        if (state.mode === "uncertain")
          return reply(202, {
            analysis_id: ids.analysis,
            run_id: "engrun_" + ids.analysis,
            state: "dispatch-uncertain",
            code: "runner-busy",
          });
        state.recorded = true;
      } else state.reads++;
      return state.recorded
        ? reply(200, {
            analysis_id: ids.analysis,
            run_id: "engrun_" + ids.analysis,
            state: "recorded",
            code: "identity-unavailable",
            revision: 1,
            payload_sha256: fingerprint,
            pricing_status: "unpriced",
            release_status: "blocked",
          })
        : reply(404, {});
    } catch {
      return reply(401, {});
    }
  });
  server.listen(58766, "127.0.0.1");
  await once(server, "listening");
  return {
    state,
    close: async () => {
      server.close();
      await once(server, "close");
    },
  };
}
