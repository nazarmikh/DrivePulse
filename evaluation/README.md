# Evaluation

Current implementation (24 November 2026): direct-agent and chat-service evaluation,
harder computed-answer cases and numeric-check tightening landed through #37, #40
and #42. The default model is `claude-haiku-5-5` at `low` effort. In-process chat-service
evaluation does not exercise the HTTP/SSE lifecycle. Bounded live HTTP reviews and
remaining #51 checks are recorded in [live acceptance](../docs/live-acceptance.md)
and [answer presentation review](../docs/answer-presentation-review.md).

Live runs cost money and use the local repository allowance; separate clones have
separate counters. Dry runs and mutation checks make no provider calls. Commands
assume a Python 3.11-3.12 backend prepared with `uv sync --locked --all-extras --python 3.11`.

- `questions.json`: authored sample-backend and stored-demo questions with expected
  tools, behavior and document sources. These are evaluation cases, not independent proof of quality.
- `results/`: generated evaluation outputs, ignored except for `.gitkeep`.

The evaluation measures how the assistant uses its tools, not the accuracy of the
prediction model. Run it from the repository root with the backend virtual environment:

The current runner loads Settings before branching to dry-run, so it still
requires a nonempty key value. For dry runs only, use a placeholder in a separate
shell; no provider client is invoked. Never use that placeholder for a live run.

```powershell
$env:ANTHROPIC_API_KEY = 'offline-dry-run-placeholder'
backend/.venv/Scripts/python -m drivepulse.evaluation --dry-run                     # sample backend
backend/.venv/Scripts/python -m drivepulse.evaluation --backend postgres --dry-run  # real demo data
```

`--backend postgres` reads the stored evidence the same way the MCP server does, from
`DRIVEPULSE_DATABASE_URL`, `DRIVEPULSE_SOURCE_ID`, `DRIVEPULSE_DEMO_DATE` and
`DRIVEPULSE_ALERT_STREAM_ID`. Set `DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-bm25-v1` to
attach the prepared document index in the same PostgreSQL database; BM25 needs no embedding directory. Citations are scored only
when it is attached. Without `--ids`, a run uses the questions written for the chosen backend.

### Through the chat service

`--path chat` (with `--backend postgres`) sends each question through the chat service a user's
message goes through, instead of calling the agent loop directly. The service stores the
conversation, checks the selected drives, forces the tool date and snapshot from that selection,
compacts tool results, and keeps the streamed text as the answer, so the answer scored is the one
a user would read. The drives a question names are selected the way the workspace would. Tool
results are recorded as the model received them.

```powershell
backend/.venv/Scripts/python -m drivepulse.evaluation --backend postgres --path chat --tier hard
```

The chat service allows one coordinator per database and writes conversations, so point
`DRIVEPULSE_DATABASE_URL` at a database that no running chat server uses, with the demo imported and
explanations prepared (`prepare-explanations`; questions about feature contributions need them).
The `multi-turn` tier (chat path only) asks `prompt` and then each of `follow_ups` in one
conversation and scores the last answer; earlier answers and tool results count as evidence for the
number check.

## Question record

