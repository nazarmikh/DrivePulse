# Uploaded HDD report investigations (#66)

The shared `/workspace` page offers a segmented **Research dataset / Your HDD
reports** selector. Research mode is the fixed-date, outcome-curated demo;
uploaded mode accepts a user's own diagnostic evidence. A single sidebar lists saved chats from both modes by recent activity and
labels their mode. Opening a chat selects its matching mode; deletion uses the
corresponding API. Conversation contexts, tools and selections stay separate. The selector is shown only before the first accepted message. Switching modes
there preserves unsent drafts; if the other mode has an older conversation, it
prepares a fresh chat instead. After the first message, use the shared sidebar to
open saved chats or New chat to show the choice again. None of these actions
stops generation. The mode and saved conversation are reflected in
the URL for reload and browser navigation. Existing `/uploads?chat=...` links
redirect to `/workspace?mode=uploads&chat=...`.
Uploaded reports have no LightGBM scores, research flags or SHAP. A model name
matching a research drive does not transfer its prediction to the uploaded drive.

## Accepted reports

Export **smartctl JSON**, normally with `smartctl -x -j <device>`, after selecting
the correct device for the user's operating system. DrivePulse does not execute
device commands. Version 1 of the JSON format, ATA/SATA protocol, rotating HDDs
and at least one supported attribute/log section are required. JSON must be UTF-8,
at most 2 MiB, with bounded structure and no duplicate keys or non-finite numbers.
SSD/NVMe/SCSI, arbitrary JSON, text, CSV, PDF and image imports are not supported.

On Windows, export explicitly as UTF-8 rather than relying on an older PowerShell
redirection encoding. First use `smartctl --scan` to identify the device and any
required `-d` arguments. For example, replacing `/dev/sda` with that device:

```powershell
smartctl -x -j /dev/sda | Set-Content -LiteralPath .\hdd-report.json -Encoding utf8
```

The system may require an elevated terminal to read the device. UTF-8 reports
with or without a BOM are supported; the original uploaded bytes are retained.

Reports may contain different attributes: the research model's 79 features are
not an upload schema. Original bytes, raw strings/integers, normalized values,
reported thresholds and logs are preserved. Missing values are never set to zero.
The report is user-provided evidence, not an independently authenticated device
measurement. A reported SMART pass is not a guarantee of health; an attribute's
prefailure category does not itself predict impending failure.

The uploaded mode offers a redacted Western Digital example from the public
smartctl_exporter parsing fixtures. Its provenance is in
[the example README](../frontend/public/examples/README.md). It retains an old
example timestamp and is not a current diagnostic result or research prediction.

The UI previews model, observation time, available attributes and missing fields
before import. It asks for an absent exact model and explicit HDD confirmation
when rotation rate is unavailable. Firmware, serial, family and logs may be
missing. When the optional report label is blank, the browser uses the uploaded
filename as the observation label. Reports on the same drive may
have different labels; the shared drive alias is retained separately. A label
is not a substitute for verified hardware identity. Optional manually supplied timestamps
must include a timezone and are labelled user-supplied. Unknown observation time
stays unknown: upload time is recorded separately and never used as measurement
time. Explicit metadata cannot override an identity/time declared in the file.

Same model and usable serial identify repeat observations; redacted serials are
not identities. Original identity strings remain inspectable. Serial-free reports can be
explicitly associated with an existing compatible uploaded drive. Identical
bytes and metadata import as a no-op. No original report is silently overwritten.

## Startup and usage

Use the existing [local demo](local-demo.md) or [live workspace](live-workspace.md)
setup, then restart the backend to apply additive migration 007. Migrations
001–006, research data, conversations and cumulative spending ledger are retained.
The usual backend entry point serves both modes; this version still uses the
normal application configuration and prepared research dataset for full startup.
No additional API key is required for public documentation lookup.

- Open `http://127.0.0.1:3000/workspace` and choose **Your HDD reports** in the centered pill-style selector. **Research dataset** switches back to stored predictions.
- In uploaded mode, use the plus button at the lower left of the message composer to attach a smartctl JSON file. Preview and explicit confirmation still precede import. Research mode has no file attachment control.
- Upload a JSON report, inspect the preview and confirm import.
- Select up to ten exact reports and ask a question. Selections persist after
  sending; each user message retains its original references.
- Later observations can be associated with the same drive. Comparisons use
  explicit report IDs/timestamps; same-drive chronological comparisons require
  increasing known times. Unknown times do not imply an ordering or elapsed rate.
- Streaming, explicit Stop, retry, reconnect/reopen and source inspection reuse
  the existing chat lifecycle. Switching modes retains each view and does not stop generation. Switching chats disconnects viewing only.

Scripted mode uses a separate deterministic uploaded-report provider. It retrieves
stored sources but makes no real LLM calls or automatic web requests and reports
token consumption as unavailable. Live mode uses the existing provider and the
same project ledger: enabling this mode does not reset or expand US$2.

## Storage and HTTP contract

