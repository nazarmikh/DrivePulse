# DrivePulse frontend

The frontend was imported from a v0 Next.js export.

## Run locally

Use Node.js and the pnpm version declared in `package.json` (`12.3.4`). From this directory:

```powershell
pnpm install
pnpm dev
```

Open the local URL printed by the development server, normally `http://localhost:3000`.
The homepage is at `/`; the chat demo is at `/workspace`.

To create and run a production build:

```powershell
pnpm build
pnpm start
```

## Structure

- `app/`: Next.js routes, layout, and global styles.
- `components/`: homepage, site, workspace, and shared UI components.
- `lib/demo/`: demo cases, sources, types, and prepared-response logic.
- `public/`: static assets.

The application currently uses demo data and prepared responses. Backend, model, and RAG integrations remain to be implemented. The empty `src/` folders belong to the earlier scaffold; the imported application uses the root `app/`, `components/`, and `lib/` folders instead.

The export's configuration allows builds to ignore TypeScript errors; a successful build alone does not establish type correctness.


## Chat workspace milestone (issue #5)

The workspace uses New chat, optional multi-select demo-drive cards, a regular
composer, removable drive/date chips and an always-available Choose drives picker.
Cards collapse after the first message. Each submitted message and answer retains
its own copied drive/prediction/snapshot context. In-memory chat history restores
messages and current selection; reload resets the demo. Pending answers stay with
the chat that submitted them. Loading and error text are explicit.

Answers are plain text. Source buttons open a fixture passage with the original
prediction/snapshot references; there is no automatic evidence panel, telemetry
chart or ticket flow. The homepage and existing visual tokens/fonts are unchanged.

### Replaceable frontend interface

`lib/demo/types.ts` defines `FrontendChatService`, injected into `WorkspaceApp`.
`listDrives()` returns selector summaries only; it must not load substantive evidence.
`submit()` accepts a message, its selected context copy and earlier messages. The
current `fixtureChatService` is local prepared-response code; it makes no network,
model, database, SHAP or document-retrieval calls. No backend endpoint is implemented.

Expected later integration request shape:

```json
{
  "text": "Compare these drives",
  "context": [{
    "driveId": "stable-drive-id",
    "serial": "display-serial",
    "model": "TOSHIBA MG07ACA14TA",
    "predictionDate": "2026-05-15",
    "predictionId": "exact-prediction-id",
    "snapshotId": "exact-snapshot-id"
  }],
  "history": []
}
```

An empty context supports general questions. History contains prior message records
with their own context and source references; later selection must never overwrite
those copies. Response shape is `{ text, sources }`, where each source has
`id`, `title`, `excerpt` and its exact `context` array. A rejected submission yields
an explicit error message without fabricated evidence. Future integration must
resolve and validate stored references on the server; fixture IDs are not real data.

All workspace drives are invented frontend fixtures for **15 May 2026**, covering
Toshiba MG07ACA14TA and MG08ACA16TA, including model-flagged and unflagged examples.
No scores, failure diagnoses or maintenance recommendations are invented. Fixture
flag status is distinct from recorded failure. Real authentication, persistence,
backend/API integration and RAG remain unimplemented.

### Verified checks

- `pnpm exec tsc --noEmit`: passed independently of Next.js build configuration.
- `pnpm build`: passed; it still skips type validation, hence the separate check.
- Browser: general question, single-drive question and two-drive comparison passed.
- Selection added/removed without submitting or creating a chat; initial cards
  collapsed on submission and Choose drives remained available.
- Changing selection preserved earlier message and source prediction/snapshot
  context. New chats and history reopening restored the correct messages/selection.
- Source inspection displayed a labelled fixture passage and original references.
- At 390x844, navigation, picker, removable chips and composer worked. Keyboard
  Space toggled checkboxes, Tab moved focus, Enter opened/closed controls and
  submitted messages, Shift+Enter inserted a composer newline, Escape closed a
  source dialog. Composer remained within the viewport; no horizontal overflow.
- No browser console warnings/errors were captured during these checks.

Screenshot capture was unavailable. A full automated accessibility audit, real mobile
software keyboard and forced service-rejection behavior were not verified. These
checks establish frontend fixture behavior only, not backend or production behavior.

Next dev generated untracked `AGENTS.md` and `CLAUDE.md`; they are framework-generated
file noise, not part of the workspace implementation.
