import assert from "node:assert/strict"
import { createHash } from "node:crypto"
import { execFileSync } from "node:child_process"
import { readFileSync } from "node:fs"
import {
  buildInitialSupportLedger, evaluateOpportunityDecision, parseIssuedSupportRegistry,
  parseOpportunityDecisionInput, productContractProjectionHash,
} from "../packages/domain/dist/index.js"

// Use the host's previously committed fixture and expectations. Do not record source inputs.
const hostFixture = name => JSON.parse(readFileSync(
  new URL(`../../plotlot/tests/contracts/goldens/${name}.json`, import.meta.url), "utf8"))
const context = {receiptRegistry: parseIssuedSupportRegistry(hostFixture("issued-support-registry")),
  evaluatedAt: new Date("2026-07-25T00:00:00Z")}
const decision = evaluateOpportunityDecision(parseOpportunityDecisionInput(hostFixture("accepted")), context)
assert.equal(decision.status, "released")
assert.equal(decision.verifiedCeilingCents, 52500000)
assert.throws(() => parseOpportunityDecisionInput(hostFixture("absent-persona")))
const candidate = buildInitialSupportLedger("five-county-candidates")
const legacy = buildInitialSupportLedger()
const countyRows = Object.fromEntries([...new Set(candidate.map(r => r.county))].sort().map(
  county => [county, candidate.filter(r => r.county === county).length]))
assert.deepEqual(countyRows, {broward:30, gaston:10, mecklenburg:10, "miami-dade":30, "palm-beach":30})
assert.equal(legacy.length, 90)
assert.ok(candidate.every(r => r.status === "unsupported" && r.evidenceReceiptIds.length === 0))
const head = execFileSync("git", ["rev-parse", "HEAD"], {encoding:"utf8"}).trim()
if (process.env.BYRIGHT_EXPECTED_HEAD) assert.equal(head, process.env.BYRIGHT_EXPECTED_HEAD)
const projection = await productContractProjectionHash()
console.log(JSON.stringify({schema:"ByRightOfflineInventoryV1", head, mode:"offline-public-test",
  legacyRows:legacy.length, candidateRows:candidate.length, countyRows, promotedRows:0,
  projectionSha256:projection, lockSha256:createHash("sha256").update(
    readFileSync(new URL("../pnpm-lock.yaml", import.meta.url))).digest("hex"),
  hostFixtureComparison:"accepted and absent-persona matched historical host expectations",
  liveProvidersCalled:false, propertyPricingValidated:false}))
