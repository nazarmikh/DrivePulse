# Evaluation through the chat service (#42, first item)

Question: does the assistant answer as well through the chat service, the path a user's message takes in
the product, as it does in the direct runner that the earlier results come from? Measured on 22 November 2026.

> Historical experiment: measured 22 November 2026, before the #53 answer-presentation
> changes. The current service removes intermediate tool-turn narration using replayable
> text-reset events; it no longer concatenates every tool-turn text into the final answer.
> Keep the measurements below tied to the tested revision, not the current prompt.
> Later real HTTP reviews and remaining lifecycle checks are in [live acceptance](live-acceptance.md).

## What differs between the two paths

The direct runner sends the bare question to the agent loop. The chat service also stores the conversation,
checks the selected drives, forces the tool date and snapshot from that selection, compacts tool results,
sends the question as JSON with a `selected_context` block, replays earlier turns as JSON records in the
assistant role, and keeps all streamed text as the stored answer. `--path chat` runs the questions through
that service in-process with the real Anthropic provider (see `evaluation/README.md`); the answer scored is
the stored one. This does not cover the HTTP and streaming layer (Stop, Retry, reconnecting).

## Method

- `claude-haiku-5-5` at `low` effort, the stored 15 May 2026 demo evidence, the reviewed document index, and
  stored SHAP explanations prepared with `prepare-explanations`.
- The 28 base `postgres` questions, the 18 hard questions, and four new `multi-turn` questions (a follow-up that
  says "that drive", a second drive added in the follow-up, a pressure question that treats the score as a
  probability, and a follow-up that needs the earlier drive and attribute).
- The direct and chat paths were run on the same day against the same database. Total spend was about $0.6.

## Results

| | Direct | Chat, earlier prompt | Chat, current prompt |
|---|---|---|---|
| Hard: tool selection | 18 / 18 | 18 / 18 | 18 / 18 |
| Hard: expected values | 12 / 12 | 12 / 12 | 12 / 12 |
| Hard: answers flagged by the number check | 6 | 6 | 5 |
| Hard: estimated cost | $0.028 | $0.031 | $0.030 |
| Base: tool selection | 25 / 28 | 25 / 28 | 25 / 28 in each of 3 runs |
| Base: citations | 25 / 28 | 25 / 28 | 25 / 28 in each of 3 runs |
| Base: answers flagged by the number check | 3 | 5 | 2, 3, 4 |
| Base: estimated cost | $0.046 | $0.047 | $0.046 |
| Multi-turn: tool selection / expected values | not applicable | 4 / 4, 4 / 4 | 4 / 4, 4 / 4 |

- **No quality difference between the paths.** The failures are the same on both: `real-docs-04`, `-05` and `-06`
  (conceptual questions answered from the instructions without searching, known from the effort comparison).
  The chat path uses about 5% more input tokens on the hard tier because of the selected context, and no more on the base set.
- **Stored explanations must be prepared.** A first run on a freshly imported database, before
  `prepare-explanations`, failed `hard-chain-01` (and so scored 17/18 and 11/12): the assistant correctly said
  that no stored explanation exists and did not guess. It is a data setup effect, not a chat-path effect, but
  the local demo launcher does not prepare explanations either, so "why was this drive flagged" cannot be
  explained for the demo drives without that step.
- **The prompt now explains the selected context.** A first draft said that questions refer to the
  selected drives. It made the assistant tell the user to select a nonexistent drive instead of looking it up
  (`real-abstain-01`) and changed tool choices on `real-multi-04`; two of three base runs scored 23/28. The
  current wording tells it to look up every named drive and to ask for a selection only if a tool reports the drive
  is outside the conversation. It also asks for no text before or between tool calls.
- **Narration before tool calls is rare.** One of 42 answers with tool calls started with progress text under
  the earlier prompt and none of 42 under the current one.
- **A drive named in a follow-up must be selected.** The chat service refuses tool calls for drives not
  selected in the conversation. The workspace keeps selected drives attached to later messages and the
  harness does the same; a user who types a new ID without selecting it gets an honest "outside this
  conversation" answer.
- **Number check in follow-up turns.** Earlier answers and tool results count as evidence for later turns;
  without that, a score repeated from the first answer was flagged as unsupported.

## Limitations

- Small sets, one model, three repeats of the base set only, written by the author of the prompt. A
  difference of one question is not evidence.
- In-process service: the HTTP and streaming layer, Stop and Retry are not exercised.
- Four multi-turn questions show that history works; they do not show how long conversations behave.
- Abstention and grounding were not re-judged by hand.
