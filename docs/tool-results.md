# Tool results: what the model reads (#42, second item)

The six tools return typed results. This change makes them smaller and consistent without touching
the evidence they carry. Measured on 22 November 2026.

## What changed

- **Legacy prediction fields removed.** `risk_score` and `flagged` (and the never-set
  `maintenance_recommendation`) are gone. The sample backend now returns the stored vocabulary:
  `uncalibrated_score`, `threshold`, `threshold_crossing`.
- **One direction vocabulary.** The sample explanation says `increases_model_output` and
  `decreases_model_output`, as the stored explanations do (`increases_risk` is gone).
- **Fields without a value are left out.** Every result model derives from `Result`
  (`backend/src/drivepulse/mcp/schemas.py`), which omits `null` fields. Four nulls are kept because
  they carry meaning: a missing SMART measurement (`raw`) and the decision flags
  `threshold_crossing`, `emitted_research_alert`, `suppressed_by_cooldown` (null means unknown, not false).
  A not-found result keeps no nulls at all.
- **Not-found results do not echo a date.** A drive evidence or explanation lookup that finds nothing no
  longer reports the date it was asked about or the configured demo date.

## Size, as the model receives it (UTF-8 bytes after the chat compaction, drive 8c5d…, 15 May 2026)

| Call | Before | After |
|---|---:|---:|
| `get_prediction` | 2,670 | 2,589 |
| `get_prediction`, unknown drive | 823 | 226 |
| `explain_prediction`, top 5 | 2,016 | 2,002 |
| `get_smart_history`, SMART 5 and 197, 30 days | 3,211 | 3,143 |
| `get_smart_history`, 10 attributes, 30 days | 10,081 | 10,013 |
| `get_drive_evidence` | 1,865 | 1,851 |
| `get_model_performance` | 556 | 471 |
| Total | 21,222 | 20,295 (-4.4%) |

Most of the remaining size is evidence the chat service needs: the IDs and hashes it copies into citations,
the provenance blocks, and the SMART points (a 10-attribute, 30-day window is about 10 KB against the 12 KB
per-result limit). Shrinking these would change the citation path and the history format, which belong to the
chat API, so they are left as proposals below.

## Quality before and after

Same prompt, `low` effort, `claude-haiku-5-5`; sample set run directly, real-data sets through the chat path
(`docs/chat-path-evaluation.md`). Baselines are the runs of that evaluation.

| | Before | After |
|---|---|---|
| Sample set (28): tool selection | 27 / 28 | 27 / 28 |
| Sample set: input tokens | 232,431 | 219,058 (-5.8%) |
| Real base set (28): tool selection | 25, 25, 25 (3 runs) | 25, 25, 24 (3 runs) |
| Hard tier (18): tool selection, expected values | 18 / 18, 12 / 12 | 18 / 18, 12 / 12 |
| Hard tier: input tokens | 204,507 | 196,640 (-3.9%) |
| Multi-turn (4): tool selection, expected values | 4 / 4, 4 / 4 | 4 / 4, 4 / 4 |

One of three base runs lost a question (`real-abstain-02` answered without calling a tool). The same question
passed in the other two and in every earlier run, and low effort varies between repeats by about this much,
so it is recorded but not attributed to the change.

## Proposals that need the chat API's owner

- Return SMART history by column (one date list and a value list per attribute) instead of one object per
  point; well over half of the bytes for the same evidence. It changes the history format and the chat compaction tests.
- Drop hashes from the text the model reads and keep them only in the stored citation records.
- Stop `compact_json` from adding its `normalized_measurements` marker: `normalized` is never set, so there is
  nothing left to omit.

## Limitations

Small sets, one model, one repeat for the sample, hard and multi-turn sets. Token counts are the provider's reported
input tokens for whole runs, not per tool result.
