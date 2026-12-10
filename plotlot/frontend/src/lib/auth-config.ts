import { isPublishableKey } from "@clerk/shared/keys";

type AuthEnvironment = {
  readonly VERCEL_ENV?: string;
  readonly NODE_ENV?: string;
  readonly PLAYWRIGHT_TESTING?: string;
  readonly NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY?: string;
  readonly CLERK_SECRET_KEY?: string;
};

export class ProductionAuthConfigurationError extends Error {
  readonly name = "ProductionAuthConfigurationError";

  constructor(message = "Production startup requires complete Clerk configuration") {
    super(message);
  }
}

export function assertProductionAuthConfiguration(environment: AuthEnvironment): void {
  const isExplicitPlaywrightProcess = environment.PLAYWRIGHT_TESTING === "1";

  if (environment.VERCEL_ENV === "preview") {
    const key = environment.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
    const secret = environment.CLERK_SECRET_KEY;
    if (isExplicitPlaywrightProcess) {
      throw new ProductionAuthConfigurationError("Preview requires Clerk; disable Playwright test mode.");
    }
    if (!key?.startsWith("pk_test_") || /\s/.test(key) || !isPublishableKey(key)) {
      throw new ProductionAuthConfigurationError(
        "Preview Clerk: set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY to the unmodified development-instance publishable key.",
      );
    }
    if (!secret?.startsWith("sk_test_") || secret.length === "sk_test_".length || /\s/.test(secret)) {
      throw new ProductionAuthConfigurationError(
        "Preview Clerk: set CLERK_SECRET_KEY to a server-only secret from the same development instance.",
      );
    }
    return;
  }

  if (
    environment.NODE_ENV === "production" &&
    !isExplicitPlaywrightProcess &&
    (!environment.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY || !environment.CLERK_SECRET_KEY)
  ) {
    throw new ProductionAuthConfigurationError();
  }
}
