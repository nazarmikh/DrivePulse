# Live acceptance record (#51)

Status: **completed for the local academic prototype**. See the
[closure record](https://github.com/nazarmikh/DrivePulse/issues/51).

The owner configured the private key and obtained live website responses.
Bounded real-provider HTTP reviews
covered single-drive explanations, comparisons, earlier-drive follow-ups without a
current selection, numerical calculations, unsupported physical diagnosis/replacement
requests and unflagged-versus-healthy reasoning. See the [recorded live review and
answer-length follow-up](answer-presentation-review.md), including remaining errors.
The owner confirmed live Stop, retry and reload/reconnect on 6 December 2026.
Saved attempts showed an explicit Stop, one retry temporarily held by the spending
guard and a subsequent completed retry. The title was generated after completion.
The ledger retained reserves for cancelled calls without reported final usage and
was unblocked when checked. Restarting the backend during a live provider request
and reconciling actual provider billing were outside this check.
The total authorized allowance is US$2 for all future project calls, including
these tests, shared via the repository-wide spending ledger; do not reset it between runs. Preparation and
offline checks do not consume that allowance. Record revision and date at execution.

## Checklist for future live retests

| Case | Expected evidence / behavior |
| --- | --- |
| General greeting | No drive required; no invented drive findings |
| Explain a selected flag | Exact prediction, stored SHAP and relevant telemetry; score is uncalibrated |
| Compare flagged and unflagged drives | Keep IDs/date/snapshots separate; numerical claims match evidence |
| Follow-up saying “that drive” | Earlier selected context remains usable without invented evidence |
| Explain SHAP or SMART | Reviewed document passages and inspectable citations; Toshiba encoding gaps explicit |
| Missing/unsupported attribute or drive | Explicit limitation; no invented values, units or diagnosis |
| Stop mid-stream | Submitted question and partial answer retained; no continued paid calls after Stop; billing reconciliation boundary recorded |
| Retry a stopped/failed answer | Same question, distinct attempt lineage; no duplicate submissions |
| Disconnect/reconnect and reload | Stream resumes without a new generation; persisted answer opens again |
| Budget or history exhaustion | Explicit incomplete state, previous history readable, no silent context truncation |

Manually compare assertions against stored tool evidence, not against another LLM.
Inspect citations for their actual supporting content. Review numerical-check
warnings from #42 as candidates rather than assuming every warning is a defect.
Avoid repeated paid tests when an offline check can establish the behavior.

Record question/context, result, sources inspected, provider usage, ledger before
and after, time to first text/completion and any limitation. Use saved screenshots
without keys or connection strings. Existing bounded results are linked above; do not
rerun paid cases automatically. Preserve the earlier snapshots as historical records.
