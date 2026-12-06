# Start the local scripted demo (Windows)

The launcher starts PostgreSQL, imports the packaged historical demo, and starts
the backend and frontend. Answers are **scripted test responses**, with real stored
prediction references and PostgreSQL chat persistence. It never enables a live
provider or computes predictions/SHAP. This is a loopback-only demo without authentication or per-user privacy boundaries.
Startup explicitly prepares the 41 reviewed passages as a PostgreSQL BM25 index, without an embedding model or download. The scripted provider remains deterministic: it does not autonomously choose documentation tools. For actual question-driven document searches use the opt-in [live workspace](live-workspace.md). The separate spending ledger is unchanged.

The extracted submission ZIP supports this scripted setup. The
[live Anthropic guide](live-workspace.md) explains the separate Git checkout and
private key requirements.

## First-run prerequisites

Install these yourself; the launcher never installs global software:

- Windows with PowerShell 5.1 or 7 and local Docker Desktop (Linux containers).
  Start Docker Desktop, select its local named-pipe context, and check
  `docker info` and `docker compose version`.
- Python **3.11 or 3.12**, Node.js **22 or 24 LTS**, and the exact pnpm version
  in `frontend/package.json` (currently 12.3.4). Reopen your terminal after
  installing tools so PATH is current.
- Backend and frontend dependencies, installed from their existing locks. From
  the repository root, with uv installed explicitly:

```powershell
cd backend
uv sync --locked --all-extras --python 3.11
cd ../frontend
pnpm install --frozen-lockfile
cd ..
```

If Windows trust uses an enterprise CA, use uv's documented `--system-certs`
option rather than disabling TLS verification. The default backend executable is
`backend/.venv/Scripts/python.exe`. An already prepared supported interpreter can
be supplied using `-Python`; no environment or source tree is copied.

Create **`.env.local-demo.json` in the repository root**, privately, with:

```json
{
  "postgres_password": "replace-with-a-private-random-password",
  "postgres_port": 5433,
  "api_port": 8000,
  "frontend_port": 3000
}
```

Use a random password of at least 12 characters. This file is ignored by Git.
Keep it private and do not paste it into bug reports. Never put credentials in
`NEXT_PUBLIC_*` variables. All configuration fields are shown above except the
optional `compose_project` (lower-case letters, digits, hyphens). The default
project name is stable for this worktree and differs across worktree paths.

The launcher uses the existing `compose.postgres.yml`, pinned PostgreSQL image,
loopback port binding and persistent named volume. Allow Docker to pull that
image on the first run. It does not remove containers or volumes. Reserve disk
space for PostgreSQL, the packaged evidence and frontend build output.

Use a clean frontend environment: frontend `.env`/development override files are
rejected because Next could load stale public settings from them. Leave any such
user files untouched and use a separate worktree or reconcile them yourself.
Inherited live-provider settings, proxy settings, Node options and browser public
variables are not passed to the launched services. Backend mode is explicitly
`scripted`, scenario `normal`; no provider key is required or forwarded.

## Start, status and stop

Run from the repository root:

```powershell
.\scripts\local-demo.ps1 start
.\scripts\local-demo.ps1 status
.\scripts\local-demo.ps1 stop
```

If your execution policy blocks local scripts, inspect the script and use an
allowed process-scoped policy under your organization's rules. Do not weaken the
machine-wide policy. An alternative explicit invocation is
`pwsh -NoProfile -File ./scripts/local-demo.ps1 start`.

Startup prints the workspace URL only after confirming database health, applying
the existing additive migrations, running the repeat-safe packaged demo import,
checking the scripted provider and allowed browser origin, reading actual stored
drive references and loading the frontend workspace. The demo date is **15 May
2026**; source and alert-stream identities come from the importer, not guessed IDs.
No chat is created merely by startup or readiness checks.

Repeated start validates the tracked services and repeats safe preparation without
launching duplicate servers. It preserves chats, predictions, nullable evidence
and operational statuses. Import integrity conflicts fail rather than overwrite.

Use a different port by editing the private JSON before starting; all three ports
must be distinct integers from 1024 through 65535. Backend origin and frontend API
URL are resolved together. A custom private file is supported with
`-Config <file>`; use the same file on subsequent starts. Stop/status use recorded
ownership and do not need credentials or a working private configuration.

To change configuration while running, stop first, edit the JSON, then start.
Changing the PostgreSQL password in the file does **not** change the password in
an existing volume. Restore its original password or explicitly choose a separate
Compose project/volume; do not reset data to fix authentication.

## Ownership and diagnostics

Private state and logs live under ignored `.local-demo/`. Its Windows ACL is
restricted to the current user and SYSTEM before secret launch requests are
written. Requests are consumed/deleted by supervisors; durable status contains no
credentials. Backend log output redacts the database URL and password. Status
does not print command lines, Docker environment values or connection strings.
Inspect the reported `backend-*/service.log` and `frontend-*/service.log` locally;
review any logs before sharing them.

Only launcher-tracked backend/frontend supervisors are reused. A foreign listener
on either HTTP port is rejected before any database preparation. A matching
Compose PostgreSQL service may be reused after checking its image, project,
service, password and loopback mapping. A running reused container is never
stopped by this launcher. A previously stopped container activated by this
launcher is owned for that activation only. Stop preserves the container, volume,
evidence and chats. A later external restart changes its activation identity and
prevents the launcher from stopping it.

