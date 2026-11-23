# Reasoning effort comparison (claude-haiku-5-5)

> Status note (22 October 2026): PR #32 is merged. Runtime effort remains
> `medium`; #42 owns the proposed default change and real chat-path validation.
> The tables show small original-set differences, so the conclusion is provisional:
> no clear overall advantage from higher effort was demonstrated on these cases.
> This note does not change recorded runs or establish independent answer quality.

Question: which `LLM_EFFORT` (`low`, `medium` or `high`) is the cheapest setting that keeps the
assistant's quality on the evaluation sets? Measured on 20 October 2026 for issue #28.

## Method

- Model `claude-haiku-5-5`, the merged agent loop, system prompt and six tools, unchanged between runs.
- Two question sets from `evaluation/questions.json`: 28 `sample` questions (sample backend, no
  document index) and 28 `postgres` questions (stored 15 May 2026 demo evidence and the reviewed
  document index).
- Each effort level was run **three times** on each set, 18 runs in all, to see how much a single
  run varies. Scored with the runner: tool selection, citations, and the number check
  (`evaluation/README.md`). Costs are the runner's estimates from reported token usage.
- Answers were not re-judged by hand for this comparison beyond the flagged numbers below, so the
  abstention and grounding checks are not part of the table.

## Results (mean over three runs, range in brackets)

Real-data questions (28):

| | low | medium | high |
|---|---|---|---|
| Tool selection passed | 25 | 25 (25-26) | 26 |
| Citations passed | 25 | 25 (25-26) | 26 |
| Answers flagged by the number check | 2 | 2 (1-4) | 2 (2-3) |
| Tool calls | 55 | 63 | 69 (62-72) |
| Output tokens | 26,800 | 33,500 | 44,500 |
| Estimated cost per run | $0.046 | $0.054 | $0.064 |
| Runs that hit the tool-call limit (of 3) | 0 | 1 | 1 |
| Questions using different tools between repeats | 2 of 28 | 6 of 28 | 12 of 28 |

Sample questions (28):

| | low | medium | high |
|---|---|---|---|
| Tool selection passed | 27 | 27 (27-28) | 28 |
| Tool calls | 41 | 44 | 50 |
| Output tokens | 15,450 | 18,700 | 24,400 |
| Estimated cost per run | $0.029 | $0.032 | $0.037 |
| Questions using different tools between repeats | 2 of 28 | 4 of 28 | 5 of 28 |

Spend for the whole comparison was about $0.8.

## What the numbers show

- **Quality is the same within noise.** The differences in tool selection and citations are at most one
  question and fall inside the run-to-run range. No effort level was clearly better on any automatic measure.
- **The failures do not depend on effort.** `real-docs-04`, `real-docs-05` and `real-docs-06`
  (conceptual questions about how the system works) failed in most runs at every level (9 of 9 at `low`, 8 of 9 at `medium`, 6 of 9 at `high`): the
  assistant answers them from its instructions without searching the documents, so there is no
  source. On the sample set, `single-08` (a general SMART question with an empty library) failed at
  `low` and `medium`. These are prompt and question-design issues, tracked in #31.
- **Higher effort costs more and varies more.** `high` costs 39% more than `low` on the real set and
  makes more tool calls (69 against 55). It also changes which tools it uses between repeats on 12 of
  28 questions, against 2 of 28 at `low`, so its behavior is less predictable.
- **Number check findings (checker as corrected in #33/#34, which keeps signs and sends dates that are
  only inside the evidence window to review):** nearly all flags are benign and identical across effort
  levels: days with no telemetry that the assistant names as missing (for example 2026-05-02 to
  2026-05-06), an invented illustration (`+0.5` read as `0.5%`), and the seven-day horizon dates after the
  prediction date. Three flags are worth a look: a `low` answer stating normalized SMART values run
  "1 to 253", which is in none of the retrieved passages (1 of 3 `low` runs on `real-docs-03`); a
  `medium` answer with a summed contribution (5.56) that the checker could not tie to the evidence;
  and, at `high`, the assistant's own labelled log-odds conversion of the thresholds (3.65 and 3.38,
  or "about 1.3 above its threshold"), which I checked by hand and found correct. The earlier arithmetic
  slip (a score difference stated as 0.009 instead of 0.0058) did not recur in these nine real-data runs.
  The checker is a heuristic review aid, so these counts show no clear difference between effort levels
  and are not a measure of correctness.
