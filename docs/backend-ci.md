# Backend pull-request checks (issue #20)

> Current status (22 October 2026): CI PR #25 is merged and hosted Ubuntu checks
> have passed, including [PR #46's backend run](https://github.com/nazarmikh/DrivePulse/actions/runs/39646521488).
> The local counts and pre-publication limitations below are historical records,
> not current blockers. New evaluation tests are discovered through the standard
> suite. This workflow still does not run frontend checks or paid-model evaluation.

`.github/workflows/backend-checks.yml` runs on pull requests and pushes to `main`.
It checks the entire backend, including offline agent/evaluation, real isolated
PostgreSQL migrations/imports/SHAP/MCP, and reviewed reference retrieval. It has no
frontend job, provider keys, production credentials, deployment or branch-protection
changes. Its disposable PostgreSQL credentials are not application credentials.

BM25 is the default application retriever and needs no model files. CI deliberately also installs the optional `embeddings` extra and verifies the retained MiniLM path; its model cache is regression-test infrastructure, not a BM25 startup dependency.

## Reproduce locally

Python 3.11 is the CI version (3.11.16); the declared package range is 3.11-3.12
because the frozen numerical dependencies predate Python 3.13. The workflow pins
uv 0.12.19 and the setuptools build backend. `backend/uv.lock` pins transitive
versions and distribution hashes across supported platforms. All extras are
installed, including `api`, `prediction`, `demo`, `retrieval`, `embeddings` and `dev`; a stale
lock fails instead of silently resolving new versions. The merged application pins
remain authoritative: Starlette is 1.7.0, not the old lock's 1.8.0. The lock refresh
retained every other resolved package version; no application pin was relaxed.

From `backend/`, with uv 0.12.19 available:

```powershell
uv sync --locked --all-extras --python 3.11.16
$env:DRIVEPULSE_TEST_DATABASE_URL = '<disposable loopback PostgreSQL URI>'
$env:DRIVEPULSE_TEST_EMBEDDING_DIR = '<absolute path to knowledge/processed/model>'
uv run --no-sync python -m drivepulse.knowledge setup-model --model-dir $env:DRIVEPULSE_TEST_EMBEDDING_DIR
uv run --no-sync python scripts/check_backend.py
```

Use a disposable PostgreSQL 17 instance, not an existing application database. Tests
create and drop unique schemas. The workflow uses an ephemeral `postgres:17.11`
service with health checks. Missing/non-loopback database configuration fails before
pytest, and *any* skipped test fails the check. JUnit validation also requires the
database, demo, SHAP, agent, evaluation, **chat API** and retrieval modules to have
executed;
failures and empty collection cannot produce a green result. The temporary JUnit
file is deleted after checking and no evidence/report artifact is uploaded.

`check_backend.py` verifies all frozen-manifest entries and reviewed repository
source/chunk checksums before running the standard `tests` directory. It does not
download manufacturer originals or loosen integrity checks. Prior raw evaluation
outcomes remain outside application retrieval. Authoritative reference-download
auditing remains an explicit separate preparation operation from #17.

Document-ingestion and retrieval tests now also use unique schemas in that
PostgreSQL service. They apply the repository migrations, currently through 008, and exercise the PostgreSQL knowledge
CLI and repeat-safe ingestion, and make no SQLite document index. The private
spending-ledger SQLite tests remain separate.

The runner removes provider/application database credentials from the child test
environment and enables a pytest socket guard: outbound connections fail, while
loopback HTTP fixtures and the explicit local PostgreSQL connection remain usable.
This is a test safeguard, not a production network security boundary. No model
provider is contacted. Automatic pytest plugin discovery is disabled and the two
needed plugins are loaded explicitly for consistent offline behavior.

## Caches and limits

uv's download cache is keyed by the lockfile. The embedding cache is keyed by OS,
the reviewed model manifest and embedding implementation. There are no broad
fallback cache keys. Explicit `setup-model` executes on cache hits too: every ONNX
and tokenizer artifact is checked against its pinned SHA256, and corrupt cached
bytes fail. On a miss it downloads the pinned MiniLM revision from Hugging Face and
verifies it before use. This free model download happens before offline pytest.
No LLM download or paid API is involved. Native inference uses CPU only.

The job has a 30-minute limit, model setup 8 minutes, tests 22 minutes and the test
subprocess 20 minutes. Action revisions are immutable commit SHAs, repository
permissions are read-only, checkout does not retain credentials, and concurrency
cancels only an older run for the same workflow and PR/ref. There are no uploads.

## Lock refresh and future merged tests

Dependency updates: edit application requirements only when intentionally required,
then run `uv lock --python 3.11.16` from `backend/`, inspect the lock diff and run
`uv sync --locked --all-extras --python 3.11.16` followed by the complete strict check.
Do not use `--upgrade` for an ordinary reconciliation or relax application pins to
fit an old lock. CI uses the lock as committed; it never refreshes it during a run.
The Python range remains 3.11вЂ“3.12; the workflow executes 3.11.16, not a cross-version
runtime matrix. Lock resolution covers both supported minors.

The strict runner discovers the standard `tests` directory. It requires key module
coverage (including `test_chat_api`) and rejects every skip, error or failure, but
never hard-codes the total number of tests. New merged tests therefore run
without copying their implementation or updating a total-count constant. Regression
checks specifically reject missing or misleadingly named chat API modules and accept
reports containing additional test cases. Guard checks exercise actual local TCP
round trips and reject provider hosts/IPs through both `connect` and `connect_ex`
before calling the underlying socket. Merged chat tests additionally cover real TCP
streaming, disconnect/replay and local PostgreSQL with the same guard enabled.

## Reconciled base and platform verification

This worktree was reconciled onto refreshed `origin/main`
`146a295c3930ed18755db36b54add50c000deb9a`, which includes merged PRs #16вЂ“#18 and
chat API PR #21. Older uncommitted dependency overlays were replaced with the merged
application files, not replayed over main. The initial dirty files and a binary patch
were backed up outside Git before reconciliation; only CI work remains in this diff.
No dependency implementation is duplicated here.

At the latest check during this task, teammate PR #23 remains open. Its evaluation
work and issue #24 are not implemented here. If that PR merges later, the standard
suite will discover its tests; any changed declarations require an intentional lock
refresh and another strict run. Failures must be investigated, not excluded.

Validation uses Windows locally. Actionlint 1.7.12 validates workflow syntax; its
release archive checksum was verified. External shellcheck/pyflakes integrations
were unavailable and were explicitly disabled for that validator invocation. All four
referenced action SHAs were checked against the stated upstream release tags; uv
0.12.19 is a stable published release and the installed tool version matches. The
setup-python manifest contains a 3.11.16 x64 build for Ubuntu 24.04. The official
`postgres:17.11` image tag contains Linux amd64. Working directories, root-relative
cache paths, exact Python selection, database user/database/health checks and port
mapping were reviewed. These metadata and syntax checks do **not** execute an
Ubuntu runner or start its container service.

The remaining publication step is a real GitHub-hosted run on Ubuntu after authorized
publication. Local Windows success is not hosted CI success. No workflow publication,
PR, push, merge, branch-protection change or hosted run was performed in this task.


Local result (19 October 2026): the strict entry point passed **223 tests, zero
failures/errors/skips**, in a fresh locked Python 3.11.16 environment with native
PostgreSQL 17.11 and checksum-verified cached embeddings. This includes all merged
chat API tests plus 18 CI report/network-guard checks. The entry point verified
45 frozen entries and seven reviewed sources / 41 passages before pytest. A clean
`uv sync --locked --all-extras --python 3.11.16` and a repeat sync succeeded. The
only resolved dependency version change was Starlette 1.8.0 → 1.7.0; the API extra
is now represented in the lock. Counts describe this run, never a CI acceptance
constant. Linux native dependencies, service startup and a GitHub-hosted execution
remain unverified until publication. Task-owned local PostgreSQL is stopped after
verification; no application database was used.

On Windows, if certificate trust differs from a tool's bundled trust, use system
certificates (`UV_SYSTEM_CERTS=true`; Git's per-command `http.sslBackend=schannel`
when fetching). Certificate verification was not disabled. Preparation can reuse
checksum-verified cached ONNX/tokenizer files; explicit `setup-model` verifies them
even on a cache hit. The actual run used a new scratch virtual environment and
disposable database outside the checkout; no developer environment was resynced.
