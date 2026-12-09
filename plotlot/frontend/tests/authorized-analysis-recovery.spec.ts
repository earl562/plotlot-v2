import { expect, test } from "@playwright/test";
import { parseReceipt } from "../src/lib/identity-screen-contract";
import { sign } from "./authorized-local-session";
import { completedPageResponse } from "./authorized-page-response";

// Invoked in a second process after the actual disposable host has restarted.
test("fresh browser recovers the expected persisted receipt after host restart without any start", async ({
  page,
  context,
}) => {
  const expected = process.env.PLOTLOT_JOURNEY_RECOVERY_SHA;
  if (!/^[0-9a-f]{64}$/.test(expected ?? "")) throw Error("Expected prior-run SHA-256");
  const workspace = "10000000-0000-4000-8000-000000000001",
    analysis = "40000000-0000-4000-8000-000000000004";
  let posts = 0;
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname.endsWith("/identity-screen"))
      posts++;
  });
  await sign(context, "tenant_a_viewer");
  await page.goto("/projects");
  await page.getByTestId("sidebar-nav-analyses").click();
  await page.getByLabel("Choose a workspace to see its linked analyses.").selectOption(workspace);
  const read = completedPageResponse(page, "GET", `/api/analyses/${analysis}/identity-screen`);
  await page.getByRole("link", { name: "Cypress test parcel" }).click();
  const r = await read;
  const receipt = parseReceipt(await r.json(), analysis, r.status());
  if (receipt?.state !== "recorded") throw Error("No persisted initial screen");
  expect(receipt.payload_sha256).toBe(expected);
  expect(receipt.revision).toBe(1);
  expect(receipt.code).toBe("identity-unavailable");
  expect(receipt.pricing_status).toBe("unpriced");
  expect(receipt.release_status).toBe("blocked");
  await expect(page.getByText(receipt.payload_sha256)).toBeVisible();
  const packet = completedPageResponse(page, "GET", `/api/analyses/${analysis}/packet-status`);
  await page.getByRole("button", { name: "Check comp review" }).click();
  expect(await (await packet).json()).toEqual({
    stage: "packet-approved", revision: 3, release_status: "blocked",
  });
  await expect(page.getByText("Comp packet approved. No acquisition price has been released.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
  expect(posts).toBe(0);
  console.log(
    JSON.stringify({
      revision: receipt.revision,
      run_id: receipt.run_id,
      payload_sha256: receipt.payload_sha256,
      browser_posts: posts,
    }),
  );
});
