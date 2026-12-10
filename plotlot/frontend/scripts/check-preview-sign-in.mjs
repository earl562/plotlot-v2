import { chromium } from "@playwright/test";

// Use only a commit-specific deployment supplied by Vercel, never an alias or Production.
const origin = process.argv[2];
if (!/^https:\/\/plotlot-v2-[a-z0-9]+-earl562s-projects\.vercel\.app$/.test(origin ?? "")) {
  throw new Error("Expected the immutable HTTPS URL of a PlotLot Preview deployment");
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const response = await page.goto(origin + "/sign-in", { waitUntil: "domcontentloaded" });
  if (response?.status() !== 200) {
    throw new Error(`Preview /sign-in returned HTTP ${response?.status() ?? "no response"}`);
  }
  // The app shell alone is not a working sign-in page. Clerk must mount an interactive control.
  const signIn = page.locator(".cl-signIn-root");
  await signIn.locator("input:visible, button:visible").first().waitFor({ timeout: 30_000 });
  const final = new URL(page.url());
  if (final.origin !== origin || !/^\/sign-in(?:\/|$)/.test(final.pathname)) {
    throw new Error("Sign-in did not render on the expected Preview");
  }
  console.log("Preview /sign-in: HTTP 200; interactive Clerk form visible (no login submitted)");
} finally {
  await browser.close();
}
