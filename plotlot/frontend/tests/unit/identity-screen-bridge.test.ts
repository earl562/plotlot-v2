// @vitest-environment node
import { once } from "node:events";
import { createServer } from "node:http";
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import { GET, POST } from "@/app/api/analyses/[analysisId]/identity-screen/route";
import { readIdentityScreen, startIdentityScreen } from "@/lib/identity-screen";

const session = vi.hoisted((): { userId: string | null; token: string | null } => ({
  userId: "test-user", token: "verified-test-session",
}));
vi.mock("@clerk/nextjs/server", () => ({
  auth: async () => ({ ...session, getToken: async () => session.token }),
}));

const analysisId = "11111111-1111-4111-8111-111111111111";
const workspaceId = "22222222-2222-4222-8222-222222222222";
const key = "33333333-3333-4333-8333-333333333333";
const scope = { analysisId, workspaceId };
const path = `/api/analyses/${analysisId}/identity-screen?workspace_id=${workspaceId}`;
const app = "https://plotlot.test";
const context = { params: Promise.resolve({ analysisId }) };
const start = { idempotency_key: key, expected_revision: 0 };
const recorded = {
  analysis_id: analysisId, run_id: `engrun_${key}`, state: "recorded", revision: 1,
  code: "identity-unavailable", payload_sha256: "a".repeat(64),
  release_status: "blocked", pricing_status: "unpriced",
};
const uncertain = {
  analysis_id: analysisId, run_id: recorded.run_id, state: "dispatch-uncertain",
  code: "engine-unavailable", revision: null, payload_sha256: null,
  release_status: null, pricing_status: null,
};
const arrivals: { method?: string; body: string }[] = [];
let status = 200;
let payload = "";
let stall = false;
const upstream = createServer(async (req, res) => {
  let body = "";
  for await (const chunk of req) body += chunk.toString();
  arrivals.push({ method: req.method, body });
  if (stall) {
    res.writeHead(200, { "content-type": "application/json" });
    res.write("{");
    return;
  }
  if (req.headers.authorization !== "Bearer verified-test-session" || req.headers.cookie ||
      req.url !== path.replace("/api/", "/api/v1/")) {
    res.writeHead(403).end("private diagnostic");
    return;
  }
  res.writeHead(status, { "content-type": "application/json", location: "/wrong" });
  res.write(payload); // Chunked, without a Content-Length shortcut.
  res.end();
});
let origin: string;
beforeAll(async () => {
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  const address = upstream.address();
  if (!address || typeof address === "string") throw new Error("Missing upstream port");
  origin = `http://127.0.0.1:${address.port}`;
});
afterAll(async () => {
  const closed = once(upstream, "close");
  upstream.close();
  upstream.closeAllConnections();
  await closed;
});
beforeEach(() => {
  session.userId = "test-user";
  session.token = "verified-test-session";
  vi.stubEnv("PLOTLOT_BACKEND_ORIGIN", origin);
  vi.stubEnv("PLOTLOT_APP_ORIGIN", app);
  arrivals.length = 0;
  status = 200;
  payload = JSON.stringify(recorded);
  stall = false;
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.unstubAllEnvs(); });

function request(method: "GET" | "POST", url = app + path, body = JSON.stringify(start), originHeader = app) {
  return new Request(url, {
    method, headers: { origin: originHeader, authorization: "Bearer caller", cookie: "outside=x",
      "content-type": "application/json", "x-forwarded-host": "elsewhere.test" },
    body: method === "POST" ? body : undefined,
  });
}

it("rejects an unsigned caller without sending any upstream request", async () => {
  session.userId = null;
  expect((await POST(request("POST"), context)).status).toBe(401);
  expect(arrivals).toHaveLength(0);
});

it("requires a usable session token even when the SDK returns a signed user", async () => {
  session.token = null;
  expect((await GET(request("GET"), context)).status).toBe(401);
  expect(arrivals).toHaveLength(0);
});

