// @vitest-environment node
import { afterEach, expect, it, vi } from "vitest";
import { GET } from "@/app/api/analyses/[analysisId]/parcel-map/route";

const id = "40000000-0000-4000-8000-000000000004";
const workspace = "10000000-0000-4000-8000-000000000001";
const query = "workspace_id=" + workspace;
const split = {
  parcel_id: "00504406", snapshot_date: "2026-12-08", lot_area_sqft: 1574.3,
  parcel_source_sha256: "a".repeat(64), jurisdiction_source_sha256: "b".repeat(64),
  mapped_areas: [{name: "Cornelius", fraction: 0.73}, {name: "Mecklenburg", fraction: 0.31}],
  single_mapped_label: null,
};
const host = vi.hoisted(() => vi.fn());
vi.mock("@/lib/admitted-host-server", async (original) => ({
  ...await original<typeof import("@/lib/admitted-host-server")>(), hostAccess: host,
}));
function read(q = query, analysisId = id) {
  return GET(new Request("http://localhost/api/analyses/" + id + "/parcel-map?" + q),
    {params: Promise.resolve({analysisId})});
}
function serve(response: Response) {
  host.mockResolvedValue({token: "controlled", origin: "https://backend.example"});
  const fetcher = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}
afterEach(() => { vi.unstubAllGlobals(); host.mockReset(); });

it.each([
  ["overlap", split],
  ["gap", {...split, mapped_areas: [{name: "Charlotte", fraction: 0.3}]}],
  ["no overlap", {...split, mapped_areas: []}],
  ["parcel only", {...split, mapped_areas: [], jurisdiction_source_sha256: null}],
  ["single", {...split, mapped_areas: [{name: "Charlotte", fraction: 1}], single_mapped_label: "Charlotte"}],
])("returns only dated evidence from the admitted analysis: %s", async (_name, row) => {
  const upstream = serve(Response.json(row));
  const result = await read();
  expect(result.status).toBe(200);
  expect(await result.json()).toEqual(row);
  expect(result.headers.get("cache-control")).toBe("private, no-store");
  const [url, init] = upstream.mock.calls[0];
  expect(String(url)).toBe("https://backend.example/api/v1/analyses/" + id + "/parcel-map?" + query);
  expect(init).toMatchObject({cache: "no-store", redirect: "error", credentials: "omit"});
  expect(new Headers(init.headers).get("authorization")).toBe("Bearer controlled");
});

it.each([
  [query + "&parcel_id=00504406", id], [query + "&source=local", id],
  [query + "&" + query, id], ["", id], ["workspace_id=nope", id], [query, "../other"],
])("rejects unscoped or caller-selected input %s", async (q, analysisId) => {
  const upstream = serve(Response.json(split));
  expect((await read(q, analysisId)).status).toBe(400);
  expect(upstream).not.toHaveBeenCalled();
});

it.each([
  {...split, parcel_id: "００５０４４０６"}, {...split, snapshot_date: "2026-02-31"},
  {...split, parcel_source_sha256: "a"}, {...split, lot_area_sqft: 0}, {...split, price: 9},
  {...split, single_mapped_label: "Cornelius"},
  {...split, jurisdiction_source_sha256: null},
  {...split, mapped_areas: [{name: "C", fraction: 0.2}], single_mapped_label: "C"},
  {...split, mapped_areas: [{name: "C", fraction: -0.1}]},
  {...split, mapped_areas: [{name: "B", fraction: 1}, {name: "A", fraction: 1}]},
  {...split, mapped_areas: [{name: "A", fraction: 1}, {name: "A", fraction: 1}]},
  {...split, mapped_areas: [{name: "C", fraction: 0.5, secret: true}]},
])("rejects malformed or contradictory map evidence %#", async row => {
  serve(Response.json(row));
  const response = await read();
  expect(response.status).toBe(502);
  expect(await response.json()).toEqual({code: "invalid-response"});
});

it.each(["oversize", "duplicate", "wrong MIME"])("rejects %s map wire body", async mode => {
  let body = JSON.stringify(split);
  if (mode === "oversize") body = " ".repeat(65536) + body;
  if (mode === "duplicate") body = body.replace('"parcel_id":', '"parcel_id":"11111111","parcel_id":');
  serve(new Response(body, { headers: {"content-type": mode === "wrong MIME" ? "text/plain" : "application/json"} }));
  expect((await read()).status).toBe(502);
});
it.each([[401,401], [403,403], [503,503], [500,502], [307,502]])("redacts upstream %i", async (status, expected) => {
  serve(Response.json({secret:"upstream-only"}, {status}));
  const result = await read();
  expect(result.status).toBe(expected);
  expect(await result.text()).not.toContain("upstream-only");
  expect(result.headers.get("cache-control")).toContain("no-store");
});
it.each([["Parcel map evidence unavailable",404], ["Not Found",502]])("distinguishes host 404: %s", async (detail, expected) => {
  serve(Response.json({detail}, {status: 404}));
  expect((await read()).status).toBe(expected);
});
it("does not read upstream on denied host access", async () => {
  const upstream = serve(Response.json(split));
  host.mockResolvedValue(Response.json({code: "forbidden"}, {status: 403}));
  expect((await read()).status).toBe(403);
  expect(upstream).not.toHaveBeenCalled();
});
