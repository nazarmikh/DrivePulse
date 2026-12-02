> Pilot record: the expanded six-encoder investigation supersedes this provisional
> recommendation. See [the stronger study](expanded-study/report.md) for the Arctic
> recommendation, lexical baseline and remaining evidence limits.

# Local embedding comparison — issue #61

This is an offline research tool, separate from the application runtime. It does
not change the production encoder, index, PostgreSQL data, API configuration or
spending allowance. It never calls an LLM. Model binaries and the isolated Python
environment belong in ignored/local experiment output, not Git.

## Result

**Retain the pinned MiniLM model for the current corpus.** The measured alternatives
do not provide a sufficient full-pipeline quality/resource advantage in this study.
This is evidence for a bounded engineering choice, not proof of universal model
superiority. See [report.md](report.md) and [recorded/summary.json](recorded/summary.json).

| Model | Reason for comparison |
| --- | --- |
| MiniLM-L6-v2 | Existing baseline; keeping it is a valid outcome. |
| Arctic Embed XS | Similar size/dimension, retrieval-focused training. Tests a low-overhead alternative. |
| Jina v5 Text Nano retrieval | Newer, intermediate-size retrieval model. Tests whether added capacity helps. Noncommercial license. |
| Qwen3-Embedding-0.6B | Larger, instruction-aware quality reference that still fits the measured laptop. |

Exact revisions, artifact SHA256 values, licenses and official model-card links are
in [models.json](models.json). Candidates were not selected as an exhaustive list
of the newest models or leaderboard winners. The optional EmbeddingGemma candidate
was not included in this four-model experiment.

## Experiment boundaries

- Seven reviewed sources, 41 unchanged passages. Document input remains source
  title, section heading, then passage text.
- 107 development/regression cases, including formerly held-out cases that had
  already been inspected. They are not claimed as fresh validation.
- 36 new, agent-authored reserved test questions: 24 answerable and 12 unsupported.
  Questions, expected passage groups and protocol were frozen before candidate
  retrieval scores were obtained. This measures new wording on the same corpus,
  not generalization to unseen documents, domains or independently authored users.
- Two modes: unfiltered cosine retrieval and the actual `KnowledgeIndex.search`
  hybrid function. An in-memory row provider replaces storage only. Production
  hardware/topic/SMART guards, query rewriting and ranking weights stay unchanged.
- Each mode/model selects its own cutoff using development cases only, on the
  same declared grid. Test scoring checks frozen settings and the retrieval-source
  hash. The existing production cutoff is never rewritten.
- CPU float32, two intra-op threads, batches of eight; no truncation. Query latency
  uses 20 fixed supported development questions, three individual repetitions.
- MiniLM/Arctic/Jina use ONNX Runtime. Qwen uses PyTorch SDPA. Their runtime costs
  describe these configurations, not architecture in isolation.
- Pooling and prefixes follow the pinned official model configurations: masked
  mean for MiniLM, CLS plus query instruction for Arctic, last non-padding token
  plus `Query:`/`Document:` for Jina, last token with left padding plus the supplied
  retrieval instruction for Qwen. Outputs are L2 normalized. Batch-versus-single
  checks guard padding/pooling mistakes.
- No custom model Python is executed. Jina's published ONNX graph and tokenizer
  are used directly; Qwen loads through Transformers with `trust_remote_code=False`.

The inputs are frozen in [inputs/](inputs/), and the chosen settings are recorded
in [recorded/settings-frozen.json](recorded/settings-frozen.json). Input checksums
exclude no test cases. Per-case returned passage IDs remain inspectable.

## Reproduce on Windows / Python 3.11

Run from the repository root. The normal backend and pinned MiniLM files must
already be prepared as described in the project's knowledge setup guide. This
benchmark does **not** need PostgreSQL, the demo export, an API key or a running app.
Allow a few GB of disk for the model files/environment. The larger CPU run takes
several minutes on the recorded machine.

```powershell
$repo = (Get-Location).Path
$bench = Join-Path $repo 'evaluation/embedding-comparison'
$out = Join-Path $repo 'evaluation/results/embedding-comparison'
$assets = Join-Path $out 'assets'
uv venv "$out/.venv" --python 3.11
$py = Join-Path $out '.venv/Scripts/python.exe'
uv pip install --python $py torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install --python $py -r "$bench/requirements.lock.txt"
& $py "$bench/fetch_pinned_models.py" --assets $assets
& $py "$bench/prepare_benchmark.py" --repo $repo --output $out

foreach ($model in @('minilm', 'arctic', 'jina', 'qwen')) {
    & $py "$bench/benchmark.py" encode --model $model --repo $repo --study $out --assets $assets
    if ($LASTEXITCODE -ne 0) { throw "Encoding failed: $model" }
}
& $py "$bench/run_scoring.py" development --repo $repo --study $out --assets $assets
if ($LASTEXITCODE -ne 0) { throw 'Development selection failed' }
& $py "$bench/run_scoring.py" test --repo $repo --study $out --assets $assets
& $py "$bench/summarize.py" --study $out
# Optional post-hoc ranking-only diagnostic; does not select or change settings:
& $py "$bench/diagnose.py" --repo $repo --study $out

$env:DRIVEPULSE_BENCHMARK_REPO = $repo
& $py -m pytest --rootdir $bench --confcutdir $bench "$bench/test_benchmark.py" -q
```

If your network uses Windows-managed certificates, add `--system-certs` to `uv`
commands; keep certificate verification enabled. CPU PyTorch has its own package
index. `requirements.lock.txt` records the remaining exact experimental packages;
it is independent of the application `backend/uv.lock`. Other operating systems
may need a platform-specific package lock and have not been tested here.

`vectors.npz`, query caches and downloaded weights remain in the ignored output
directory. With those caches retained, rerun scoring without reloading models.
The tracked `recorded/` folder contains the observed measurements, identities,
settings and per-case results, not binaries. Re-running the same test questions
does not make them a fresh holdout again. New tuning should use new validation.

## Interpreting the metrics

Complete evidence coverage requires **every labelled evidence part** to appear in
the bounded results. Part recall counts the parts individually; MRR@5 records
the first matching required passage. Unsupported-result rate counts nonempty
candidate sets for questions whose answer is absent. It does not measure whether
an LLM subsequently refuses, qualifies or hallucinates an answer.

Two test cases require overlapping caveat sources; a partial result may already
support a useful answer. Therefore 20/24 complete-source coverage must not be
reported as 83% answer accuracy. Relevance labels need human review for a stronger
claim. Similarity cutoffs are calibration settings, not factual confidence scores.
