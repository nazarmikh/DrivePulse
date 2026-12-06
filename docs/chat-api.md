# Local persistent chat HTTP contract (issue #19)

Local-only, no authentication. Bind 127.0.0.1:8000. Only explicitly configured
browser origins are accepted; absent Origin is permitted for local CLI clients.
The frontend uses this contract; opt-in live setup is in [live workspace](live-workspace.md). IDs and idempotency keys are UUIDs.

## Resources
- POST /conversations {"title":"Investigation"} -> 201 conversation.
  Browser clients can add `"auto_title":true` to mark the supplied title provisional.
  A live workspace can generate one replacement after the first successful answer.
  The conversation list exposes `title_pending` so the sidebar can refresh while a
  title is outstanding. See [automatic chat titles](chat-titles.md).
- GET /conversations -> all conversation summaries, newest first (no hidden paging).
- GET /conversations/{id} -> conversation, ordered user messages, every attempt
  including retries, accumulated text, trusted citations, status and usage.
- DELETE /conversations/{id} -> 204. Commit deletion, cancel active work, and cascade-delete
  only chat records. HDD evidence is never deleted.
- POST /conversations/{id}/messages -> 202 attempt. Body:
  {"request_id":"UUID","text":"Compare these drives","context":[
    {"dataset_id":"DrivePulse_demo_2026-05-15_v2","drive_id":"stored-id",
     "date":"2026-05-15","prediction_id":"exact-id","snapshot_id":"exact-id"}]}
  Empty context supports general questions. Max 10 selected drives, no duplicate
  drives. Extra fields (including client evidence/model metadata) are rejected.
  Validate the exact tuple against the configured dataset/source/stream; enrich
  from stored records only. Immutable context is copied onto the user message.
- POST /attempts/{id}/retry {"request_id":"UUID"} -> 202 new linked attempt on
  the SAME user message. Only the latest message's latest terminal attempt can be
  retried (conservative ordering rule). No implicit retries.
- GET /attempts/{id} -> accumulated snapshot; never starts generation.
- POST /attempts/{id}/stop -> 200 snapshot. Idempotent. First terminal transition
  wins: a completed attempt stays completed if it wins the race against Stop.
- GET /attempts/{id}/events?after=0 -> text/event-stream. Last-Event-ID also
  accepted. Persisted sequence numbers strictly increase per attempt. Reattach
  replays events after that sequence, with no model request. Cursor ahead of the
  persisted log is rejected. Terminal cursor returns a snapshot then closes.

POST response example: {"id":"attempt UUID","message_id":"UUID",
"status":"queued","text":"","sources":[],"attempt_number":1,...}.
GET conversation preserves the original question once and lists all its attempts;
failed/stopped text is explicitly incomplete, never represented as a second question.

## Streaming and lifecycle
Persisted order: created -> started -> text_delta/citation/usage (interleaved) -> terminal.
Stop before a worker claims an attempt may produce created -> terminal.
SSE example: id: 3\nevent: text_delta\ndata: {"text":"Stored evidence..."}\n\n.
A citation event contains a validated stored reference or an exact resolved document
chunk, not a citation inferred from generated prose. Citations mean retrieved
supporting sources, not a claim every returned source was used in the prose.
No thinking/internal reasoning, prompts or raw tool results are sent to HTTP clients.
States: queued/running are active; completed, incomplete, stopped, failed and
interrupted are terminal. Terminal events include status, stop_reason, error code,
incomplete flag and known usage. Interrupted means backend restart/shutdown.

A background task owns generation independently of any streaming connection.
Disconnect or switching consumers does not stop it. Stop persists stopped before
cancelling the provider task; late text/citations cannot append after a terminal
state. Cancellation closes the real provider stream where supported; already
executed readonly tools and incurred usage cannot be reversed. Unknown cancellation
usage is explicitly labelled partial. A single coordinator holds a PostgreSQL
session advisory lock. Another coordinator for the same database is refused.
On restart, queued/running attempts become interrupted; history/events survive.
This is a single-process local milestone, not a distributed worker service.

## History and bounds
The server sends ALL persisted user text, all previous attempt text with its status,
and the original context/citation references, without summaries or silent selection.
Retries add an operational retry marker, not a duplicate persisted user message.
Prior raw tool results are never automatically resent. Current-turn tool results
are compacted as JSON at the LLM boundary before budget checks and model
context insertion. Whitespace is removed first. For telemetry only, unavailable
`normalized: null` point fields are omitted and a single explicit
`normalized_measurements: "unavailable where omitted"` marker records that meaning.
Available normalized values stay intact. All raw measurements (including explicit
NULLs), unknown alert states, numeric precision, dates, encoding caveats and
references are retained. There is no recursive NULL removal or interpolation. Non-JSON tool errors stay readable
and keep their error flag. Full records remain unchanged in MCP and storage.

