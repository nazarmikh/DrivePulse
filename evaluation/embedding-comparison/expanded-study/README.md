# Expanded embedding selection — issue #61

Start with [the report](report.md). The recommendation is **Arctic XS as the
practical semantic encoder**, with **BM25 the strongest measured standalone
retriever**. Neither has replaced the production MiniLM pipeline.

This extends the pilot in the parent folder. It preserves the initial failed E5
selection, exploratory grouped-CV analysis and freshly frozen confirmation as
separate stages. Do not collapse them into a claim of one independently human-
validated trial. All relevance labels are agent-authored and self-audited.

## Records

- [Selection criteria and protocol](inputs/protocol.json).
- [Source-first label audit](inputs/label-audit.json) and [all main cases](inputs/cases.json).
- [Fresh confirmation settings](fresh-inputs/final-settings.json), fixed before scoring.
- [Six-model identities and hashes](models.json).
- [First confirmation and uncertainty](recorded/main/summary.json).
- [Grouped calibration stability summary](recorded/main/calibration-stability-summary.json).
- [Fresh confirmation](recorded/fresh/summary.json) and [paired intervals](recorded/fresh/analysis.json).
- [Exploratory fallback tradeoff](recorded/fresh/fallback-exploratory.json).
- [Repeatability verification](recorded/repeat-verification.json).

Full CV predictions are stored as a deterministic gzip file to avoid checking in
8.5 MB of repetitive JSON. Its uncompressed SHA256 is recorded in the research
manifest. The numerical-repair record distinguishes this corrected artifact from
the historical pre-repair hash retained in the original fresh settings. Other results are readable JSON.
Model binaries, vectors and environments are local/ignored, not committed assets.

## Reproduce

Use the isolated environment from the parent's [setup guide](../README.md), never
install PyTorch into the application environment. These scripts reuse the parent's
encoder implementation, with official BGE/E5 pooling/prefix settings added in
`study.py`. No PostgreSQL server, API key or paid calls are required.

From the repository root, after the parent's environment setup:

```powershell
$repo = (Get-Location).Path
$pilot = Join-Path $repo 'evaluation/embedding-comparison'
$studyCode = Join-Path $pilot 'expanded-study'
$out = Join-Path $repo 'evaluation/results/embedding-selection-v2'
$assets = Join-Path $out 'assets'
$main = Join-Path $out 'study-reviewed'
$additional = Join-Path $studyCode 'additional-models.json'
$py = '<absolute path to your isolated benchmark Python>'

& $py "$pilot/fetch_pinned_models.py" --lock "$studyCode/models.json" --assets $assets
New-Item -ItemType Directory -Force $main | Out-Null
Copy-Item "$studyCode/inputs/*" $main
& $py "$studyCode/run_blocks.py" --repo $repo --study $main --assets $assets --additional $additional
& $py "$studyCode/run_decisions.py" --phase select --repo $repo --study $main --assets $assets --additional $additional
& $py "$studyCode/run_decisions.py" --phase confirm --repo $repo --study $main --assets $assets --additional $additional
& $py "$studyCode/analyze.py" --study $main
& $py "$studyCode/diagnostics.py" --repo $repo --study $main --assets $assets --additional $additional
& $py "$studyCode/calibration_stability.py" --repo $repo --study $main --assets $assets --additional $additional

$fresh = Join-Path $out 'fresh-confirmation'
New-Item -ItemType Directory -Force $fresh | Out-Null
Copy-Item "$studyCode/fresh-inputs/*" $fresh
& $py "$studyCode/run_final_confirmation.py" --repo $repo --study $fresh --assets $assets --additional $additional
& $py "$studyCode/final_analysis.py" --study $fresh
& $py "$studyCode/fallback_diagnostic.py" --study $fresh
& $py -m pytest --rootdir $studyCode --confcutdir $studyCode "$studyCode/test_study.py" -q
```

Check each command's exit status; a failed stage must not be reported as passed.
`--resume` on `run_blocks.py` reuses completed timing blocks, and on
`run_final_confirmation.py` reuses completed encoder caches. For a fresh timing
comparison, use a new output directory instead. These are one-off research tools;
they do not run during application startup or normal backend tests.

The source-first preparation/audit scripts are preserved to explain question
authorship. Reproduction should use the frozen `inputs/` and `fresh-inputs/`
snapshots above, rather than reauthoring labels after seeing results.
