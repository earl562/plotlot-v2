import { expect, type BrowserContext } from "@playwright/test";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import { readFile, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
export async function sign(context: BrowserContext, identity = "tenant_a_analyst") {
  const file =
    process.env.PLOTLOT_TASK8_TOKEN_FILE ??
    resolve(
      tmpdir(),
      "plotlot-task8-" + createHash("sha256").update(resolve(".")).digest("hex").slice(0, 16),
      "tokens.json",
    );
  if (((await stat(file)).mode & 0o077) !== 0) throw Error("Unsafe local fixture permissions");
  const token = JSON.parse(await readFile(file, "utf8"))[identity];
  const res = await context.request.post("/api/local-auth/session", {
    headers: { authorization: "Bearer " + token },
  });
  expect(res.status()).toBe(204);
}
