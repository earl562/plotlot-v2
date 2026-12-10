// Trusted Mac runner only. No admin key, persisted browser state, trace or caller-supplied host.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const preview =
  "https://plotlot-v2-git-byright-five-county-engine-earl562s-projects.vercel.app";
const fapi = "exciting-python-693.clerk.accounts.dev";
const email = "plotlot-five-county-canary+clerk_test@example.com";
const org = "org_3NG8CEFdTbFGrfCpUD6RVVhH09q"; // public ID of PlotLot Staging QA
const service = "com.plotlot.staging.e2e";
const account = "plotlot-five-county";
const directory = preview + "/api/me/workspace-options";

function keychain() {
  if (process.platform !== "darwin") throw Error();
  const item = spawnSync(
    "/usr/bin/security",
    ["find-generic-password", "-a", account, "-s", service, "-w"],
    { encoding: "utf8", timeout: 10000 },
  );
  if (item.status !== 0 || !/^[0-9a-f]{64}$/.test(item.stdout.trim()))
    throw Error();
  return item.stdout.trim();
}

let browser;
let step = "unsupported_arguments";
try {
  const args = process.argv.slice(2);
  if (args.length) throw Error();
  // Exact checkout runtime, not a provider-supplied command or an arbitrary interpreter.
  step = "staging_preflight";
  const host = fileURLToPath(new URL("../../", import.meta.url));
  const probe = spawnSync(
    host + ".venv/bin/python",
    ["-I", "-m", "plotlot.staging_preflight"],
    {
      cwd: host,
      encoding: "utf8",
      timeout: 210000,
      env: { PATH: "/usr/bin:/bin" },
    },
  );
  const diagnostic = JSON.parse(probe.stdout || "{}");
  if (
    [
      "private_hosted_db_expires_soon",
      "private_hosted_db_expiry_reached",
    ].includes(diagnostic.warning)
  ) {
    console.error(JSON.stringify({ warning: diagnostic.warning }));
  }
  if (probe.status !== 0 || diagnostic.ok !== true) {
    const { failed } = diagnostic;
    if (
      [
        "preview_clerk",
        "clerk_discovery",
        "staging_database",
        "anonymous_directory",
      ].includes(failed)
    )
      step = failed;
    throw Error();
  }
  step = "staging_keychain";
  const password = keychain();
  step = "open_clean_browser";
  browser = await chromium.launch();
  const ctx = await browser.newContext({ serviceWorkers: "block" });
  ctx.setDefaultTimeout(20000);
  await ctx.route("**/*", (route) => {
    const origin = new URL(route.request().url()).origin;
    return [preview, "https://" + fapi].includes(origin)
      ? route.continue()
      : route.abort();
  });
  step = "preview_identity";
  const page = await ctx.newPage();
  const signIn = new URL("/sign-in", preview);
  signIn.searchParams.set("redirect_url", preview + "/analyses");
  await page.goto(signIn.href, { waitUntil: "domcontentloaded" });
  await page
    .locator(".cl-signIn-root input:visible")
    .first()
    .waitFor({ timeout: 30000 });
  await page.waitForFunction(
    ({ preview, fapi }) =>
      location.origin === preview &&
      window.Clerk?.loaded &&
      window.Clerk.frontendApi === fapi &&
      !window.Clerk.user,
    { preview, fapi },
    { timeout: 10000 },
  );
  step = "anonymous_frontend";
  const anon = await ctx.request.get(directory, { maxRedirects: 0 });
  if (![401, 403, 404].includes(anon.status())) throw Error();

  step = "password_sign_in";
  const form = page.locator(".cl-signIn-root");
  const next = form.getByRole("button", { name: "Continue", exact: true });
  await form.getByLabel("Email address").fill(email);
  await next.click();
  await form.locator("input[type=password]").fill(password);
  await next.click();
  step = "verify_new_device";
  const otp = form.locator('input[autocomplete="one-time-code"]');
  await Promise.race([otp.waitFor(), page.waitForURL(preview + "/analyses**")]);
  if (await otp.isVisible()) await otp.fill("424242");
  step = "session_identity";
  await page.waitForFunction(
    (email) => window.Clerk?.user?.primaryEmailAddress?.emailAddress === email,
    email,
    { timeout: 20000 },
  );
  step = "qa_organization";
  const memberships = await page.evaluate(() =>
    window.Clerk.user.organizationMemberships.map((m) => [
      m.organization.id,
      m.role,
    ]),
  );
  if (
    memberships.length !== 1 ||
    memberships[0][0] !== org ||
    memberships[0][1] !== "org:member"
  )
    throw Error();
  if (
    !(await page.evaluate((org) => window.Clerk.organization?.id === org, org))
  ) {
    await page.evaluate((org) => {
      void window.Clerk.setActive({
        organization: org,
        redirectUrl: location.origin + "/analyses",
      });
    }, org);
    await page.waitForFunction(
      (org) => window.Clerk?.organization?.id === org,
      org,
      { timeout: 20000 },
    );
  }
  // Sign-in and organization activation may finish a navigation of their own. Verify in a
  // fresh tab sharing only the browser session; don't race a second navigation in the auth tab.
  const workspace = await ctx.newPage();
  step = "signed_directory_request";
  const checked = workspace.waitForResponse(
    (r) =>
      r.url().replace(/\?$/, "") === directory &&
      r.request().method() === "GET",
    { timeout: 30000 },
  );
  const [receipt] = await Promise.all([
    checked,
    workspace.goto(preview + "/analyses", { waitUntil: "domcontentloaded" }),
  ]);
  step = "signed_directory_http_" + receipt.status();
  if (receipt.status() !== 200) throw Error();
  step = "signed_directory_body";
  const body = await receipt.json();
  if (
    !Array.isArray(body?.items) ||
    body.items.length ||
    body.next_cursor !== null ||
    Object.keys(body).length !== 2
  )
    throw Error();
  step = "render_workspace";
  await workspace
    .getByRole("region", { name: "Host workspaces" })
    .getByText(/No host workspaces are assigned/)
    .waitFor({ timeout: 15000 });
  step = "sign_out";
  await Promise.all([
    workspace.waitForURL(preview + "/sign-in**", { timeout: 20000 }),
    workspace.evaluate(() => {
      void window.Clerk.signOut({ redirectUrl: location.origin + "/sign-in" });
    }),
  ]);
  const after = await ctx.request.get(directory, { maxRedirects: 0 });
  if (![401, 403, 404].includes(after.status())) throw Error();
  console.log(
    JSON.stringify({
      ok: true,
      anonymous: anon.status(),
      signed: receipt.status(),
      empty_workspace_rendered: true,
      signed_out: after.status(),
    }),
  );
} catch {
  console.log(JSON.stringify({ ok: false, failed: step }));
  process.exitCode = 1;
} finally {
  await browser?.close();
}
