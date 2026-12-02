# Documentation

Start with the root [project overview](../README.md). This index separates current
instructions from historical verification; dated counts and old branch states are
not claims about today's complete suite.

## Current guides

| Guide | Use it for |
| --- | --- |
| [Live workspace](live-workspace.md) | Explicit Anthropic setup, readiness and US$2 acceptance allowance |
| [Live acceptance](live-acceptance.md) | Completed bounded HTTP reviews and remaining live lifecycle checks |
| [Local demo](local-demo.md) | First-run Windows setup and one-command scripted start/status/stop |
| [Frontend](../frontend/README.md) | UI behavior, manual launch and browser checks |
| [Backend](../backend/README.md) | Runtime modes, entry points and dependencies |
| [Frontend integration](frontend-chat-integration.md) | HTTP wiring, exact context and scripted lifecycle |
| [Answer presentation](answer-presentation.md) | Markdown, exact source inspection and response guidance |
| [Live review](answer-presentation-review.md) | Recorded real-provider results and remaining model-quality limits |
| [Consistency review](consistency-review.md) | Provider labels, current documentation and offline UI verification |
| [Current screenshots](screenshots/README.md) | Sanitized shared desktop/mobile UI captures |
| [Uploaded HDD reports](uploaded-reports.md) | Separate report ingestion, evidence tools, chat and official documentation lookup |
| [Fleet discovery](fleet-discovery.md) | Population filters, score/change rankings, pagination and verified follow-ups |
| [Chat API](chat-api.md) | Persistence, SSE, cancellation/retry/recovery and budgets |
| [Prediction storage](prediction-storage.md) | Frozen artifacts, snapshot contracts and migrations |
| [Demo dataset](demo-dataset.md) | Fixed-date evidence import, provenance and missing data |
| [Stored explanations](stored-explanations.md) | Explicit SHAP preparation and interpretation |
| [Knowledge](../knowledge/README.md) | Reviewed corpus, PostgreSQL index preparation and coverage limits |
| [BM25 retrieval](bm25-retrieval.md) | Selection rationale, current ranking rules, verification and remaining misses |
| [PostgreSQL retrieval migration](knowledge-postgres.md) | Fresh setup, SQLite transition, storage design and verification |
| [Evaluation](../evaluation/README.md) | Direct and chat-service runners, manual review and numeric-check limits |
| [Backend checks](backend-ci.md) | Locked offline CI reproduction with disposable PostgreSQL |

The default website demo is scripted; opt-in live workspace use and live backend evaluation cost money.
Neither a scripted UI pass nor a clean numeric check proves LLM answer quality.

## Historical verification and decisions

These records preserve what ran at the stated revision/date. Earlier failures,
unmerged dependencies and local paths describe that historical run. Resolution
notes point out completed follow-ups; do not alter old results to look current.

- [Live workspace preparation verification](live-workspace-verification.md): historical offline preparation; subsequent results are in the live review.
- [Snapshot verification](prediction-verification.md), [demo verification](demo-verification.md), [SHAP verification](shap-verification.md) and [packaging repair](review-fix-verification.md).
- [Original retrieval verification](../knowledge/verification.md) and [coverage audit](../knowledge/coverage-audit.md).
- [Effort comparison](effort-comparison.md): direct-run and chat-path evidence; `low` is the code default since #42.
- [Chat-path evaluation](chat-path-evaluation.md): the same question sets through the chat service, multi-turn checks and the selected-context prompt (#42).
- [Tool results](tool-results.md): which fields the tools return, how large the results are, and what changed in #42.
- [Prompt tuning](prompt-tuning.md): shorter tool descriptions and the documentation rule, with before-and-after results (#42).
- [Navigation cleanup](navigation-cleanup.md). The merged homepage decision is recorded in [homepage update](homepage-evidence-update.md).

Frozen `prediction/handoff/` documents are source artifacts protected by the
manifest. Do not rewrite them during editorial cleanup; application guides explain
their scope and any later decisions.

## Internal source provenance

Issue #47 recovers the exact reviewed demo/SHAP originals in
[frozen references](../knowledge/references/README.md), retaining the existing
source hashes and passage text. Current setup guides can now evolve separately.
Fresh ingestion uses PostgreSQL BM25 index ID `reviewed-bm25-v1` after migrations through 006. Existing vector indexes remain intact. Legacy
SQLite files are preserved but are no longer used for retrieval. The corpus and
source hashes are unchanged; see the knowledge guide for preparation and verification.

## Future documentation updates

- **For #51 completion:** record remaining live Stop/retry/reconnect and cancellation-usage checks; preserve already recorded answer-review results. Scripted tests alone do not close this item.
- **For later prompt/model changes:** attach the tested revision and cases to new results; do not present old evaluations as current guarantees.
- **Before any public deployment:** document the actual hosting, authentication, ownership, usage limits, secrets, retention, backup/restore and operational procedures that are implemented. These are not current local-demo capabilities.
- **At final academic handoff:** record the release revision, reproduction steps, independently reviewed acceptance cases and supported/untested environments. Link dated test/evaluation reports instead of inventing a permanent total-test count.

Documentation provenance: the earlier #47 refresh used main `e58278d` on 22 October 2026. Current consistency notes were reconciled in #55 on 24 November 2026.

- [Retrieval wording and overview routing](retrieval-routing.md): bounded fallback, preserved boundaries and one-off live acceptance.

- [Local embedding comparison](../evaluation/embedding-comparison/README.md): dated
  four-model CPU/retrieval experiment, frozen settings and limits; no production
  encoder replacement.

- [Expanded embedding investigation](../evaluation/embedding-comparison/expanded-study/report.md):
  six encoders, lexical baseline, grouped calibration and fresh confirmation;
  research recommendations are separate from the deployed MiniLM configuration.
