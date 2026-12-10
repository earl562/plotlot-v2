// @vitest-environment node
import { once } from "node:events";
import { createServer } from "node:http";
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import { GET as directory } from "@/app/api/me/workspace-options/route";
import { GET as picker } from "@/app/api/analyses/route";
const session = vi.hoisted(() => ({ userId: "user" as string | null }));
vi.mock("@clerk/nextjs/server", () => ({
  auth: async () => ({ ...session, getToken: async () => "server-issued" }),
}));
const w = "aaaaaaaa-0000-4000-8000-000000000001";
const rows = JSON.stringify({ items: [], next_cursor: null });
const paths: string[] = [];
let payload = rows,
  status = 200,
  origin = "";
const host = createServer((req, res) => {
  paths.push(req.url ?? "");
  if (req.headers.authorization !== "Bearer server-issued" || req.headers.cookie)
    return res.writeHead(403).end();
  res
    .writeHead(status, { "content-type": "application/json", location: "/redirect-target" })
    .end(payload);
});
beforeAll(async () => {
  host.listen(0, "127.0.0.1");
  await once(host, "listening");
  const addr = host.address();
  if (!addr || typeof addr === "string") throw Error("no test port");
  origin = "http://127.0.0.1:" + addr.port;
});
afterAll(async () => {
  const closed = once(host, "close");
  host.close();
  host.closeAllConnections();
  await closed;
});
beforeEach(() => {
  paths.length = 0;
  status = 200;
  payload = rows;
  session.userId = "user";
  vi.stubEnv("PLOTLOT_BACKEND_ORIGIN", origin);
});
afterEach(() => vi.unstubAllEnvs());
const request = (path: string) =>
  new Request("https://app.invalid" + path, {
    headers: {
      authorization: "Bearer caller",
      cookie: "caller=yes",
      "x-forwarded-host": "untrusted.invalid",
    },
  });
it("serves only authenticated fixed GET paths with no-store", async () => {
  const res = await directory(request("/api/me/workspace-options"));
  expect(res.status).toBe(200);
  expect(res.headers.get("cache-control")).toContain("no-store");
  expect(await res.json()).toEqual({ items: [], next_cursor: null });
  payload = JSON.stringify({ items: [], next_cursor: null, can_start_identity: false });
  expect((await picker(request("/api/analyses?workspace_id=" + w))).status).toBe(200);
  expect(paths).toEqual([
    "/api/v1/me/workspace-options",
    "/api/v1/analyses?workspace_id=" + w + "&view=identity-picker",
  ]);
});
it("never contacts the host for unsigned or malformed selectors", async () => {
  session.userId = null;
  expect((await directory(request("/api/me/workspace-options"))).status).toBe(401);
  expect((await directory(request("/api/me/workspace-options?user_id=invented"))).status).toBe(422);
  expect((await picker(request("/api/analyses?workspace_id=" + w + "&view=raw"))).status).toBe(422);
  expect(paths).toEqual([]);
});
it.each([
  "duplicate",
  "oversize",
  "redirect",
  "metadata",
  "denied",
])("rejects %s without reflecting bodies", async (mode) => {
  payload =
    mode === "duplicate"
      ? '{"items":[],"items":[],"next_cursor":null}'
      : mode === "oversize"
        ? " ".repeat(66000) + rows
        : '{"items":[],"next_cursor":null,"metadata_json":"secret"}';
  if (mode === "redirect") status = 302;
  if (mode === "denied") status = 403;
  const res = await directory(request("/api/me/workspace-options"));
  expect(res.status).toBe(mode === "denied" ? 403 : 502);
  expect(await res.text()).not.toContain("secret");
  expect(paths).toHaveLength(1);
});
