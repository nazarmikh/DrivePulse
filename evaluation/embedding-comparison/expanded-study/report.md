# DrivePulse: stronger embedding-model investigation

27 November 2026 · [issue #61](https://github.com/nazarmikh/DrivePulse/issues/61)

## Recommendation

**Arctic Embed XS is the practical semantic-encoder recommendation among the six
tested configurations.** This replaces the pilot's provisional recommendation to
retain MiniLM. It is a task-specific engineering choice, not a claim that Arctic
is the world's best embedding model or a statistically proven winner over E5.

**BM25 was the strongest measured standalone retriever for this small corpus.**
That is a separate, important finding. The evidence does not justify presenting a
vector-only pipeline as the best retrieval solution. Arctic provides useful
semantic complementarity, but a combined policy needs its own validation.

The production application still uses MiniLM. No encoder, index, database,
frontend, API configuration or spending allowance was changed by this study.

## What was improved

The pilot used 24 answerable reserved questions, one timing run per model and
mostly existing regression examples. Its full-pipeline result also mixed encoder
quality with topic rules that can exclude relevant passages. It was insufficient
to establish a strong model-selection conclusion.

This investigation adds:

- Six pinned local encoders: MiniLM, Arctic XS, BGE-small-en-v1.5, E5-small-v2,
  Jina v5 Text Nano retrieval and Qwen3-Embedding-0.6B. BM25 is a lexical control.
- **300 distinct question wordings**, covering every one of the 41 reviewed
  passages, 17 groups of hard unsupported facts, explicit encoding caveats and
  separate easy boundary controls. These are not 300 independent information needs.
- Source-first claim labels with sufficient-source alternatives, useful-context
  grades and an inspectable pre-scoring label-audit record. Redundant caveat
  sources are not required together. The labels are self-audited and agent-authored,
  **not independently human-adjudicated**.
- A development/selection/confirmation sequence, then explicit investigation of a
  failed selection, grouped calibration stability, and a freshly frozen confirmation.
- Three fresh-process timing blocks per encoder, with rotated/reversed order,
  identical category-balanced queries, bounded CPU threads and no concurrent
  model inference.
- Paired group-bootstrap uncertainty, weight sensitivity, a lexical baseline,
  production-policy diagnostics and complete machine-readable records.

## Candidate justification

| Candidate | Reason to include it |
| --- | --- |
| MiniLM-L6-v2 | The existing small, local production baseline. |
| Arctic Embed XS | Retrieval-focused training at approximately MiniLM's parameter count and the same 384 output dimensions. Tests improvement without a much larger encoder. |
| BGE-small-en-v1.5 | A compact retrieval-focused English encoder using CLS pooling and a retrieval query instruction. |
| E5-small-v2 | A compact English encoder trained for query/passage retrieval, with distinct prefixes and masked-mean pooling. |
| Jina v5 Text Nano retrieval | A newer, intermediate-size, retrieval-specialized alternative. Its noncommercial license is a deployment consideration. |
| Qwen3-Embedding-0.6B | A larger instruction-aware reference that is still feasible on the measured CPU laptop. |
| BM25 | Tests whether semantic embeddings are actually helping beyond lexical retrieval on the current small technical corpus. |

The shortlist spans training approaches and resource levels. It is not an
exhaustive search of every available encoder. Newness alone was not a selection
criterion. Exact revisions, file hashes, licenses and official links are in
[models.json](models.json). BGE and E5 usage follows their official cards:
[BGE](https://huggingface.co/BAAI/bge-small-en-v1.5),
[E5](https://huggingface.co/intfloat/e5-small-v2).

Including a lexical baseline and task-specific evaluation is motivated by
[BEIR](https://arxiv.org/abs/2104.08663) and
[MTEB](https://arxiv.org/abs/2210.07316). Published leaderboard results justified
considering models; scores from incompatible benchmark versions were not treated
as a head-to-head DrivePulse comparison.

## Criteria fixed before scoring

The primary comparison removes topic/SMART gates, lexical bonuses and query
rewriting. It retains explicit hardware applicability, uses the same source-title,
section and passage input, and ranks the same 41 passages. This isolates a more
meaningful encoder comparison than the existing topic-filtered pipeline.

The quality score is:

`0.50 × claim completeness + 0.25 × graded nDCG@5 + 0.25 × correct empty results`

Completeness gets the greatest weight because an assistant cannot ground an answer
without its required evidence. Ranking rewards placing useful evidence early.
Correct-empty behavior matters when the reviewed passages cannot answer a question.
This is a retrieval utility score, **not answer accuracy or factual confidence**.

Metrics are averaged within information-need groups, then within categories,
then across categories. The many similar SMART rows therefore do not overwhelm
hardware, diagnosis, feature engineering, model scope, SHAP and dataset questions.
Paraphrases remain together during grouped resampling and cross-validation.

Each model receives its own development-calibrated cosine cutoff. BM25 receives a
cutoff on its own lexical score scale. Exact score breakpoints are considered,
avoiding the pilot's coarse shared grid. These are retrieval cutoffs, unrelated to
the HDD predictor's research-flag thresholds.

Admissibility requires valid local embeddings, no paid embedding API, worst-block
p95 query time below one second and measured peak process RSS below 8 GiB. All six
passed. The limits leave room for the rest of the application on the 32 GB laptop;
they do not exclude Qwen to force a small-model result.

The predeclared practical tie margin is **0.01 absolute utility**. Within that
margin, repeated median latency decides, then memory. This rule does not favor the
incumbent: a test explicitly verifies it can choose Arctic over MiniLM.

## The initial selection failed—and was retained

The first 242 questions contain 58 development, 58 selection, 116 confirmation,
four caveat-stress and six easy boundary-control cases. All inputs and labels were
hashed before retrieval scoring.

E5 won the selection stage, and its choice and all cutoffs were frozen before
confirmation. Its confirmation utility fell to **0.669**, compared with Arctic's
**0.763** and MiniLM's **0.748**. Its cutoff rejected too much relevant evidence.
The predeclared instability flag was triggered. The original result and selected
E5 identity remain in the record; they were not silently rewritten as an Arctic win.

This matters: choosing a model from one small split and one optimized cutoff was
not robust enough. A high public benchmark score did not solve calibration.

## Calibration stability

After the failed confirmation, an explicitly **exploratory** analysis used five-fold
cross-validation repeated five times. All four wordings of an information need
were assigned to the same fold; thresholds were fitted only on the other groups.
There are 58 groups, not 232 independent examples. Overlapping CV repetitions are
not independent experiments, and this stage is not a new untouched test.

| Encoder / control | Mean grouped-CV utility | Range across five repeats | Median query time | Peak process RSS |
| --- | ---: | ---: | ---: | ---: |
| MiniLM | 0.760 | 0.747–0.770 | 7.5 ms | 0.216 GiB |
| Arctic XS | **0.784** | 0.772–0.789 | **10.2 ms** | **0.215 GiB** |
| BGE small | 0.763 | 0.737–0.773 | 17.5 ms | 0.258 GiB |
| E5 small | **0.791** | 0.785–0.792 | 15.6 ms | 0.258 GiB |
| Jina Nano retrieval | 0.758 | 0.749–0.769 | 61.0 ms | 0.641 GiB |
| Qwen3 0.6B | 0.701 | 0.697–0.707 | 566.9 ms | 3.656 GiB |
| BM25 control | **0.860** | 0.851–0.863 | Not measured in the encoder timing protocol | No embedding runtime |

E5 and Arctic were within the fixed one-point margin. Arctic was therefore chosen
by the latency rule. It was about one third faster than E5 in this configuration,
used the same existing ONNX runtime family as the app and had a smaller artifact.
MiniLM was faster still, but was outside the practical quality-tie margin.

The older pilot's slight Arctic-over-MiniLM timing advantage did not persist with
the new balanced query mix. Memory differences between those two are negligible;
the recommendation does not depend on a rounded few-MiB difference.

## Fresh confirmation of the practical recommendation

Arctic and the median grouped-CV cutoffs were frozen before another **58 new
wordings** were scored: one for each of the 41 supported needs and 17 unsupported
groups. The leading small alternatives, MiniLM and E5, and the lexical control
were included. Other encoders already had six-model confirmation and repeated CV;
they were not silently omitted from the overall investigation.

| Configuration | Complete supported questions | Unsupported questions returning candidates | Macro nDCG@5 | Utility |
| --- | ---: | ---: | ---: | ---: |
| MiniLM | 26/41 | 5/17 | 0.760 | 0.660 |
| **Arctic XS** | **27/41** | **2/17** | 0.776 | **0.752** |
| E5 small | 27/41 | 6/17 | **0.901** | 0.736 |
| **BM25** | **34/41** | **1/17** | **0.904** | **0.894** |

Arctic retained the highest fresh utility among the checked encoders, so the
practical recommendation's instability flag was not triggered. E5 ranked relevant
passages better before thresholding, but had more unsupported nonempty results at
its fixed cutoff. The table does not establish that Arctic wins every quality metric.

Paired group-bootstrap descriptive 95% intervals for Arctic's utility difference:

- Versus MiniLM: **+0.092**, interval approximately **+0.001 to +0.184**.
- Versus E5: **+0.016**, interval **−0.047 to +0.079**.
- Versus BM25: **−0.142**, interval **−0.237 to −0.045**.

These are conditional benchmark-stability intervals, not probabilities of universal
superiority. Arctic/E5 remain a practical tradeoff rather than a proven statistical
ordering. The independently authored/human-judged validation needed for a stronger
real-user claim is still absent.

## Why keep a semantic component at all?

Arctic answered **six** fresh evidence-retrieval cases that BM25 missed, including
surrounding-air temperature paraphrases and several interpretation questions.
BM25 answered thirteen that Arctic missed. This demonstrates complementary
capabilities; neither subsumes the other.

A post-hoc, deterministic diagnostic used BM25 first and Arctic only when BM25
returned nothing, with the already frozen thresholds. It retrieved complete
evidence for **38/41** supported questions, versus BM25's 34/41, but returned
candidates for **3/17** unsupported questions instead of 1/17. Its utility was
0.894, essentially tied with BM25 alone. It was designed after inspecting
complementarity and is **exploratory**, not a prospectively validated hybrid or
an implemented application change. The oracle union would cover 40/41, but an
actual retriever cannot know which answer was missed, so that is not a success rate.

The defensible next retrieval experiment is a lexical/semantic policy with
independent validation, not simply installing a larger encoder. Current topic
rules also remain a separate issue: an encoder cannot rank a passage a rule has
already excluded. Production-policy diagnostics preserve and expose that problem.

## Operational and reproducibility boundaries

- Hardware: Intel i7-13700H, 14 cores / 20 logical processors, 31.53 GiB installed
  RAM, Windows 11. Measurements use CPU float32 and two inference threads.
- Each timing block uses the same 24 category-balanced development queries twice,
  in a shuffled order. The table uses the median of three block medians. RSS is
  process high-water resident memory, not total laptop RAM or a minimum requirement.
- ONNX Runtime is used for five small/intermediate encoders; Qwen uses PyTorch
  SDPA. Runtime/cache/background-load effects limit architecture-only comparisons.
- Model-specific prefixes, pooling, padding and normalization follow the pinned
  configurations. Batch/single parity and finite unit-length vectors are checked.
  No custom model Python is executed. No inputs are silently truncated.
- No LLM was run. Candidate false positives are not measured hallucinations.
  Queries reserve new wording on the same reviewed corpus, not new documents,
  new users, physical failure outcomes or a representative production fleet.
- The BM25 control is a simple deterministic k1=1.2, b=0.75 implementation with
  lowercase alphanumeric tokenization; it is not a tuned Elasticsearch baseline.
- Twelve focused evaluator tests pass. Cache-only reruns reproduce the recorded
  decisions and results. The application/backend suite was not rerun because
  no production implementation or dependency was changed.

The repeatability audit found two numerical issues: unordered BM25 term
accumulation and unstable floating-point comparisons on equal-quality CV cutoff
plateaus. Query terms are now sorted, and CV tie-breaks ignore differences below
`1e-12`; repeated CV metric accumulation also uses deterministic summation.
These are recorded numerical repairs, not new labels or a new optimization target.
Some exploratory fold decisions changed, so the corrected records are retained
rather than claiming every historical byte was unchanged. The first selected
model, the Arctic recommendation and the originally frozen fresh-confirmation
model/cutoffs remained unchanged. The fresh settings retain a historical hash
of pre-repair derived CV bytes; the corrected artifact has a new hash, explained
in `recorded/determinism-repair.json`.

## What the project can now defend

We compared six locally feasible encoders instead of choosing by release date.
We evaluated evidence coverage, ranking, unsupported-result behavior and repeated
resource cost, balanced across the actual documentation needs. An initially
selected model failed confirmation; that failure was retained and led to a more
stable calibration investigation. Arctic emerged as the practical small-encoder
choice and held up on fresh wording, while BM25 exposed the value of lexical
retrieval for this corpus. The evidence supports a bounded engineering decision,
not a claim that a particular neural encoder is universally superior.

Adopting Arctic would still require its proper CLS/query-prefix adapter, a new
versioned document index and integration tests. Matching 384 dimensions does not
make old MiniLM vectors compatible. This research does not perform that rollout.
