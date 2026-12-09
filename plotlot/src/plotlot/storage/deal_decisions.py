"""Private packet admission. Raw documents, holdings and calculated values never leave this module."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import re
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from sqlalchemy import text

from plotlot.api.workspace_admission import WorkspaceAdmission
from plotlot.api.decision_command import (
    Digest,
    canonical_bytes,
    decision_digest,
    PrepareResult,
    EvaluateResult,
)
from plotlot.api.decision_runner import invoke_decision
from plotlot.storage.identity_screen import ScreenBinding

Stage = Literal["packet-recorded", "packet-approved"]
HASH = re.compile(r"[0-9a-f]{64}")
MAX_NODES = 128
MAX_BYTES = 512 * 1024


class DecisionIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    idempotency_key: UUID
    expected_revision: int = Field(strict=True, ge=1, le=2147483646)
    expected_parent_sha256: Digest
    packet_sha256: Digest


class DecisionMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    analysis_id: str
    run_id: str
    revision: int
    revision_sha256: Digest
    parent_sha256: Digest
    packet_sha256: Digest
    stage: Stage
    release_status: Literal["blocked"] = "blocked"


def unavailable() -> HTTPException:
    return HTTPException(404, "Governed decision evidence unavailable")


def _references(value: JsonValue) -> set[str]:
    if isinstance(value, dict):
        refs: set[str] = set()
        for key, nested in value.items():
            if key.endswith("Ref") or key == "policyBasis":
                if nested is not None:
                    if not isinstance(nested, str) or not HASH.fullmatch(nested):
                        raise unavailable()
                    refs.add(nested)
            elif key == "orderedPages":
                if not isinstance(nested, list) or not all(
                    isinstance(v, str) and HASH.fullmatch(v) for v in nested
                ):
                    raise unavailable()
                refs.update(nested)
            else:
                refs.update(_references(nested))
        return refs
    if isinstance(value, list):
        return {ref for child in value for ref in _references(child)}
    return set()


@dataclass(frozen=True, slots=True)
class Coordinate:
    admission: WorkspaceAdmission
    binding: ScreenBinding
    root: str
    parcel_id: str

    @property
    def params(self) -> dict[str, str | UUID]:
        return {
            "workspace": self.admission.workspace_id,
            "analysis": self.binding.analysis_id,
            "tenant": self.binding.tenant_id,
            "run": self.binding.engine_run_id,
            "root": self.root,
        }

    @property
    def scope(self) -> dict[str, str]:
        return {
            "tenantId": self.binding.tenant_id,
            "workspaceId": "workspace_" + self.admission.workspace_id,
            "analysisId": "analysis_" + self.binding.analysis_id,
            "runId": self.binding.run_id,
            "parentSha256": self.root,
        }


async def lock_current_subject(admission: WorkspaceAdmission, binding: ScreenBinding) -> str:
    # Use the existing update-capable analysis row as the CAS mutex. Serialize only this
    # analysis; don't give UPDATE to the immutable R8 reservation to take a row lock.
    parcel = await admission.session.scalar(
        text("""
        SELECT s.parcel_id FROM public.analyses a
        JOIN plotlot.identity_screen_starts b ON a.id=b.analysis_id AND a.workspace_id=b.workspace_id
        JOIN public.projects p ON a.project_id=p.id AND b.project_id=p.id AND a.workspace_id=p.workspace_id
        JOIN public.sites s ON s.id=a.site_id AND s.id=b.site_id AND s.workspace_id=a.workspace_id AND s.project_id=p.id
        WHERE a.id=:analysis AND a.workspace_id=:workspace AND b.tenant_id=:tenant AND b.engine_run_id=:run
        FOR UPDATE OF a FOR SHARE OF p,s
    """),
        {
            "workspace": admission.workspace_id,
            "analysis": binding.analysis_id,
            "tenant": binding.tenant_id,
            "run": binding.engine_run_id,
        },
    )
    if not isinstance(parcel, str) or not re.fullmatch(r"[0-9]{17}", parcel):
        raise unavailable()
    return parcel


@dataclass(frozen=True, slots=True)
class EvidenceBundle:
    digest: str
    packet: dict[str, JsonValue]
    records: list[dict[str, JsonValue]]
    citations: list[dict[str, JsonValue]]

    async def run(
        self, scope: dict[str, str], review: dict[str, JsonValue] | None
    ) -> PrepareResult | EvaluateResult:
        return await invoke_decision(
            canonical_bytes(
                {
                    "version": "ByRightDealDecisionV1",
                    "op": "prepare" if review is None else "evaluate",
                    "scope": scope,
                    "packet": self.packet,
                    "records": self.records,
                    "citations": self.citations,
                    "review": review,
                }
            )
        )


async def locked_closure(c: Coordinate, packet_sha: str) -> EvidenceBundle:
    docs: dict[str, JsonValue] = {}
    receipts: dict[str, JsonValue] = {}
    todo = {packet_sha}
    total = 0
    while todo:
        if len(todo) + len(docs) > MAX_NODES:
            raise unavailable()
        rows = (
            (
                await c.admission.session.execute(
                    text("""SELECT * FROM plotlot.lock_deal_records(
            :analysis,:tenant,:run,:root,CAST(:refs AS text[]))"""),
                    {**c.params, "refs": sorted(todo)},
                )
            )
            .mappings()
            .all()
        )
        if {r["sha"] for r in rows} != todo:
            raise unavailable()
        todo = set()
        for record in rows:
            digest, doc = record["sha"], record["payload"]
            if doc is not None:
                try:
                    content = canonical_bytes(doc)
                except (ValueError, TypeError, UnicodeError):
                    raise unavailable() from None
                total += len(content)
                if total > MAX_BYTES or sha256(content).hexdigest() != digest:
                    raise unavailable()
                todo.update(_references(doc))
            docs[digest] = doc
            receipts[digest] = [
                record["snapshot_sha"],
                record["snapshot_version"],
                record["rights_ref"],
            ]
        todo.difference_update(docs)
    packet = docs.get(packet_sha)
    if (
        not isinstance(packet, dict)
        or packet.get("scope") != c.scope
        or (packet.get("subjectParcelId") != c.parcel_id or not isinstance(packet.get("asOf"), str))
    ):
        raise unavailable()
    try:
        as_of = date.fromisoformat(packet["asOf"])
    except ValueError:
        raise unavailable() from None
    rows = (
        (
            await c.admission.session.execute(
                text("""SELECT * FROM plotlot.lock_deal_citations(
        :analysis,:tenant,:run,:root,CAST(:refs AS text[]),CAST(:day AS date))"""),
                {**c.params, "refs": sorted(docs), "day": as_of},
            )
        )
        .mappings()
        .all()
    )
    if len(rows) > 256:
        raise unavailable()
    citations = [
        {
            "scope": c.scope,
            "recordSha256": r["record_sha"],
            "sha256": r["source_sha"],
            "purpose": r["purpose"],
            "effectiveOn": r["effective_on"],
            "asOf": r["as_of"],
            "rightsRef": r["rights_sha"],
            "provenanceRoot": r["provenance_root"],
        }
        for r in rows
    ]
    records = [
        {"sha256": k, "payload": v}
        for k, v in sorted(docs.items())
        if v is not None and k != packet_sha
    ]
    return EvidenceBundle(
        decision_digest({"records": receipts, "citations": citations}), packet, records, citations
    )


async def qualification(c: Coordinate, user: str, prior: UUID | None) -> UUID:
    result = await c.admission.session.scalar(
        text("""SELECT id FROM plotlot.lock_deal_qualification(
        :analysis,:tenant,:run,:root,:principal,:org,CAST(:prior AS uuid))"""),
        {**c.params, "principal": user, "org": c.admission.clerk_organization_id, "prior": prior},
    )
    if result is None:
        raise HTTPException(403, "Current qualified comp reviewer required")
    return result


async def current_decision(
    c: Coordinate, intent: DecisionIntent | None = None, stage: Stage = "packet-recorded"
) -> DecisionMetadata:
    session = c.admission.session
    principal = c.admission.actor.user_id
    where = """workspace_id=:workspace AND analysis_id=:analysis AND tenant_id=:tenant
        AND engine_run_id=:run AND root_sha=:root"""
    head = (
        (
            await session.execute(
                text(
                    "SELECT * FROM plotlot.deal_revisions WHERE "
                    + where
                    + " ORDER BY revision DESC LIMIT 1"
                ),
                c.params,
            )
        )
        .mappings()
        .one_or_none()
    )
    if head is None and intent is None:
        raise unavailable()
    number, parent = (head["revision"], head["sha"]) if head else (1, c.root)
    packet = intent.packet_sha256 if intent else head["packet_sha"]
    evidence = await locked_closure(c, packet)
    closure = evidence.digest
    if head and head["packet_sha"] == packet and head["closure_sha"] != closure:
        raise unavailable()
    if intent is None:
        if head["qualification_id"] is not None:
            await qualification(c, head["principal"], head["qualification_id"])
        row = head
    else:
        prior = (
            (
                await session.execute(
                    text(
                        "SELECT * FROM plotlot.deal_revisions WHERE workspace_id=:workspace AND idempotency_key=:key"
                    ),
                    {**c.params, "key": intent.idempotency_key},
                )
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                not head
                or prior["sha"] != head["sha"]
                or (
                    prior["op"],
                    prior["principal"],
                    prior["packet_sha"],
                    prior["parent_sha"],
                    prior["revision"] - 1,
                )
                != (
                    stage,
                    principal,
                    packet,
                    intent.expected_parent_sha256,
                    intent.expected_revision,
                )
            ):
                raise HTTPException(409, "Decision changed; read current revision")
            if prior["qualification_id"] is not None:
                await qualification(c, principal, prior["qualification_id"])
            row = prior
        else:
            if (intent.expected_revision, intent.expected_parent_sha256) != (number, parent):
                raise HTTPException(409, "Stale decision revision")
            q = None
            if stage == "packet-approved":
                if not head or head["op"] != "packet-recorded" or head["packet_sha"] != packet:
                    raise HTTPException(409, "Approve the current recorded packet")
                q = await qualification(c, principal, None)
            review = (
                {
                    "scope": c.scope,
                    "packetSha256": packet,
                    "principalId": "user_" + sha256(principal.encode()).hexdigest(),
                    "approvalId": str(intent.idempotency_key),
                    "closures": head["section_closures"],
                }
                if q
                else None
            )
            calc = await evidence.run(c.scope, review)
            if calc.output.packetSha256 != packet or calc.output.closures is None:
                raise HTTPException(409, "Packet evidence cannot be prepared")
            sections = calc.output.closures.model_dump(by_alias=True)
            if q is None and not isinstance(calc, PrepareResult):
                raise HTTPException(503, "Invalid decision engine response")
            if q is not None and (
                not isinstance(calc, EvaluateResult)
                or calc.output.approvalId != review["approvalId"]
                or calc.output.principalId != review["principalId"]
                or sections != head["section_closures"]
                or calc.output.blockers
            ):
                raise HTTPException(409, "Packet cannot be approved for comp evaluation")
            if (await locked_closure(c, packet)).digest != closure:
                raise unavailable()
            if q is not None:
                await qualification(c, principal, q)
            sealed = decision_digest(
                {
                    "version": "host-deal-intake.v1",
                    "scope": c.scope,
                    "parent": parent,
                    "revision": number + 1,
                    "stage": stage,
                    "packet": packet,
                    "closure": closure,
                    "output": calc.outputSha256,
                    "principal": principal,
                    "qualification": str(q) if q else None,
                    "action": str(intent.idempotency_key),
                }
            )
            row = (
                (
                    await session.execute(
                        text("""INSERT INTO plotlot.deal_revisions
                (workspace_id,analysis_id,tenant_id,engine_run_id,root_sha,revision,sha,parent_sha,packet_sha,
                 closure_sha,op,principal,idempotency_key,qualification_id,internal_output,output_sha,section_closures)
                VALUES (:workspace,:analysis,:tenant,:run,:root,:revision,:sha,:parent,:packet,
                        :closure,:stage,:principal,:key,:qualification,CAST(:output AS jsonb),:output_sha,CAST(:sections AS jsonb))
                ON CONFLICT DO NOTHING RETURNING *"""),
                        {
                            **c.params,
                            "revision": number + 1,
                            "sha": sealed,
                            "parent": parent,
                            "packet": packet,
                            "closure": closure,
                            "stage": stage,
                            "principal": principal,
                            "key": intent.idempotency_key,
                            "qualification": q,
                            "output": calc.output.model_dump_json(by_alias=True),
                            "output_sha": calc.outputSha256,
                            "sections": json.dumps(sections),
                        },
                    )
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise HTTPException(409, "Decision changed; read current revision")
    return DecisionMetadata(
        analysis_id=c.binding.analysis_id,
        run_id=c.binding.run_id,
        revision=row["revision"],
        revision_sha256=row["sha"],
        parent_sha256=row["parent_sha"],
        packet_sha256=row["packet_sha"],
        stage=row["op"],
    )
