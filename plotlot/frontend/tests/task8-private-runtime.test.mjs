import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { privateRuntime } from "./task8-private-runtime.mjs";

test("stages only public app sources in private scratch and does not touch unrelated or pre-existing files", async () => {
  const root = await mkdtemp(join(tmpdir(), "plotlot-runtime-check-"));
  try {
    const token = join(root, "tokens.json");
    await writeFile(token, "collision", { mode: 0o600 });
    await assert.rejects(privateRuntime(token));
    assert.equal(await readFile(token, "utf8"), "collision");
    const dir = join(root, "fresh");
    await mkdir(dir, { mode: 0o700 });
    await writeFile(join(dir, "keep"), "keep");
    const owned = await privateRuntime(join(dir, "tokens.json"));
    assert.equal((await readdir(owned.app)).includes(".env"), false);
    assert.equal((await readdir(owned.app)).includes("src"), true);
    await owned.clean();
    assert.deepEqual(await readdir(dir), ["keep"]);
    await assert.rejects(privateRuntime(join(dir, "keep")));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
