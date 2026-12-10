import type { Pool, PoolClient } from "pg"

export async function inTransaction<T>(pool: Pool, work: (client: PoolClient) => Promise<T>) {
  const client = await pool.connect()
  let discard = true
  try {
    await client.query("BEGIN")
    await client.query("SET LOCAL lock_timeout = '5s'")
    await client.query("SET LOCAL statement_timeout = '10s'")
    const result = await work(client)
    await client.query("COMMIT")
    discard = false
    return result
  } catch (error) {
    await client.query("ROLLBACK")
    discard = false
    throw error
  } finally {
    client.release(discard)
  }
}
