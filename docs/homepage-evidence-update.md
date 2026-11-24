# Original palette and evidence homepage (#5)
> Historical homepage decision report. #55 later simplified provider wording while preserving the palette, historical scope and non-interactive illustration. Current captures: [screenshots](screenshots/README.md).


The original palette is approved and remains the default. This update removes
the rejected preview alternatives and corrects obsolete homepage content; it
does not redesign the workspace or add product functionality.

## Local recovery and commit sequence

- `4cbebd9e9dbb9b8b87f3ed33a64b369ce70ff9dd`: experimental checkpoint, preserving
  all four palettes, URL handling, focused tests and comparison documentation.
- `0260f939ca780775910fd7cdaf4b6322b19105a4`: separate palette removal. The three
  workspace files changed solely for the experiment match pre-experiment main
  `6542c53`; temporary CSS, helpers, props, test config and tests are gone.
- The following homepage commit changes copy, the static illustration, metadata,
  related documentation and focused navigation/content tests. No backend, model,
  storage, dependency, global palette, typography or chat behavior changes.

The branch is still `feat/5-palette-previews` in `DrivePulse-palette-previews`.
Nothing has been pushed, published, merged or used to close issue #5.

## Content and evidence

The homepage describes optional drive selection, questions/comparisons and source
inspection. Stored structured evidence and reviewed-reference retrieval are
separate inputs to the intended assistant architecture. The current browser
explicitly uses scripted responses and stored-prediction source inspection,
without live LLM reasoning or reference retrieval. Historical evidence and
scripted responses are disclosed separately.

The old Seagate/March 2023 example, invented scores/measurements, maintenance
ticket panel, asset location, inventory and warranty claims are removed. The
replacement comparison illustration is non-interactive, shows no individual
drive identifiers or measurements, and is labelled illustrative. No fabricated
source citation or operational record was added.

Application-only packaged Parquet records verified the scope: 266 Toshiba
MG07ACA14TA/MG08ACA16TA drives and predictions; 7,779 visible telemetry records
from 16 April through 15 May 2026; separate 261 warm-up records from 15 April.
No evaluation-only records were read to construct the page. Scores remain
uncalibrated, flags are distinct from emitted research alerts and failures,
missing data remains missing, and SHAP describes model contributions in raw
log-odds rather than physical causes or maintenance instructions.

## Verification — 21 October 2026

| Check | Result |
| --- | --- |
| Palette cleanup: standalone TypeScript + existing desktop/mobile suite | Passed; 12 browser tests |
| Final homepage/navigation/workspace browser suite | 14 passed, 56.5 s |
| Existing pending/error/history component check | 1 passed, 6.0 s |
| Final standalone `pnpm typecheck` | Passed |
| Production build with `.next-test-build` output and TypeScript enabled | Passed; homepage, docs and workspace generated |
| Actual scripted preview, desktop and mobile Chromium | Passed on both widths: homepage/docs/evaluation navigation, general/single/multi-drive questions, stored source inspection, original message context after changing selection, saved history |
| Accessibility and layout | Axe checks, one h1/valid headings, keyboard navigation, existing focus checks and no unintended horizontal overflow passed; screenshots inspected |
| Scope/integrity | Application-only counts/date boundaries checked, obsolete operational claims audited, `git diff --check` passed |

No test failures or skips remain. A private smoke helper initially checked a
previous completed answer before a newly submitted message appeared; waiting
for the new message corrected the helper, and the full final smoke passed.
No application workaround or weakened assertion was needed.

No unrelated backend experiments, real LLM calls, scoring or SHAP preparation
were run. Firefox/WebKit, physical mobile devices and assistive technology remain
unverified. Generated personal `frontend/AGENTS.md` and `CLAUDE.md` and ignored
private configuration/output are excluded from commits.

## Preview and acceptance review

The preview serves this worktree and remains running:

- Homepage: <http://127.0.0.1:3000/>
- Workspace: <http://127.0.0.1:3000/workspace>
- Documentation: <http://127.0.0.1:3000/docs>

Only stale processes recorded as owned by this preview were recovered; the
existing PostgreSQL container, volume and chats were retained. Other services
and worktrees were left untouched. Browser smoke tests delete only the chats
they create. Check status with `.\scripts\local-demo.ps1 status` from this
worktree; do not stop the stack while reviewing it.

The current #5 frontend acceptance criteria appear satisfied: optional context,
multi-drive selection, immutable message context, labelled scripted examples,
inspectable sources, no inference on selection/open, responsive interaction
checks and documented API contracts (`frontend-chat-integration.md` and
`chat-api.md`). Final visual approval remains with the user. This report does
not close #5, establish real-LLM answer quality or claim full reference coverage.
