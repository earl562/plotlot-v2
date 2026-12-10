import { expect, type Page } from "@playwright/test";
import { parseReceipt } from "../src/lib/identity-screen-contract";

// The UI only renders a recorded screen after consuming and validating the response.
// Compare that visible result to a separate read using this browser's signed session.
export async function displayedReceipt(page: Page, workspace: string, analysis: string) {
  const screen = page.getByRole("region", { name: "Initial identity screen" });
  const digest = screen.getByText(/^[a-f0-9]{64}$/);
  await expect(digest).toBeVisible({ timeout: 55_000 });
  await expect(screen.getByText("Revision 1 records the initial check.", { exact: false })).toBeVisible();
  await expect(screen.getByText("Parcel identity was unavailable from the configured sources.")).toBeVisible();
  await expect(screen.getByText("Unpriced · Release blocked")).toBeVisible();
  const response = await page.request.get(`/api/analyses/${analysis}/identity-screen`, {
    params: { workspace_id: workspace }, maxRedirects: 0,
  });
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]?.split(";")[0].trim().toLowerCase()).toBe("application/json");
  const bytes = await response.body();
  expect(bytes.length).toBeGreaterThan(0);
  expect(bytes.length).toBeLessThanOrEqual(4096);
  const body: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  const receipt = parseReceipt(body, analysis, response.status());
  if (receipt?.state !== "recorded") throw Error("No valid recorded receipt");
  expect(receipt.revision).toBe(1);
  expect(receipt.code).toBe("identity-unavailable");
  expect(receipt.pricing_status).toBe("unpriced");
  expect(receipt.release_status).toBe("blocked");
  await expect(digest).toHaveText(receipt.payload_sha256);
  return receipt;
}
