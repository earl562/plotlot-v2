import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { randomBytes, randomUUID } from "node:crypto"
import { setTimeout as delay } from "node:timers/promises"
import { Client } from "pg"

// Local verification only. The image is pulled explicitly by CI, never by this runner.
export const image =
  "postgis/postgis@sha256:44126d872ac91993766c341e369c539e8196614321765d36a6f1bab0419a5fa5"
const label = "org.byright.storage-verification"
const hexId = /^[0-9a-f]{64}$/
function docker(args, extra = {}) {
  const result = spawnSync("docker", args, {
    encoding: "utf8",
    timeout: 45_000,
    stdio: ["ignore", "pipe", "pipe"],
    env: { PATH: process.env.PATH, HOME: process.env.HOME, ...extra },
  })
  // Never print process arguments, Docker output, inspect.Env or connection information on error.
  if (result.status !== 0) throw new Error("Docker verification operation failed")
  return result.stdout.trim()
}

export async function withOwnedPostgres(action) {
  assert(
    !Object.keys(process.env).some((key) => /^PG|DATABASE|DB_URL/.test(key)) &&
      [
        "BYRIGHT_ENABLE_NETWORK",
        "BYRIGHT_ENABLE_LIVE_SOURCE_SMOKE",
        "BYRIGHT_ENABLE_LIVE_WEB_SEARCH",
      ].every((key) => process.env[key] === "false"),
    "Use the isolated verify-storage launcher",
  )
  const endpoint = docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
  assert(/^unix:\/\/\//.test(endpoint), "Verification requires a local Docker socket")
  const run = (args, env) => docker(["--host", endpoint, ...args], env)
  const owner = randomUUID()
  const name = `byright-r6-${owner}`
  const password = randomBytes(32).toString("hex")
  let volume
  let id
  let initialCluster
  const checkVolume = () => {
    assert(hexId.test(volume), "Expected a Docker-generated volume identifier")
    const [metadata] = JSON.parse(run(["volume", "inspect", volume]))
    assert(
      metadata.Name === volume && metadata.Labels?.[label] === owner && metadata.Driver === "local",
      "Volume ownership mismatch",
    )
  }
  const inspect = () => {
    assert(hexId.test(id), "Invalid container ID")
    const [metadata] = JSON.parse(run(["inspect", "--type", "container", id]))
    assert(
      metadata.Id === id &&
        metadata.Name === `/${name}` &&
        metadata.Config.Labels?.[label] === owner,
      "Container ownership mismatch",
    )
    return metadata
  }
  const checkMount = (meta) => {
    assert(
      meta.Mounts.length === 1 &&
        meta.Mounts[0].Type === "volume" &&
        meta.Mounts[0].Name === volume &&
        meta.Mounts[0].Destination === "/var/lib/postgresql/data",
      "Unexpected persistence mount",
    )
  }
  const connect = async () => {
    checkVolume()
    const meta = inspect()
    checkMount(meta)
    const ports = meta.NetworkSettings.Ports["5432/tcp"]
    assert(ports?.length === 1 && ports[0].HostIp === "127.0.0.1", "Expected loopback binding")
    const port = Number(ports[0].HostPort)
    assert(Number.isInteger(port) && port > 0 && port <= 65535, "Invalid dynamic port")
    const config = {
      host: "127.0.0.1",
      port,
      database: "byright_verify",
      user: "postgres",
      password,
      ssl: false,
      connectionTimeoutMillis: 2000,
      statement_timeout: 8000,
    }
    const sql = "SELECT system_identifier::text AS cluster FROM pg_control_system()"
    const deadline = Date.now() + 60_000
    while (Date.now() < deadline) {
      const client = new Client(config)
      try {
        await client.connect()
      } catch {
        await client.end()
        await delay(200)
        continue
      }
      try {
        const inside = run([
          "exec",
          id,
          "psql",
          "-XAt",
          "-U",
          "postgres",
          "-d",
          config.database,
          "-c",
          sql,
        ])
        const outside = (await client.query(sql)).rows[0]?.cluster
        assert(
          /^\d+$/.test(inside) &&
            inside === outside &&
            (!initialCluster || initialCluster === inside),
          "Cluster identity mismatch",
        )
        initialCluster = inside
        return config
      } finally {
        await client.end()
      }
    }
    throw new Error("Owned PostgreSQL startup timed out")
  }
  let interrupted = false
  const interrupt = () => {
    interrupted = true
    process.exitCode = 1
  }
  process.on("SIGINT", interrupt)
  process.on("SIGTERM", interrupt)
  try {
    volume = run(["volume", "create", "--label", `${label}=${owner}`])
    checkVolume()
    id = run(
      [
        "create",
        "--pull",
        "never",
        "--name",
        name,
        "--label",
        `${label}=${owner}`,
        "--mount",
        `type=volume,src=${volume},dst=/var/lib/postgresql/data`,
        "-p",
        "127.0.0.1::5432",
        "-e",
        "POSTGRES_DB=byright_verify",
        "-e",
        "POSTGRES_PASSWORD",
        image,
      ],
      { POSTGRES_PASSWORD: password },
    )
    checkMount(inspect())
    run(["start", id])
    const config = await connect()
    assert(!interrupted, "Interrupted before verification")
    await action(config, async () => {
      assert(!interrupted, "Interrupted before restart")
      inspect()
      run(["restart", "--timeout", "10", id])
      return connect()
    })
  } finally {
    try {
      // The daemon may create a resource even if the CLI times out before returning its ID.
      const recover = (args) => {
        const listed = run(args)
        assert(listed === "" || hexId.test(listed), "Ambiguous owned resource recovery")
        return listed || undefined
      }
      volume ??= recover(["volume", "ls", "-q", "--filter", `label=${label}=${owner}`])
      id ??= recover(["ps", "-aq", "--no-trunc", "--filter", `label=${label}=${owner}`])
      if (id) {
        checkVolume()
        checkMount(inspect())
        run(["rm", "--force", id])
      }
      if (volume) {
        checkVolume()
        run(["volume", "rm", volume])
      }
      assert(
        run(["ps", "-aq", "--filter", `label=${label}=${owner}`]) === "",
        "Owned container remains",
      )
      assert(
        run(["volume", "ls", "-q", "--filter", `label=${label}=${owner}`]) === "",
        "Owned volume remains",
      )
      console.log(`Cleanup confirmed: no engine container or volume with ${label}=${owner}`)
    } finally {
      process.off("SIGINT", interrupt)
      process.off("SIGTERM", interrupt)
    }
  }
}
