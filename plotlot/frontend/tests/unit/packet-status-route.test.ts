// @vitest-environment node
import { afterEach, expect, it, vi } from "vitest";
import { GET } from "@/app/api/analyses/[analysisId]/packet-status/route";

vi.mock("@/lib/admitted-host-server", () => ({
  hostAccess: async () => ({ token: "test-only", origin: "http://localhost" }),
  privateHeaders: {"cache-control": "private, no-store"},
  reject: (status: number) => Response.json({}, { status }),
}));
afterEach(() => vi.unstubAllGlobals());

it.each([
  ["Governed decision evidence unavailable", 404],
  ["Not Found", 502],
  ["Recorded identity parent required", 502],
])("distinguishes the host's 404 reason: %s", async (detail, expected) => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ detail }, { status: 404 })));
  const id = "40000000-0000-4000-8000-000000000004";
  const result = await GET(new Request(
    `http://localhost/api/analyses/${id}/packet-status?workspace_id=${id}&run_id=engrun_${id}`
  ), {params: Promise.resolve({analysisId: id})});
  expect(result.status).toBe(expected);
});
