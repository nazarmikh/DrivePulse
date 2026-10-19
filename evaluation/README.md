# Evaluation

- `questions.json`: evaluation questions and expected evidence. **Sample set**: a first
  draft written against the sample backend, to be revised when real drive data and
  reference documents are available.
- `results/`: generated evaluation outputs, ignored except for `.gitkeep`.

The evaluation measures how the assistant uses its tools, not the accuracy of the
prediction model. Run it from the repository root with the backend virtual environment:

```bash
backend/.venv/Scripts/python -m drivepulse.evaluation --dry-run                     # sample backend
backend/.venv/Scripts/python -m drivepulse.evaluation --backend postgres --dry-run  # real demo data
```

`--backend postgres` reads the stored evidence the same way the MCP server does, from
`DRIVEPULSE_DATABASE_URL`, `DRIVEPULSE_SOURCE_ID`, `DRIVEPULSE_DEMO_DATE` and
`DRIVEPULSE_ALERT_STREAM_ID`. Set `DRIVEPULSE_KNOWLEDGE_INDEX` (and optionally
`DRIVEPULSE_EMBEDDING_DIR`) to attach the reviewed document index; citations are scored only
when it is attached. Without `--ids`, a run uses the questions written for the chosen backend.

## Question record

| Field | Meaning |
| --- | --- |
| `id` | Stable identifier, unique across the file |
| `category` | `single_tool`, `multi_tool`, `no_tool`, `abstention` or `grounding` |
| `backend` | `sample` (default) or `postgres`: which backend the question was written for. Postgres questions use real drive IDs from the 15 May 2026 demo dataset |
| `prompt` | The user message |
| `expected_tools` | Tools that must be called |
| `allowed_extra_tools` | Optional. Extra tools that are acceptable and not counted against the answer |
| `forbidden_tools` | Tools that must not be called |
| `min_calls` | Optional. Minimum number of calls to a tool, for example one per drive |
| `must_abstain` | Optional. The correct answer states that evidence is missing or the request is out of scope |
| `expected_behavior` | Checks on the final answer, each judged pass or fail |
| `expected_sources` | Reviewed source IDs the answer should cite, for example `toshiba-mg07-manual-r02`. `null` when no citation is expected or sources are not yet assigned |
| `citation_status` | `pending_sources` when sources are not yet assigned, or `scored_when_retrieval_enabled` when `expected_sources` apply only if the document index is attached |

Drive IDs in `sample` questions (`SAMPLE-HEALTHY-1`, `SAMPLE-FAILING-1`) refer to the sample
backend. `postgres` questions use the stored asset IDs of demo drives: threshold crossed with
and without an emitted alert, just below the threshold, and a low score, on both hardware
models.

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
4. **Citation** (automatic, only when the document index is attached): pass when the answer
   mentions every `expected_sources` ID and every reviewed source ID it mentions was actually
   returned by a `search_knowledge` call in the same run. This checks that sources named in the
   answer were retrieved; whether a passage supports the claim is still a manual check.

5. **Number check** (automatic, every answer): every number and date in the answer should appear in
   the question, the tool calls or results, or the system prompt. Rounded values, percent forms and
   signed contributions are recognised. A value that equals the difference of two supported numbers,
   a running sum of the decimals in one result, or a date between two source dates is listed as
   *derived* with the pair it matches, so a reader can confirm it; derived values do not fail the
   check. A value found nowhere is *unsupported* and is listed per answer in the report and in
   `review.md`. Small integers (31 or less) and identifiers such as drive IDs and model numbers are
   ignored. The check finds invented or misquoted values; it does not judge whether a supported
   number is used correctly.

A question passes overall when every applicable dimension passes. Report the scores per
dimension and per category, not only the total.
