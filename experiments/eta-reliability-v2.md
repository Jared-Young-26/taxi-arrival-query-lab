# ETA reliability follow-up

## Evidence boundary

The four pinned historical releases have already been inspected. This run is exploratory. Keep the existing classroom model and forecasts as the reference. Confirm any promotion on newly acquired, untouched dates with as-of weather and disjoint journey-level fitting, calibration, and evaluation roles.

## 1. Matched transformer weather ablation

Retrain the shipped prefix architecture from scratch in four leave-one-city-out folds at checkpoints 3, 5, and 8. Use identical whole-journey partitions, hash-selected samples, batches and seeds (63810 and 63811), retaining at most 2,000 fitting and 1,500 source-calibration journeys per source city. Use all pinned paired test journeys in the held-out city. Complete earlier journeys before the next role starts. Fit scalers and pinball loss on source training only. Use six epochs and the registered batch size, architecture, optimizer and quantiles. Use equal city weights in fitting. For weather-off, remove temperature, precipitation and wind entirely, including their columns in the initial context weights. Start both arms with identical shared weights and batch/dropout random streams. For each arm fit a separate source interval expansion and start-plus-13 isotonic calibration. Score MAE, CRPS, 80% interval coverage/width, Brier and selected-promise statistics by city, checkpoint, seed, and the retrospective 23-minute subgroup. Missing or unsupported training prefixes are explicitly excluded from both arms. The test must reproduce all pinned paired IDs.

## 2. Difficulty-aware long-trip intervals

Use the frozen Xi'an prefix forecasts and the same 800 completed local calibration journeys and 19,730 test journeys as the previous local experiment. At each checkpoint compare the frozen source interval, pooled local equal-tail signed conformal corrections, and the same signed corrections grouped by predicted total duration. Set the difficult-group boundary at the calibration median of predicted total duration. Fall back to pooled corrections for a group smaller than 100. Fit corrections to the 10th and 90th quantile errors separately via the one-sided finite-sample rank at 90%, and keep the resulting interval within model support and containing the median. Keep the existing fixed-event probabilities and atoms in all three arms so the experiment isolates the intervals. Report metrics for all, actual long, and predicted difficult journeys, plus paired-day estimates against source. Check whether overall coverage is closer to 80%, long coverage improves, and neither mean width increases by more than 10%. An estimated group-conditional coverage on these data is not a guarantee for actual long trips.

After the uncapped exploratory interval exceeded the long-trip width budget, add a sensitivity arm with a per-journey width limit of 110% of the frozen source interval. Shrink towards the unchanged median proportionally on both sides when needed. This arm uses the existing width limit and no additional outcome-based tuning. Treat the resulting coverage as exploratory.

## 3. Calibrated deadline curve

For the same frozen Xi'an model and local calibration/test cohorts, fit isotonic maps independently at each checkpoint and elapsed deadline 10, 13, 16, 20, 25, 30 and 40 minutes. Fit a shared-map comparison across deadlines. Constrain per-deadline predictions to nondecreasing order with an equal-weight isotonic projection over elapsed deadlines before scoring. Include raw CDF and the published event calibrator at minute 13 as references. Report Brier, calibration-in-the-large, count and realized arrival among 80% selections on the grid. Separately score the midpoint of every adjacent pair of calibrated deadlines using linear interpolation. Expose the artifact as opt-in research for the matching frozen model and city across the fitted range. Preserve raw queries at other deadlines and the default classroom event. Record monotonicity checks and separate calibration and forecast versions.

## Decision

Review changes by fold, checkpoint and seed before adopting weather. Require interval and selected-query guardrails alongside distribution accuracy. Validate the experimental deadline mapping on a fresh time period before promoting it.
