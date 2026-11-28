# Local scripted chat integration (#26)

> Current status (24 November 2026): #26/#39, navigation #45, launcher #44 and
> homepage/search refinement #46 are merged. The browser supports explicitly
> matched scripted and live Anthropic providers. Use [live workspace](live-workspace.md)
> for current live setup or [keyless startup](local-demo.md) for scripted operation.
> The manual setup, dated screenshots and verification records below describe the
> original scripted integration, not a restriction on current live browser support.

The keyless mode uses real HTTP/PostgreSQL with deterministic test responses and
no paid API calls. Its token usage is unavailable, not zero consumption. Browser
and backend provider settings must agree; there is no automatic mode fallback.

## Run from a clean checkout

Use Python 3.11–3.12 (3.11 recommended) and the existing local PostgreSQL instructions
in `prediction-storage.md`. Import the versioned repository dataset, not a ZIP:

```powershell
cd backend
uv sync --locked --all-extras --python 3.11
# Set DRIVEPULSE_DATABASE_URL to your explicitly chosen local database privately.
.venv\Scripts\python -m drivepulse.prediction migrate
$demo = .venv\Scripts\python -m drivepulse.prediction import-demo | ConvertFrom-Json
```

The import result supplies the exact source ID and alert stream ID. No scoring or SHAP
preparation is needed for this integration. In that same backend terminal:

```powershell
$env:DRIVEPULSE_CHAT_PROVIDER='scripted'
$env:DRIVEPULSE_SCRIPT_SCENARIO='normal'
$env:DRIVEPULSE_SOURCE_ID=$demo.source_id
$env:DRIVEPULSE_DEMO_DATE='2026-05-15'
$env:DRIVEPULSE_ALERT_STREAM_ID=$demo.stream_id
$env:DRIVEPULSE_CHAT_ORIGINS='http://127.0.0.1:3000'
.venv\Scripts\python -m drivepulse.chat.api
```

Check the actual source ID returned by import; it is an exact immutable dataset
reference, not an arbitrary display label. Start the browser app in another terminal:

```powershell
cd frontend
pnpm install --frozen-lockfile
$env:NEXT_PUBLIC_DRIVEPULSE_API_URL='http://127.0.0.1:8000'
pnpm dev --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000/workspace`. Never put database URLs or provider keys in
browser environment variables. Restart Next after changing public configuration.
`NEXT_PUBLIC_DRIVEPULSE_FIXTURES=1` selects the inherited isolated fixture tests;
it is not a network-error fallback. Default startup always uses HTTP.

Operator startup scenarios: `normal` streams a bounded prepared response;
`slow` delays chunks for Stop/switch/reconnect checks; `fail-once` fails attempt 1
and succeeds after explicit Retry; `incomplete` deliberately ends incomplete.
The server requests stored predictions for the attached validated references,
using a fixed internal tool plan. Questions cannot supply arbitrary tools or
change scenarios. No telemetry, inference, SHAP preparation, evaluation outcomes,
or remote model calls are needed. A general question has no evidence sources.

Optional reviewed-document retrieval now uses the same PostgreSQL database.
Prepare it as in [knowledge setup](../knowledge/README.md), then explicitly set
`DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-bm25-v1` in the backend environment. BM25 needs no embedding directory. The scripted provider remains deterministic and does not
choose documentation tools automatically. The migration changes no frontend
contract or source-card fields.

## HTTP additions

Existing lifecycle routes and SSE ordering remain defined in `chat-api.md`.

* `GET /configuration` returns `provider_mode`.
* `GET /drives?limit=20&cursor=...&flagged=true&q=...` returns `items`,
  `next_cursor`, `context_date`, and `selection_limit:10`. Limit is 1–50.
  `q` is a bounded serial/model substring; `flagged` is omitted, `true`, or
  `false`; `drive_id` can resolve exact metadata when reopening. Items contain
  serial, model, saved nullable flag and alert status, and exact dataset, drive,
  date, prediction and snapshot IDs. Results use saved flag rank (flagged, unflagged, unknown), serial number ascending, then drive ID, with PostgreSQL C collation. Pagination uses a versioned opaque cursor bound to dataset/date/stream and applied filters. The server resolves the cursor member to its complete immutable sort key. Legacy drive-ID cursors, malformed tokens, mismatched filters and missing members return 422 `invalid_summary_cursor`; restart from the first page. Page size can change without losing the continuation position. This
  reads summary/reference tables only. The outcome-curated 266-drive sample is
  not a representative fleet; flags and emitted research alerts are not failures.
