"""A real held child must not spend another analysis's initial reservation."""

from contextlib import closing
import json
from pathlib import Path
from uuid import uuid4

import anyio
import psycopg2
import pytest
from httpx import AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import WORKSPACE, Sign

from plotlot.api import identity_runner


async def test_saturated_child_does_not_reserve_or_spawn(
    analysis: str,
    sign: Sign,
    migrated: OwnedDatabase,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    another = str(uuid4())
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name,metadata_json)
            SELECT %s,workspace_id,project_id,site_id,name,skill_name,metadata_json FROM analyses WHERE id=%s""",
            (another, analysis),
        )
    ready, release = tmp_path / "ready", tmp_path / "release"
    module = tmp_path / "busy.cjs"
    module.write_text(
        "const fs=require('node:fs');fs.appendFileSync("
        + json.dumps(str(ready))
        + ",'started\\n');"
        "const check=setInterval(()=>{if(fs.existsSync(" + json.dumps(str(release)) + ")){"
        "clearInterval(check);console.log(JSON.stringify({ok:false,code:'engine-unavailable'}))}},10);"
    )
    monkeypatch.setattr(identity_runner, "MODULE", module)
    monkeypatch.setattr(identity_runner, "CHILDREN", anyio.CapacityLimiter(1))
    monkeypatch.setenv("PLOTLOT_BYRIGHT_LOCAL_RUNNER", "1")
    # Controlled child never connects to this offline synthetic DSN.
    monkeypatch.setenv(
        "BYRIGHT_ENGINE_DATABASE_URL", "postgresql://runner:offline@127.0.0.1:1/engine"
    )
    params = {"workspace_id": WORKSPACE}
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    other = f"/api/v1/analyses/{another}/identity-screen"
    body = {"idempotency_key": str(uuid4()), "expected_revision": 0}

    async def hold() -> None:
        result = await client.post(path, headers=headers, params=params, json=body)
        assert result.status_code == 202

    with anyio.fail_after(6):
        async with anyio.create_task_group() as group:
            group.start_soon(hold)
            while not ready.exists():
                await anyio.sleep(0.02)
            try:
                response = await client.post(
                    other,
                    headers=headers,
                    params=params,
                    json={**body, "idempotency_key": str(uuid4())},
                )
                assert response.status_code == 503
                assert (await client.get(other, headers=headers, params=params)).status_code == 404
                get = await client.get(path, headers=headers, params=params)
                retry = await client.post(path, headers=headers, params=params, json=body)
                assert get.status_code == retry.status_code == 202
                assert get.json() == retry.json()
                assert get.json()["code"] == "runner-busy"
            finally:
                release.touch()
    assert ready.read_text().splitlines() == ["started"]
