export class UnreachableCaseError extends Error {
  override readonly name = "UnreachableCaseError"

  constructor(readonly value: never) {
    super(`Unhandled variant: ${String(value)}`)
  }
}

export function assertNever(value: never): never {
  throw new UnreachableCaseError(value)
}