An individual result over the per-result byte limit is replaced with a bounded
`tool_result_too_large` error (`is_error=true`, `retryable=true`). No portion of that
rejected evidence or its citations is delivered. Guidance asks for fewer telemetry
attributes/shorter available windows, fewer passages, or fewer contributors as the
tool supports. The agent may retry under the remaining budgets; rejected calls
still count toward tool-call limits and their bounded error bytes count toward the
overall evidence allowance. Traces store size/rejection metadata, not large payloads;
rejected arguments over 1 KiB are omitted from the trace explicitly, and rejected
tool names are bounded to 128 characters with an explicit marker. Rejection metadata
is persisted before retry so Stop/restart retains it in the existing attempt record. Aggregate
evidence exhaustion ends incomplete with `evidence_limit`; if a configured per-result
limit cannot even fit the error, termination uses `tool_result_limit`. No result is
silently truncated. Stored traces contain metadata, not raw evidence payloads.

Defaults: 128,000 conservative context-estimate units, 65,536 UTF-8 bytes of
delivered evidence/reserve, 8,000 cumulative reported output tokens, 12 tool calls,
12,288 UTF-8 bytes per result, 32,768 public output bytes, 180 seconds.
Offline conservative estimate: UTF-8 bytes of serialized messages/system/tool
schemas + 1,024 protocol overhead, as a byte-based token estimate. This overestimates common
text, is not provider token accounting, and performs no paid token-count requests.
Preflight must fit context minus BOTH reserves, before accepting a message or
starting a provider request; mid-loop checks reserve output and reject excess tool
payloads/context explicitly, never silently trim. Duration/output/tool/context
exhaustion produces incomplete, preserving partial output and an explicit reason.
The output allowance is cumulative within one generation attempt. Each provider
request receives `max_tokens = allowance - previously reported output_tokens`
(capped by the per-call maximum). Provider-reported output usage includes reasoning
where the provider includes it; visible text bytes are not used to estimate tokens.
No further provider request or tool execution starts after exhaustion. If the last
response cannot complete the answer, the attempt becomes incomplete with
`stop_reason=output_token_limit`, retaining accumulated text, citations and usage.
An `end_turn` answer that exactly uses the allowance remains completed. Retry starts
a new attempt with its own allowance; no conversation billing quota is introduced.
Context/output reserves, visible-output bytes, tool and duration limits still apply.
Known usage is persisted per response;
interrupted/cancelled in-flight usage may be unknown and is labelled partial.

## Errors and security
JSON {"error":{"code":"...","message":"..."}}. 404 unknown/deleted ID;
409 active_generation, idempotency_conflict or retry_order; 413 context_limit
(start a new chat, existing history remains readable); 422 invalid input/context
or event cursor; 403 disallowed Origin. Same request key + same body returns the
original attempt; changed content conflicts. Database uniqueness and row locks,
not a client flag, enforce one active generation per chat. Different chats are
independent. Request bodies are bounded before JSON parsing. Production/public
hosting, authentication, quotas and ownership are explicitly outside this contract.

## Integration base

PRs #16 (artifact repair), #17 (retrieval) and #18 (tool-limit fallback) are
merged. This milestone is based on origin/main e8f8e65. The earlier offline
verification used the same dependency content as temporary overlays; publication
reconciled the branch/index without changing working source files. The PR contains
only issue #19 implementation, tests and documentation.

## Setup and verification

For the keyless scripted website, use [local demo startup](local-demo.md).
The following manual setup is for intentional backend operation. From `backend/`,
use Python 3.11–3.12 and install from the lock:

```powershell
uv sync --locked --all-extras --python 3.11
# Activate .venv before using bare python below.
# First set DRIVEPULSE_DATABASE_URL privately in this shell.
python -m drivepulse.prediction migrate
$demo = python -m drivepulse.prediction import-demo | ConvertFrom-Json
```

See [dataset setup](demo-dataset.md), [stored explanations](stored-explanations.md)
and [reference setup](../knowledge/README.md) for explicit preparation. Chat opening,
context selection and reads perform no inference, SHAP or evidence prefetch.
Set these shell variables (credentials are local, never committed):

