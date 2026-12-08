import assert from "node:assert/strict"

export async function verifyScopePolicies(
  { app, admin },
  { scope, other, wrongWorkspace, screen },
) {
  const sqlState = (code) => (error) => error?.code === code
  const client = await app.connect()
  try {
    const role = (
      await client.query("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")
    ).rows[0]
    assert.deepEqual(role, { rolsuper: false, rolbypassrls: false })
    for (const table of ["engine_runs", "engine_revisions"]) {
      assert.equal((await client.query(`SELECT * FROM byright.${table}`)).rowCount, 0)
    }
    const insert =
      "INSERT INTO byright.engine_runs(tenant_id,workspace_id,analysis_id,run_id,host_run_id) VALUES ($1,$2,$3,$4,'host')"
    const insertRevision =
      "INSERT INTO byright.engine_revisions(tenant_id,workspace_id,analysis_id,run_id,revision,actor_id,idempotency_key,screen,payload_sha256) VALUES ($1,$2,$3,$4,8,'actor','denied',$5::jsonb,repeat('0',64))"
    await assert.rejects(
      client.query(insert, [scope.tenantId, scope.workspaceId, "missing", "missing"]),
      sqlState("42501"),
    )
    await assert.rejects(
      client.query(insertRevision, [
        scope.tenantId,
        scope.workspaceId,
        scope.analysisId,
        scope.runId,
        JSON.stringify(screen),
      ]),
      sqlState("42501"),
    )
    await client.query("BEGIN")
    await client.query(
      "SELECT set_config('app.tenant_id',$1,true),set_config('app.workspace_id',$2,true)",
      [scope.tenantId, scope.workspaceId],
    )
    for (const table of ["engine_runs", "engine_revisions"]) {
      const visible = (
        await client.query(`SELECT DISTINCT tenant_id, workspace_id FROM byright.${table}`)
      ).rows
      assert.deepEqual(visible, [{ tenant_id: scope.tenantId, workspace_id: scope.workspaceId }])
    }
    for (const [tenant, workspace] of [
      [other.tenantId, scope.workspaceId],
      [scope.tenantId, wrongWorkspace.workspaceId],
    ]) {
      await client.query("SAVEPOINT denied")
      await assert.rejects(
        client.query(insert, [tenant, workspace, "cross", "cross"]),
        sqlState("42501"),
      )
      await client.query("ROLLBACK TO SAVEPOINT denied")
      await assert.rejects(
        client.query(insertRevision, [
          tenant,
          workspace,
          scope.analysisId,
          scope.runId,
          JSON.stringify(screen),
        ]),
        sqlState("42501"),
      )
      await client.query("ROLLBACK TO SAVEPOINT denied")
    }
    await client.query("ROLLBACK")
    for (const table of ["engine_runs", "engine_revisions"]) {
      for (const verb of [
        "UPDATE byright." + table + " SET run_id='changed'",
        "DELETE FROM byright." + table,
      ]) {
        await assert.rejects(client.query(verb), sqlState("42501"))
      }
      await assert.rejects(
        admin.query(`UPDATE byright.${table} SET run_id=run_id`),
        sqlState("P0001"),
      )
    }
  } finally {
    client.release(true)
  }
}
