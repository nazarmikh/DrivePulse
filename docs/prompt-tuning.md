# Prompt and tool-description tuning (#42, third item)

Two changes, each re-run on all question sets and kept only if nothing got worse. Measured on 22 November
2026 with `claude-haiku-5-5` at `low` effort; the sample set is run directly, the real-data sets (base, three
runs; hard; multi-turn) through the chat path (`docs/chat-path-evaluation.md`).

## 1. Tool descriptions say what each tool returns

The descriptions went from about 3,700 to about 1,800 characters (51% shorter), including the line about `available_attribute_ids` added later. The dataset's 16 SMART IDs, the two-batches
instruction, "normally request top_k=3" and the behaviour rules were removed; each description now states what
the tool returns and how its arguments work. The behaviour that matters (uncalibrated scores, no maintenance
advice, separating estimates from measurements) already lives in the system prompt.

Without the ID list the assistant could not discover which SMART attributes exist, so `get_smart_history` now returns
`available_attribute_ids` (the IDs stored for that drive, also when the requested ones are missing). The information
comes from the data instead of a hard-coded description. `test_complete_comparison_through_http_mcp_and_stored_evidence`
used to check that the description advertised the two batches of IDs; it now checks the result's
`available_attribute_ids`.

## 2. Questions about how the system works are answered from the documentation

Decision: retrieve and cite. `real-docs-04`, `-05` and `-06` (how SHAP values are produced, what the features
are, how scores should be read) failed in nearly every run because the assistant answered them from its
instructions without searching. The reviewed corpus contains the model card, the SHAP contract and the feature
dictionary, so the prompt now says to search it first and cite, and that the model's own horizon, threshold and
metrics are not documentation (those come from `get_model_performance`).

## Results

| | Start (after the cleanup) | Shorter descriptions | Kept: plus documentation rule and `available_attribute_ids` |
|---|---|---|---|
| Sample (28): tool selection | 27 | 27 | 28 |
| Sample: input tokens | 219,058 | 182,672 | 192,582 |
| Real base (28): tool selection, 3 runs | 25, 25, 24 | 27, 27, 25 | 27, 27, 28 |
| Real base: citations, 3 runs | 25, 25, 25 | 27, 27, 25 | 28, 28, 28 |
| Real base: answers flagged by the number check | 4, 3, 5 | 2, 2, 2 | 2, 2, 1 |
| Real base: input tokens per run | about 330,000 | about 293,000 | about 318,000 |
| Hard (18): tool selection, expected values | 18, 12 / 12 | 18, 12 / 12 | 18, 12 / 12 |
| Multi-turn (4): tool selection, expected values | 4, 4 / 4 | 4, 4 / 4 | 4, 4 / 4 |

- Shorter descriptions cut input tokens by 10 to 17% (2% on the hard tier) with no loss. The kept configuration still
  uses 4% less on the sample and base sets than the start; the hard tier and the multi-turn set use more (about 227,000
  against 197,000 and 40,000 against 40,000) because single hard questions vary between 7 and 10 tool calls.
- The two base runs at 27 each missed only `real-multi-04`, which asks for two `get_prediction` calls and instead got the
  threshold from `get_drive_evidence`; the answers were correct. An earlier run of the documentation rule alone, before
  `available_attribute_ids`, scored 28, 28, 28.
- The documentation rule fixes the three questions that had failed throughout the effort comparison, which also removes
  ungrounded detail from those answers: the number check flags fell from 4, 3, 5 answers to 2, 2, 1.

- **Completeness without the ID list.** `hard-all-01` asks for the latest value of every stored SMART attribute of a drive
  (16 attributes, so at least two calls of at most 10). It was added after the descriptions lost the ID list and passed in 3 of 3
  runs on the chat path at `low`: all 16 values were correct, in three calls. The assistant first guesses IDs from general
  knowledge (1, 7, 10, 187, 188), reads `available_attribute_ids` in the result, and then requests the stored ones.

## Rejected

Each of these was also measured and dropped:

- **"State a number, range or date only when a tool result or passage gives it."** Meant to reduce ungrounded
  numbers. With it the hard tier lost computed answers (10 and 11 of 12 correct against 12 of 12): the assistant
  stopped writing derived counts such as "27 of 30 days". The flags it was meant to fix fell anyway once the
  documentation rule made answers grounded.
- **Tool-use rules in the prompt** (one call per drive, at most 10 SMART attributes and check for missing ones,
  SHAP contributions are a subset, retrieval scores are not confidence). They repeat what the tools already enforce
  or say, and the assistant made more calls (one hard question went from 7 to 10 calls and doubled its tokens).
- The first wording of the documentation rule, without the sentence about `get_model_performance`: the sample question
  about the model's horizon and threshold then also searched the documentation, which that question forbids.

## Limitations

Single runs of the sample, hard and multi-turn sets, three of the base set; token totals on the hard tier vary by
about 10% between identical settings because one question can take 7 or 10 calls. The sets were written by the
author of the prompt, and the three questions the documentation rule fixes were the ones it was written for.
The `low` default itself is the last item in #42.
