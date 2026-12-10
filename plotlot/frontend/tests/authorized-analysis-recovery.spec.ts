import { expect, test } from "@playwright/test";
import { sign } from "./authorized-local-session";
import { displayedReceipt } from "./authorized-page-response";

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
  await page.getByRole("link", { name: "Cypress test parcel" }).click();
  const receipt = await displayedReceipt(page, workspace, analysis);
  expect(receipt.payload_sha256).toBe(expected);
  await page.getByRole("button", { name: "Check comp review" }).click();
  await expect(page.getByText("Comp packet approved. No acquisition price has been released.")).toBeVisible();
  const packet = await page.request.get(`/api/analyses/${analysis}/packet-status`, {
    params: { workspace_id: workspace, run_id: receipt.run_id }, maxRedirects: 0,
  });
  expect(packet.status()).toBe(200);
  expect(await packet.json()).toEqual({
    stage: "packet-approved", revision: 3, release_status: "blocked",
  });
  await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
  if (process.env.BYRIGHT_VERIFY_PINNED_GIS === "1") {
    await page.getByRole("link", { name: "Back to analyses" }).click();
    await page.getByLabel("Choose a workspace to see its linked analyses.").selectOption(workspace);
    await page.getByRole("link", { name: "Public split-boundary control" }).click();
    const map = page.getByRole("region", { name: "Parcel map evidence" });
    await map.getByRole("button", { name: "Check parcel map" }).click();
    for (const fact of ["00504406", "2026-12-08", "Cornelius: 73.92%", "Huntersville: 25.87%",
      "Mecklenburg: 0.21%", "No single mapped area is established for this parcel."]) {
      await expect(map.getByText(fact, { exact: true })).toBeVisible();
    }
    await map.getByText("Source files and fingerprints").click();
    await expect(map.getByText("611f7318f87ad2dd4c994f8f04131d2569700359e3509224d0e5958ae22f5639")).toBeVisible();
    await expect(map.getByText("276d95d5d873c7c1de052dd4917a670d0111565380973996d75fe00ba1b7a392")).toBeVisible();
    console.log("journey-phase:pinned-gis-split-confirmed");
  }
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