```powershell
$env:DRIVEPULSE_DATABASE_URL = '<local PostgreSQL URI>'
$env:DRIVEPULSE_SOURCE_ID = 'DrivePulse_demo_2026-05-15_v2'
$env:DRIVEPULSE_DEMO_DATE = '2026-05-15'
$env:DRIVEPULSE_ALERT_STREAM_ID = $demo.stream_id
$env:DRIVEPULSE_CHAT_PROVIDER = 'anthropic' # intentional paid use; browser must explicitly match anthropic mode
$env:ANTHROPIC_API_KEY = '<your key; only needed for an intentional real run>'
# Optional reviewed index; without it document retrieval reports unavailable.
# First follow knowledge/README.md from backend/: apply all migrations and ingest:
# python -m drivepulse.prediction migrate
# python -m drivepulse.knowledge ingest --corpus ../knowledge --index-id reviewed-bm25-v1
# Preserve old SQLite files; they are not application retrieval stores anymore.
# Uncomment only after preparing the PostgreSQL BM25 index (no embedding files needed):
# $env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = "reviewed-bm25-v1"
python -m drivepulse.chat.api
```

The CLI reads shell environment, not a .env file. `LLM_MODEL` follows the existing
backend default. `LLM_EFFORT` is passed through to every provider request and uses
the same validation as backend settings: `low`, `medium`, `high`, `xhigh`, `max`.
An omitted override defaults to `low`; invalid values fail configuration. Real requests cost money; verification uses only scripted providers.
`DRIVEPULSE_CHAT_PORT` defaults to 8000; `DRIVEPULSE_CHAT_ORIGINS` is a comma-separated
explicit origin list. Override bounds with `DRIVEPULSE_CHAT_CONTEXT`, `_EVIDENCE`,
`_OUTPUT`, `_TOOL_CALLS`, `_TOOL_BYTES`, `_OUTPUT_BYTES`, `_SECONDS` (each with the
full `DRIVEPULSE_CHAT` prefix). Seconds may be fractional. Invalid limits fail startup.

Example local client (reuse the same request_id only to repeat the SAME submission):

```python
import httpx, uuid
base = 'http://127.0.0.1:8000'
chat = httpx.post(base+'/conversations', json={'title':'Demo'}).json()
attempt = httpx.post(base+'/conversations/'+chat['id']+'/messages', json={
    'request_id':str(uuid.uuid4()), 'text':'What are the model limitations?',
    'context':[]}).json()
with httpx.stream('GET', base+'/attempts/'+attempt['id']+'/events', timeout=None) as response:
    for line in response.iter_lines():
        print(line)
```

For offline checks, set `DRIVEPULSE_TEST_DATABASE_URL` to a disposable local database,
prepare the checksum-verified embedding files and set `DRIVEPULSE_TEST_EMBEDDING_DIR`.
Run `python -m pytest tests/test_chat_api.py tests/test_agent.py tests/test_evaluation.py`
and `python -m pytest` for the complete backend suite. Database tests create/drop
unique schemas; they must not be pointed at an application database. Migration 004
adds only chat state; migrations 001-003 and evidence records remain unchanged.

Drive-tool authorization uses only server-stored validated references from the
current message and earlier messages in that same conversation, including on retry.
Deselecting a drive does not revoke historical access. Generated prose and another
conversation's context never grant access. Reading history does not prefetch drive
evidence. Duplicate identical references are deduplicated for authorization only;
original per-message selections and full history remain unchanged.

Existing `drive_id`, `date` and `snapshot_id` tool arguments filter allowed contexts.
A unique match binds the exact stored date/snapshot; no match returns an explicit
outside-conversation tool error. Multiple distinct matches return an explicit
ambiguity tool error so the assistant can clarify rather than silently choosing
any snapshot, even if one is selected currently. Distinct predictions/models that
share the same date/snapshot cannot be disambiguated by current tool arguments and
therefore fail closed; the current fixed-date demo has one prediction per snapshot.
No new context tables or selection records are introduced.

Conservative assumptions: retries are ordered as described above. Citation events expose
verified retrieved support, not semantic attribution of generated claims. A single
local coordinator is supported. Provider text streaming, cancellation and closure
are tested through scripted SDK streams; live provider timing, cancellation billing,
model availability and actual token usage remain unverified. Cancellation cannot
reverse already completed read-only tools or provider work. A process restart marks
active attempts interrupted rather than automatically charging for a resumed request.

## Recorded local verification

