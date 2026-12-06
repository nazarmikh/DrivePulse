# Automatic chat titles

New browser chats start with a short version of the first question. In live mode
both workspaces can replace that title once after the first completed answer.
The title is saved with the conversation and appears in the header and sidebar.
The title begins with a topic or supplied HDD model when available so it stays
recognizable in the narrow sidebar. If the title request fails, the app uses the
known model and selection type when available, and logs a reason code without
the question, provider reply or report details. Exact duplicates across the
shared sidebar receive a leading number such as `2 ·`, without another model call.
Existing conversations and callers that supply a fixed API title keep their titles.
Scripted mode uses the provisional title and makes no title request.

The request includes at most 600 UTF-8 bytes of the first question, the workspace,
selection count and at most three short model names when present in validated
context. Report labels, filenames, full reports, answers, conversation history and
tool results are excluded. The provider returns a JSON object with one title
field. Title requests disable adaptive thinking, allow up to 128 output tokens,
and time out after eight seconds. The saved title is capped at 64 characters
and uses the same provider and US$2 ledger as chat answers.
A title already in flight can briefly delay the start of another answer while
its reservation settles. It does not delay delivery of the answer that triggered
it. A timeout uses the ledger's usual conservative cancellation accounting.

Migration 008 adds a nullable title state. The database claims a title once
before a provider call. Recovery keeps the provisional title if an earlier title
job was interrupted, avoiding paid retries on process restart.

## One-off live verification

Seven synthetic questions covered typos, a vague comparison, a longer question,
a SMART definition, missing health data, Dutch and input truncation. An initial
comparison title counted three reports as three drives. The prompt now distinguishes
reports from drives. All seven confirmation titles completed, using 188–322 input
tokens and 15–21 output tokens each. The Dutch title was usable but less specific
than the question. These seven checks establish behavior on this set.

A live HTTP upload comparison in disposable PostgreSQL completed with four source
references and saved **Compare HDD temperature and runtime readings** after its
answer. The answer's deltas were correct, but it separately said that 336 hours
was less than the 336-hour window. The chat-title change does not modify the
investigation answer prompt. Standalone title checks cost an estimated US$0.000441
across both runs. The HTTP answer and title cost US$0.001868 together. Paid
verification is explicitly invoked and is excluded from startup and CI.

The affected offline backend suites passed 221 tests with zero skips, including
PostgreSQL title state and existing chat, upload, startup and CI checks. The
upload browser suite passed all nine tests, including a simulated title update
in the header and sidebar. Standalone TypeScript checking passed.

## Follow-up verification (#74)

With the old plain-text request and a synthetic uploaded-report question,
the live provider completed within the token limit but returned 149 characters
across multiple lines. The backend rejected that response. With the new JSON
response format, the same question produced **Review uploaded HDD report**.
A synthetic research question produced **Investigate why one HDD is flagged**.
The three title-only calls cost an estimated US$0.000147 in total through the
shared allowance. No saved conversations or uploaded telemetry were sent.

## Title quality review

Ten synthetic chats exercised the normal HTTP and PostgreSQL title path
with live Claude title calls and scripted answers. The cases covered the
same vague question on different HDDs, a duplicate title, comparisons across
and within models, SMART 197, a temperature typo, power-on hours, prediction
thresholds and SHAP. All ten generated suitable titles and matched the
titles returned by the shared history endpoints.

For the same vague question, the saved names included **WD20EFRX-68EUZN0 HDD
investigation**, **ST4000DM004 HDD investigation**, and **2 · WD20EFRX-68EUZN0
HDD investigation** for the repeat. The final run used 16–31 output tokens
per title and cost US$0.000692. Earlier iterations reproduced a token-cap
failure with adaptive thinking and a timeout with the five-second setting.
Forty-seven offline title and allowance tests passed.
