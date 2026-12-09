import { expect, test, type Response } from "@playwright/test";
import { sign } from "./authorized-local-session";
import { parseReceipt } from "../src/lib/identity-screen-contract";

// Emit only closed phase labels. Driver errors and upstream payloads are private.
async function recordedReceipt(response: Response, analysis: string) {
  expect(response.status()).toBe(200);
  console.log("journey-phase:read-response-body");
  const bytes = await response.body().catch((error: unknown) => {
    if (response.request().failure()) console.log("journey-phase:request-failed");
    else if (error instanceof Error && error.message.includes("No resource with given identifier"))
      console.log("journey-phase:driver-body-unavailable");
    throw new Error("Browser response body could not be read");
  });
  console.log("journey-phase:check-response-length");
  expect(bytes.length).toBeGreaterThan(0);
  expect(bytes.length).toBeLessThanOrEqual(4096);
  console.log("journey-phase:check-response-type");
  expect(response.headers()["content-type"]?.split(";")[0].trim().toLowerCase()).toBe("application/json");
  console.log("journey-phase:decode-response-json");
  const body: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  console.log("journey-phase:check-receipt-schema");
  const receipt = parseReceipt(body, analysis, response.status());
  if (receipt?.state !== "recorded") throw Error("No valid recorded receipt");
  return receipt;
}
// Only invoked by the explicit real-stack project. This test has no fake host or browser route interceptions.
test("signed browser starts one actual host identity revision and reads the same receipt after reload", async ({
  context,
  page,
}) => {
  const workspace = "10000000-0000-4000-8000-000000000001";
  const analysis = "40000000-0000-4000-8000-000000000004";
  let posts = 0;
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname.endsWith("/identity-screen"))
      posts++;
  });
  await sign(context);
  console.log("journey-phase:navigate");
  await page.goto("/projects");
  await page.getByTestId("sidebar-nav-analyses").click();
  await page.getByLabel("Choose a workspace to see its linked analyses.").selectOption(workspace);
  await page.getByRole("link", { name: "Cypress test parcel" }).click();
  const start = page.getByRole("button", { name: "Start identity screen" });
  await expect(start).toBeVisible();
  expect(posts).toBe(0);
  const write = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/identity-screen"),
    { timeout: 52_000 },
  );
  await start.click();
  console.log("journey-phase:write");
  const saved = await write;
  console.log("journey-phase:validate-receipt");
  const receipt = await recordedReceipt(saved, analysis);
  expect(receipt.code).toBe("identity-unavailable");
  expect(receipt.pricing_status).toBe("unpriced");
  expect(receipt.release_status).toBe("blocked");
  await expect(page.getByText(receipt.payload_sha256)).toBeVisible();
  const read = page.waitForResponse(
    (r) => r.request().method() === "GET" && new URL(r.url()).pathname.endsWith("/identity-screen"),
  );
  await page.reload();
  console.log("journey-phase:reload");
  const recovered = await read;
  const reloadedReceipt = await recordedReceipt(recovered, analysis);
  console.log("journey-phase:compare-reloaded-receipt");
  expect(reloadedReceipt).toEqual(receipt);
  await expect(page.getByText(receipt.payload_sha256)).toBeVisible();
  await expect(page.getByText("Unpriced · Release blocked")).toBeVisible();
  const packetRead = page.waitForResponse(r =>
    r.request().method() === "GET" && new URL(r.url()).pathname.endsWith("/packet-status"));
  await page.getByRole("button", { name: "Check comp review" }).click();
  const packetResponse = await packetRead;
  expect(packetResponse.status()).toBe(404);
  expect(packetResponse.headers()["content-type"]).toContain("application/json");
  // The page itself parses the error code before it can display this message.
  await expect(page.getByText("No comp review is available for this run.")).toBeVisible();
  expect(posts).toBe(1);
  await sign(context, "tenant_a_viewer");
  console.log("journey-phase:viewer");
  const [viewerResult] = await Promise.all([
    page.waitForResponse(
      (r) => r.request().method() === "GET" && new URL(r.url()).pathname.endsWith("/identity-screen"),
    ),
    page.waitForResponse((r) => new URL(r.url()).pathname === "/api/analyses").then(async (r) => {
      expect(r.status()).toBe(200);
      expect((await r.json()).can_start_identity).toBe(false);
      console.log("journey-phase:viewer-permissions-confirmed");
    }),
    page.evaluate(() => window.dispatchEvent(new Event("focus"))),
  ]);
  expect(await recordedReceipt(viewerResult, analysis)).toEqual(receipt);
  console.log("journey-phase:viewer-receipt-confirmed");
  await expect(page.getByText(receipt.payload_sha256)).toBeVisible();
  await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
  await sign(context, "tenant_b_analyst");
  console.log("journey-phase:tenant-switch");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("You don’t have access to this workspace.")).toBeVisible();
  await expect(page.getByText(receipt.payload_sha256)).toHaveCount(0);
  await page.getByRole("link", { name: "Back to analyses" }).click();
  await expect(page.getByText(/No host workspaces are assigned/)).toBeVisible();
  expect(posts).toBe(1);
  console.log(
    JSON.stringify({
      analysis_id: analysis,
      run_id: receipt.run_id,
      revision: receipt.revision,
      payload_sha256: receipt.payload_sha256,
      pricing_status: receipt.pricing_status,
      release_status: receipt.release_status,
      browser_posts: posts,
      recovered_same_receipt: true,
    }),
  );
});
