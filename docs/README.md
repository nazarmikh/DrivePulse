# Documentation

Start with the root [project overview](../README.md). This index separates current
instructions from historical verification; dated counts and old branch states are
not claims about today's complete suite.

## Current guides

| Guide | Use it for |
| --- | --- |
| [Live workspace](live-workspace.md) | Explicit Anthropic setup, readiness and US$2 acceptance allowance |
| [Live acceptance](live-acceptance.md) | Browser and answer-review cases; live results pending |
| [Local demo](local-demo.md) | First-run Windows setup and one-command scripted start/status/stop |
| [Frontend](../frontend/README.md) | UI behavior, manual launch and browser checks |
| [Backend](../backend/README.md) | Runtime modes, entry points and dependencies |
| [Frontend integration](frontend-chat-integration.md) | HTTP wiring, exact context and scripted lifecycle |
| [Chat API](chat-api.md) | Persistence, SSE, cancellation/retry/recovery and budgets |
| [Prediction storage](prediction-storage.md) | Frozen artifacts, snapshot contracts and migrations |
| [Demo dataset](demo-dataset.md) | Fixed-date evidence import, provenance and missing data |
| [Stored explanations](stored-explanations.md) | Explicit SHAP preparation and interpretation |
| [Knowledge](../knowledge/README.md) | Reviewed corpus, index preparation and coverage limits |
| [Evaluation](../evaluation/README.md) | Direct agent runner, manual review and numeric-check limits |
| [Backend checks](backend-ci.md) | Locked offline CI reproduction with disposable PostgreSQL |

The default website demo is scripted; opt-in live workspace use and live backend evaluation cost money.
Neither a scripted UI pass nor a clean numeric check proves LLM answer quality.

## Historical verification and decisions

These records preserve what ran at the stated revision/date. Earlier failures,
unmerged dependencies and local paths describe that historical run. Resolution
notes point out completed follow-ups; do not alter old results to look current.

- [Live workspace preparation verification](live-workspace-verification.md): offline checks and preparation for #51; live results remain pending.
- [Snapshot verification](prediction-verification.md), [demo verification](demo-verification.md), [SHAP verification](shap-verification.md) and [packaging repair](review-fix-verification.md).
- [Original retrieval verification](../knowledge/verification.md) and [coverage audit](../knowledge/coverage-audit.md).
- [Effort comparison](effort-comparison.md): direct-run and chat-path evidence; `low` is the code default since #42.
- [Chat-path evaluation](chat-path-evaluation.md): the same question sets through the chat service, multi-turn checks and the selected-context prompt (#42).
- [Tool results](tool-results.md): which fields the tools return, how large the results are, and what changed in #42.
- [Prompt tuning](prompt-tuning.md): shorter tool descriptions and the documentation rule, with before-and-after results (#42).
- [Navigation cleanup](navigation-cleanup.md). The approved homepage/palette decisions are also recorded in PR #46; its report joins this index after merge.

Frozen `prediction/handoff/` documents are source artifacts protected by the
manifest. Do not rewrite them during editorial cleanup; application guides explain
their scope and any later decisions.

## Internal source provenance

Issue #47 recovers the exact reviewed demo/SHAP originals in
[frozen references](../knowledge/references/README.md), retaining the existing
source hashes and passage text. Current setup guides can now evolve separately.
Fresh ingestion uses `index-v3.sqlite3`; old indexes are preserved and must not be
overwritten. See the knowledge guide for preparation and verification.

## Future documentation updates

- **After PR #46:** remove pending-PR notes in the root/frontend READMEs and reconcile search instructions with automatic filtering. Add its homepage decision report to this index.
- **After #37/#40/#42:** update evaluation/knowledge guidance and effort findings only from the merged implementation and recorded runs. Keep authored tests distinct from independent validation; document real chat-API results separately from direct runs.
- **When live LLM browser mode is implemented:** revise frontend setup, public `/docs`, homepage mode disclosures, API contract and launcher instructions together. Explain explicit provider choice, credentials, costs and live cancellation/retry limits. Do not silently enable paid calls.
- **Before any public deployment:** document the actual hosting, authentication, ownership, usage limits, secrets, retention, backup/restore and operational procedures that are implemented. These are not current local-demo capabilities.
- **At final academic handoff:** record the release revision, reproduction steps, independently reviewed acceptance cases and supported/untested environments. Link dated test/evaluation reports instead of inventing a permanent total-test count.

Documentation refresh: issue #47, reviewed against main `e58278d` on 22 October 2026.
