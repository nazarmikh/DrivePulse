# Assistant answer presentation (#53)

Assistant messages render Markdown through pinned react-markdown 10.1.0 and
remark-gfm 4.0.1. User messages remain literal text. Existing stored answers gain
formatting when read; no resubmission, model call or history rewrite is required.
New stream deltas are parsed as the same evolving Markdown string; incomplete
syntax may look literal until completed. Final and reopened messages use the same renderer.

Paragraphs, headings, emphasis, lists, code and GFM tables are supported. Answer
headings stay below the workspace heading. Wide code/tables scroll inside focusable,
labelled regions rather than widening the page. The original palette/layout remain.
Source buttons still use server-validated citation references outside generated Markdown.

Raw HTML is skipped, unsafe URLs keep the library's default filtering, and only
HTTP(S) links become external links with noopener/noreferrer. Markdown images are
rendered as alt text without remote requests. No raw-HTML plugin is installed.

The prompt now leads with the conclusion, prefers meaningful differences and
compact tables, and avoids unsolicited contributor/measurement dumps. Explicitly
requested evidence, citations, missing-data handling and research limitations remain
required. Existing answers change formatting only; the new structure applies to
future generations. Prompt quality is not established by offline fake-provider tests;
the [live acceptance record](live-acceptance.md) summarizes the owner’s live
checks and the cumulative US$2 allowance.

Drive-name/serial mapping is deferred. Selected drives remain attached after sending;
new selection edits do not alter earlier per-message contexts. No new tools, schemas,
predictions, SHAP calculation or model settings are introduced by this issue.

Verified locally: 5 component tests, 14 desktop/mobile browser tests, 3 scripted
HTTP streaming/recovery/Markdown tests, and 46 focused backend agent/evaluation/
scripted-startup tests passed. Standalone TypeScript and the production build passed.
A saved live-provider answer rendered its existing table at desktop and mobile widths
without page overflow or resubmission. This initial implementation check made no paid
model calls; later owner-authorized live reviews and their costs are recorded below.
Mobile verification used Chromium emulation; real-device testing remains unverified.


## Follow-up corrections from live review

The model incorrectly described a rise from 54,001 to 54,690 over April 16 to
May 15 as 16 per day: 689 divided by 29 elapsed days is about 23.8. Prompt guidance
now explicitly checks elapsed-day arithmetic, gaps and unknown units, avoids
unsupported claims that a rate is normal, and distinguishes local SHAP contributions
from global weights or an attribution of the difference between predictions.
These instructions reduce predictable mistakes; they do not prove live arithmetic
or causal reasoning correct. Live answer quality remains a review requirement.

Source labels distinguish predictions, contributions, SMART history and notes, with
the selected serial where available. New structured citations retain bounded tool
parameters so inspection opens the requested stored evidence, not a substitute
prediction. Previously saved explanation/telemetry citations that lack those
parameters explicitly report that their exact original result cannot be reconstructed.
Saved chat content and old citation records are not rewritten. Document citations
retain their reviewed source titles and section/page references.

A `text_reset` SSE event clears text emitted by a completed tool-use turn, both in
storage and in connected/replayed clients. Final-answer deltas continue streaming;
the model retains the original tool-use turn internally. Visible narration can appear
briefly before its tool-use stop reason is known, but is not concatenated into the
final saved answer. Output usage and cumulative byte limits still count that text.

The observed blocked attempt began while another investigation was still running
and succeeded on explicit retry after it finished. The spending ledger has no
unresolved reservation from that incident. Same-process active calls now report
`spend_call_active` (wait, then retry); unrecognized unfinished reservations or invalid
usage report `spend_usage_unresolved` (review required). This distinction never
clears or refunds a reservation, raises the US$2 limit or automatically retries a paid
call. Other-process activity cannot be safely classified as locally active and remains
blocked for review. No paid calls were made while implementing these corrections.


Follow-up verification: 148 focused backend cases passed across bounded batches,
including real isolated PostgreSQL, stored-source dispatch, output accounting and
text-reset replay. Five component tests, standalone TypeScript and production build
passed. The HTTP browser run passed 16 of 17 cases; its existing wall-clock debounce
assertion fired early under concurrent load, and that unchanged case passed when
rerun alone. Thus all 17 scenarios were covered, with the timing sensitivity recorded
rather than treating the first run as clean. The live preview's stored notes inspector
was checked without resubmitting a question. Paid-call ledger count remained 21,
with zero unfinished reservations. Tests used scripted providers; no live answer
quality or provider billing claim is made by these checks.


The bounded real-provider follow-up is recorded in [the one-time live review](answer-presentation-review.md). It is separate from automatic offline tests and startup.


The latest routine-response format is a direct answer, at most two short evidence
bullets (or a small comparison table), and only a material limitation. Explicitly
requested detailed analysis retains all requested items. Live follow-up reduced
answer length, but the model still sometimes adds caveats or overstates an attribution;
see the answer-length follow-up in the review report. Prompt compliance is not fully
verified, and no post-generation truncation is used.
