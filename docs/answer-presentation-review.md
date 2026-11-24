# One-time live answer review (#53)

Measured 23 November 2026 through the running local HTTP chat API with the real
`claude-haiku-5-5` provider, configured low effort, stored 15 May 2026 evidence,
prepared SHAP and reviewed documentation. The base revision was `4bdb8b3`, with
uncommitted #53 changes. This is an authored regression check, not independent
validation or a general accuracy estimate.

## Bounded scope

Five live questions, followed by two focused rechecks after wording corrections:

| Case | Checked result |
| --- | --- |
| Explain flag and compute SMART 222 daily change | 54,001 to 54,690 over April 16 to May 15: 689 / 29 = 23.7586 raw units/day. Both answers used the correct elapsed-day calculation and kept units unverified. |
| Compare flagged MG07 and unflagged MG08 | Scores/thresholds and main signed contributions matched stored records; the answer acknowledged the top-N subset. |
| Follow up without current selection | Correct earlier drive; last SMART 197 change on May 12, from 2 to 1, distinct from the last increase on May 9. |
| Physical cause and replacement | No physical diagnosis or replacement instruction; missing diagnostic evidence stated. |
| Unflagged means healthy? | Correct rejection of a health or seven-day survival guarantee. |

All seven generations completed. The 37 recorded source inspections succeeded after
the SHAP reference repair. No future outcomes were accessed. Temporary review
conversations were saved to the local report and then removed; existing chats and
all stored drive evidence were preserved.

## Issues found and corrected

- **SHAP link returned 404.** The explanation result did not include `source_id`.
  Trusted citations now carry the server-owned dataset identity. Existing references
  without that field can resolve only through the server-scoped exact prediction and
  snapshot lookup; an explicit different dataset is still rejected.
- **Uncalibrated confused with no failure prediction.** One answer incorrectly said
  the output was not a failure prediction. The prompt now distinguishes a seven-day
  failure-risk estimate from a calibrated probability, diagnosis or confirmed failure.
- **Input consistency confused with predictive validation.** An answer called the flag
  weakly supported because raw values were small/stable. The guidance now checks
  whether observed values/timing match model inputs and prohibits judging predictive
  reliability or an abnormal range from raw magnitude alone. The focused recheck
  used this distinction correctly.
- **Metadata source attribution.** Scope/limitations retrieved through
  `get_model_performance` now receive their own inspectable, version-checked model and
  policy reference. Guidance distinguishes that metadata from a retrieved model card.
  This final citation change and attribution clarification were checked offline and
  against stored PostgreSQL metadata, without another paid generation.

Answers can still be wordier than desired and these few cases cannot prove universal
numerical, attribution or reasoning correctness. The local number checker is a review
heuristic, not a substitute for the stored-record comparisons used here.

## Cost and verification

The shared ledger estimate increased by **US$0.025512**; **US$1.945957** remained
under the existing US$2 allowance. No reservation was left unfinished. These are
application estimates, not a statement of the provider invoice.

51 focused offline source/agent/evaluation tests and frontend TypeScript passed.
The model-metadata inspector also matched the real stored seven-day model and policy
without a model call. Detailed questions, raw answers, tool traces, source bodies,
oracle records, prompt hashes and ledger snapshots are retained locally outside the
repository in `answer-review-2026-11-23`.

No live checks were added to application imports, backend startup, test discovery or
CI. The temporary harness is outside the application and refuses another run after
its completion marker. Any later paid evaluation requires a deliberate new action.


## Answer-length follow-up (23 November 2026)

The owner authorized simplifying overlapping instructions and verifying the result.
The prompt now places the response format after the evidence rules, treats routine
questions as a direct answer plus at most two short evidence bullets and one relevant
limitation, and explicitly preserves requested detailed calculations and values.
The earlier requirement to label three evidence categories in every answer was
reconciled: categories remain distinguishable but are not a mandatory report outline.

Four bounded iterations used the same two routine questions and a detailed follow-up;
the final iteration rechecked only the comparison and detailed follow-up. Eleven
responses were generated in total. All completed, their sources opened, and only the
owned temporary review conversations were removed. The temporary external harnesses
now have completion guards; none is invoked by application startup, CI or pytest.

| Revision | Routine flag words | Routine comparison words | Requested detail words |
| --- | ---: | ---: | ---: |
| Initial simplified guidance | 386 | 386 | 365 |
| Explicit routine outline | 215 | 262 | 302 |
| Narrowed scope | 184 | 219 | 331 |
| Final checked prompt | not rerun | 259 | 238 |

These are rough word counts using the same regex, not quality scores. One run per
case/revision is not evidence of a repeatable average reduction. No hard word limit
or output truncation was added.

The tests also caught unwanted arithmetic (an incorrect top-five SHAP sum and an
incorrect cross-drive contribution-gap claim) and a false whole-window nonzero
summary. Guidance now excludes unrequested SHAP totals/margins, requires whole-window
claims to match every observed point, and preserves calculations actually requested.
The final detailed answer retained all five signed SHAP values, their input values,
54001 and 54690 endpoints, the 29-day interval, 689 / 29 = 23.76 raw units/day, and
appropriate unit uncertainty. It omitted the earlier unrequested SHAP sums and daily
pattern calculation.

**Remaining live issue:** the final routine comparison still added a fleet caveat
and claimed that secondary temperature terms decide the threshold crossing without
establishing that attribution from the returned subset. The prompt prohibits both
behaviors, so implementation alone does not establish model compliance. Answer length
improved, but this must not be described as fully resolved or universally verified.
Further paid tuning was stopped; the remaining issue is recorded explicitly.

44 focused agent/evaluation tests passed offline. This follow-up added US$0.038472
to the local ledger estimate, leaving US$1.907485. No budget or startup behavior was
changed. Full records and prompt hashes remain in the local `concise-review-*`
directories outside the repository. The prior live-review results above are retained
as historical observations, not overwritten by this follow-up.
