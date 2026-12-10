import { expect, test } from "@playwright/test";
import { sign } from "./authorized-local-session";
import { displayedReceipt } from "./authorized-page-response";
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
  await sign(context, "tenant_a_viewer");
  console.log("journey-phase:navigate");
  await page.goto("/projects");
  await page.getByTestId("sidebar-nav-analyses").click();
  await page.getByLabel("Choose a workspace to see its linked analyses.").selectOption(workspace);
  await page.getByRole("link", { name: "Cypress test parcel" }).click();
  const start = page.getByRole("button", { name: "Start identity screen" });
  await expect(page.getByText("Read-only access. A workspace analyst can start the screen.")).toBeVisible();
  await expect(start).toHaveCount(0);
  await sign(context);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(start).toBeVisible();
  expect(posts).toBe(0);
  console.log("journey-phase:write");
  await start.click();
  const receipt = await displayedReceipt(page, workspace, analysis);
  expect(posts).toBe(1);
  console.log("journey-phase:reload");
  await page.reload();
  expect(await displayedReceipt(page, workspace, analysis)).toEqual(receipt);
  await page.getByRole("button", { name: "Check comp review" }).click();
  // The page only renders this after a 404 with the expected not-found code.
  const missingPacket = page.getByText("No comp review is available for this run.");
  await expect(missingPacket).toBeVisible();
  expect(posts).toBe(1);
  await sign(context, "tenant_a_viewer");
  console.log("journey-phase:viewer");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  // The prior packet label must disappear when the old session's screen is discarded.
  await expect(missingPacket).toHaveCount(0);
  const options = await page.request.get("/api/analyses", {
    params: { workspace_id: workspace, analysis_id: analysis }, maxRedirects: 0,
  });
  expect(options.status()).toBe(200);
  expect(await options.json()).toMatchObject({
    can_start_identity: false, items: [{workspace_id: workspace, analysis_id: analysis}],
  });
  expect(await displayedReceipt(page, workspace, analysis)).toEqual(receipt);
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
