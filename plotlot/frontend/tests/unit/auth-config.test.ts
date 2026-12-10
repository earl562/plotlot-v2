import { describe, expect, it } from "vitest";

import {
  ProductionAuthConfigurationError,
  assertProductionAuthConfiguration,
} from "@/lib/auth-config";

describe("assertProductionAuthConfiguration", () => {
  const preview = {
    VERCEL_ENV: "preview",
    NODE_ENV: "production",
    NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: `pk_test_${btoa("plotlot.example.invalid$")}`,
    CLERK_SECRET_KEY: "sk_test_fixture",
  };

  it("accepts a structurally valid Preview key pair without contacting Clerk", () => {
    expect(() => assertProductionAuthConfiguration(preview)).not.toThrow();
  });

  it.each([
    ["the observed whitespace-only public key", { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: " \n" }],
    ["an undecodable public key", { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: "pk_test_dummy" }],
    ["a newline after the public key", { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: preview.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY + "\n" }],
    ["a whitespace-only secret", { CLERK_SECRET_KEY: "\t" }],
    ["a production secret", { CLERK_SECRET_KEY: "sk_live_fixture" }],
    ["a production public key", { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: preview.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY.replace("pk_test_", "pk_live_") }],
    ["a hosted test bypass", { PLAYWRIGHT_TESTING: "1" }],
  ])("rejects %s before serving Preview traffic", (_description, override) => {
    expect(() => assertProductionAuthConfiguration({ ...preview, ...override }))
      .toThrow(/Preview.*Clerk/);
  });

  it("Given production without Clerk keys, when startup is validated, then it fails closed", () => {
    expect(() =>
      assertProductionAuthConfiguration({ NODE_ENV: "production" }),
    ).toThrow(ProductionAuthConfigurationError);
  });

  it("Given production with complete Clerk keys, when startup is validated, then it succeeds", () => {
    expect(() =>
      assertProductionAuthConfiguration({
        NODE_ENV: "production",
        NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: "pk_test_configured",
        CLERK_SECRET_KEY: "sk_test_configured",
      }),
    ).not.toThrow();
  });

  it("Given the explicit Playwright process without Clerk keys, when startup is validated, then it may exercise the public shell", () => {
    expect(() =>
      assertProductionAuthConfiguration({
        NODE_ENV: "production",
        PLAYWRIGHT_TESTING: "1",
      }),
    ).not.toThrow();
  });

  it("Given production with any non-enabled Playwright value, when startup is validated, then it still fails closed", () => {
    expect(() =>
      assertProductionAuthConfiguration({
        NODE_ENV: "production",
        PLAYWRIGHT_TESTING: "0",
      }),
    ).toThrow(ProductionAuthConfigurationError);
  });
});
