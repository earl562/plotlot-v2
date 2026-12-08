import { createHash } from "node:crypto"
import { readFile } from "node:fs/promises"
import type { Pool } from "pg"
import { inTransaction } from "./storage-transaction.js"

export class MigrationHistoryError extends Error {}

// Explicit administrative operation. No environment lookup, automatic migration, or down/reset.
export async function migrateCandidateScreenStore(pool: Pool): Promise<void> {
  const migrations = await Promise.all(
    ["001_candidate_screen.sql", "002_parcel_observation_attempt.sql"].map(async (file, index) => {
      const sql = await readFile(new URL("../migrations/" + file, import.meta.url), "utf8")
      return { version: index + 1, sql, checksum: createHash("sha256").update(sql).digest("hex") }
    }),
  )
  await inTransaction(pool, async (client) => {
    await client.query("SELECT pg_advisory_xact_lock(1649554521, 1)")
    await client.query("CREATE SCHEMA IF NOT EXISTS byright_migration")
    await client.query(
      "CREATE TABLE IF NOT EXISTS byright_migration.versions (version integer PRIMARY KEY, checksum text NOT NULL)",
    )
    const { rows } = await client.query<{ version: number; checksum: string }>(
      "SELECT version, checksum FROM byright_migration.versions ORDER BY version",
    )
    for (const [index, row] of rows.entries()) {
      const expected = migrations[index]
      if (!expected || row.version !== expected.version || row.checksum !== expected.checksum)
        throw new MigrationHistoryError("Unrecognized migration history or checksum")
    }
    for (const migration of migrations.slice(rows.length)) {
      await client.query(migration.sql)
      await client.query("INSERT INTO byright_migration.versions VALUES ($1,$2)", [
        migration.version,
        migration.checksum,
      ])
    }
  })
}