17 October 2026: Python 3.11.16 with the declared API extras, PostgreSQL 17.11 and
scripted providers: **163 backend tests passed, zero failures/skips**, including
21 chat API cases. This includes real TCP incremental streaming/disconnect/replay,
Stop/completion races, concurrent and repeat-safe submissions, retry lineage,
queued/running restart recovery, exact multi-drive context, source resolution,
full-history and tool/output/time bounds, whitespace-only final responses,
provider-error sanitization and SDK reasoning-delta filtering/closure. The complete
suite includes existing native snapshot/storage/SHAP and retrieval tests. A prior
Python 3.10 run passed 162 tests before the final whitespace regression was added.
An installed wheel verified all 45 frozen entries, API imports, fresh/repeated
migrations and chat CRUD in an isolated schema. No live provider was contacted.


Review corrections verified on 17 October 2026: **68 focused chat/agent/evaluation
checks and 181 full-backend checks passed, zero failures/errors/skips**, using
Python 3.11.16, isolated PostgreSQL 17.11 and the offline socket guard. Regression
coverage includes decreasing per-call token allowances from reported usage,
exhaustion with retained citations/text/usage, successful boundary completion,
unknown in-flight usage on Stop, configured/default effort and invalid effort,
historical-drive access with changed or empty current selections, cross-chat and
mismatched-reference rejection, deduplication/ambiguity, immutable selections and
retry context with a fresh attempt budget. Non-API agent callers retain the old
per-call `max_tokens` behavior unless they opt into `output_budget`. The HTTP
resource/response schemas are unchanged; `output_token_limit` is a new terminal
stop reason. No paid model/provider calls were made.


Retrieval paths above are resolved from `backend/` to absolute paths. When the model
directory is omitted, the CLI uses `model` alongside the explicitly selected index.
Startup validates the existing index version and its retrieval configuration (including embeddings for legacy indexes) and never
creates, migrates, replaces or silently falls back to another index. Missing or
incompatible indexes report their resolved path and preparation guidance. These
checks do not authorize overwriting an existing index.


## Tool-result payload measurements

Measured from actual MCP text responses for two saved demo drives (one flagged,
one unflagged), requesting the 30-day visible window. Counts are UTF-8 bytes, not
measured provider tokens:

| SMART attributes per drive | MCP JSON | Whitespace-only compact | Delivered compact view |
| --- | ---: | ---: | ---: |
| 3 (5, 197, 198) | 11,193 | 6,025 | 4,459 |
| 5 (5, 9, 194, 197, 198) | 17,687 | 9,197 | 6,551 |

The delivered view additionally omits only unavailable normalized measurements as
specified above. Savings versus MCP JSON are 6,734 bytes (60.2%) and 11,136 bytes
(63.0%) respectively. Token savings have not been measured. These are representative
fixtures, not bounds for every drive or request. Two five-attribute results total
13,102 bytes and fit the then-current 16,000-byte evidence allowance. That
telemetry-only experiment did not establish a complete investigation budget. The
comparison defaults below supersede those former 8,192-byte / 16,000-byte limits;
output and duration limits remain unchanged.
There is no new drive-count limit; request sizes can be reduced using supported
attribute/window/passage controls while retaining exact evidence identity.

The visible export has absent observation dates but no NULL raw measurements.
Tests verify its real gaps and zeroes, and use a labelled synthetic typed MCP
fixture for explicit raw NULLs, available normalized values and precision. No
synthetic observations are imported into application storage.


Integration fixes verified on 17 October 2026: **80 focused chat/agent/evaluation
checks and 193 full-backend checks passed, zero failures/errors/skips**, using
scripted providers, actual MCP serialization and isolated PostgreSQL 17.11 on
Python 3.11.16. This includes two-drive 30-day telemetry, four-drive shorter-window
requests, source/citation integrity, selective NULL preservation, readable tool
errors, oversized-result recovery, bounded repeated rejections, Stop durability,
overall exhaustion, and all prior output-budget/effort/historical-access regressions.
The wheel includes the new compaction module. Current v2 index loading and legacy
v1 rejection were also verified read-only against existing user indexes, with both
index files unchanged byte-for-byte. No paid provider calls were made; live-provider
behavior and token savings remain unmeasured. No defaults, frozen artifacts,
manifests, migrations or frontend files changed.


## Bounded comprehensive comparisons (19 October 2026)

The reference workflow is two saved May-15 demo predictions, stored SHAP top-N
(default 5, maximum 15, **not all 79 contributions**), all 16 exported SMART raw
attributes over 16 AprilР Р†Р вЂљРІР‚Сљ15 May, and applicable reviewed documentation. The MCP
telemetry description advertises the fixed demo's actual IDs and these batches:

