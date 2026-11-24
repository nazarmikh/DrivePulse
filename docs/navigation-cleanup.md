# Navigation and placeholder cleanup (#5)
> Historical verification. Frontend issue #5 and PR #46 are now complete; #55 removes the static Local demo row without reintroducing account placeholders.


> Historical implementation report. PR #39 and cleanup PR #45 are now merged.
> The user retained the original palette; the homepage scope update is in PR #46,
> open at the 22 October 2026 review. Original branch and verification details below are retained.

## Review scope

Branch: `fix/5-navigation-placeholders`. Base: `4f9e404e9f3f3dd8e9e3db31dd62ecd551a8c1fe` from `feat/26-frontend-chat-integration`. PR #39 was open when the worktree was created, so this change depends on that frontend integration; it was not based on main. No dependency was merged here.

The header and footer GitHub destinations now use the actual DrivePulse repository through `frontend/lib/site.ts`. `/docs` and `/docs#evaluation` now resolve to a concise user guide, with links to maintained repository evidence and evaluation documentation. The linked repository files and verification anchor were checked against refreshed main.

Sign in, Sign out, the invented account identity/email and disabled Preferences were removed. The header offers Open workspace; the sidebar has a non-interactive Local demo indicator. Saved-chat deletion remains available. The obsolete ticket illustration has since been replaced with a non-interactive evidence comparison; see [the homepage update](homepage-evidence-update.md).

Mobile pointer testing exposed a homepage grid/glow overflow (447px content width in a 360px viewport). Explicit single-column sizing, minimum-width constraints and a smaller mobile glow fix that overflow without changing the desktop composition, palette, fonts or component styling. This does not complete issue #5's separately pending visual refinement.

## Changed files

- `frontend/app/docs/page.tsx`: new user guide and evaluation anchor.
- `frontend/lib/site.ts`: shared repository destination.
- `frontend/components/site/site-header.tsx`: real destinations and accessible mobile menu state.
- `frontend/components/site/site-footer.tsx`: shared repository destination.
- `frontend/components/workspace/sidebar.tsx`: remove account placeholders.
- `frontend/components/home/hero.tsx` and `hero-preview.tsx`: bounded mobile overflow fix and explicit concept labels.
- `frontend/tests/e2e/navigation.spec.ts`: desktop/mobile destinations, anchors, keyboard/menu focus, account removal and accessibility regressions.
- This handoff document.

## Verification

All checks ran locally on Windows with the frozen dependency lock. No real LLM calls were made.

| Check | Result |
| --- | --- |
| `pnpm install --frozen-lockfile` | Passed; no dependency or lock changes |
| `pnpm test:e2e` | 12 passed, desktop/mobile, including 4 new navigation cases |
| `pnpm test:components` | 1 passed, pending/error/history behavior |
| Selected existing HTTP browser regressions | 5 passed against scripted provider and disposable PostgreSQL |
| `pnpm typecheck` | Passed independently |
| `pnpm build` with `DRIVEPULSE_TEST_DIST_DIR=.next-test-build` | Passed, including static `/docs` generation and TypeScript |
| `git diff --check` | Passed |

The HTTP regressions covered real catalog selection, immutable multi-drive message context, stored source inspection, reopening/reloading history, deletion, filtering, Stop and its completion race. The navigation tests checked actual footer pointer activation, keyboard menu access and focus return, local destination status/anchors, repository hrefs, removed account controls, no horizontal overflow and an axe audit of the docs page. Desktop/mobile documentation screenshots were visually inspected. No broken navigation was found in the audited homepage, docs, workspace and mobile menus. Remote GitHub page availability was not browser-tested; destinations and repository document existence were verified.

The disposable PostgreSQL cluster and task-owned browser-test services were stopped. Existing user services and populated application databases were not changed. No backend, migrations, manifests, model artifacts, global styling or dependency files changed.

Generated untracked `frontend/AGENTS.md` and `frontend/CLAUDE.md` are tooling noise, outside the intended change. Nothing was staged, committed or pushed.

## Reproduce frontend checks

From `frontend/`, run `pnpm install --frozen-lockfile`, `pnpm test:e2e`, `pnpm test:components` and `pnpm typecheck`. On PowerShell, use `$env:DRIVEPULSE_TEST_DIST_DIR='.next-test-build'; pnpm build` for an isolated build output. For HTTP tests use the existing `docs/frontend-chat-integration.md` instructions and an isolated test database; do not point the test runner at a populated application database. The five focused cases were selected with `pnpm test:http --grep 'real catalog|immediate race-safe|sidebar menu|composer stop action|stop gesture'` while supplying the test environment required by that runner.

Suggested commit: `fix(frontend): repair navigation and remove account placeholders`
