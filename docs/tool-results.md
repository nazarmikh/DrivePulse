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

## Model input features (`get_model_features`, 24 November 2026)

**The gap.** "Give me all features that were used for prediction" returned 10 of 79 names. The reviewed
documents name only the 15 raw SMART features in their passage text; the 64 derived features appear only in
the hidden `identifiers` metadata that search matches on and never returns. `explain_prediction` stops at 15
contributions, so no drive-level call could list all 79 either. The assistant said so honestly, but the
question could not be answered.

**The tool.** `get_model_features()` takes no arguments and returns the 79 inputs in model order, each with its
position, name and meaning, plus `not_model_inputs` (SMART 191 and drive capacity: stored, not used by the model).
It reads `contracts/feature_schema.json` from the frozen handoff, after checking the file against the handoff
manifest, and refuses a changed file or a count that differs from the stored model's `feature_count`. The result is
7,726 bytes as the model receives it (limit 12,288). A source card, "Model input features", opens the same list
and is refused when the model or pipeline version differs. The sample backend returns not-found instead of
inventing a list. The prompt gains one sentence: the list comes from the tool, what a feature means from the
documentation.

**Four new questions** (`real-features-01` and `-02`, `hard-features-01` and `-02`; the hard tier is now 21 questions):
the full list and its count, whether SMART 191 or capacity is an input, how many inputs use SMART 197 (9) and how
many are 7-day deltas (11). All four passed on tool choice, citations and values, and the answers' positions and
attributes match the schema. Two scoring changes came out of this run: a check can now opt in to a spelled-out
number (`"word": "nine"`), because two correct answers said "Nine" and "Eleven", and the `hard-premise-03` check
accepts "every visible day". Neither change affects the other questions.

### The final system on the chat path (`claude-haiku-5-5`, `low`, one run each)

Revision `0925ac6` (the #54 and #56 merges) plus the tool, demo evidence, reviewed documents and prepared explanations.

| | Result |
|---|---|
| Base set (30): tool selection, citations | 30 / 30, 30 / 30 |
| Hard tier (21), first run: tool selection, expected values (15 scored) | 20 / 21, 10 / 15 |
| Hard tier, second run, after the two scoring changes | 21 / 21, 15 / 15 |
| Multi-turn (4): tool selection, expected values | 4 / 4, 4 / 4 |
| Estimated cost: base, hard, multi-turn | $0.054, $0.039, $0.006 |

The first hard run had five misses. Three were wording: "Nine" and "Eleven" for the feature counts, and "0 on every
visible day" for `hard-premise-03`. Two were real: `hard-count-01` counted 25 nonzero days from 26 recorded dates
(the data has 24 of 25), and `hard-conflict-01` used SMART 196 instead of SMART 5 for "reallocated sectors" and did not
read the SMART history. Neither repeated in the second run.

### Did the new prompt or the new tool cause the real misses?

Three questions (`hard-count-01`, `hard-conflict-01`, `hard-premise-03`), three runs per version, same database:

| Version | Computed answers correct (of 9) |
|---|---|
| `4bdb8b3`: the #42 prompt, six tools | 9 |
| `0925ac6`: the #54 prompt, six tools | 7 |
| current: the #54 prompt and `get_model_features` | 8 |

The tool is not the cause. The #54 prompt asks for one direct sentence and at most two bullets, and the answers moved
from "zero" to "0 on every visible day", and in one run to the wrong attribute. Nine runs per version cannot separate this
from run-to-run variation (the second full hard run had none of these misses), so it is a lead and not a finding.
Re-measure after any further prompt change.

## Limitations of this addition

One run per set for the final system, nine runs per version in the comparison, questions written by the same author
as the tool, and a model that answers from a list it reads each time (it can count or filter wrongly, as it did on
`hard-count-01`). Whether a user would ask this question in the same words is untested.

## Proposals that need the chat API's owner

- Return SMART history by column (one date list and a value list per attribute) instead of one object per
  point; well over half of the bytes for the same evidence. It changes the history format and the chat compaction tests.
- Drop hashes from the text the model reads and keep them only in the stored citation records.
- Stop `compact_json` from adding its `normalized_measurements` marker: `normalized` is never set, so there is
  nothing left to omit.

## Limitations

Small sets, one model, one repeat for the sample, hard and multi-turn sets. Token counts are the provider's reported
input tokens for whole runs, not per tool result.
