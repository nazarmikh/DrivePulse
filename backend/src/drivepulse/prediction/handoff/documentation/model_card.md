# Model card: retained historical shared seven-day reference



Intended use: bounded historical replay inference on precomputed causal Gold-v1 snapshots for the two Toshiba families. Not calibrated risk, failure diagnosis, RUL, deployment or maintenance recommendation.

Target: failure_within_7d=1 only when a recorded event occurs at t+1 through t+7. A0 evaluation label requires all seven future calendar observations and no failure; unknown/censored outcomes are excluded, not labeled0. Failure-day and post-first-failure rows are not prediction rows. Historical training/validation additionally require t+7 no later than their information cutoff. Runtime scoring never needs or reads this future target.



## Training and selection

Training predictions January1–April23 2025, outcomes through April30. Purged validation predictions May1–May24, outcomes through May31. Historical HDD split assignments retained: failure month Jan–Apr=train,May=validation,June=test; non-failing H1 HDDs pmod(xxhash64(serial,42),100), buckets<70/train,<85/validation,otherwise/test. HDD membership is retrospective H1 assignment, not a claim of randomized real deployment.

56,518 sampled rows:1,948 positives/54,570 negatives,54,599 HDDs,301 independent failures (176 MG07/125 MG08). MG07 sample27,478 rows (1,104positive/26,374negative); MG08 sample29,040 (844positive/28,196negative). One seeded eligible negative date per eligible training HDD; all eligible positive rows. Positive base weight1/event-positive-row-count; multiplier181.29568106312297; negatives1. No double class weighting.

246 selected trees; upper limit1000, learning_rate.03,num_leaves15,max_depth5,min_child_samples100,subsample.8/freq1,colsample.8,reg_alpha.1,reg_lambda1,seed42. Early stopping75 using original binary_logloss plus average_precision (first_metric_onlyFalse). Training elapsed time not persisted; do not invent it. Complete first-fit native tree serialization was recovered with category metadata, without refit.



## Serving feature version and policy

Strict-slope-NULL correction preserves all79 names/order. OLS requires7/30 consecutive dates and7/30 finite values. Historical correction scope404cells/67keys/fiveMG08drives, June28/Aug18 2025; none in Jan–Apr training or these2026fixture dates. Original Gold/model files were not changed. Other historical feature behavior is preserved, including conservative contiguous-run deltas and NULL-skipping rolling measurements.

Saved Q1-2026 family operational0.5 policy is selected for this handoff because it belongs to this exact retained model, both families are enabled, and the existing verified inference fixture uses it. Calibration January1–March24,outcomesMarch31. Q1 policy freeze October5 2026 before original Q2 scoring. This is NOT the original May/global .9608339196771318 operational0.5 or an economic-policy threshold. No new threshold optimized.



## Main results under THIS policy

AP below is average_precision_score, NOT trapezoidal PR area. All eligible fleet evaluation rows; no downsampling. Q1 predictionsJan1–Mar24/Q2Apr1–Jun23,outcomesMar31/Jun30 respectively. Explicit cold startJan1/Apr1; continuous cooldown within each quarter, no monthly reset.



|Period|Family|Eligible rows|AP|Official detected/eligible failures|Early-only|Genuine misses|Mean/median official lead|Emitted false/1000negative days|

|---|---|---|---|---|---|---|---|---|

|Q1|ALL|6,317,624|0.03237|72/186|13|101|4.31/4.0days,n=72|0.42302|

|Q1|MG07|3,073,443|0.04369|43/86|7|36|4.49/4.0days,n=43|0.46275|

|Q1|MG08|3,244,181|0.02827|29/100|6|65|4.03/4.0days,n=29|0.38538|

|Q2|ALL|6,416,606|0.07096|165/271|31|75|4.51/5.0days,n=165|0.47295|

|Q2|MG07|3,096,533|0.08849|125/172|19|28|4.59/5.0days,n=125|0.54627|

|Q2|MG08|3,320,073|0.04883|40/99|12|47|4.25/4.0days,n=40|0.40459|



Official means emitted warning during D−7..D−1; early-only warnings are neither official detections nor genuine misses. A missed event has no emitted warning before failure. Partial warning windows remain separate from fully observed windows; events without eligible rows are coverage exclusions, not model misses. Known-negative drive-days include HDDs that fail later, not only never-failing HDDs.

Q1:186 eligible failure windows (153full/33partial). Q2:271eligible (175full/96partial), versus281 recorded failures,10excluded. Selected-family counts and coverage ledger totals are preserved in source records. MG08 is substantially weaker than MG07 under this same model/policy.

Training-HDD overlap: Q1 54,051/77,294 eligible drives; Q2 53,905/77,098. Those include139/185 eligible failed drives previously present in the training sample. This is later existing-fleet scoring, not an independent-drive holdout. All these periods have now been inspected development evidence, not fresh confirmation.

No calibrated probabilities, diagnosis of physical cause, causal maintenance benefit or proven financial savings. Public recorded failure does not establish repairs or maintenance history. Retain the economic no-additional-model-action decision. The historical original70.7% selected H1-test result used a different model/population/policy and is not this package’s performance claim.



## Export limitations

Databricks currently rejects new notebook runs as temporarily disabled and its warehouse could not process the targeted source-history query. Existing saved files remain accessible. Source history for the eight outcome examples is losslessly reconstructed from their observed raw-current feature columns; those are not freshly exported Silver BIGINT records. Never interpret absent eligible feature dates as an authoritative raw-observation gap. Seven full-history case anchors have independently supported calendar windows; the short-history case checks the saved declared run and causal NULL behavior but does not independently establish absence of a preceding Silver observation. Four additional original Silverv3 raw-history fixtures independently verify all79 feature calculations, including quarter-boundary context. No values/gaps are fabricated or filled.

This package is ready for snapshot inference integration; a direct source-Silver export for all outcome-case histories remains blocked. Full fleet preparation, source-history verification and repository integration are separate tasks.