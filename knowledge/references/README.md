# Frozen internal reference revisions

These are source snapshots for provenance verification, not current setup guides.
For running DrivePulse, use [current documentation](../../docs/README.md).

Both originals were recovered from Git revision
`b7958fa194ea61bb4d9e3dfe8e65e7a244da867a`, restoring CRLF line endings to match
the already-recorded source SHA256 values exactly. No hash was replaced and no
passage was rewritten. Their original relative links were written for `docs/` at
that revision; consult the original Git revision for those historical destinations.
Old milestone/setup statements are retained as source evidence, not current product status.

| Reviewed source | Original path at that revision | Bytes | SHA256 |
| --- | --- | --- | --- |
| [drivepulse-shap-contract-v1](drivepulse-shap-contract-v1.md) | `docs/stored-explanations.md` | 6841 | `c424314766eb9d7350e47d5ec9b55af730a4a63eae288cc2f00ed7cfab6dcb5b` |
| [drivepulse-demo-evidence-v1](drivepulse-demo-evidence-v1.md) | `docs/demo-dataset.md` | 11688 | `ae069b5721f807d91fe98e32d85a25e03f5a064fe76dccf4cf7ac692544beb32` |

The source IDs, original hashes, review dates, reviewed JSON passages and passage
checksums remain unchanged. `knowledge/sources.json` now points to these protected
copies rather than mutable installation guides. `.gitattributes` disables newline
conversion for this directory on every platform. Do not edit these snapshots;
create and review a new source revision if interpretation contracts change.

The changed source paths alter the corpus fingerprint even though embedding input
text is unchanged. Build `knowledge/processed/index-v3.sqlite3` for fresh ingestion
using the current knowledge guide. The SQLite engine/schema version remains v2;
v3 in the filename identifies this corpus/provenance revision, not a storage migration.
Do not replace or migrate an existing v2 index automatically. Existing indexes
remain readable with their stored metadata; new ingestion at an old path must
reject the changed fingerprint. Keep an old index only for reproducing its original run.

Recovery/review: issue #47, 22 October 2026. The seven reviewed passages from
these originals were compared with their source sections and current contracts:
saved-status separation, exploration/warm-up boundaries, NULL/zero distinctions,
telemetry versus features, sample limitations, SHAP scale and exact references
remain applicable. This does not establish independent answer quality or new
manufacturer encoding evidence.

## Repair verification — 22 October 2026

- All seven original-source hashes passed with outbound source downloads disabled;
  existing verified manufacturer/manual caches were copied into this worktree.
- All original SHA256 values and all 41 reviewed passage-file bytes are unchanged.
- Fresh `index-v3.sqlite3`: 41 inserts; repeated ingestion: zero inserts.
- Original authored retrieval: 25/25. Existing coverage set: 25/26 development
  documentation cases and 10/10 held-out, with zero boundary violations. These
  reproduce the existing limits; they are not new independent validation.
- 36 focused retrieval/coverage tests passed. The PostgreSQL-only case was
  deselected; no complete backend/database suite was run for this repair.
- Attempting new-corpus ingestion into a copied old index rejected the fingerprint
  mismatch without modifying that copy. The actual existing index SHA256 is unchanged.
- Git clean-filter checks with `core.autocrlf=true` preserve both reference blobs;
  frozen files are protected by `-text`. Existing index files/services are untouched.

Reproduce original-source verification from `backend/` after the documented setup:

```powershell
.venv/Scripts/python.exe -m drivepulse.knowledge verify-sources --corpus ../knowledge
```

Fresh index setup and evaluation commands are in the knowledge guide. Source
verification downloads pinned public originals only when its local cache is absent;
retrieval serving and the recorded repair verification do not download them.
