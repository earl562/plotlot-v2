// Trusted maintainer workstation only. This program can read a PR; it cannot write one.
import { execFileSync } from "node:child_process"
import { isAbsolute } from "node:path"
import { pathToFileURL } from "node:url"

const repo = "earl562/plotlot-v2"
const base = "feat/plotlot-production-agentic-harness-mvp"
const head = "byright/five-county-engine"
const required = "ByRight domain and host fixture"
const number = Number(process.argv[2])
const headSha = execFileSync("git", ["rev-parse", "HEAD"], {encoding:"utf8"}).trim()
const sdk = process.env.BYRIGHT_GITHUB_SDK
if (!Number.isSafeInteger(number) || number < 1 || !isAbsolute(sdk ?? "")) {
  throw Error("Pass a positive PR number and BYRIGHT_GITHUB_SDK, the absolute path to the trusted installed GitHub SDK.")
}
const {client} = await import(pathToFileURL(sdk))
const input = {repo, number}
const matches = pr => pr.headSha === headSha && pr.base === base && pr.head === head && pr.state === "OPEN"
if (!matches(await client.pr.view({...input, body:false}))) throw Error("Unexpected PR or head; stop.")
const result = await client.pr.wait({...input, headSha, timeoutMinutes:4, intervalSeconds:15, failFast:true})
const [pr, rollup, review] = await Promise.all([
  client.pr.view({...input, body:false}), client.pr.checks(input),
  client.pr.reviews({...input, unresolvedOnly:true})
])
const scope = rollup.checks.find(c => c.name === required)
const current = matches(pr) && rollup.headSha === headSha
const clean = current && result.verdict === "pass" && scope?.bucket === "pass" &&
  review.threads.length === 0 && !review.truncated && review.reviewDecision !== "CHANGES_REQUESTED" &&
  !review.reviews.some(r => String(r.state).toLowerCase() === "changes_requested")
console.log(JSON.stringify({repo,number,headSha,current,verdict:result.verdict,
  requiredCheck:scope?.bucket ?? "missing",unresolvedThreads:review.threads.length,
  reviewDecision:review.reviewDecision,truncated:review.truncated,
  failures:rollup.checks.filter(c => ["cancel","fail"].includes(c.bucket)).map(c => ({name:c.name,runId:c.runId})),
  next:clean?"leave-draft-for-review":current?"diagnose-or-escalate":"stop-head-moved"}))
if (!clean) process.exitCode = 1
