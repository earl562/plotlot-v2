import type { FixedCosts, SaleEvent } from "./comp-packet.js"

export type CentsRange = readonly [number, number, number]
type Fraction = readonly [bigint, bigint]
function compare([a, b]: Fraction, [c, d]: Fraction) {
  const delta = a * d - c * b
  return delta < 0n ? -1 : delta > 0n ? 1 : 0
}
function safeRounded(n: bigint, d: bigint) {
  const whole = (2n * n + d) / (2n * d) // Nonnegative USD; half a cent rounds up only at the output.
  return whole > BigInt(Number.MAX_SAFE_INTEGER) ? null : Number(whole)
}
/** Equal-weight linear quartiles on normalized land price, or whole completed-home sale price. */
export function compRange(
  events: readonly SaleEvent[],
  landSubjectSqft: number | null,
): CentsRange | null {
  if (events.length < 2) return null
  const sorted = events
    .map(
      (e): Fraction =>
        landSubjectSqft === null
          ? [BigInt(e.priceCents), 1n]
          : [BigInt(e.priceCents) * BigInt(landSubjectSqft), BigInt(e.areaSqft)],
    )
    .sort(compare)
  function quartile(k: number) {
    const rank = (sorted.length - 1) * k,
      offset = rank % 4,
      left = sorted[Math.floor(rank / 4)],
      right = sorted[Math.ceil(rank / 4)]
    if (!left || !right) return null
    return safeRounded(
      BigInt(4 - offset) * left[0] * right[1] + BigInt(offset) * right[0] * left[1],
      4n * left[1] * right[1],
    )
  }
  const low = quartile(1),
    base = quartile(2),
    high = quartile(3)
  return low === null || base === null || high === null ? null : [low, base, high]
}
export function fixedAcquisitionRange(sellout: CentsRange, profile: FixedCosts) {
  const costKeys = [
    "hard",
    "soft",
    "site",
    "permits",
    "contingency",
    "selling",
    "carry",
    "financing",
  ] as const
  const nonLandCents = costKeys.reduce((sum, k) => sum + profile[k].cents, 0)
  const deduction = nonLandCents + profile.profit.cents
  const residual = [sellout[0] - deduction, sellout[1] - deduction, sellout[2] - deduction] as const
  const cap = (value: number) =>
    value <= 0 || profile.financingCeiling.cents === 0
      ? null
      : Math.min(value, profile.financingCeiling.cents)
  const maximum = [cap(residual[0]), cap(residual[1]), cap(residual[2])] as const
  return {
    kind: maximum[2] === null ? "no-bid" : maximum[0] === null ? "mixed" : "positive",
    sellout,
    nonLandCents,
    requiredProfitCents: profile.profit.cents,
    financingCeilingCents: profile.financingCeiling.cents,
    residual,
    maximum,
  } as const
}