1. `[3,4,5,9,12,192,193,194,196,197]` per drive, `days=30`.
2. `[198,199,220,222,226,191]` per drive, same exact date/snapshot.

Both batches are required when the question asks for all measurements. Focused
prediction explanations can use SHAP-directed subsets instead; selecting a drive
does not prefetch anything. Preserve each result's encoding caveats: these are raw
vendor values, not automatically physical units. Missing days stay absent, NULL
means a missing value, and zero is an observed zero. Warm-up rows are excluded.
Normally request `top_k=3` documentation passages, with separate calls for distinct
selected hardware models where needed. Two predictions + two SHAP + four telemetry
+ two documentation calls require 10 executions, leaving two of the default 12
for hardware/observable-note discovery or bounded retries. If both drives need
`get_drive_evidence` to discover their hardware, those two calls consume that margin;
no retries are then guaranteed. A rejected result supplies no evidence/citation and its error
counts toward the same byte/call/context/output/duration budgets. Larger or repeated
requests can still end explicitly incomplete; no budget is silently increased.

The measured defaults are `CONTEXT=128000`, `EVIDENCE=65536`, `TOOL_CALLS=12`,
`TOOL_BYTES=12288`, with `OUTPUT=8000`, `OUTPUT_BYTES=32768`, `SECONDS=180` unchanged
(all environment overrides use the `DRIVEPULSE_CHAT_` prefix). Context is a
conservative estimate in serialized UTF-8 bytes plus 1,024 overhead, **not an exact
LLM token count**. Evidence and per-result/output byte limits use UTF-8; output
allowance uses cumulative provider-reported tokens, including reported reasoning.

At preflight the complete history, new message, system and tool schemas must fit
`128000 - 65536 - 8000 = 54464` estimate units. Subsequent requests must fit
`128000 - 8000 = 120000`, now including compact delivered results and tool envelopes.
The full output reserve remains in every context check; previously reported output
usage separately reduces the next provider request's `max_tokens`. JSON escaping
means the evidence-byte reserve is not a promise that arbitrary payloads fit the
context estimate. Both checks remain authoritative. No history is summarized or
dropped, no evidence is truncated, and a history overflow is rejected before a
model call while prior messages stay readable.

These defaults cover the measured two-drive workflow, not unrestricted fleet or
document retrieval. They introduce **no new selection limit**; the existing HTTP
maximum of 10 selections remains. Larger comparisons, longer histories, extra
searches and arbitrary attributes/longer datasets remain subject to explicit limits.
If one result is oversized, use its bounded error to request fewer attributes or
passages; do not present rejected or unrequested data as delivered.

### Provider capacity and remaining live checks

