# Automatic chat titles

New browser chats start with a short version of the first question. In live mode
both workspaces can replace that title once after the first completed answer.
The title is saved with the conversation and appears in the header and sidebar.
The initial title remains if the request times out, is skipped while another
request is active, exceeds the shared allowance, or returns invalid text.
Existing conversations and callers that supply a fixed API title keep their titles.
Scripted mode uses the provisional title and makes no title request.

The request includes at most 600 UTF-8 bytes of the first question, the workspace,
selection count and at most three short model names when present in validated
context. Report labels, filenames, full reports, answers, conversation history and
tool results are excluded. The response has a 32-token cap and a five-second
provider timeout. It uses the same provider and US$2 ledger as chat answers.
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
