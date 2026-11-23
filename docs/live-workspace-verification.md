# Live workspace preparation verification вЂ” 23 November 2026

Scope: #50 implementation and offline preparation for #51. Base: main
`b377746949af0417312ef2f2ea8d52e09a983584`; local branch `feat/50-live-workspace`.
No real key was used and no paid model calls were made during these checks.

## Prepared application setup

A separate Docker Compose project, `drivepulse-live-workspace`, uses a persistent
volume and loopback PostgreSQL port 5434. Existing demo volumes/chats are untouched.
The ignored `backend/.env` contains a generated local database password and an
empty `ANTHROPIC_API_KEY` entry. The owner supplies that entry privately.

Explicit preparation imported 266 predictions, 266 snapshots, 266 decision records,
266 metadata/notes records, 7,779 visible telemetry rows and 261 warm-up rows.
All 266 stored SHAP explanations were prepared and verified (79 signed feature
contributions each). Maximum raw-margin reconstruction error: 1.2434497875801753e-14;
maximum stored-score reconstruction error: 4.440892098500626e-16.

The index contains seven reviewed sources and 41 passages, current corpus SHA256
`e538bfa34753b56d3a86085a7aa177821e678fa1ab0be01c3691a1256514193c`.
The readiness command validates the stored counts, corpus identity, passage checksums,
embedding compatibility and an actual retrieval query. It reports key presence only.
The spending ledger reports US$2 remaining, zero calls and zero unresolved reserves.
Starting live mode with the blank key fails before starting a provider request.

## Offline verification

Completed offline checks:

- 20 initial configuration/allowance tests passed; the former collision case plus those tests passed together (21).
- All 16 Anthropic-mode browser transport cases passed across the broad run (14) and corrected targeted rerun (2). No real provider was used.
- 14 desktop/mobile fixture browser tests and one component lifecycle test passed.
- Standalone TypeScript, production build and PowerShell parser checks passed.
- Four focused keyless scripted HTTP/browser cases passed (catalog/persistence, streaming/reconnect/Stop, retry and provider mismatch).
- Full outbound-blocked backend check: **325 passed, zero skipped**, in 878.45 seconds on an isolated native PostgreSQL server.
- After the final cancellation-reservation refinement, **23 focused allowance/configuration tests passed**. The broad run had collected the earlier 20-case version of this module; 328 is not claimed as a full-suite result.
- Final private ledger: zero calls, US$0 estimated spend/reserves, US$2 remaining.
- Application evidence remains in the healthy Docker PostgreSQL volume; the disposable native verification server is stopped after checks.

Tests use fake providers;
Anthropic-mode browser tests validate the transport/provider contract, not AI quality.
PostgreSQL browser and backend tests require separate databases because the chat
coordinator advisory lock is database-wide, even for isolated test schemas.

The first broad backend run had 323 passes and one coordinator-lock collision
caused by concurrent browser verification on the same disposable database. The
specific failed case plus the 20 new configuration/allowance cases subsequently
passed (21 total). Final full verification uses a fresh dedicated test database.

The initial browser attempt could not launch because Chromium was absent. The
pinned browser was installed; later runs exercised the actual UI and HTTP/SSE.
Two inherited wording assertions were updated for the explicit provider modes.
Slow scripted completion is allowed 30 seconds without weakening its required
terminal-state assertion. A new mismatch check scopes the workspace alert rather
than Next.js's route announcer, and verifies that no question can be submitted.

## Boundaries

No model, threshold, feature pipeline, frozen artifact, migration, palette or layout
changes. Predictions/SHAP remain precomputed; chat reads retrieve stored evidence.
No commits, staging, pushes or PRs were authorized. Generated Next instruction files
remain untracked and outside the task diff. Live answer grounding, first-token latency,
real cancellation billing/timing and live retry behavior remain pending under #51.
Cancelled/failed closed streams keep their full reservation against the allowance so Stop/retry remains usable within the remaining balance. Crashes or inconsistent usage stay blocked. The application allowance is not a provider-side billing hard cap; see live-workspace.md.

## Reproduction

Use `backend/scripts/check_backend.py` with a disposable
`DRIVEPULSE_TEST_DATABASE_URL` and the verified `DRIVEPULSE_TEST_EMBEDDING_DIR`.
For HTTP/browser checks use a **different database** plus
`DRIVEPULSE_HTTP_TEST_PYTHON` pointing at the prepared backend interpreter.
Set `DRIVEPULSE_HTTP_TEST_MODE=anthropic` for offline live-mode transport tests,
then run `pnpm test:http`. The test launcher still forbids real SDK construction.
Scripted-mode focused verification used `--grep "real catalog|stream reload|explicit retry|provider mismatch"`.
Other checks: `pnpm test:e2e`, `pnpm test:components`, `pnpm typecheck`, `pnpm build`.
Native threads were bounded with OMP_NUM_THREADS=2 and OPENBLAS_NUM_THREADS=2.

## Cumulative project-budget follow-up

The scope was clarified to US$2 for **all future calls combined**, not US$2 only
for acceptance tests. The direct and chat-service evaluation bypasses were removed.
Both synchronous and streaming clients now enforce the same fixed allowance from
shared Git metadata; environment overrides cannot create another counter or raise
its limit. The old zero-call balance was preserved. The private key remains in the
same backend/.env and was neither printed nor used for a paid request.
Initial targeted regression: 81 configuration, allowance, direct-evaluation and agent tests passed with no provider traffic. The final outbound-blocked check passed **87 tests** covering configuration, the cumulative allowance, direct evaluation, the agent, chat-path evaluation, scripted startup and the real SDK streaming adapter with a fake transport. The private key is now configured (presence only checked). Shared project balance remains US$0 used and US$2 remaining; no paid/provider requests were made.
Provider-side workspace limits require the account owner and remain unconfigured;
monthly provider limits are distinct from this cumulative local allowance.
