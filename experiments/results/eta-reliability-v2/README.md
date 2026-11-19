# ETA reliability follow-up results

All results are exploratory and use the previously inspected v0.1.0 historical evidence. See the [protocol](../../eta-reliability-v2.md) for the paired splits and predeclared decision rules.

## Transformer weather ablation

The 16 retrains issued 396,168 held-out forecasts across 33,014 journeys. Columns below show average weather-on minus weather-off differences across the two seeds and three checkpoints, with equal weight per comparison. Negative differences are improvements.

| Held-out city | Journeys | Δ MAE (min) | Δ CRPS (min) | Δ Brier | Weather-on Brier wins |
| --- | ---: | ---: | ---: | ---: | ---: |
| Porto | 6,417 | −0.192 | −0.110 | +0.0006 | 2/6 |
| San Francisco | 6,758 | +0.081 | +0.034 | +0.0107 | 0/6 |
| Chengdu | 109 | +2.381 | +1.579 | +0.1092 | 0/6 |
| Xi'an | 19,730 | +0.050 | +0.021 | +0.0062 | 0/6 |

Weather-off is the stronger candidate for deadline reliability in this run. Porto's mean absolute error and CRPS favor weather-on. Small Chengdu support, retrospective weather, and geographic, provider, and period differences limit generalization. Evaluate on an untouched period before recommending a model change. See [metrics](weather_metrics.csv), [cohorts](weather_cohorts.json), and the [run receipt](weather_run.json).

## Difficulty-aware intervals

Fit on 800 completed local journeys and evaluate on 19,730 Xi'an journeys, including 5,309 actual long trips. At minute 8:

| Method | Overall coverage | Long-trip coverage | Mean width (overall) | Mean width (long trips) |
| --- | ---: | ---: | ---: | ---: |
| Frozen source | 72.98% | 47.05% | 9.54 min | 13.75 min |
| Pooled local equal tails | 77.82% | 57.02% | 10.95 min | 15.15 min |
| Difficulty-aware equal tails | 76.73% | 68.79% | 10.49 min | 15.86 min |
| Difficulty-aware with width cap | 75.07% | 64.46% | 10.02 min | 15.00 min |

Difficulty-aware intervals increased long-trip coverage by 21.74 points, with a descriptive paired-day bootstrap interval of 20.02 to 23.61 points across four historical test days. Mean long-trip width increased by 15.4% and exceeded the 10% width guardrail. The added capped variant gained 17.40 points of long-trip coverage with 9.1% wider long-trip intervals and 5.0% wider intervals overall. Both variants hold atoms and event probabilities fixed, so deadline Brier and threshold selections stay equal to source. Confirm the capped result on a fresh period before changing the classroom interval. See [metrics](interval_metrics.csv), [parameters](interval_parameters.json), and [paired-day estimates](interval_paired_days.csv).

## Deadline curves

The projected curve was nondecreasing on all 59,190 issued Xi'an states. The average Brier score across three checkpoints and seven fitted deadlines fell from 0.12460 (raw) to 0.10296 (projected), with 18 of 21 fitted cells improved. Across six interpolation midpoints, Brier fell from 0.13692 to 0.11125, with 16 of 18 cells improved. Each checkpoint/deadline cell gets equal weight.

At minute 8 and the original 13-minute deadline, the frozen event calibrator scored 0.08445 and the projected curve scored 0.08510. Both selected 3,198 journeys at the 80% threshold and observed 89.74% arrival among those selected. At minutes 3 and 5, the projected curve lowered Brier but selected fewer trips. The comparator fitted one shared isotonic map per checkpoint. See [metrics](deadline_metrics.csv), [curve artifact](deadline_curve.json), and the [run receipt](run.json).

## Reproduce

Run from the repository root with the pinned evidence restored:

```sh
python -m taxi_arrival.transformer_weather --output outputs/transformer-weather-v2
python -m taxi_arrival.calibration.reliability_v2 --output outputs/eta-calibration-v2
python -m taxi_arrival.query_lab --research-calibration experiments/results/eta-reliability-v2/deadline_curve.json --output outputs/query-lab-research.html
```

In the generated lab, choose Xi'an and **Research · calibrated deadline curve**. Deadlines run from 10 to 40 minutes after start. Values at other deadlines inside this range are interpolated estimates. The original default event remains separately available. The local service supports the same research curve in its API when started with `--research-calibration`; the research pane uses the embedded curve so it remains usable offline.