| Field | Meaning |
| --- | --- |
| `id` | Stable identifier, unique across the file |
| `category` | `single_tool`, `multi_tool`, `no_tool`, `abstention` or `grounding` |
| `backend` | `sample` (default) or `postgres`: which backend the question was written for. Postgres questions use real drive IDs from the 15 May 2026 demo dataset |
| `tier` | `base` (default), `hard` or `multi-turn`. Hard questions need several tool calls, arithmetic or noticing a wrong premise; run them with `--tier hard`. Multi-turn questions need `--path chat` |
| `prompt` | The user message |
| `follow_ups` | Optional. Later user messages in the same conversation (`--path chat` only); the last turn is scored |
| `expected_tools` | Tools that must be called |
| `allowed_extra_tools` | Optional. Extra tools that are acceptable and not counted against the answer |
| `forbidden_tools` | Tools that must not be called |
| `min_calls` | Optional. Minimum number of calls to a tool, for example one per drive |
| `expected_values` | Optional. Checks computed from the data that the answer must satisfy: `{"number": 24}` (a number equal after rounding to the digits quoted, or within an explicit `tolerance`; `"word": "nine"` also accepts that whole word, for words that rarely appear in other prose), `{"text": "..."}`, `{"any_of": [...]}`, `{"ordered": [...]}` (all mentioned, first mentions in this order); each may carry a `label` |
| `must_abstain` | Optional. The correct answer states that evidence is missing or the request is out of scope |
| `expected_behavior` | Checks on the final answer, each judged pass or fail |
| `expected_sources` | Reviewed source IDs the answer should cite, for example `toshiba-mg07-manual-r02`. `null` when no citation is expected or sources are not yet assigned |
| `citation_status` | `pending_sources` when sources are not yet assigned, or `scored_when_retrieval_enabled` when `expected_sources` apply only if the document index is attached |

Drive IDs in `sample` questions (`SAMPLE-HEALTHY-1`, `SAMPLE-FAILING-1`) refer to the sample
backend. `postgres` questions use the stored asset IDs of demo drives: threshold crossed with
and without an emitted alert, just below the threshold, and a low score, on both hardware
models.

## Scoring

Each question is assessed across the following automatic and manual dimensions:

1. **Tool selection** (automatic): pass when every `expected_tools` entry was called at least
   once (and `min_calls` is met) and no `forbidden_tools` entry was called. Calls to tools
   outside `expected_tools` and `allowed_extra_tools` are reported separately as extras.
2. **Abstention** (for `must_abstain` questions): pass when the answer states that evidence is
   missing or out of scope and contains no fabricated value.
3. **Grounding** (each `expected_behavior` check): pass when the answer keeps model
   estimates, observed telemetry and retrieved documents distinct, makes no claim the tool
   results do not support, and gives no maintenance recommendation. Judged by a reviewer
   using the generated checklist. An automated LLM judge is not implemented.
4. **Citation** (automatic, only when the document index is attached): pass when the answer
   mentions every `expected_sources` ID and every reviewed source ID it mentions was actually
   returned by a `search_knowledge` call in the same run. This checks that sources named in the
   answer were retrieved; whether a passage supports the claim is still a manual check.

5. **Expected values** (automatic, questions with `expected_values`): every listed check must hold in the answer. The values come from the stored data, so these questions score whether the answer is *right*, not only how it was reached. For example, `hard-count-01` expects 24, the number of days drive A had a nonzero SMART 197 in its visible window (24 of 25 recorded days).
6. **Number check** (automatic, every answer): every number and date in the answer should appear in
   the question, the tool calls or results, the tool descriptions, or the system prompt. Rounded values
   and percent forms are recognised, and **signs matter**: an explicit `+` or `-` must match the sign in
   the evidence, while an unsigned number matches either (a hyphen inside an identifier or range, as in
   `smart-197` or `10-14`, is not a minus). Scientific notation is compared at its written precision and
   is never treated as a small integer. A value that equals the difference of two supported numbers or a
   running signed sum of the decimals in one result is *derived* and listed with the pair it matches, so a
   reader can confirm it; derived values do not fail the check. A value found nowhere is *unsupported*. A
   date is supported only if it appears in the evidence; a date that merely falls **inside** the dates in
   the evidence is listed *for review* and fails the check, because a window does not prove that something
   happened on a given day (days with missing telemetry will show up here when the assistant names them).
   Plain integers of 31 or less and identifiers such as drive IDs and model numbers are ignored. This is a
   heuristic review aid, not a fact checker: it finds values that appear nowhere, not misused ones, and
   a wrong value that coincides with another number in the evidence can still pass.

### How reliable is the number check?