it("never activates the loopback identity path in production even with both test flags", async () => {
  session.userId = null;
  vi.stubEnv("NODE_ENV", "production");
  vi.stubEnv("PLOTLOT_LOCAL_AUTH_INTEGRATION", "1");
  vi.stubEnv("PLOTLOT_LOCAL_AUTH_TEST_ONLY", "1");
  expect((await GET(request("GET"), context)).status).toBe(401);
  expect(arrivals).toHaveLength(0);
});

it.each([
  ["PLOTLOT_BACKEND_ORIGIN", "http://internal.test"],
  ["PLOTLOT_BACKEND_ORIGIN", "https://localhost/path"],
  ["PLOTLOT_APP_ORIGIN", ""],
])("rejects invalid server configuration %s = %s without using a client-supplied fallback", async (name, value) => {
  vi.stubEnv(name, value);
  const response = await POST(request("POST"), context);
  expect(await response.json()).toEqual({ code: "unavailable" });
  expect(response.status).toBe(503);
  expect(arrivals).toHaveLength(0);
});

it.each([
  ["external Origin", path, JSON.stringify(start), "https://elsewhere.test"],
  ["missing Origin", path, JSON.stringify(start), ""],
  ["wrong workspace", path.replace(workspaceId, "org_example"), JSON.stringify(start), app],
  ["duplicate workspace", path + "&workspace_id=" + key, JSON.stringify(start), app],
  ["unexpected query", path + "&destination=elsewhere", JSON.stringify(start), app],
  ["extra body attribute", path, JSON.stringify({ ...start, actor: "owner" }), app],
  ["invalid key", path, JSON.stringify({ ...start, idempotency_key: "000" }), app],
  ["wrong revision", path, JSON.stringify({ ...start, expected_revision: 1 }), app],
  ["malformed JSON", path, "{", app],
  ["oversize request", path, JSON.stringify(start) + " ".repeat(4096), app],
])("rejects %s before dispatch", async (_, url, body, originHeader) => {
  const response = await POST(request("POST", app + url, body, originHeader), context);
  expect([400, 403, 413, 422]).toContain(response.status);
  expect(arrivals).toHaveLength(0);
});

it("rejects a non-UUID analysis selector before dispatch", async () => {
  const response = await GET(request("GET"), { params: Promise.resolve({ analysisId: "bad" }) });
  expect(response.status).toBe(400);
  expect(arrivals).toHaveLength(0);
});

it.each([
  ['"expected_revision":1,"expected_revision":0', '"idempotency_key":' + JSON.stringify(key)],
  ['"expected_revision":1,"\\u0065xpected_revision":0', '"idempotency_key":' + JSON.stringify(key)],
  ['"expected_revision":0', `"idempotency_key":"${analysisId}","idempotency_key":"${key}"`],
  ['"expected_revision":1e-500', '"idempotency_key":' + JSON.stringify(key)],
  ['"expected_revision":0.0', '"idempotency_key":' + JSON.stringify(key)],
])("rejects ambiguous JSON start %# without forwarding a normalized command", async (revision, operation) => {
  const response = await POST(request("POST", app + path, `{${revision},${operation}}`), context);
  expect(response.status).toBe(400);
  expect(arrivals).toHaveLength(0);
});

it.each([
  ['"release_status":"blocked"', '"release_status":"released","\\u0072elease_status":"blocked"'],
  ['"analysis_id":', '"analysis_id":"wrong","analysis_id":'],
  ['"revision":1', '"revision":1.00000000000000001'],
  ['"revision":1', '"revision":1e0'],
])("rejects an ambiguous JSON receipt %# instead of displaying revision one", async (field, ambiguous) => {
  payload = JSON.stringify(recorded).replace(field, ambiguous);
  const response = await GET(request("GET"), context);
  expect(response.status).toBe(502);
  expect(await response.json()).toEqual({ code: "invalid-response" });
});

