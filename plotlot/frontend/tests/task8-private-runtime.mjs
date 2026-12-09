import { cp, lstat, mkdir, mkdtemp, open, realpath, rm, symlink, unlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, sep } from "node:path";

// No .env, session files, developer cache or unrelated assets from the checkout are copied.
const appInputs = [
  "src",
  "public",
  "package.json",
  "next.config.ts",
  "next-env.d.ts",
  "postcss.config.mjs",
  "tsconfig.json",
];
export async function privateRuntime(tokenFile, isolated = true) {
  if (!isAbsolute(tokenFile) || basename(tokenFile) !== "tokens.json")
    throw Error("Expected an absolute private tokens.json path");
  const parent = dirname(tokenFile),
    info = await lstat(parent);
  const parentReal = await realpath(parent);
  const roots = await Promise.all([tmpdir(), "/tmp"].map((p) => realpath(p)));
  if (
    !roots.some((root) => {
      const r = relative(root, parentReal);
      return r && r !== ".." && !r.startsWith(".." + sep) && !isAbsolute(r);
    }) ||
    !info.isDirectory() ||
    (info.mode & 0o077) !== 0 ||
    (process.getuid && info.uid !== process.getuid())
  )
    throw Error("Token parent must be a private, owned temporary directory");
  const handle = await open(tokenFile, "wx", 0o600);
  let stage = null,
    cleaned = false;
  async function clean() {
    if (cleaned) return;
    cleaned = true;
    await handle.close();
    await unlink(tokenFile);
    if (stage) await rm(stage, { recursive: true, force: true });
  }
  try {
    let app = process.cwd();
    if (isolated) {
      stage = await mkdtemp(join(parentReal, "plotlot-ui-"));
      app = join(stage, "plotlot", "frontend");
      await mkdir(app, { recursive: true, mode: 0o700 });
      await Promise.all(
        appInputs.map((p) => cp(join(process.cwd(), p), join(app, p), { recursive: true })),
      );
      await symlink(join(process.cwd(), "node_modules"), join(app, "node_modules"), "dir");
    }
    return {
      app,
      writeTokens: async (tokens) => handle.writeFile(JSON.stringify(tokens) + "\n", "utf8"),
      clean,
    };
  } catch (e) {
    await clean();
    throw e;
  }
}
