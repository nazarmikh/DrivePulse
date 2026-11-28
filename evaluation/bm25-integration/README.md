# Serving-profile retrieval audit (#62)

This explicit offline check evaluates the actual BM25 serving rules against the
expanded comparison's recorded questions. It also verifies the BM25 score formula
against the research implementation before applicability/rewrite rules. Expected
passages, input hashes and cutoff remain unchanged. No database, embedding model
or LLM request is needed.

From the repository root, using the prepared backend environment:

```powershell
backend/.venv/Scripts/python evaluation/bm25-integration/verify.py
```

The script verifies frozen input hashes and rewrites `results.json`. The result
separates the original study splits and the later fresh-wording splits. Those
questions have already been inspected: these are repeatable regression results,
not a new unseen validation set. `complete_cases` requires at least one expected
passage for every required evidence part. `nonempty_unsupported` counts unsupported
questions returning any candidate; this is not a measurement of generated claims.

The new serving profile includes short identifier/specification compatibility
rules and no broad topic gate. These results must not be substituted for the
historical six-encoder study's original measurements. Read the
[integration guide](../../docs/bm25-retrieval.md) for the separate original-25 and
coverage-regression results, setup checks and remaining limitations.

For the older sets, with a migrated disposable database and a prepared BM25 index,
run from `backend/`:

```powershell
python -m drivepulse.knowledge evaluate --corpus ../knowledge --index-id reviewed-bm25-v1
python -m drivepulse.knowledge evaluate-coverage --corpus ../knowledge --index-id reviewed-bm25-v1 --split development
python -m drivepulse.knowledge evaluate-coverage --corpus ../knowledge --index-id reviewed-bm25-v1 --split held_out
```

Historical reports and their provenance are retained. No source text or expected
answer was changed to improve the measured result.