* `GET /attempts/{id}/sources/{index}` inspects a persisted trusted source.
  Prediction sources resolve the exact stored identities; document sources
  return their recorded supporting excerpt. Invalid/unavailable indexes return
  404. No client-defined tool name or arguments are accepted.
* Browser calls send `X-DrivePulse-Mode: scripted`. A different server mode
  returns 409 `provider_mode_mismatch`, before any mutation/provider construction.
  Explicit configured origins remain required, including for preflight.

## Product assumptions

Chat creation happens on the first submission, never on drive selection. Draft
text and unsubmitted selection changes are per-chat memory state. Reload restores
the last **submitted** selection and persisted messages/attempts; it does not
persist unsent drafts or unsubmitted picker changes. Historical message context
is immutable. Reopening within the session preserves its current picker state.
Delete is in each saved chat's labelled three-dot sidebar menu. Opening the menu does not select the chat; deleting an inactive chat preserves the current chat. Deleting the active chat shows a new-chat state. Deletion is immediate, including active work, matching the API; failures preserve the chat and announce an error, including inside mobile navigation.

Switching/reloading closes the browser stream, not generation. The adapter
replays persisted SSE by sequence, replaces accumulated text rather than appending
a second answer, and refreshes terminal state. It never POSTs during reconnect.
Explicit Stop retains the question, partial text and sources. Retry creates a new
attempt under the same question; earlier attempts remain visible. A busy chat
allows drafting but disables Send. A context-limit rejection retains history and
the unsent question. Public errors contain no internal reasoning.

## Verification

Use a **disposable local PostgreSQL database**, not application data. Set its URL
privately as `DRIVEPULSE_TEST_DATABASE_URL`. Backend tests create isolated schemas.
The browser launcher imports the repository dataset into this explicitly selected
test database and starts only a loopback scripted server. It rejects live-provider
construction and remote socket connections. Nothing exposes scenario controls
over HTTP. Stop/remove your disposable PostgreSQL resource after verification.

```powershell
cd backend
$env:DRIVEPULSE_TEST_EMBEDDING_DIR='<checksum-verified embedding model directory>'
.venv\Scripts\python -m pytest -q --tb=short
cd ../frontend
$env:DRIVEPULSE_HTTP_TEST_PYTHON=(Resolve-Path ../backend/.venv/Scripts/python.exe).Path
pnpm exec playwright install chromium
pnpm exec playwright test -c playwright-http.config.ts
pnpm test:components
pnpm test:e2e
pnpm typecheck
pnpm build
```

The HTTP tests own port 8188 and Next port 3190, and stop their child process
trees, including Windows venv launchers. Inherited fixture tests use ports
3187/3188. Do not run against services already occupying those ports. All tests
are deterministic and require no paid API. Browser traces/screenshots are
generated under ignored `frontend/test-results/`.

## Historical Git provenance — issue #26

Publication integrates origin/main 5aedb79 with the existing frontend branch
`test/frontend-interactions-accessibility`. Original commits `80092b3` (v0
baseline), `2e3f053` (multi-drive workspace) and `88cd5f0` (interaction/accessibility
tests) remain ancestors through an explicit baseline merge. Issue #26 changes are
committed separately from that inherited history. No other worktree is changed.

Earlier implementation and tests used the equivalent frontend tree as an unstaged
overlay on main 146a295 because commits were not authorized at that stage. During
authorized publication, merged upstream CI/evaluation changes were retained; no
existing integration source was overwritten. A recoverable pre-publication backup
was saved outside the repository.

