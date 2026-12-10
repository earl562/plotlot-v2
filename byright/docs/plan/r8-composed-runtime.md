# R8: PlotLot API and ByRight engine in one opt-in image

An authenticated operator can start a synthetic parcel's initial identity screen through a packaged PlotLot API, restart the API, and recover the same stored result without repeating the operation. This is a packaging and authorization test. It does **not** establish a real parcel's jurisdiction, verified comps, acquisition price, production readiness or frontend acceptance.

The existing deployment Dockerfile and frontend are unchanged. From repository root:

```sh
docker build -f byright/PlotLot.Dockerfile -t plotlot-byright:local .
python3 byright/scripts/verify-composed-runtime.py "$(docker image inspect --format '{{.Id}}' plotlot-byright:local)"
```

Use a local Docker daemon. The verifier requires the separately approved, locally cached pgvector and PostGIS images pinned in the script (no implicit pulls). It generates all test credentials, creates an internal network with no published ports and two separate tmpfs databases, runs the packaged migration commands, then starts the stock image command with restricted DB logins. No Docker socket or host filesystem is mounted. Each container is limited to 2 CPUs, 1 GiB RAM and 256 processes. Exact labeled resources are checked and removed, including on failure. SIGINT/SIGTERM initiate cleanup; daemon loss or SIGKILL can require operator recovery.

The compiled engine lives at the host's fixed path, `/app/byright/packages/workflows/dist/local-runner.js`; the editable PlotLot Python package retains its original entrypoints and source layout under `/app/plotlot/src`. Official Node 24.23.0, Python 3.12.13 and uv 0.11.7 base indexes are digest-pinned in the Dockerfile. Production dependencies use the existing frozen pnpm and uv locks, including the host MLflow extra. Build-only editable tooling is version-constrained; it is not a runtime tool. Base/tool pins are not a bit-for-bit reproducible-build or supply-chain attestation. The Dockerfile-specific context excludes tests, local workspaces, dotenv files and lead data; only declared dependency, application source and migration paths are eligible. Keep private material out of source files. Non-root runtime, auth enabled, runner and live parcel retrieval **off** by default. Do not enable paid or live features as part of this check.

## What the packaged run found

December 8 infrastructure recheck: worktree-built image `sha256:6b7d222b5c5b76887bc65889b36c0bbd5e0be9efcc66edc0f06a3739e8d91340` passed the packaged verifier. An unauthorized request returned 401. Initial signed request: 3,208 ms; read and idempotent retry after API restart: 1,431 ms. Direct engine read found exactly one revision with digest `fb836cb61973daf7a25fc2dc9f9ef060e40865bf15b4e96e9d10fbcf2258216c`, live lookup disabled/not attempted, unpriced. All invocation-owned containers and network were removed. Timings are a single local synthetic observation, not a benchmark. This is image-specific evidence, separate from the browser run and not a hosted CI result.

The legacy Python-only image could not locate Node or the engine. The first composed build fixed that but a real signed HTTP request still returned 500: PlotLot's remote JWKS decoder treated every key member as a string. A valid RSA public key can contain `key_ops: ["verify"]`. Earlier tests injected a decoded JWKS, bypassing that HTTP decoding path.

The host now validates the public RS256 fields, checks operation/use and algorithm where specified, rejects ambiguous key IDs and private RSA material, and bounds the decoded response size. Invalid/unavailable key responses cannot grant access. Independent review found a second issue: a 1024-bit key produced only a library warning. The selected verification key must now be at least 2048 bits. Unknown-key refresh remains; this change does **not** implement a TTL for known-key revocation.

## Verification receipt (precommit, Linux/arm64)

All 381 tracked build inputs matched commit `20d66fb4788fac68a83c00fcfa46f90a7b02d82e`. Engine lock SHA-256 `3ba303e0d1c01849f797f8e56c3d79ab7e55bd07bc03b77d844ca5b864c82853`; host lock `8f7f05b58dc78dfb5c271726d71b4b77242215f2f05dabd2fed3cddbf0a47bd2`. The reviewed build-input manifest (`review-inputs.sha256`) hashes to `7bec5bd767c556a78115ff045a4a70faaacaf12f3bc721ffed1a0d0f2837de61`. Separately hashed packaging drafts: Dockerfile `48f6d0b49e79525e7a56f6d4c58c999ad32edc637647aa1141c3227bac2289a6`; context filter `d00bd44ec65363107a07138ce6ee89a9b6c5c8bb874fe6a624b23a98ca74ef60`; verifier `1a6ac948b612b4d65fb5d45a63e5a789c6e60a9b47998a3430546de37f77bbf1`.

Local final image ID `sha256:6620a73146c4f0cb1977837e60804588e635204fde0e1461f1ced34ebd83fb33`. No registry push. In-image check verified both host auth SHA-256 `a23c0afc3ffd7fe8a49add6864bd82944db7019aad834c9e0205483377b6f8af` and the reviewed evaluation source `8e91b4c765f86f34d9e4881af60da5b97430b130a62479516359efeae1359f8b`. This refresh supersedes the earlier image with an older evaluation source. Do not reuse the receipt after changing artifact inputs.

| Scenario and invocation | Observable | Local artifact under `.omo/evidence/r8-composed/` |
| --- | --- | --- |
| Run Python probe in previously built legacy image, network off | Node absent, fixed entry absent; expected assertion failed | `baseline-red.log` |
| Run composed verifier before JWKS fix | Actual Uvicorn POST returned 500; sanitized trace pointed to remote JWKS decoder | `diagnostic-source2.log` |
| Run Clerk remote-key regression before fix; then minimum-key test before its fix | Positive standard JWKS failed; 9/10 key cases failed overall. Weak signed token unexpectedly accepted | `jwks-red.log`, `weak-key-red.log` |
| Run final Clerk, workspace admission, identity and runner selections | 56 passed; no provider or shared DB required | `final-jwks.log` |
| Build above; run isolated image import/version/metadata probe | Linux/arm64 successful; UID 1000, PlotLot 2.0.0 installed, entrypoints on PATH, Python 3.12.13, Node 24.23.0, default runner off. BuildKit warns on the **boolean** `AUTH_ENABLED` setting (no credential supplied) | `review-build.log`, `review-layout.log` |
| Inspect pinned PostGIS entrypoint; run verifier with final TCP startup check | Temporary starter sets `listen_addresses=''`: the earlier socket check could return too early, not a false pass in the completed test. Before migrations, final check connects with the generated DB password over TCP and matches database, user, schema and loopback server address on **both** owned clusters | `temp-server-source.log`, `review-http.log` |
| Run verifier above against exact final ID | Missing JWT: 401. Signed analyst POST: recorded revision 1, identity unavailable, unpriced, blocked. Restart API then GET and exact POST retry: identical receipt. Independent DB read: **one** revision, same SHA-256, parcel attempt explicitly disabled/not-attempted. No owned containers/network remained | `review-http.log` |

One synthetic case, local wall-clock, no accuracy cohort: first signed POST **513 ms**, fresh-process GET + exact POST **1,180 ms** (excludes startup); entire verification ~31 s. No model or parcel-source request; local compute cost not measured. This is not a production latency or cost estimate. The test's JWKS is locally generated and served on the container's loopback, not a real customer identity provider. No external listings, sales, real leads or production credentials were used. The final image remains locally inspectable, and the shared Docker cache was not pruned.
