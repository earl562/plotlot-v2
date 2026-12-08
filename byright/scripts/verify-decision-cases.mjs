// Operator gate for the synthetic decision workflow, not a real-property accuracy cohort.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const required = [
  'derives separate comp-backed, residual and capped internal ranges without a releasable offer',
  'subtracts a $10k cost shift once, before applying financing limits',
  'distinguishes supported negative economics from absent evidence',
  'counts repeated deed rows once and retains a source-specific duplicate disposition',
  'requires renewed approval of changed financing provenance even when all amounts and input references match',
  ...['short-enumeration', 'missing-deed', 'multi-parcel', 'stale', 'future', 'wrong-market', 'alias', 'wrong-hash', 'higher-minimum', 'mis-scoped', 'stale-policy', 'exclusion'].map(x => `blocks ${x} without upgrading candidates or fabricating a zero price`),
  ...['duplicate', 'wrong-product', 'missing-cost', 'partial', 'no-review', 'changed', 'different-subject', 'discretionary'].map(x => `withholds acquisition range for ${x}`),
  ...['no-jurisdiction-proof', 'no-yield-proof', 'no-finance-proof', 'same-provenance', 'citation-transplant', 'correlated-index', 'unlinked-row'].map(x => `requires the actual scoped citation backing for ${x}`),
]
const report = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const suites = report.testResults.filter(s => s.name === resolve('packages/workflows/tests/deal-decision.test.ts'))
if (!report.success || suites.length !== 1) throw new Error('Missing or unsuccessful decision workflow suite')
const cases = suites[0].assertionResults
for (const title of required) {
  const hits = cases.filter(c => c.title === title)
  if (hits.length !== 1 || hits[0].status !== 'passed') throw new Error(`Missing, duplicate or unsuccessful required case: ${title}`)
}
if (cases.some(c => c.status !== 'passed')) throw new Error('Decision workflow contains an unexecuted or failed case')
console.log(`Verified ${required.length} registered decision cases; all ${cases.length} observed cases passed`)