#26 adds the scripted provider, summary/source API, HTTP frontend adapter,
lifecycle wiring, ordering/filtering/actions and integration tests. It does not
complete #5 visual refinement or the separate navigation/documentation cleanup.
Generated frontend AGENTS.md and CLAUDE.md are excluded from publication.

## Initial integration verification — 20 October 2026 (before follow-up)

| Check | Result |
| --- | --- |
| Complete backend suite, disposable PostgreSQL, remote socket guard | 212 passed; 0 failed/errors/skipped; 324.69 s |
| Real HTTP/PG browser scenarios | 9 passed; 2.8 min |
| Final occupied-port safeguard smoke test | 1 passed; 21.4 s |
| Inherited fixture browser tests, desktop and mobile | 8 passed; 37.5 s |
| Inherited pending/rejected service component test | 1 passed |
| Standalone TypeScript | Passed, including final generated route types |
| Production build, including its own TypeScript check | Passed |
| Frozen handoff integrity | All 45 manifest entries passed |
| Application dataset integrity | All 7 entries, 266 source/feature comparisons; score max error 1.11e-16 |

Actual HTTP checks cover pagination/filtering, 10-drive selection, general/single/
multi-drive questions, unchanged earlier exact context, saved source inspection,
reload/history/deletion, incremental streaming, Stop/drafting, switch while running,
disconnect/replay, explicit retry lineage, incomplete output, context rejection and
uncertain submission response recovery with one persisted question/attempt. The
last case deliberately loses actual HTTP responses; it does not fabricate backend
records. Live-provider construction is a failing assertion in the test launcher
and focused backend tests, with credentials removed. No paid API was used.

The backend suite includes agent/evaluation, retrieval, model/storage/SHAP and all
chat API regressions. This verifies existing code without changing those scopes.
Task-owned PostgreSQL was loopback-only, with fresh schemas for tests and no
application database use. Browser runners stop their own process trees; the
temporary PostgreSQL instance was stopped after verification.

The mobile screenshot was visually inspected:
`frontend/test-results/http/mobile-chat.png` (ignored local output). Automated Axe
and narrow-screen checks passed; physical mobile keyboards, assistive technologies,
Firefox/WebKit, hosted deployment and live-provider quality remain unverified.

Review scope relative to the frontend branch: 41 inherited files remain byte-
identical, including homepage/layout, global palette/type styles, brand assets and
dependency lock; 17 inherited files changed and 5 frontend integration files were
added. Backend changes are limited to API startup/service/HTTP, scripted/catalog
modules, two focused test modules and the private browser verification launcher.
No schema migration, model/policy, frozen artifact or CI implementation changed.
Generated personal `frontend/AGENTS.md` and `frontend/CLAUDE.md` remain untracked
and outside implementation scope. The index is empty; no commit/push/PR occurred.

Implementation checks pass. The ancestry limitation above still needs an explicit
Git integration decision before treating the entire requested delivery as ready
to publish; no merge commit or index mutation was performed here.

## Interaction follow-up (#26)

The initial cards are a separate `flagged=true&limit=3` summary request, independent
of picker search state. Fewer available flagged records produce fewer cards; no
unflagged record is substituted. Neither cards nor filtering fetch substantive
evidence or create a chat. General questions remain available if cards cannot load.

The saved-flag dropdown fetches its first page immediately, preserving selected
references outside those results. Text changes search automatically after 300 ms,
including deletion and clearing. Enter only prevents form submission. Changing the
flag cancels a pending debounce and fetches the latest text/filter pair immediately.
Load more retains that active pair. First-page changes reset pagination and
clear previous results while loading. A monotonically increasing request version
ignores obsolete successes/errors/finalizers, including overlapping Load more.
Criteria edits invalidate responses immediately and abort obsolete HTTP requests.
Unmounting cancels the pending timer and request. Workspace controls use shared
150 ms color/border/shadow feedback, visible focus and reduced-motion overrides;
Send/Stop behavior and positioning are unchanged.
The picker shows loading, empty and error states without altering chat context.