Windows supervisors assign children to kill-on-close Job Objects **before** they
execute. Stop signals an unguessable per-run token, not a saved PID. This covers
pnpm/Node and Python child processes and prevents stale PID records from killing
unrelated services. If a supervisor dies, its job handle closes and its tree ends.
Stale/incomplete state requires explicit `status` and `stop` before starting again;
the launcher does not infer ownership from a port. Do not delete state while
services are running. Stop and failed-start cleanup never run Compose down, remove
volumes, reset a database, or terminate an unknown process.

Launcher `stop` shuts down the application processes; it is separate from the
workspace's Stop response action. An in-flight answer may be incomplete. Saved
questions/output remain in PostgreSQL, and the API's existing restart recovery
marks abandoned running attempts interrupted on the next start.

| Problem | Action |
| --- | --- |
| Missing Docker / daemon / remote context | Start local Docker Desktop, verify its context and `docker info`; do not use a remote daemon. |
| Missing/wrong runtime or dependencies | Follow first-run setup and use the pinned pnpm/lock; pass `-Python` for a prepared 3.11/3.12 environment. |
| Missing/malformed private JSON | Create the example privately; unknown fields and invalid/duplicate ports are rejected. |
| Occupied port | Leave the service running; choose another port. For tracked services, use status/stop first. |
| Existing database configuration mismatch | Restore that database's matching project/password/port, or choose a separate project and port. No reset is needed. |
| Import/migration failure | Check the private configuration and existing data integrity; rerun the documented commands manually if needed. Never change frozen manifests or overwrite conflicting evidence. |
| Backend reachable but wrong mode/data/origin | No success is reported. Inspect the backend log/configuration; stop only owned resources, then retry. |
| Frontend does not become ready | Inspect frontend log, dependencies and port. Failed-start cleanup stops only owned resources. |
| Stale state / cleanup-required | Run status, then stop. An externally restarted container is deliberately left running for operator review. |

Read [frontend integration](frontend-chat-integration.md) for chat semantics and
manual commands, and [storage setup](prediction-storage.md) for existing migrations
and import behavior. This launcher does not alter frontend appearance or provide
live-provider evaluation, deployment, authentication or retrieval preparation.

## Historical verification and dependency

The implementation branch started at `4f9e404` on
`origin/feat/26-frontend-chat-integration`: PR #39 was **open** when #43 began.
Its commits remain ancestors; no dependency overlay was copied. PR #39 and this
launcher PR #44 are now merged, as is navigation cleanup #45. No dependency merge
is required to use the launcher from current main. PR #46 is a separate frontend refinement.

Offline regressions are in `backend/tests/test_local_demo_launcher.py` and the
existing `test_scripted_startup.py`. From `backend/`, run
`.venv/Scripts/python -m pytest tests/test_local_demo_launcher.py tests/test_scripted_startup.py -q`.
The Windows-specific ownership test exercises a real child/grandchild process
tree. Lifecycle smoke verification must use a fresh named Compose project and
unused ports, never a populated application database. See the verification record
below for actual results; local checks do not establish behavior on other hosts.

### Local verification — 20 October 2026

| Check | Result |
| --- | --- |
| Final launcher + existing scripted-startup tests | **23 passed**, no failures/skips; 10.92 s |
| Launcher/scripted startup, existing scripted HTTP/catalog, agent and offline evaluation run | **66 passed**, no failures/skips; 76.70 s (before the final additional launcher cases) |
| Actual PowerShell start → status → stop, pinned Docker PostgreSQL and Next frontend | Passed with a fresh UUID Compose project and unused ports |
| Repeat startup/import | Passed; 266 predictions/snapshots, 8,040 telemetry rows (7,779 visible + 261 warm-up), 266 saved decisions unchanged; all repeat insertion counters zero |
| Saved chat and exact context after full stop/restart | Passed, including server-owned model/pipeline references and stored source inspection |
| Inherited live-provider/browser settings | Overridden; scripted configuration and actual scripted answer verified without a key or live call |
| Occupied listener and late frontend startup failure | Failed safely; unknown listener and reused PostgreSQL survived, owned API tree stopped |
| Stop with a reused database | Reused running service survived; the harness subsequently stopped only its own disposable database |
| Windows process ownership | Child/grandchild cleanup, timed-out preparation, nonce and process-creation-time checks passed; unrelated process survived |
| Privacy | Split secret output redacted, consumed credential requests absent, no password in durable state/logs |
| Static checks | PowerShell parser, Python compilation and `git diff --check` passed |

Actual local versions: Python 3.11.16, Node 24.14.1, pnpm 12.3.4, Docker
29.3.1, PostgreSQL 17.11, PowerShell 7. Windows PowerShell 5.1 and the other
declared supported runtime versions were not exercised. No full backend suite,
hosted run, live LLM or browser visual-refinement run is claimed for this startup
task. Existing scripted HTTP tests used isolated schemas and blocked remote
sockets/provider construction. No inference or SHAP preparation was performed.

An initial restart smoke assertion incorrectly compared the five client context
fields with the server-enriched object (which also has model/pipeline identity).
The assertion was corrected to verify those exact client fields and the added
server references; the final smoke passed without changing application behavior.

All task-owned servers and the disposable PostgreSQL resource were stopped.
The container and volume were deliberately retained. Existing services, user
databases, navigation work and other worktrees were not modified. Nothing was
staged, committed or pushed.

Suggested commit: `feat(dev): add safe local scripted demo startup commands`
