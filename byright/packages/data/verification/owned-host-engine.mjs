import { randomBytes } from "node:crypto"
import { migrateCandidateScreenStore } from "@byright/data/candidate-screen-store"
import { Pool } from "pg"
import { withOwnedPostgres } from "./owned-postgres.mjs"

/** Both real-host scenarios use the same disposable, non-owner engine login. */
export async function withRestrictedEngine(action) {
  return withOwnedPostgres(async (config) => {
    const password = randomBytes(32).toString("hex")
    const admin = new Pool(config)
    try {
      await migrateCandidateScreenStore(admin)
      await admin.query(
        `CREATE ROLE r8_host_engine LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '${password}' IN ROLE byright_engine`,
      )
    } finally {
      await admin.end()
    }
    await action(`postgresql://r8_host_engine:${password}@127.0.0.1:${config.port}/byright_verify`)
  })
}