it("accepts same public Origin behind a reverse proxy without trusting forwarded Host", async () => {
  const response = await POST(request("POST", "http://internal.test" + path), context);
  expect(response.status).toBe(200);
  expect(await response.json()).toEqual(recorded);
  expect(response.headers.get("cache-control")).toContain("no-store");
  expect(arrivals.map(r => JSON.parse(r.body))).toEqual([start]);
});

it.each([
  [200, JSON.stringify({ ...recorded, pricing_status: "ready" }), 502],
  [200, JSON.stringify({ ...recorded, offer: 100_000 }), 502],
  [200, JSON.stringify({ ...recorded, analysis_id: key }), 502],
  [200, JSON.stringify({ ...recorded, payload_sha256: "invalid" }), 502],
  [202, JSON.stringify(recorded), 502],
  [200, JSON.stringify(uncertain), 502],
  [202, JSON.stringify({ ...uncertain, revision: 1 }), 502],
  [200, "<html>private diagnostic</html>", 502],
  [200, " ".repeat(65536) + JSON.stringify(recorded), 502],
  [303, "private diagnostic", 502],
  [401, "private diagnostic", 401],
  [403, "private diagnostic", 403],
  [404, "private diagnostic", 404],
  [409, "private diagnostic", 409],
  [503, "private diagnostic", 503],
])("sanitizes response case %# (upstream %i)", async (code, body, expected) => {
  status = code;
  payload = body;
  const response = await GET(request("GET"), context);
  expect(response.status).toBe(expected);
  const codes: Record<number, string> = {
    401: "authentication-required", 403: "forbidden", 404: "not-found", 409: "conflict",
    502: "invalid-response", 503: "unavailable",
  };
  expect(await response.json()).toEqual({ code: codes[expected] });
  expect(response.headers.get("location")).toBeNull();
  expect(arrivals).toHaveLength(1);
});

it("bounds a stalled upstream response body without redispatch", async () => {
  stall = true;
  const nativeTimeout = AbortSignal.timeout.bind(AbortSignal);
  vi.spyOn(AbortSignal, "timeout").mockImplementation(() => nativeTimeout(100));
  const response = await POST(request("POST"), context);
  expect(response.status).toBe(504);
  expect(arrivals).toHaveLength(1);
});

it.each([401, 403])("returns denied access for middleware HTTP %s without exposing its response body", async status => {
  vi.stubGlobal("fetch", async () => new Response("<html>private sign-in details</html>", { status }));
  expect(await readIdentityScreen(scope)).toEqual({
    kind: "error", status, code: status === 401 ? "authentication-required" : "forbidden",
  });
});

it("does not interpret a missing-route HTML page as an absent initial screen", async () => {
  vi.stubGlobal("fetch", async () => new Response("<html>not found</html>", { status: 404 }));
  expect(await readIdentityScreen(scope)).toEqual({ kind: "error", status: 502, code: "invalid-response" });
});

it("preserves the original operation key and reads the initial revision after dispatch uncertainty", async () => {
  // Only supply the browser's relative-URL resolution; the route fetches over real TCP.
  const transport = globalThis.fetch;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, options?: RequestInit) => {
    if (typeof input !== "string" || !input.startsWith("/")) return transport(input, options);
    const req = new Request(new URL(input, app), options);
    req.headers.set("origin", app);
    return req.method === "POST" ? POST(req, context) : GET(req, context);
  });
  status = 202;
  payload = JSON.stringify(uncertain);
  expect(await startIdentityScreen(scope, key)).toMatchObject({ kind: "dispatch-uncertain", receipt: uncertain });
  expect(arrivals).toHaveLength(1);
  status = 200;
  payload = JSON.stringify(recorded);
  expect(await readIdentityScreen(scope)).toEqual({ kind: "recorded", receipt: recorded });
  expect(await startIdentityScreen(scope, key)).toEqual({ kind: "recorded", receipt: recorded });
  expect(arrivals.map(r => [r.method, r.body && JSON.parse(r.body)])).toEqual([
    ["POST", start], ["GET", ""], ["POST", start],
  ]);
});
