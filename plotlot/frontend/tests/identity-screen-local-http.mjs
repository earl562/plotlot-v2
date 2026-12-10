// Run from plotlot/frontend with the task8 local-auth webserver. See the R8 bridge receipt.
import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
const fixture = join(tmpdir(), "plotlot-task8-" + createHash("sha256").update(process.cwd()).digest("hex").slice(0,16));
const { tenant_a_analyst: token } = JSON.parse(await readFile(join(fixture, "tokens.json"), "utf8"));
const app = "http://127.0.0.1:54819";
const analysis = "11111111-1111-4111-8111-111111111111";
const workspace = "22222222-2222-4222-8222-222222222222";
const key = "33333333-3333-4333-8333-333333333333";
const endpoint = `/analyses/${analysis}/identity-screen?workspace_id=${workspace}`;
const receipt = { analysis_id: analysis, run_id: `engrun_${key}`, state: "recorded", revision: 1,
  payload_sha256:"a".repeat(64), code:"identity-unavailable", pricing_status:"unpriced", release_status:"blocked" };
let starts = 0, reads = 0, arrivals = 0;
const server = createServer(async (req,res) => {
  arrivals++;
  if (req.url !== "/api/v1" + endpoint || req.headers.authorization !== "Bearer " + token || req.headers.cookie) {
    return res.writeHead(403).end("protected");
  }
  if (req.method === "POST") {
    let text = "";
    for await (const chunk of req) text += chunk.toString();
    const cmd = JSON.parse(text);
    if (cmd.idempotency_key !== key || cmd.expected_revision !== 0) return res.writeHead(422).end();
    starts++;
  } else if (req.method === "GET" && starts) {
    reads++;
  } else {
    return res.writeHead(404).end();
  }
  res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(receipt));
});
server.listen(54876, "127.0.0.1");
await once(server, "listening");
try {
  const session = await fetch(app+"/api/local-auth/session", { method: "POST", headers: { authorization: "Bearer "+token } });
  assert.equal(session.status, 204);
  const cookie = session.headers.get("set-cookie").split(";")[0];
  const url = app+"/api"+endpoint;
  const before = await fetch(url, { headers:{cookie} });
  assert.equal(before.status,404);
  const command = JSON.stringify({ idempotency_key:key, expected_revision:0 });
  for (const disallowed of [undefined, "http://localhost:54819", "http://127.0.0.1:54820"]) {
    const headers = new Headers({ cookie, "content-type":"application/json" });
    if (disallowed) headers.set("origin", disallowed);
    const denied = await fetch(url,{ method:"POST",headers, body: command });
    assert.equal(denied.status,403);
    assert.deepEqual(await denied.json(),{ code:"forbidden" });
  }
  assert.equal(arrivals,1, "Only the initial GET may reach the upstream");
  const started = await fetch(url,{ method:"POST",headers:{cookie, origin: app, "content-type":"application/json"},
    body:JSON.stringify({ idempotency_key:key, expected_revision:0 }) });
  assert.equal(started.status,200);
  assert.deepEqual(await started.json(),receipt);
  const reloaded = await fetch(url,{ headers:{cookie} });
  assert.equal(reloaded.status,200);
  assert.deepEqual(await reloaded.json(),receipt);
  assert.equal(starts,1); assert.equal(reads,1); assert.equal(arrivals,3);
  console.log("PASS: session 204; unstarted GET 404; missing Origin, localhost alias and different port POSTs all denied 403 with zero upstream calls; exact-origin POST 200; restored GET 200; same revision/hash, unpriced/blocked. Controlled HTTP upstream, not real backend/Clerk/valuation.");
} finally {
  const closed = once(server,"close");
  server.close(); server.closeAllConnections(); await closed;
}
