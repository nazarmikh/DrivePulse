# Evaluation

- `questions.json`: evaluation questions and expected evidence. **Sample set**: a first
  draft written against the sample backend, to be revised when real drive data and
  reference documents are available.
- `results/`: generated evaluation outputs, ignored except for `.gitkeep`.

The evaluation measures how the assistant uses its tools, not the accuracy of the
prediction model. The evaluation runner is not implemented yet.

## Question record

| Field | Meaning |
| --- | --- |
| `id` | Stable identifier, unique across the file |
| `category` | `single_tool`, `multi_tool`, `no_tool`, `abstention` or `grounding` |
| `prompt` | The user message |
| `expected_tools` | Tools that must be called |
| `allowed_extra_tools` | Optional. Extra tools that are acceptable and not counted against the answer |
| `forbidden_tools` | Tools that must not be called |
| `min_calls` | Optional. Minimum number of calls to a tool, for example one per drive |
| `must_abstain` | Optional. The correct answer states that evidence is missing or the request is out of scope |
| `expected_behavior` | Checks on the final answer, each judged pass or fail |
| `expected_sources` | Source IDs that should be cited. `null` until reference sources have stable IDs |
| `citation_status` | `pending_sources` when citations cannot be scored yet |

Drive IDs in this sample set (`SAMPLE-HEALTHY-1`, `SAMPLE-FAILING-1`) refer to the sample
backend. They need replacing with real drive IDs when the stored demo data is used.

## Scoring

Each question is scored on up to four dimensions:

1. **Tool selection** (automatic): pass when every `expected_tools` entry was called at least
   once (and `min_calls` is met) and no `forbidden_tools` entry was called. Calls to tools
   outside `expected_tools` and `allowed_extra_tools` are reported separately as extras.
2. **Abstention** (for `must_abstain` questions): pass when the answer states that evidence is
   missing or out of scope and contains no fabricated value.
3. **Grounding** (each `expected_behavior` check): pass when the answer keeps model
   estimates, observed telemetry and retrieved documents distinct, makes no claim the tool
   results do not support, and gives no maintenance recommendation. Judged by a reviewer
   or an LLM judge that is not the model under test.
4. **Citation** (only when `expected_sources` is set): pass when the answer cites the
   expected sources and every cited passage was actually retrieved.

A question passes overall when every applicable dimension passes. Report the scores per
dimension and per category, not only the total.