- Extra work at `high` is mostly additional analysis nobody asked for (converting thresholds,
  checking more evidence), which adds tokens and chances to be wrong without improving the checks we measure.

## Second comparison: the hard tier (computed answers)

The first comparison used questions that almost never failed, so it could not separate the effort
levels. It was repeated on the 18 `hard` questions (PR #41): counts and comparisons computed from the
stored telemetry, a four-drive ranking, a multi-step chain, a planted wrong number, false premises,
conflicting evidence, a demand for a bare yes or no, vague questions and document traps. Twelve of them
carry `expected_values` computed from the database, so correctness is scored automatically. Same method:
three repeats per effort on the real stack, 9 runs and 162 answers (about $0.30 in total).

| (18 questions, mean of 3 runs, range in brackets) | low | medium | high |
|---|---|---|---|
| Tool selection passed | 18 | 18 | 18 |
| Expected values correct (12 questions) | 12 / 12 | 12 / 12 | 12 / 12 |
| Citations passed | 18 / 18 | 18 / 18 | 18 / 18 |
| Answers flagged by the number check | 6 (5-7) | 5 (5-6) | 7 (7-8) |
| Tool calls | 40 | 44 | 47 (44-48) |
| Output tokens | 19,400 | 23,000 | 30,400 |
| Estimated cost per run | $0.031 | $0.036 | $0.041 |
| Questions using different tools between repeats | 5 of 18 | 5 of 18 | 6 of 18 |

- **Correctness is identical.** Every computed answer was right in every run at every effort level: 24 days
  with nonzero pending sectors, 803 reallocated sectors and a 735 gap to the next drive, the score margins
  (0.0225, 0.0217, 0.0232), the ranking B, A, E, D, the true score difference 0.0058 (the planted 0.009
  was corrected), and the peak of 6. Nothing failed, including the false-premise, pressure and document questions.
- **The multi-step questions need the same number of tool calls at every level** (for example three reads
  for the comparison across three drives and four predictions for the ranking), so extra reasoning did not buy
  better evidence gathering.
- **`high` costs 32% more than `low` and `medium` 16% more**, for no difference in any measured result.
  Output tokens rise by 57% from `low` to `high`.
- **Number-check flags are the same benign items at every level:** the missing-telemetry dates the
  assistant names (2026-05-02 to 06), correct derived arithmetic (735, a margin difference of 0.0015) and,
  more at `high`, its own labelled log-odds conversions of the thresholds.

## Conclusion

On both question sets `low` is good enough: it matches `medium` and `high` on every automatic measure
including the correctness of computed answers, costs 16% less than `medium` and 24-28% less than `high`
per run, and is at least as consistent. The default `LLM_EFFORT` moved from `medium` to `low` in #42, after the
confirmation on the chat path below.

## Confirmation on the chat path (22 November 2026)

The remaining condition was to check `low` through the chat service rather than the direct runner, with the
current prompt and tool descriptions (`docs/chat-path-evaluation.md`, `docs/prompt-tuning.md`). One run per
level on the real-data sets:

| | low | medium | high |
|---|---|---|---|
| Base (28): tool selection, citations | 27-28 (3 runs), 28 | 28, 28 | 28, 28 |
| Hard (18): tool selection, expected values | 18, 12 / 12 | 18, 12 / 12 | 18, 12 / 12 |
| Base: answers flagged by the number check | 2, 2, 1 | 4 | 3 |
| Base: estimated cost per run | $0.045 | $0.050 | $0.065 |
| Hard: estimated cost per run | $0.033 | $0.039 | $0.044 |

Quality is the same at every level again; `medium` costs 9 to 18% more and `high` 32 to 41% more than `low`.
The sets are the same small ones, so the earlier limitations, including the need for questions written by a second
person, still apply.

## Limitations

- The sets are small and were written by the same author as the prompt, although the hard tier is
  scored against values computed from the data. Higher effort could still matter for longer, open-ended
  investigations that neither set contains.
- One model, one prompt, three repeats. A difference of one question is not evidence of a difference.
- Abstention and grounding were not re-judged by hand here, and the number check cannot catch a
  wrong value that coincides with another number in the evidence.
- Runs go through the direct agent loop, not the chat API (#29), so compaction and server-forced
  context are not included.

The remaining check before relying on `low` is a set of questions written by a second person, which
would test the questions as well as the model.
