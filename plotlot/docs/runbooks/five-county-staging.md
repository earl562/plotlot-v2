# Five-county staging: verify before retrying

Run from `plotlot/` in the feature worktree. No admin keys, Vercel env pull,
browser dashboard, paid provider, production URL or database owner login are needed.

```sh
uv run --frozen python -m plotlot.staging_preflight
```

Exit 0 means the branch HTML identifies the isolated Clerk instance, its public
discovery metadata agrees, Render reports a working DB connection, and the
workspace directory denies anonymous reads. The first failure returns exit 1
and a JSON step name, not raw logs or provider responses. Stop there and fix
that boundary. Only the read-only Render health request gets one additional
attempt on a read timeout or gateway 502/503/504; explicit database failures
are terminal. This is not a browser sign-in or proof of private networking.

## Run the hosted browser E2E from the trusted QA Mac

```sh
cd frontend  # from plotlot/
npm run test:e2e:five-county-staging
```

The command first checks the hosted dependencies, then starts a fresh Chromium
profile. It submits the dedicated QA user's password through the real Preview
form and completes Clerk Development's test-email verification when requested.
It requires exactly the expected ordinary member in the empty QA organization.
It checks the signed-out denial, the signed-in directory's HTTP 200 with the
exact empty response, the rendered Analyses page and denial again after logout.
The public check and the signed browser command are not interchangeable.

Install the locked frontend and Python dependencies and Playwright Chromium
first. Only run from reviewed code on the trusted Mac. The single user password
is in macOS Keychain (service `com.plotlot.staging.e2e`, account
`plotlot-five-county`); no admin secret, browser session export, GitHub secret
or Production credential. The command cannot create a user, create an
organization or change memberships. If it reports `staging_keychain`, stop and
ask the fixture owner to provision the runner. If the identity or membership
changes, investigate; do not auto-enroll or grant access.

## Private, no-spend product E2E (including after hosted DB expiry)

From `byright/` run `pnpm verify:authorized-journey` with local Docker running
and the pinned dependencies/images installed. This is also the PR's hosted CI
journey. It creates its own loopback-only PostgreSQL stores, tests one actual
write and reload, restarts the host, verifies the same receipt and no duplicate
write, then removes its stores. It uses synthetic tenant identities and never
uses Render or Production. It does not claim to test hosted Clerk or produce a
defensible live parcel price. Never recycle the hosted DB as if it were a backup.

For an authenticated API check, a trusted runner may pipe a short-lived session
from the isolated QA identity into the same command with `--session-stdin`.
Use the empty QA workspace directory as the expected result. Never use an
admin key, put a token in a shell command, or ask someone to paste one in chat.
Without a session, the public check reports `signed_in: not_tested` and the
required signed check exits nonzero. No session issuer or secret store is
provisioned by this command. To verify the full frontend path separately,
sign in to the five-county branch with the QA user and active test organization;
open `/api/me/workspace-options` on that same Preview and expect a 200 with
`{"items":[],"next_cursor":null}`. A 401 or redirect is not success.

On the private Render staging service only, startup compares the configured
issuer, signing-key URL, audience and allowed browser origins against
`src/plotlot/staging_identity.py` before opening a database connection or
accepting traffic. A mismatch names only the setting. Correct staging's value
and retry once; do not widen the allowed origins or disable authentication.
An intentional change of staging tenant or hostname needs a reviewed contract
update. This launcher is not used by Production.

The free Render database was provisioned with a dashboard expiration of
2027-01-08. Starting 14 days before that date, each check emits an expiry
warning, independently of the live result. This is not a backup or renewal.
Without an approved long-lived private host, continue product E2E on the
disposable private lane; mark hosted E2E unavailable if the database stops.
Never change the public IP allowlist, connect Production, or change plans to
get a green result. Update the date only after verifying a new provider receipt.
