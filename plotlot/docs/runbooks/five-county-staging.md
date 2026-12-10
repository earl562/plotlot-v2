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
that boundary. This is not a browser sign-in or proof of private networking.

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
2027-01-08. The read-only check detects unavailability; it does not renew the
database, back it up, change plans, or silently fall back to a public endpoint.
