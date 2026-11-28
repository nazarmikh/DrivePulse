# BM25 document retrieval (#62)

## Decision

BM25 is the default reviewed-document retriever. The
[six-encoder comparison](../evaluation/embedding-comparison/expanded-study/report.md)
found it stronger than the evaluated standalone embeddings on the small technical
corpus. In the study's fresh confirmation, it retrieved complete required evidence
for **34/41** supported needs and returned a nonempty result for **1/17** unsupported
needs. Arctic XS remains a reasonable semantic-encoder choice if that component
is needed later; it is not enabled as an automatic fallback.

The production choice is bounded to these seven sources and 41 passages. It does
not establish BM25 as universally better, independently validate generated answers
or establish that every future question will retrieve correctly. The previously
inspected questions are now regression cases, not fresh unseen validation.

## How it works

The existing `search_knowledge(query, top_k=5, drive_model=None)` tool keeps its
input/output contract. Preparation stores reviewed text and source metadata in
PostgreSQL index `reviewed-bm25-v1`; no vector is fabricated. At query time, local
BM25 ranks source title + section + passage using k1=1.2 and b=0.75, case-folded
alphanumeric tokens and a deterministic sum over unique query terms. Statistics
use the full corpus, then hardware/SMART applicability filters are applied.
See the [BM25 parameter/formula reference](https://lucene.apache.org/core/9_9_1/core/org/apache/lucene/search/similarities/BM25Similarity.html).

The general score cutoff is **7.514875904697736**, frozen by the comparison.
It is neither a cosine threshold nor factual confidence; scores can exceed 1.
Stable chunk IDs break ranking ties. Short exact SMART definitions and narrow
hardware-specification lookups retain positive identifier/topic matches below
that cutoff. Hardware names normally select applicability without adding relevance
by themselves. General overviews explicitly search the reviewed specifications.
These compatibility rules are recorded in the immutable production profile.

Unsupported hardware/SMART identifiers, cross-hardware conflicts and requests
for multiple hardware families in one search retain explicit boundaries. Broad
topic gating is removed: vocabulary that suggests one topic no longer removes
otherwise relevant contract passages before ranking. Results remain candidate
evidence; the agent must check whether a passage actually supports its claim.

No prompt, LLM model, tool-count/evidence budget, prediction threshold, corpus
text, stored SHAP value or source-card schema is changed. Reads never trigger
inference, SHAP preparation, ingestion, model downloads or evaluation questions.

## Storage and startup

Additive migration `006_lexical_knowledge.sql` permits a NULL embedding/checksum
pair in `knowledge_chunks`. Existing vectors remain byte-identical. Configuration,
corpus and passage checksums are validated; conflicting immutable index content
fails instead of overwriting an index. Concurrent identical imports serialize
on the same identity and add records once. Old migrations and historical indexes
are preserved.

The loader selects BM25 or legacy MiniLM from the persisted profile. BM25 needs
no embedding artifacts. ONNX/tokenizers moved to the optional `embeddings` extra;
the lock changed extra membership without changing resolved package versions.
Full CI still installs that extra to test the retained MiniLM path.

The live-workspace preparation command and scripted local launcher explicitly
prepare BM25. Serving itself only loads a prepared index. The scripted provider
does not become an autonomous documentation agent. See [knowledge setup](../knowledge/README.md),
[database upgrade](knowledge-postgres.md) and [live-workspace instructions](live-workspace.md).

## Retrieval regression results

The actual production profile was evaluated without changing expected passages
or tuning its cutoff against these results:

| Existing question set | Complete supported evidence | Unsupported questions returning evidence |
|---|---:|---:|
| Original retrieval regression | 24/25 overall cases passed | Included in overall result |
| Coverage development | 23/26 documentation questions | Zero hardware boundary violations |
| Coverage historical held-out | 8/10 documentation questions | Zero hardware boundary violations |
| Expanded study, fresh-confirmation wording | 34/41 | 1/17 |

The original set's remaining miss is `vendor-raw`, which retrieves no passage.
The coverage evaluator also checks explicit unsupported/structured-only cases;
its scored totals are 25/28 development and 9/11 historical held-out. These
different totals measure different things and should not be combined into one
accuracy number. Full result records and reproduction are in
[the integration audit](../evaluation/bm25-integration/README.md).

The BM25 arithmetic matches the research implementation with maximum absolute
score difference **7.11e-15** before applicability/rewrite rules. Its serving rules
are additionally tested for concise identifier lookups, hardware overviews, saved
snapshot references and unsupported price/screw-torque questions.

Lexical paraphrase misses and occasional related-but-insufficient candidates
remain. Retrieved evidence does not prove the generated answer is correct. No
paid LLM evaluation was run during this integration.

## Implementation verification

On 27 November 2026, the strict full backend check passed **426 tests, zero
failures/errors/skips**, with isolated PostgreSQL and the outbound-network guard.
It exercised both BM25 and the retained real MiniLM path, MCP, chat API/streaming,
evidence import, SHAP reconstruction and source resolution. An initial run exposed
five outdated migration/loader/CI assertions; those expectations were updated for
the additive migration and profile dispatch before the final passing run.

Verified environment: Windows, Python 3.11.16 and PostgreSQL 17.11. Hosted Linux
execution and real-provider answer quality under BM25 were not evaluated here.
Normal startup does not run these tests or evaluation questions.

The installed wheel was checked in a clean environment with **neither ONNX Runtime
nor tokenizers installed**: six migrations, all 45 frozen artifact hashes, 41
initial inserts, zero repeat inserts, three MG07 manual passages and exact source
resolution passed. MCP and persistent HTTP chat checks verify document source
cards, streaming, reopening and inspection without constructing a live provider.

The configured local database was upgraded and its private index setting switched
to BM25. All records in 18 application tables, existing vector-index records,
migrations 001–005 and the shared spending-ledger bytes were unchanged. Readiness
found 266 predictions, 266 explanations and 41 passages. Its prior stopped state
was restored; no user services or data were removed.
