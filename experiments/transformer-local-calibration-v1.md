# Xi'an local calibration of the frozen prefix transformer

Protocol v1 · 2026-11-17 · exploratory historical evaluation · frozen before new intervention scoring

## Question and inputs

Does a fixed amount of earlier Xi'an experience improve the existing source-only transformer's deadline reliability, including the long-trip tail? Use the frozen v0.1.0 prefix model, its fitting-only normalizer and source calibrators, and the pinned qualified trajectories, checkpoint context, issued forecasts and atoms. Use seed 63810. The source training cities are Porto, San Francisco and Chengdu. Their original fitting and calibration roles stay as declared in [the attention protocol](../attention_protocol.json). Preserve the matched tree comparison as historical context. It uses a different model and cannot establish the effect of this intervention.

All four current releases have been examined. The class experiment uses an already inspected held-out Xi'an period and supports exploratory claims. Confirmation requires a new untouched compatible period or city and its own frozen protocol. Keep the original protocols and pinned hashes unchanged.

## Cohort and label budget

Use checkpoints 3, 5 and 8. Each journey must have exactly one eligible past-only row at each checkpoint. Use the same whole-journey IDs across checkpoints and methods. Qualify using the pinned evidence and [forecast contract](../docs/DATA_CONTRACT.md). Use `Asia/Shanghai` for local cutoff dates.

| Role | Whole-journey cutoff | Selection |
| --- | --- | --- |
| Residual fitting | Qualified Xi'an `train` journeys completed strictly before local 2018-10-09 00:00 | 1,200 distinct journeys |
| Independent calibration | Qualified Xi'an `calibration` journeys started on or after local 2018-10-09 00:00 and completed strictly before 2018-10-12 00:00 | 800 distinct journeys |
| Evaluation | Pinned paired Xi'an `test` forecast identities, local starts October 12–15 | All eligible IDs at their natural frequency |

Select local IDs by ascending hexadecimal BLAKE2b-64 digest of UTF-8 `63810:{trip_id}`, then trip ID for ties. Verify disjoint roles, strict label cutoffs, unique keys, all three checkpoints and matching evaluation identities before fitting. Fail the run if a required pool is undersized or a pairing check fails. Write a split/selection manifest and hashes. Read fitting/calibration labels only when needed. Preserve outcome-free predictions before joining evaluation labels.

The pinned-cache preflight found 39,666 fitting candidates, 11,816 calibration candidates and 19,730 evaluation journey IDs. The evaluation ID set matches the outcome-free issued forecast snapshot. These are eligibility counts, with no intervention scoring.

## Methods

1. **Frozen source.** Use the saved source-only transformer forecasts, original interval expansion, and checkpoint/event isotonic calibration.
2. **Local calibration.** Hold the atoms fixed. Fit a local 80% interval expansion and a checkpoint-specific isotonic event calibrator using the 800 calibration journeys.
3. **Residual shift and local calibration.** At each checkpoint, fit the median of actual minus predicted median remaining time on the 1,200 earlier fitting journeys. Apply that shift to every time atom, clip to `[0, 60 - checkpoint_min]`, and keep the original masses. Fit interval expansion and event calibration using the same 800 journeys as method 2.

Use the notebook's nonnegative interval score and higher empirical quantile at `min(1, ceil((n+1)*0.8)/n)`. Clip intervals to the same support. Use isotonic regression with out-of-range clipping on the raw probability of arrival by start + 13 minutes. Fit separate versions by method and checkpoint. Record the event label and fitted values with issue versions. A probability of at least 0.8 with the fixed query tolerance qualifies. There is no target retraining or evaluation-set tuning.

## Scoring and interpretation

- Primary comparison is method 3 vs method 1 at minute 8, on the paired cohort. Report all methods at 3/5/8 on all journeys and fixed long trips with actual total duration ≥23 minutes. Report counts, MAE, finite-distribution CRPS, nominal 80% coverage and width, event Brier, number and share selected, mean promise, observed success and signed promise gap. Empty selection rates and missing subgroup rates are undefined.
- Report per-local-day paired differences for the primary measures and the number of days. Bootstrap days with 2,000 resamples and seed 63810 for descriptive intervals. The limited historical days constrain precision.
- To recommend the intervention for the classroom default, require a smaller absolute gap to 80% overall interval coverage, no higher overall Brier score, long-trip coverage no more than 2 percentage points below source-only, mean interval width no more than 10% wider in either group, and a nonempty selected set of at least half the source-only count. Report adverse tail or selected-promise behavior even when these engineering guardrails pass. Report all arms and keep source-only as the demo default until results are reviewed.
- Log batch inference and local fitting time separately, together with platform, versions and label counts. Database write/query and freshness experiments use their own comparison in the [roadmap](../docs/ROADMAP.md).

Publish compact metrics, versions and split provenance with the eventual run. This document records a design and contains no intervention results. Any design revision must receive a new version that records whether outcomes had already been inspected.
