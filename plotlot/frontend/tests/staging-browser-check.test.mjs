import { spawnSync } from "node:child_process";
import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(
  new URL("../scripts/check-staging-browser.mjs", import.meta.url),
);
test("refuses a caller-selected destination before opening Keychain or a browser", () => {
  const result = spawnSync(process.execPath, [script, "https://plotlot.app"], {
    env: { PATH: "/usr/bin:/bin" },
    encoding: "utf8",
  });
  assert.equal(result.status, 1);
  assert.deepEqual(JSON.parse(result.stdout), {
    ok: false,
    failed: "unsupported_arguments",
  });
  assert.equal(result.stderr, "");
});
