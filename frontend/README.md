# DrivePulse frontend

Next.js workspace and homepage inherited from the v0 frontend. The default
workspace connects to the actual local HTTP chat service and PostgreSQL using an
**explicitly scripted provider**. Responses are labelled test responses, not LLM
reasoning. No provider key or paid API call is needed.

For the full Windows stack, start with [local demo startup](../docs/local-demo.md).
Opt-in live mode is documented in [live workspace setup](../docs/live-workspace.md).
The browser explicitly matches the backend provider; no key belongs in browser configuration.

For manual scripted operation, see [scripted backend setup and HTTP contract](../docs/frontend-chat-integration.md)
for database import, exact environment configuration, scenarios and lifecycle
assumptions. The API must be running before the workspace can load stored drives;
connection failures never silently enable fixtures or a live provider.

## Run

Use Node.js 22 or 24 and pnpm 12.3.4 (declared in `package.json`). From `frontend/`:

```powershell
pnpm install --frozen-lockfile
$env:NEXT_PUBLIC_DRIVEPULSE_API_URL='http://127.0.0.1:8000'
pnpm dev --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000/workspace`; the homepage remains at `/`.
Only the local API URL and explicit expected-provider mode belong in browser configuration. Never expose database
URLs or provider keys. Backend origins must include the exact browser origin.

## Structure and behavior

* `app/`, `components/`: existing homepage, workspace and shared UI.
* `lib/chat/`: replaceable HTTP repository and explicit fixture-test adapter.
* `lib/demo/`: the original prepared fixtures and shared view types.
* `public/`: inherited static assets.

General questions need no selection. Drive selection reads bounded metadata only;
it does not create a chat or fetch substantive evidence. Each submitted question
keeps its exact original dataset/drive/date/prediction/snapshot context. The picker
remains available after the initial cards collapse, including flagged and unflagged
stored examples. Flags do not establish recorded failure or physical diagnoses.

Chats and attempt lineage persist through the backend. Switching chats detaches
the stream; only Stop cancels generation. Reload/reconnect replays server events
without resubmitting. Failed, stopped and incomplete responses remain labelled;
Retry keeps the original question and earlier attempt. Drafting remains available
in a busy chat. Unsent drafts and picker edits are in memory; reload restores the
last submitted selection. Source buttons inspect actual stored supporting records.
There is no automatic evidence panel, graph or ticket workflow.

Real authentication and public deployment remain
outside the current local demo. Documentation is implemented at `/docs`, with
evaluation notes at `/docs#evaluation`. Account and Preferences placeholders have
been removed. The current palette is retained. PR #46 merged the homepage and interaction refinements;
text search is automatic with a 300 ms debounce.

## Verification

```powershell
pnpm typecheck
pnpm test:components
pnpm test:e2e
# Disposable PostgreSQL configuration is required; see integration guide.
pnpm exec playwright test -c playwright-http.config.ts
pnpm build
```

Production builds now enforce type checking; standalone checking is also required.
Inherited fixture E2E tests explicitly set `NEXT_PUBLIC_DRIVEPULSE_FIXTURES=1` in
their own server configuration. They are not evidence of HTTP integration. The
component harness injects the original service interface to verify a pending and
rejected promise. HTTP tests use the real service, stored demo evidence and
disposable PostgreSQL, while preventing real-provider construction.

Playwright/Chromium and Axe are existing pinned development dependencies. Automated
accessibility checks do not establish full conformance; physical mobile keyboards,
screen readers and Firefox/WebKit remain unverified. Tests preserve keyboard focus,
source inspection, immutable context, chat history and narrow-screen controls.

Owned test ports: fixture E2E 3187, component harness 3188, HTTP frontend 3190 and
scripted backend 8188. Runners refuse existing frontend servers and stop their
children. Traces/screenshots and separate Next output directories are ignored.
Next may generate personal `AGENTS.md`/`CLAUDE.md` files; keep those separate from
implementation review. No changes are staged or committed by the test commands.


### Drive selection and chat controls

In HTTP mode, initial cards are a separate flagged-only summary collection. The
picker applies flag changes immediately and searches text automatically after a
300 ms pause, including deletion and clearing. Enter does not submit the picker.
Pagination retains the active search and flag criteria. Selection survives
filter changes. Saved-chat three-dot menus contain Delete; deleting an inactive
chat keeps the current chat. The composer switches Send → pending submission →
Stop → Send, retaining drafts. See the integration guide for ordering/cursor
details, safe restarts and follow-up verification. Run frontend test servers
sequentially; HTTP test ports are configurable to avoid existing local services.


## Provider presentation and current screenshots

Fixture, scripted and Anthropic copy is selected from one shared provider contract
in `lib/chat/presentation.ts`. Historical data (15 May 2026), local hosting and live
AI are separate concepts. The header shows the historical date; the composer and
mode banner agree on the provider. The sidebar has Documentation and no dummy
account/environment row. Current sanitized captures are in
[shared screenshots](../docs/screenshots/README.md); old ignored Playwright captures
remain historical test output, not files available in a fresh checkout.

## Uploaded reports mode

Open `/workspace` and choose **Your HDD reports** in the segmented mode selector. The **Research dataset** option returns to stored predictions. The centered selector changes mode. Both modes share one saved-chat list, with mode labels and automatic mode selection when reopening a chat. The selector appears only before the first message. New chat shows it again; choosing another mode prepares a new/unsent draft instead of reopening an older conversation. Saved chats open in their original mode from the shared list. Unsent drafts and selections are retained while choosing a mode, and navigation does not stop generation. Use the composer’s plus button to attach a smartctl JSON file in uploaded mode; research mode has no upload button. `/uploads` links redirect to the uploaded mode. Preview and confirm smartctl JSON reports, select dated observations and use the separate persistent chat. [Scope and setup](../docs/uploaded-reports.md). Provider settings match the research mode; scripted mode performs no live interpretation or web lookup.


Both workspace modes share the composer, header and provider notice. The research
welcome screen stays within the viewport; optional preview cards condense or hide
on short screens, with full selection available through Choose drives. Uploaded
reports keep their attachment plus and selected-report chips.
