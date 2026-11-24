# Retrieval routing and bounded live acceptance

Verified 24 November 2026 against the seven-source, 41-passage corpus, based on
`29bdce3` after the model-feature tool integration. This report covers hardware
overview routing, bounded semantic fallback and their acceptance checks.

## Problem and change

The recorded MG07 question called `search_knowledge` with a specifications-overview
query. Its words matched no topic alias, so retrieval returned before embedding the
query. The tool description also incorrectly equated an empty search with absent
corpus coverage, encouraging a claim that contradicted the indexed manual.

- Recognised topics retain their existing filtering.
- General hardware overviews route to capacity, sector format, ambient temperature
  and workload. MG07/MG08 abbreviations resolve only to the two supported exact
  models. Broad overview queries remain broad even when they also mention capacity
  or interface; this shape was found in the first live probe.
- Unfamiliar wording reaches semantic retrieval. Hardware identity still filters
  sources, but is removed from relevance wording on this fallback path. Otherwise
  the model number alone made price, weight and screw-torque questions match a
  capacity passage in the unguarded experiment.
- Fallback results explicitly remain candidate evidence. The prompt and MCP tool
  description require direct support and allow at most one narrower follow-up search
  within the existing budget. Empty results do not establish that documents do not
  exist. Hardware questions must not be replaced with prediction-model settings.

No indexed text, source metadata, embeddings, index format, 0.30 cosine cutoff,
SMART-identifier boundary, tool/result allowance, model or stored predictions changed.
Existing indexes work without rebuilding. The cosine cutoff and final hybrid score
are different quantities; a final score below 0.30 does not imply a lowered cutoff.

## Verification

| Check | Result |
| --- | --- |
| Authored wording-routing cases | 13/23 before; 23/23 after |
| Unsupported controls within that set | 13/13 remain rejected |
| Original authored retrieval cases | 25/25 retained |
| Existing development documentation evidence | 25/26, unchanged |
| Previously held-out documentation cases | 10/10 retained; reused as regression checks |
| Coverage hardware/citation boundary violations | 0 |
| Focused retrieval/MCP/agent checks | 81 passed; database case left for complete suite |
| Complete backend suite with real isolated PostgreSQL and outbound guard | 375 passed; zero failures/errors/skips |
| Frozen artifact checksums | 45/45 |
| Original source hashes and anchors, downloads disabled | 7/7 |

The complete suite initially found one brittle fixture: a full-history test assumed
that exactly three 20,000-character answers fit, independent of system/tool text.
It now fills the actual default budget until rejection and verifies the rejected
turn makes no provider call and all accepted history remains readable. Application
limits were not increased. The separate mid-loop exhaustion test also passed.

## Live HTTP acceptance

Four final one-off questions used the configured live Anthropic provider and the
existing shared US$2 project ledger:

1. MG07 details: correct capacity/format, ambient range and workload with the three
   Toshiba passages; no substitution with prediction settings.
2. MG08 overview: the corresponding MG08 specifications and sources.
3. Screw torque: two bounded searches, then missing support acknowledged, no invented
   torque and no claim that documentation cannot exist elsewhere.
4. Warranty: related candidate material was not treated as warranty evidence; no
   warranty period was invented.

Source inspection and persisted terminal SSE replay passed. Frontend TypeScript and
a browser smoke check of the reloaded workspace also passed. Each final answer was
read qualitatively as well as checked for expected facts/abstention. The first live
probe had returned only capacity and an unrequested missing-specifications list;
that exposed the mixed overview/capacity query shape and was corrected before the
four final checks. The probe and final checks increased the local estimated ledger
by about US$0.007965. No allowance was reset. Only task-created verification chats
were deleted; existing chats and evidence remain intact.

These tests are explicitly invoked and are not application-startup tasks. Raw local
results are in ignored `.local-demo/retrieval-routing/`; the paid runner is an
external one-off verification helper, not a dependency of the app or test suite.

## Trade-off and remaining limits

The trade-off is favourable in the measured scope: supported overview wording now
finds the reviewed specifications while existing exclusions and unsupported controls
remain intact. A general semantic fallback is less selective than a keyword gate.
A warranty query can return workload or model-limitations passages even though they
do not establish warranty terms. Candidate flags and answer-level relevance checks
matter; the final live warranty answer abstained correctly.

The 23 wording cases are authored regression cases, not an independent evaluation.
The four final live answers are one run each, not a guarantee for every phrasing.
The existing numeric score-as-probability evidence miss remains; novel wording may
still fall below the cutoff or retrieve related but insufficient material. We did
not lower the cutoff or manufacture coverage to eliminate those limitations.

Reproduce the offline suite from `backend/` after setting a disposable loopback
`DRIVEPULSE_TEST_DATABASE_URL` and the existing `DRIVEPULSE_TEST_EMBEDDING_DIR`:

```powershell
.venv/Scripts/python.exe scripts/check_backend.py
```

See [knowledge setup and routing](../knowledge/README.md) for corpus/index preparation.