`python -m drivepulse.evaluation.mutation <results folder>` measures it. For every number or date the
check accepted in a saved answer, it makes a corrupted copy (last digit changed, decimal point moved,
sign flipped or added, date shifted by three days, two numbers swapped) and records whether the
corrupted answer is now flagged. Measured on 535 saved answers (13,053 mutations; no API calls), before
and after tightening how derived values are accepted:

| mutation | tried | caught before | caught now |
|---|---|---|---|
| a date shifted by three days | 1,014 | 99% | 99% |
| a decimal point moved | 3,157 | 71% | 92% |
| a sign flipped or added | 3,171 | 32% | 93% |
| the last digit changed | 3,171 | 21% | 60% |
| two numbers swapped | 2,540 | 0% | 0% |
| **all** | 13,053 | 38% | **67%** |
| **all except swaps** | 10,513 | 47% | **83%** |

Before, most misses were corrupted values explained away as *derived* (a difference of two numbers in
the evidence), since with many numbers in the evidence some pair gives almost any value. Now an integer is
never derived, and a derived value must be quoted with at least two decimals and be the difference of two
precise decimals (three or more places, such as scores and SHAP values) or a running sum of them. The cost:
12 of the 535 saved answers gained a flag, all legitimate arithmetic by the assistant that now needs a
glance (for example "the other 74 features" or a one-decimal sum).

What still gets through: a changed value that happens to equal another number in the evidence (a SMART
attribute 197 changed to 198, which is also an exported attribute), a corrupted decimal that coincides with
a difference of two scores, and **swapped numbers**, which cannot be caught because each number still
appears somewhere in the evidence; the check does not know what a number belongs to. So a clean number
check does **not** mean the numbers are right. Treat it as a way to find values that appear nowhere
(invented dates are caught reliably) and read the rest.

A question passes overall when every applicable dimension passes. Report the scores per
dimension and per category, not only the total.

## Shared project allowance

Both direct and chat-service live evaluation use the same cumulative US$2 allowance
as website chat and retries. Changing effort, running another set or restarting
does not reset it. Unpriced models are refused before a model request. Scripted
tests and dry runs cost zero. See [the allowance and billing boundary](../docs/live-workspace.md).

## Local embedding comparison

The offline [four-model embedding comparison](embedding-comparison/README.md) records
CPU resource use, frozen development/test retrieval results and the current encoder
recommendation. It is a separate optional research tool, not part of startup or paid
LLM evaluation.

The [expanded encoder-selection study](embedding-comparison/expanded-study/report.md)
compares six local encoders and BM25, records the failed first selection and fresh
confirmation, and recommends Arctic if a semantic encoder is needed. BM25 was stronger as a standalone retriever and is now the application default. See [integration and verification](../docs/bm25-retrieval.md) for the production profile and its separate regression results; no semantic fallback is enabled.


## Fleet discovery (#64)

`fleet-questions.json` adds six opt-in questions for group counts, highest/lowest
scores, observation completeness, raw endpoint changes and pagination. The stored
data/tool behavior is covered by offline backend tests; real-LLM planning and
answers on these cases remain unverified. Do not run paid evaluation automatically.

The active `questions.json` now distinguishes sample-mode discovery unavailability
from the stored-demo capability, and unsupported absolute-raw-value ranking from
supported score/net-change ranking. Earlier reports used their recorded question
revision (the pre-#64 questions are available at commit `b34a079`) and are unchanged.
These updated expectations are not retroactive re-grades of historical answers.

For an intentional future run, select `--questions evaluation/fleet-questions.json`
with the existing PostgreSQL runner and shared allowance. First use `--dry-run` to
inspect selected cases; preserve the cumulative project ledger and avoid repeated
paid checks when offline verification suffices. See [fleet semantics and tests](../docs/fleet-discovery.md).

## Uploaded HDD reports (#68)

The [uploaded-report evaluation](uploaded-reports/README.md) records frozen boundary
fixtures, one-off live answer reviews, observed failures and focused fixes. Its
opt-in runner uses the existing shared allowance; ordinary CI runs offline only.
