# Uploaded HDD report milestone — 1 December 2026

Branch `feat/66-uploaded-hdd-reports` starts at published fleet-discovery commit
`8fc369ad2968152fb2d8f9bdcde955ceef5cf3ea` (PR #65). PR #65 targets the BM25 branch
(#63), itself stacked on PostgreSQL consolidation (#60). Publication and dependency status are tracked in GitHub. No dependency PR was merged
for this work. Earlier dated sections record historical validation stages.

## Verified implementation

- Strict bounded smartctl ATA HDD JSON parsing and explicit preview/confirmation.
- PostgreSQL original-byte/checksum storage, immutable report records, supplemental
  metadata provenance, repeat imports, explicit identity association and deletion.
- Missing timestamps, missing/empty/redacted identities, NULLs, zero and raw integer
  precision are preserved. Redacted serials do not implicitly merge distinct files.
- Separate research/upload conversation namespaces, MCP servers, selection shapes
  and prompts, sharing the existing streaming, Stop/retry/replay and provider ledger.
- Three uploaded tools: report reading, deterministic comparison and applicable
  documentation lookup. Research predictor sources cannot become uploaded hardware
  documentation, even for an identically named Toshiba model.
- Automatic bounded official-source lookup, cache and inspectable recorded excerpts.
- Separate uploaded-report window, report management, original-byte browser uploads,
  source inspection, responsive controls and current user documentation.

## Checks

Focused stages passed 122 affected research-chat/fleet/upload cases and a later
82-case provider/upload/CI regression group. They overlap and are not additive.
The migration follow-up passed 35 cases, including all uploaded-report cases at
that stage. The installed final wheel uses the existing locked dependencies and
has 77 Python source files byte-identical to the checkout; seven migrations,
repeat import, 17-attribute external example and three uploaded MCP tools pass.

Frontend checks passed three scripted HTTP/Chromium scenarios, including source
inspection, reopen, explicit Stop/retry, mobile layout and accessibility checks.
The byte-fidelity case retains a UTF-8 BOM and checks the stored SHA256 against
the original browser File bytes. Existing desktop/mobile fixture regressions
passed 16 cases and component regressions passed eight. Final documentation and
navigation rerun passed six cases. These reruns overlap the broader frontend set.
Standalone TypeScript and production build passed. Screenshots are sanitized
scripted examples in ignored `frontend/test-results/http/uploaded-*.png`.

An initial full run had 488 passes and two failures: an old test's explicit
six-migration list, now updated while retaining hash/old-evidence assertions, and
an unchanged Windows launcher atomic-file replacement failing with WinError 5.
The migration follow-up passed; the unchanged launcher test passed in isolation.
The final fresh strict offline run, without concurrent frontend work, passed
**490 tests with zero failures, errors or skips**, in 708.88 seconds (11:48).
The initial failures are retained here rather than represented as a green run.

Integrity/scope checks preserve all 45 frozen artifacts, existing migrations
001–006, the seven-source/41-passage corpus, historical research and dependency
declarations/locks. The current guide audit resolved 86 local Markdown links.
User application databases, secrets and spending configuration were not changed.

## Public lookup and remaining acceptance

A free-network smoke test using only the public Western Digital fixture model
fetched the official smartctl manual, SHA256
`e55dc636e77ddd0e6a2a1ec10fc691ee8a260225aaf420fc794c7936d7d0b486`.
It found **general SMART material**, not model-specific encoding support. The tool
reported that distinction. Mocked cases separately verify official-page selection,
source hashes, caching, failed lookup and general-reference fallback.

No paid LLM calls were made. Live uploaded-report interpretation, real prompt-
injection resistance and model-specific web coverage remain unverified. Bing RSS
and manufacturer websites can be unavailable or change; failure is explicit.
Offline and scripted passes do not certify diagnostic accuracy or a universal
decoder. Visual approval and bounded live acceptance remain for the owner.

Verification environment: Windows/PowerShell, Python 3.11.16, PostgreSQL 17.11,
Node 24 and Chromium desktop/mobile emulation. Other physical devices/platforms
have not been certified by these local checks. The disposable container is owned
by task #66 and uses loopback port 64666; task services are stopped after testing.


## Unified workspace follow-up — 2 December 2026

Issue #66 now specifies a single `/workspace` page with a segmented Research
dataset / Your HDD reports switch. The two modes retain independent chats,
unsent drafts and selections during switching; they use the same isolated API
namespaces and shared provider allowance as before. Mode switches never send a
message or cancel generation. `/uploads?chat=...` redirects to the matching mode
and conversation. Browser Back/Forward restores the corresponding view. Closed
source inspectors cannot reopen from a late request in the inactive mode.

The focused HTTP browser suite passed four cases with real isolated PostgreSQL
and scripted providers: import/preview and exact hashes, legacy saved links,
sources and reload; partial/invalid input and mobile accessibility/overflow;
running-response mode switches, explicit Stop and retry; and independent drafts,
selections, keyboard access and browser history. All 16 inherited desktop/mobile
browser cases passed. Standalone TypeScript and the production build passed.
The earlier 490-test backend result above remains the backend verification;
this frontend routing follow-up does not change backend code or migrations.

The owner's live frontend was restarted on loopback port 3002 against the
existing backend/database. No user chats, reports or spending ledger were reset,
and this follow-up submits no paid requests. Drafts remain browser-session state
and are not persisted across a full reload.


## Shared history and composer attachments — 2 December 2026

Both modes now display one shared saved-chat list, sorted by recent activity and
labelled by mode. Opening an entry selects its mode and uses its original API
namespace; deleting a chat also uses that namespace. Conversation evidence and
LLM histories remain separate. The selector is centered over the conversation.
Uploaded reports are attached using the composer's plus button, retaining the
original preview and confirmation. Research mode has no attachment control.
Mobile uses the same sidebar in a navigation sheet. The Next.js development
indicator is hidden because browser verification found that it intercepted the
mobile attachment button; compilation/runtime error reporting remains enabled.

Verification: six HTTP browser scenarios passed with isolated PostgreSQL and
scripted providers, including desktop/mobile file choosers, shared-history
opening/deletion with namespace checks, centered positioning, reload and browser
history, independent drafts/selections, streaming/Stop/retry, exact report hashes
and accessibility. All 16 inherited desktop/mobile browser cases passed;
standalone TypeScript and the production build passed. An early mobile test was
corrected to wait for the navigation button instead of checking visibility before
the workspace finished mounting. A file-chooser check then exposed the genuine
development-indicator overlap; the focused case passed after its removal.

This follow-up changes frontend code/configuration, tests and guidance only.
The live preview was checked through read-only browser actions; no paid messages
were submitted, and no existing chats, reports or allowance were reset.


## Shared workspace presentation — 2 December 2026

Research and uploaded-report modes now use the same Composer, ChatHeader and
ProviderBanner components. Both inputs use Ask a question..., the research
composer dimensions and button states, and matching provider text and spacing.
The live banner is Live AI · paid API usage · shared project allowance. Scripted
and frontend-fixture modes retain explicit non-live labels. Upload mode keeps
its plus attachment action and removable selected-report chips; the original
report preview, source inspection and evidence boundaries are preserved.

The audit also aligned answer font size (15 px), user-bubble geometry, assistant
avatar placement, source spacing/colors, loading notices, horizontal gutters and
preview-field widths. Header subtitles and composer notices truncate on narrow
screens instead of changing control heights. Send/Stop cannot shrink to make
room for the upload action. Report chips can reuse saved context labels when an
older selected observation is outside the currently loaded report-summary page.

The research welcome view is vertically aligned within a non-scrolling message
pane. Compact summary cards retain drive identity and flag state; the common
date remains in their legend. On short viewports, optional preview cards hide
while Choose drives remains available with the full selection dialog. Container
height checks also account for selected-drive chips, so selecting several drives
does not clip or scroll the greeting. Long
conversations, report lists and dialogs retain their own scrolling.

Verification: 18 desktop/mobile browser cases, eight component cases and eight
scripted HTTP browser cases passed. The two cross-mode geometry checks compare
composer position/dimensions, input typography, enabled/disabled button colors,
header height and provider-banner text/bounds. Color assertions wait for the
existing CSS transition to settle; initial checks sampled different animation
frames. Standalone TypeScript and the production build passed.

Read-only checks of the running live preview additionally verified 1280×900,
1280×720, 360×800 and 360×600 viewports against real stored summaries. The full
welcome block fits without page/pane scrolling. No paid questions were sent.
Backend/model/data behavior was not changed by this presentation follow-up.

## Release verification — 2 December 2026

The final full offline backend check passed **492 tests, zero failures or skips**,
in 685.11 seconds, with real isolated PostgreSQL and the outbound safeguard.
The installed wheel reproduced seven fresh/repeated migrations, 45 frozen hashes,
17-attribute report import with zero repeat inserts, per-report labels and legacy
context restoration, exact 14-day comparison, scripted HTTP and all three uploaded
MCP tools. All 77 packaged Python source files matched the checkout.

The latest frontend verification passed 34 checks (18 desktop/mobile, eight
component and eight HTTP), standalone TypeScript and production build. Later
geometry and saved-context checks were targeted reruns, not additional unique tests.
No paid model requests were made during these release checks.