PostgreSQL tables `uploaded_drives` and immutable `uploaded_reports` hold separate
drive IDs, exact original byte/checksum identities, parsed fields and explicitly
supplied metadata. `uploaded_document_cache` stores bounded retrieved excerpts.
The existing chat tables have a `workspace` discriminator, defaulting existing
records to `research`. Each service filters list, read, submit, attempts, retry,
events, recovery and dispatch by its workspace. This is data separation in a local
prototype, **not authentication or multi-user authorization**.

The browser provider/origin guards remain in effect. Routes below use the same
API host/port as research, under `/uploads`:

| Route | Behavior |
| --- | --- |
| `POST /uploads/reports/preview` | Original JSON body; bounded parse, no persistent import |
| `POST /uploads/reports?confirmed=true` | Original JSON body; optional `model`, `label`, `observed_at`, `drive_id`, `confirm_hdd=true` query fields |
| `GET /uploads/reports?limit=30&offset=0` | Bounded report summaries and `next_offset` |
| `GET /uploads/reports/{report_id}` | Full supported parsed evidence and metadata provenance |
| `DELETE /uploads/reports/{report_id}` | Delete original bytes and parsed report; later source reads become unavailable |
| `/uploads/conversations`, `/uploads/attempts/...` | Same CRUD/message/SSE/Stop/retry/source contract as research, isolated by workspace |

Message context is `[{"report_id":"UUID"}]`, never a research dataset/prediction
tuple. The server enriches it with drive/model/hash/time references. Previously
selected reports in that conversation remain usable without reselection. Guessed
report IDs, research context fields and cross-mode conversation/attempt IDs are
rejected. All report selection is local-service access, not user ownership.

Deleting a report does not erase text already saved in conversations or cached
public documentation. Delete the relevant conversations separately to remove
saved answers. Report IDs cannot be revived by guessing their former references.

## Three uploaded-evidence MCP tools

- `read_uploaded_report`: exact attached report, up to 20 requested attributes,
  identity, reported measurements/status and bounded diagnostic logs. The full
  parsed report remains inspectable in the source; oversized logs are explicitly
  omitted from the LLM-facing copy rather than silently truncated.
- `compare_uploaded_reports`: two exact attached reports, requested SMART IDs,
  preserved endpoints and raw integer differences only for matching model/firmware.
  Arithmetic is not a verified physical unit or trend; separate drives are peers,
  not a longitudinal history. Unknown encodings remain unresolved.
- `search_report_documentation`: prepared applicable references first, automatic
  official web lookup when needed, with bounded results and explicit limitations.

These tools do not expose prediction/SHAP/model-evaluation/fleet tools. The
research tool set remains unchanged. Each uploaded source carries an exact report
hash or a retrieved excerpt hash; original evidence is not taken from model prose.

## Automatic official documentation

Lookup uses the exact model and query, includes firmware in cache identity and
tries reviewed applicable passages first. Public search currently uses a bounded
Bing RSS query without a paid search API. Search results are pointers only:
evidence must be fetched from approved manufacturer or smartmontools HTTPS hosts.
Toshiba, Seagate and Western Digital documentation hosts and the official
smartmontools repository are supported; other vendors may have only generic
documentation available. Model-name matching does not prove that a passage
documents a particular raw encoding. General SMART material is labelled general.

Fetches reject credentials/nonstandard ports/private addresses, pin connections
to the checked public IP while verifying the original TLS hostname, limit
redirects, timeouts, downloads and excerpts, and never execute document content.
PDF extraction is bounded. Retrieved excerpts keep URL, applicability, retrieval
time and checksum and remain separate from the seven-source reviewed corpus.
Successful lookup responses are cached for seven days. The source inspector uses
the originally recorded excerpt, not a later mutable web page.

The search service and manufacturer pages may be unavailable, block automated
requests or lack a decoding reference. In that case the assistant must state the
gap. Online lookup is an evidence aid, not universal HDD decoding or validated
failure prediction. The exact model and search query leave the local machine
when live lookup is invoked; original report files are not posted to websites.

## Verification

Offline parser/storage/MCP/HTTP tests are in `backend/tests/test_uploaded_reports.py`.
Browser tests in `frontend/tests/http/uploads.spec.ts` use real isolated PostgreSQL
and the scripted provider. Follow [backend CI](backend-ci.md) for locked checks and
[frontend integration](frontend-chat-integration.md) for browser-test configuration.
The initial uploaded-report release passed **492 offline backend tests, zero failures/skips**.
The latest frontend verification passed 34 checks (18 desktop/mobile, eight
component and eight HTTP), standalone TypeScript and production build. A fresh
installed wheel verified migrations, imports, labels, comparisons and uploaded MCP
tools. See the [dated verification record](uploaded-reports-verification.md) for
precise scope, historical runs and limitations.
They never contact a paid provider. Live interpretation and public-website
availability require separate explicit acceptance; offline passes are not proof
of hardware diagnosis or LLM answer quality.


## Answer-quality acceptance

See [first-message and uploaded-answer verification](uploaded-answer-verification.md)
for the one-off live cases, grounded-answer changes, report-label compatibility
and exact comparison fields. These paid checks are not part of startup or CI.

For the broader empty/sparse/multiple-report checks and subsequent fixes, see the
[uploaded-report evaluation](../evaluation/uploaded-reports/README.md). Invalid
named measurements and unsupported floating precision are rejected rather than
assigned units or rounded into evidence.
