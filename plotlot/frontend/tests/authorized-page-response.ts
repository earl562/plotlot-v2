import type { Page, Response } from "@playwright/test";

// A scope refresh may cancel the first GET after headers. Observe a transfer
// actually completed by this page; do not issue a replacement read or retry a write.
export async function completedPageResponse(
  page: Page, method: "GET" | "POST", path: string, timeout?: number,
): Promise<Response> {
  const request = await page.waitForEvent("requestfinished", {
    predicate: req => req.method() === method && new URL(req.url()).pathname === path,
    timeout,
  });
  const response = await request.response();
  if (!response) throw Error("Completed page request has no response");
  return response;
}