The composer uses one action: Send when idle, disabled Submitting while awaiting
an attempt ID, and Stop for a known queued/running attempt. The draft stays editable.
Enter cannot submit during generation; Shift+Enter remains a newline. Send and Stop
are distinct button instances, with press-intent tracking and repeated pointer
click rejection to prevent a finishing Stop gesture from sending the retained draft.
Switching chats still aborts only the browser stream. Only explicit Stop calls the
server cancellation route. Completed, failed and stopped attempts return to Send.

Browser tests support `DRIVEPULSE_HTTP_TEST_API_PORT` and
`DRIVEPULSE_HTTP_TEST_FRONTEND_PORT` (defaults 8188/3190). Use free local ports if
these are occupied; the runner refuses existing services. This verification used
ephemeral ports and a new disposable PostgreSQL cluster, never the populated local
application database. Production build verification uses `.next-test-build` to
avoid a running developer server's `.next` directory.

### Review the update

If your frontend dev server already runs from this worktree, source updates use
its usual hot reload. **Restart your existing backend yourself** to load the new
summary ordering/cursor code, keeping its database/source/date/stream settings:

```powershell
# From this checkout's repository root:
cd backend
$env:DRIVEPULSE_CHAT_PROVIDER='scripted'
.venv\Scripts\python -m drivepulse.chat.api
```

Then refresh `/workspace` to discard old pagination cursors. To start the frontend
when it is not already running:

```powershell
# In a separate terminal, from this checkout's repository root:
cd frontend
$env:NEXT_PUBLIC_DRIVEPULSE_API_URL='http://127.0.0.1:8000'
pnpm dev --hostname 127.0.0.1 --port 3000
```

Keep the backend's explicit browser origin consistent with that URL. Do not start
a second service on an occupied port. No dataset reset/reimport or migration is
needed for this follow-up, and no live LLM is enabled.

### Follow-up verification — 20 October 2026

| Check | Final result |
| --- | --- |
| Real HTTP / disposable PostgreSQL browser suite | 13 passed, 5.2 min |
| Summary/cursor/scripted-provider backend tests | 8 passed, 36.39 s; no skips |
| Offline agent/evaluation tests | 31 passed, 7.29 s; no paid APIs |
| Inherited desktop/mobile fixture tests | 8 passed, 35.8 s |
| Pending/rejected response component test | 1 passed, 5.8 s |
| Standalone TypeScript | Passed |
| Isolated production build with its own TypeScript validation | Passed |

New checks page the entire 266-drive population and both flag subsets, preserving
references without duplicates/omissions. A test-only stream with two copied saved
decisions and otherwise absent status verifies flagged → unflagged → unknown
ordering and serial ordering within unknowns. Invalid/legacy and cross-filter
cursors are rejected. No historical record is changed to create those cases.

HTTP checks use actual stored summaries and delayed actual responses to verify
stale-response rejection, applied query pagination, selections outside a filter,
independent flagged cards, empty/loading/error states, sidebar deletion and its
failure path on mobile, and Send/Stop/Send with preserved drafts and no duplicate
question. Holding Enter on Stop until completion and releasing it does not send
the draft. Real-provider construction is forbidden by the existing verification
launcher, and scripted startup remains keyless. Existing history, source, retry,
budget rejection and reconnect checks pass.

An earlier concurrent run of two Next development test servers encountered a
client chunk startup timeout. The final complete HTTP suite ran serially and
passed without retries or relaxed assertions. Run the frontend test commands
sequentially. The full 212-test suite recorded above belongs to the initial
integration; this bounded follow-up reran the relevant backend modules, not the
entire backend suite.

The populated application database and user services were not used or stopped.
The fresh task-owned PostgreSQL cluster was stopped after verification. Root
`.gitignore`, model/storage/migration files, homepage/styles and other worktrees
were not edited. Next added generated `.next-test-build` type includes; generated
personal instruction files remain untracked. All implementation changes remain
uncommitted and unstaged; the previously documented ancestry situation is unchanged.

Suggested message for this verified interaction milestone:
`feat(frontend): refine drive filtering and chat actions`

## Publication verification

The original verification counts above describe the implementation runs. The
previous unstaged-overlay/ancestry limitations are resolved by the publication
procedure described above. No real LLM calls were used.
