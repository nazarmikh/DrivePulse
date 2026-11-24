# Provider and documentation consistency (#55)

Reviewed and updated 24 November 2026, based on #53 commit `30b3d87`.
Issue #55 is published as a separate follow-up to PR #54; it depends on that
answer-presentation work rather than replacing it.

## Changes

- One provider presentation contract covers frontend fixtures, scripted backend and
  Anthropic across the status banner, composer and empty-state evidence notice.
- The header identifies historical data, and the static Local demo sidebar row is
  removed. Documentation remains the actual sidebar destination.
- Homepage copy describes investigations first and explains provider modes once.
  Its preview stays explicitly illustrative; the implemented evidence flow is no
  longer described as merely intended. Metadata describes both supported modes.
- Current guides now use low effort and recognize completed #7/#37/#40/#42 work.
  #7 production feature generation remains out of scope. Dated reports retain
  their original results with current-status notes, including the later text-reset
  behavior and partial live lifecycle acceptance under #51.
- The index links current answer presentation, live findings and shared screenshots.
  Screenshots exclude private conversation titles and do not demonstrate a new
  model generation. The GitHub repository description now states the actual scope.

## Verification

- Standalone TypeScript and production build passed.
- Eight component tests passed, including all three provider modes.
- Sixteen desktop/mobile navigation and workspace browser tests passed, including
  long-chat scroll confinement and document-scroll recovery.
- Scripted and Anthropic-labelled HTTP mode checks passed on isolated PostgreSQL,
  covering empty-state labels, streaming, reload and mobile navigation. The real SDK
  is forbidden in this harness, so these are not paid model-quality tests.
- The initial new live-labelled assertion mistakenly included its deliberately
  scripted response body. It was narrowed to application status notices, preserving
  the test provider's truthful disclosure and allowing arbitrary user/answer text.
- Updated local Markdown links resolve. All seven sources / 41 reviewed passages
  and 45 frozen artifact checksums remain valid.
- Current shared desktop/mobile captures were visually inspected. No page-wide
  overflow was observed. Captures are in [screenshots](screenshots/README.md).

The local frontend was refreshed after the build; the application backend, private
configuration, Docker volume and saved chats were preserved. Only the isolated test
PostgreSQL server was stopped. Verification made no paid API calls.
Existing model-quality and live lifecycle limitations
remain recorded rather than marked resolved by copy changes.

## Workspace scrolling follow-up

The owner's long-chat screenshot showed excess page space beneath the workspace.
The workspace is now anchored to the dynamic viewport; only its message pane
scrolls. Automatic positioning on a new message or terminal response scrolls that
pane directly rather than using `scrollIntoView`, which can move page ancestors.
The redundant empty list item was removed. Desktop/mobile regressions cover long
answers, wheel scrolling at both boundaries, reopening history, viewport resizing
and ordinary scrolling after navigating back to documentation. This uses prepared
responses only; no paid requests or stored user conversations are changed.
