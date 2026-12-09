import { expect, test, type Page } from "@playwright/test";
import { sign } from "./authorized-local-session";
import { resolve } from "node:path";
import {
  analysisPath,
  fingerprint,
  ids,
  startControlledHost,
  type FixtureMode,
} from "./authorized-analysis-fixture";
let host: Awaited<ReturnType<typeof startControlledHost>>;
test.beforeAll(async () => {
  host = await startControlledHost();
});
test.afterAll(async () => {
  await host?.close();
});
test.beforeEach(() => {
  Object.assign(host.state, {
    recorded: false,
    packetApproved: false,
    mapReads: 0,
    mapMode: "split",
    revoked: false,
    mode: "normal",
    reads: 0,
    posts: [],
  });
});
const localTree = (page: Page) =>
  page.evaluate(() =>
    ["plotlot_workspaces", "plotlot_sites", "plotlot_projects"].map((k) => localStorage.getItem(k)),
  );
test("parcel map is opt-in; split, missing and revoked reads never leave stale evidence", async ({context, page}) => {
  await sign(context, "tenant_a_viewer");
  await page.goto(analysisPath);
  await expect(page.getByText(/Read-only access/)).toBeVisible();
  expect(host.state.mapReads).toBe(0);
  const map = page.getByRole("region", {name: "Parcel map evidence"});
  const check = map.getByRole("button", {name: "Check parcel map"});
  await check.click({timeout: 5000});
  await expect(map.getByText("00504406", {exact: true})).toBeVisible();
  await expect(map.getByText("2026-12-08", {exact: true})).toBeVisible();
  for (const label of ["Cornelius: 73.92%", "Huntersville: 25.87%", "Mecklenburg: 0.21%"])
    await expect(map.getByText(label, {exact: true})).toBeVisible();
  await expect(map.getByText(/No single mapped area is established/)).toBeVisible();
  await expect(map.getByText(/do not establish legal planning authority/)).toBeVisible();
  await expect(map.getByText(/Zoning and capacity are withheld/)).toBeVisible();
  await expect(map.getByText(/This map alone cannot establish an acquisition price/)).toBeVisible();
  await expect(map.getByRole("link", {name: "Mecklenburg County GIS"})).toHaveAttribute("href",
    "https://maps.mecklenburgcountync.gov/openmapping/data.html");
  if (process.env.PLOTLOT_JOURNEY_CAPTURES)
    await map.screenshot({path: resolve(process.env.PLOTLOT_JOURNEY_CAPTURES, "controlled-split.png")});
  await map.getByText("Source files and fingerprints").click();
  await expect(map.getByText("b".repeat(64), {exact: true})).toBeVisible();
  await page.setViewportSize({width: 320, height: 800});
  await expect.poll(() => page.locator("aside").evaluate(el => el.getBoundingClientRect().right))
    .toBeLessThanOrEqual(0);
  expect(await map.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  if (process.env.PLOTLOT_JOURNEY_CAPTURES)
    await map.screenshot({path: resolve(process.env.PLOTLOT_JOURNEY_CAPTURES, "controlled-split-mobile.png")});
  host.state.mapMode = "missing";
  await check.click();
  await expect(map.getByText(/No dated map evidence is available/)).toBeVisible();
  await expect(map.getByText(/00504406|73.92%|2026-12-08/)).toHaveCount(0);
  host.state.mapMode = "parcel-only";
  await check.click();
  await expect(map.getByText("00504406", {exact: true})).toBeVisible();
  await expect(map.getByText(/Jurisdiction map unavailable/)).toBeVisible();
  await expect(map.getByText(/10,000.25 sq ft/)).toBeVisible();
  await expect(map.getByText(/Cornelius/)).toHaveCount(0);
  host.state.mapMode = "unavailable";
  await check.click();
  await expect(map.getByText(/could not be checked/)).toBeVisible();
  await expect(map.getByText(/00504406|10,000.25|upstream test diagnostic/)).toHaveCount(0);
  host.state.mapMode = "split";
  await check.click();
  await expect(map.getByText("00504406", {exact: true})).toBeVisible();
  host.state.revoked = true;
  await check.click();
  await expect(page.getByText("You don’t have access to this workspace.")).toBeVisible();
  await expect(map).toHaveCount(0);
  expect(host.state.mapReads).toBe(5);
  expect(host.state.posts).toEqual([]);
});
test("viewer reads packet review without receiving a released price", async ({context, page}) => {
  host.state.recorded = true;
  await sign(context, "tenant_a_viewer");
  await page.goto(analysisPath);
  const check = page.getByRole("button", {name: "Check comp review"});
  await check.click();
  await expect(page.getByText("Comp packet recorded. Approval is pending; no acquisition price has been released.")).toBeVisible();
  host.state.packetApproved = true;
  await check.click();
  await expect(page.getByText("Comp packet approved. No acquisition price has been released.")).toBeVisible();
  await expect(page.getByText("Unpriced · Release blocked")).toBeVisible();
  expect(host.state.posts).toEqual([]);
});
test("sidebar to admitted workspace, explicit start and immutable refresh; old access clears", async ({
  context,
  page,
}) => {
  await sign(context);
  await page.goto("/projects");
  await page.evaluate(() => {
    localStorage.setItem(
      "plotlot_workspaces",
      '[{"id":"local-only","name":"Private local workspace"}]',
    );
    localStorage.setItem(
      "plotlot_projects",
      '[{"id":"local-project","workspaceId":"local-only","name":"Private local project"}]',
    );
    localStorage.setItem(
      "plotlot_sites",
      '[{"id":"local-site","projectId":"local-project","sessionId":"local-session","address":"Private local site"}]',
    );
  });
  const before = await localTree(page);
  await page.getByTestId("sidebar-nav-analyses").click();
  const select = page.getByLabel("Choose a workspace to see its linked analyses.");
  await expect(select.locator("option")).toHaveCount(2);
  await expect(select.locator("option", { hasText: "Private local workspace" })).toHaveCount(0);
  await select.selectOption(ids.workspace);
  await page.getByRole("link", { name: "Cypress test parcel" }).click();
  const start = page.getByRole("button", { name: "Start identity screen" });
  await expect(start).toBeVisible();
  expect(host.state.posts).toHaveLength(0);
  await start.click();
  await expect(page.getByText(fingerprint)).toBeVisible();
  await page.reload();
  await expect(page.getByText(fingerprint)).toBeVisible();
  await expect(page.getByText("Unpriced · Release blocked")).toBeVisible();
  expect(host.state.posts).toHaveLength(1);
  expect(await localTree(page)).toEqual(before);
  host.state.revoked = true;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("You don’t have access to this workspace.")).toBeVisible();
  await expect(page.getByText(fingerprint)).toHaveCount(0);
  await expect(page.getByText("Cypress test parcel")).toHaveCount(0);
  expect(host.state.posts).toHaveLength(1);
});
test("viewer can recover but not start; another organization sees no options", async ({
  context,
  page,
}) => {
  await sign(context, "tenant_a_viewer");
  await page.goto(analysisPath);
  await expect(page.getByText(/Read-only access/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
  host.state.recorded = true;
  await page.getByRole("button", { name: "Check stored screen" }).click();
  await expect(page.getByText(fingerprint)).toBeVisible();
  await sign(context, "tenant_b_analyst");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("You don’t have access to this workspace.")).toBeVisible();
  await page.getByRole("link", { name: "Back to analyses" }).click();
  await expect(page.getByText(/No host workspaces are assigned/)).toBeVisible();
  expect(host.state.posts).toEqual([]);
});
test("forged workspace/project/site/analysis path never reads a screen", async ({
  context,
  page,
}) => {
  await sign(context);
  for (const x of [ids.workspace, ids.project, ids.site, ids.analysis]) {
    await page.goto(analysisPath.replace(x, ids.other));
    await expect(page.getByText(/does not match an admitted|don’t have access/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
  }
  expect(host.state.reads).toBe(0);
  expect(host.state.posts).toEqual([]);
});
for (const [mode, label] of [
  ["uncertain", "Dispatch is uncertain"],
  ["conflict", "conflicts with an existing operation"],
  ["invalid-receipt", "start could not be confirmed"],
  ["input", "inputs are missing or invalid"],
] as const) {
  test("start outcome " + mode + " never retries automatically", async ({ context, page }) => {
    host.state.mode = mode satisfies FixtureMode;
    await sign(context);
    await page.goto(analysisPath);
    await page.getByRole("button", { name: "Start identity screen" }).click();
    await expect(page.getByText(new RegExp(label))).toBeVisible();
    await page.getByRole("button", { name: "Check stored screen" }).click();
    await expect(page.getByText(/No recorded result yet|No initial screen/)).toBeVisible();
    if (mode !== "input")
      await expect(page.getByRole("button", { name: "Start identity screen" })).toHaveCount(0);
    await page.reload();
    await expect(page.getByText(/No initial screen/)).toBeVisible();
    expect(host.state.posts).toHaveLength(1);
  });
}
test("workspace selection and recorded identity remain readable in each supported viewport and theme", async ({
  browser,
}) => {
  host.state.recorded = true;
  for (const width of [390, 1440])
    for (const theme of ["light", "dark"] as const) {
      const context = await browser.newContext({
        baseURL: "http://127.0.0.1:" + (process.env.PLAYWRIGHT_PORT ?? "3303"),
        viewport: { width, height: 900 },
        colorScheme: theme,
        reducedMotion: "reduce",
      });
      try {
        await sign(context);
        const page = await context.newPage();
        for (const name of ["directory", "detail"] as const) {
          await page.goto(name === "directory" ? "/analyses" : analysisPath);
          if (name === "directory") {
            const select = page.getByLabel("Choose a workspace to see its linked analyses.");
            await select.selectOption(ids.workspace);
            await expect(page.getByRole("link", { name: "Cypress test parcel" })).toBeVisible();
          } else await expect(page.getByText(fingerprint)).toBeVisible();
          const overflow = await page
            .locator("main")
            .evaluate((el) => el.scrollWidth > el.clientWidth);
          expect(overflow).toBe(false);
          if (width < 1024)
            await expect
              .poll(() => page.locator("aside").evaluate((el) => el.getBoundingClientRect().right))
              .toBeLessThanOrEqual(0);
          if (process.env.PLOTLOT_JOURNEY_CAPTURES)
            await page.screenshot({
              path: resolve(
                process.env.PLOTLOT_JOURNEY_CAPTURES,
                name + "-" + width + "-" + theme + "-after.png",
              ),
            });
        }
      } finally {
        await context.close();
      }
    }
  expect(host.state.posts).toEqual([]);
});
