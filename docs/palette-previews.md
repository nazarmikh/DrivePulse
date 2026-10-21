# Workspace palette comparison (#5)

This is a color-only experiment, not completion of #5 or a chosen design.
Branch `feat/5-palette-previews` starts at refreshed main `6542c53`.
PRs #39 (integration), #44 (startup) and #45 (navigation cleanup) were all merged;
their commits remain ancestors. There is no dependency overlay or pending merge.

One shared frontend is running from `DrivePulse-palette-previews`, with the existing
explicit scripted API and a separate persistent Compose database. Open separate tabs:

- <http://127.0.0.1:3000/workspace?palette=current> — unchanged existing palette.
- <http://127.0.0.1:3000/workspace?palette=slate>
- <http://127.0.0.1:3000/workspace?palette=teal>
- <http://127.0.0.1:3000/workspace?palette=indigo>

Missing, unknown or repeated palette values use current. The choice lives only in
the URL; creating/submitting/reopening/deleting chats retains it. No storage,
global preference, settings UI or separate app copy is introduced.

## Scope

The workspace page validates its query and passes a route marker to the existing
app. `palettes.css` overrides color tokens only while that marker exists. Body
`:has()` scoping supplies the same tokens to portalled sheets, menus and tooltips;
the homepage and docs have no marker. Current gets no CSS override. Existing
layout, fonts, spacing, icons, component shapes and chat/evidence behavior remain.

Alternatives use the supplied page/text/sidebar/accent values, white cards and
inputs, derived accent hover/selection colors, visible primary focus outlines,
amber model flags, neutral unflagged/unknown labels, and red request errors.
Input boundaries are darker than decorative borders to reach 3:1 on white.
Flags remain threshold crossings, never confirmed failures; unflagged is not healthy.

Changed implementation: `frontend/app/workspace/page.tsx`, new `palettes.css`,
`frontend/lib/workspace-palette.ts`, `workspace-app.tsx` URL handling and the
existing `drive-picker.tsx` status marker. Added only a focused Playwright config,
`frontend/tests/palette/palettes.spec.ts`, and this note. No dependencies, backend,
startup-tooling source, homepage, docs-page or global token definitions changed.

## Verification — 21 October 2026

- **10 Chromium desktop/mobile browser checks passed** (2.4 minutes), using the
  actual scripted HTTP API and stored demo predictions, not frontend fixtures.
- Covered empty state, unflagged/flagged selection, two-drive submission,
  conversation, stored source inspection, sidebar menus, Stop, reopen/reload,
  deletion and request-error color. Test cleanup deletes only its own new chats.
- Verified URL fallback, independent tabs, unchanged current style values,
  homepage/docs colors, keyboard focus, mobile overflow and portalled token inheritance.
- Axe text-contrast checks passed on stable empty, picker, source, conversation
  and menu states. Measurements wait for animations rather than disable them.
- Standalone `pnpm typecheck` and `git diff --check` passed. No backend suite or
  extra screenshot-testing framework was added. Screenshots under ignored
  `frontend/test-results/palette/` were visually inspected.

| Alternative | White / primary | Secondary / page | Input border / white |
| --- | ---: | ---: | ---: |
| Slate | 6.18:1 | 5.68:1 | 3.44:1 |
| Teal | 5.56:1 | 5.56:1 | 3.47:1 |
| Indigo | 6.15:1 | 5.49:1 | 3.53:1 |

Ratios use WCAG relative sRGB luminance.
Firefox/WebKit, physical mobile devices and assistive technology were not exercised.
There is no currently rendered workspace tooltip control; its shared portal tokens
inherit through the same scope, but no tooltip interaction is claimed as tested.

During an earlier run the existing API supervisor exited unexpectedly; its state
reported failure without a cause. Only the preview-owned API was recovered, using
the exact recorded database/source/date/stream configuration. The frontend and
database were not restarted or reset. The final complete browser run passed.
Startup tooling was left unchanged; this is a recorded infrastructure limitation.

## Running and reviewing

The required preview services remain running: frontend `127.0.0.1:3000`, scripted
API `127.0.0.1:8000`, task-owned PostgreSQL `127.0.0.1:5433`. Existing user services
and the previously running database were left untouched. The new demo has 266
stored drive predictions. No keys, paid calls, fresh scoring or SHAP calculations
were used. Private configuration and ownership/logs stay in ignored files.

From this worktree's `frontend/`, rerun:

```powershell
pnpm typecheck
pnpm exec playwright test -c playwright-palette.config.ts
```

The test config attaches to the running preview; it does not start another server.
For different ports set `DRIVEPULSE_PALETTE_URL` to the preview frontend URL.
For diagnostics or eventual shutdown, from the worktree root use
`.\scripts\local-demo.ps1 status` or `.\scripts\local-demo.ps1 stop`.
If existing startup tooling reports a stale API after another unexpected exit,
its documented stop/start sequence preserves the volume and saved chats.

Nothing was staged, committed or pushed. All four versions remain available
pending visual feedback; no palette was chosen or applied globally.