On 19 October 2026, the official [Claude Haiku 5.5 overview](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
documents model ID `claude-haiku-5-5`, a **1M-token context window** and **128K maximum
output**. The existing model/default effort are unchanged. No context-capacity
incompatibility was identified for the default model; an operator overriding
`LLM_MODEL` must verify that model's supported context/output/effort separately.
Our 128,000 estimate-unit guard is not 128,000 measured provider tokens. No exact
compatible local tokenizer was verified, and no remote token-count request was made.

Scripted-provider integration proves that the backend accepts a specified workflow
and preserves its evidence. It does not prove that a real LLM independently selects
the correct batches, grounds its prose or completes within 180 seconds. Live provider
stream/cancellation behavior, usage incurred in interrupted requests and account
access remain unverified; cancellation cannot undo already incurred usage.

Preparation and chat setup use PostgreSQL BM25 index ID `reviewed-bm25-v1`, without embedding files. Apply all repository migrations, currently through 008, and explicitly ingest before starting retrieval; startup never writes an index. Old SQLite files remain untouched.
Example commands above resolve from `backend/`; see [storage migration](knowledge-postgres.md).

### Reproducing offline verification

From `backend/`, with declared `.[api,prediction,demo,retrieval,embeddings,dev]` dependencies,
set `DRIVEPULSE_TEST_DATABASE_URL` to a **disposable** local PostgreSQL database
and `DRIVEPULSE_TEST_EMBEDDING_DIR` to checksum-verified local model files:

```powershell
python -m pytest tests/test_chat_api.py tests/test_agent.py tests/test_evaluation.py -q
python -m pytest tests/test_chat_api.py -k complete_comparison -q -s
python -m pytest -q
```

The complete-comparison tests import the versioned repository application dataset,
explicitly prepare stored SHAP in an isolated schema, build a temporary v2 index,
and exercise HTTP submission/history/SSE, actual MCP serialization, current
compaction, citations and budget accounting. They assert all 16 attribute histories
without duplicates, exact integers/references/dates, gaps and zeroes. A separately
labelled synthetic protocol fixture covers raw NULLs and 64-bit integer precision;
synthetic oversized passages test rejection/recovery without fabricating app evidence.
No scratch database, credentials, generated index or large sizing output is required
in Git. Use an offline network guard when available; no test requires a live LLM key.


Verification on 19 October 2026: **92 focused checks and 205 full-backend checks
passed, zero failures/errors/skips**, on Python 3.11.16 and disposable PostgreSQL
17.11 with outbound sockets blocked except loopback. The full run included the
final strengthened metadata-discovery case. Each comparison includes 15,200 bytes
of prior assistant text, retained with original per-message context. The conservative
context estimate below includes that history, instructions, tool schemas and tool
envelopes; it is not an exact tokenizer count.

| Pair / SHAP view | Metadata calls | Total calls | Largest result bytes | Delivered evidence bytes | Peak context estimate |
| --- | ---: | ---: | ---: | ---: | ---: |
| high / top-5 | 0 | 10 | 11,826 | 55,807 | 92,106 |
| gapped / top-5 | 0 | 9 | 3,816 | 25,889 | 56,857 |
| high / top-15 | 2 | 12 | 11,826 | 63,317 | 100,822 |
| gapped / top-15 | 0 | 9 | 3,816 | 29,568 | 60,860 |

The high top-15 case includes both `get_drive_evidence` calls, so hardware is available
before the two hardware-specific searches, and uses all 12 tool slots. Other cases
exercise the core workflow without metadata discovery. Gapped drives retain four
and five actual observed days across the requested 30-day interval; no dates or
values are filled. The maximum individual response remains under 12,288 bytes,
combined evidence under 65,536, and context under the 120,000 in-loop ceiling with
8,000 output reserve. The complete suite also retains output/effort/historical-access,
retry/cancellation, explicit exhaustion, frozen artifact, native SHAP reconstruction
and v2 index compatibility/isolation regressions.

All test schemas were removed and the task-owned server stopped. No live model or
remote token counting was used. Whole-worktree `git diff --check` still flags the
pre-existing authoritative CRLF metrics CSV; its exact frozen bytes are unchanged.
This task's scoped tracked-file whitespace check passes. Dependency overlays were reconciled with merged main before publication;
the original test results above were obtained before that Git-only reconciliation.

## Scripted browser integration

See [issue #26 local setup](frontend-chat-integration.md) for the explicitly scripted provider, bounded drive-summary and stored-source endpoints. The default browser requires scripted mode. Opt-in [live mode](live-workspace.md) explicitly matches the Anthropic backend; the key stays server-side. Existing lifecycle, context and budget contracts remain in force.


### Tool-turn text reset

SSE clients must handle `text_reset` by replacing accumulated answer text with an
empty string, retaining citations and sequence position. It removes interim text
from a tool-use turn before the final answer streams. Replaying the event sequence
and reopening the stored attempt produce the same final text. This event does not
reset token or cumulative byte accounting. Busy local allowance reservations return
`spend_call_active`; unresolved/unrecognized usage remains `spend_usage_unresolved`.


## Fleet discovery and follow-ups (#64)

The `find_drives` MCP tool can search the configured historical demo without a
current selection. It returns counts and up to five matching drives per family,
with exact prediction/snapshot references and an opaque continuation cursor.
Highest/lowest score rankings stay separate by hardware family; scores are not
confidence levels or calibrated probabilities. See [the complete contract](fleet-discovery.md).

An accepted, server-verified page produces a `fleet_search` source card. Its exact
returned references can be used by later tools in the same attempt and subsequent
messages/retries in that conversation, without adding or modifying user selections.
Generated prose, guessed identifiers, other chats and rejected/oversized results
cannot grant access. Prior discovery references are revalidated against the stored
page and exact prediction context before reuse. Saved sources can be reopened and
inspected through the existing endpoint; stale/conflicting evidence is unavailable.
No new route, migration, frontend redesign or paid-provider call is required.

## Uploaded report conversations

The same resources are mounted under /uploads, with report-only contexts and isolated conversation/attempt access. Existing records default to the research workspace. See [uploaded reports](uploaded-reports.md) for ingestion, selection, documentation lookup and deletion semantics.
