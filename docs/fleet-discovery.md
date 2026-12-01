# Fleet discovery and evidence-backed shortlisting (#64)

`find_drives` expands investigation from manually chosen drives to discovering
matching drives across the configured demo population. The backend performs
filtering, arithmetic, counts, sorting and pagination; the LLM selects supported
criteria and explains the returned evidence. This is the curated 266-drive sample,
not a representative production fleet or an automatic maintenance decision system.

## Questions it supports

- “Show the five highest-scoring MG07 drives.”
- “Which unflagged MG08 drives have the highest model scores?”
- “Find flagged drives whose SMART 197 raw value increased over the visible window.”
- “Which drives have incomplete telemetry history?”
- “Explain the first drive you found.” No manual re-selection is required.

Scores remain **uncalibrated seven-day model scores**, not confidence levels,
failure probabilities, guarantees of health or confirmed failures. Results always
group rankings by exact hardware family. A request across both families produces
separate lists; the tool never invents a globally most dangerous drive.

## Tool contract

| Parameter | Values / meaning |
|---|---|
| `drive_model` | Exact `TOSHIBA MG07ACA14TA` or `TOSHIBA MG08ACA16TA`; omit for both groups |
| `flagged` | `any`, `flagged`, `unflagged`, `unknown`; uses saved threshold crossing, not emitted alert status |
| `history` | `any`, `complete`, `incomplete` |
| `days` | 1–30 calendar dates, inclusive, ending at configured historical today |
| `smart_changes` | Up to two AND criteria: `attribute_id` and `direction` (`increased`, `decreased`, `unchanged`, `any`) |
| `order` | `score_desc` (default), `score_asc`, `change_desc`, `change_asc`, `serial` |
| `limit` | 1–5 items **per family**, default 5; at most ten items across both families |
| `cursor` | Opaque `next_cursor` from the preceding page; keep every other parameter identical |

Example:

```json
{
  "flagged": "flagged",
  "smart_changes": [{"attribute_id": 197, "direction": "increased"}],
  "days": 30,
  "order": "change_desc",
  "limit": 5
}
```

Change ordering uses the first SMART criterion. Score/change ties are ordered by
serial, drive ID and prediction ID. Results include each item's serial, source,
date, prediction/snapshot references, score, saved threshold/flag, observation
coverage and requested raw-value changes. Counts describe **all matching drives**,
not just the page, with separate family totals and flag/history breakdowns.
`unavailable_change_count` counts candidates passing family/flag/history filters
but excluded because a requested boundary measurement is missing.

## Measurement semantics

For a 30-date window on 15 May 2026, the boundaries are **16 April–15 May**.
Change is raw value on the last date minus raw value on the first date. This spans
29 elapsed days and is **not** the model's 30-day feature delta, which uses warm-up
data. Discovery never reads warm-up or future observations.

Both exact boundary values must exist and be non-null. Missing boundaries exclude
the change candidate and are counted explicitly; they are never filled, treated
as zero or replaced by the nearest observed date. Zero is a real value. Middle
gaps do not invalidate a known endpoint change, but remain visible as incomplete
history. A net increase does not establish a continuous/monotonic rise. `unchanged`
means equal endpoints, not necessarily stable values between them; inspect history
before making a stability claim. Values
retain vendor-encoding uncertainty; the tool does not infer physical units.

Without SMART criteria, complete history means all calendar observation rows are
present. With SMART criteria, it also requires non-null readings for those
attributes on every date. It does not certify every other attribute, the source
collection process or drive health. Unknown saved flag status is separate from
unflagged. Attribute IDs with no stored measurements in the visible population
produce an explicit error, as do unsupported criteria or an out-of-window request.

## Follow-ups and sources

Accepted results create an inspectable `fleet_search` source through the existing
chat citation/SSE mechanism. Only exact references actually returned on that page
become usable for follow-up tools. The backend verifies source, stream, date,
prediction, snapshot, model and pipeline, and preserves those references in the
conversation's source history. Generated text cannot grant access.

The references work during the same attempt, in a subsequent unselected message,
after reopening/restart and during an explicit retry. They do not alter the
immutable selections attached to user messages. Another conversation, guessed
IDs and omitted results have no access. Rejected results that exceeded tool or
overall evidence limits grant no references and produce no citations.

These are investigation-context checks, not authentication or user isolation.
The application remains a local prototype with the access boundaries described
in the main README; this feature adds no public-deployment security claim.

Inspection replays the saved query and compares a canonical result hash. Cursors
are bound to source/date/stream, criteria and the observed population. Changed
criteria, corrupt cursors or changed evidence fail explicitly instead of silently
showing another page. A stale source requires a fresh search. Pagination is a
continuation mechanism, not an authentication boundary.

## Setup and execution boundaries

Use the existing migrated database and packaged demo import. No migration or new
table is introduced. Restart the backend to expose the eighth MCP tool; the
frontend uses the existing source-card interface and needs no design change.
Sample mode reports discovery unavailable. The standard scripted demo remains a
fixed test provider and does not independently plan fleet searches.

Read operations run in a consistent read-only transaction, scoped to configured
source/date/policy stream. Work is bounded to 1,000 predicted drives and 30 dates;
a larger population fails explicitly. No arbitrary SQL, evaluation outcomes,
new prediction/SHAP calculation, retraining, ingestion or paid request occurs.
The existing 12 KiB per-result, 64 KiB evidence, call and context limits remain.

## Verification

On **28 November 2026**, the final strict backend run passed **456 tests**, with
zero failures, errors or skips, using real isolated PostgreSQL and the outbound
network safeguard. The focused fleet/context rerun passed 31 checks; the separate
evaluation regression run passed 26. These overlap the full suite and are not
additional independent samples.

An initial full run had 454 passes and two failures: a context-exhaustion fixture
used a fixed overhead sized for fewer tools, and a Windows process-cleanup timing
check failed during overlapping verification. The fixture now derives its
request overhead without increasing production limits. The Windows check passed
unchanged in isolation and in the final full run.

Installed-wheel checks used a fresh schema and an environment without ONNX Runtime
or tokenizers: import, six migrations, 266 predictions, eight MCP tools, rankings
and exact source inspection passed. The final wheel's 69 Python source files
match the tested source bytes; final installed imports, MCP schema and strict
validation passed. The final suite verifies that representative two-attribute
pages across both families fit the unchanged 12,288-byte result limit.

All 45 frozen artifacts, 126 historical research checksums and six migration files
remain unchanged. Frontend, model, corpus, dependencies, API allowance configuration
and user databases/services were not modified. No new schema migration is needed.

Verified environment: Windows, Python 3.11.16 and PostgreSQL 17.11. No paid calls
were made. Hosted Linux checks and real-provider planning/answer quality for fleet
questions remain unverified; six opt-in cases are in `evaluation/fleet-questions.json`.

The tests cover known population counts and ranks, exact endpoint calculations,
NULL/zero/gap behavior, pagination, source isolation, result size, MCP, persistence,
source inspection and scripted multi-turn follow-ups. They do not establish real
LLM planning or answer quality. Tests run only when explicitly invoked:

```powershell
# backend/, disposable local PostgreSQL configured through DRIVEPULSE_TEST_DATABASE_URL:
python -m pytest tests/test_fleet_discovery.py -q
# Full offline suite additionally requires optional legacy encoder files:
python scripts/check_backend.py
```
