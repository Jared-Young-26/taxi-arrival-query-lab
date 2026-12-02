> **Historical development findings.** See `FINAL_INVESTIGATION.md` for the completed fourth-city investigation.

# Experiment findings: probabilistic taxi arrival reliability

**Class proposal:** We study whether taxi arrival probabilities remain trustworthy across trip lengths and cities, and whether a model can work somewhere it has never seen before.

## What is finished

The Porto imbalance experiment, the same modelling pipeline for San Francisco and a limited Chengdu pilot, a source/target transfer matrix, three-city pooled learning, and probability-based arrival queries are executed. There are **18,374 later development journeys** in evaluation. **The fourth-city evaluation has not run.** Xi’an's author sample is downloaded and unopened; a full compatible release still needs qualification.

Open [the complete illustrated notebook](../docs/MULTICITY_RESEARCH_NOTEBOOK.html) or [the editable notebook](../notebooks/00_multicity_research.ipynb). The city companions repeat the same review structure from saved measured outputs.

## 1. Exactly what we predict

At three minutes into a journey, the destination is supplied. Past GPS, relative distance/progress, observed motion, clock and prediction-hour weather produce a **remaining-time distribution**. The model gives a median ETA, an interval, and a probability of arriving within ten more minutes. Actual sampled endpoint time supplies the later observed outcome.

All retained journeys last 6–60 minutes in total. This is an offline cohort defined after completion, not a production rule that can know future total duration. Occupancy-derived sources have sampled pickup/dropoff boundaries, not precise taximeter labels. No future path geometry, final distance/duration or city/taxi identity enters the predictor matrix.

Each city joins its own weather at its own UTC prediction hour. The three source periods are **separate retrospective studies**, combined by common feature columns for pooled learning. They are not a join of unrelated trips and weather dates.

| City / local source period | Train | Calibrate | Test | ≥20 min remaining in test |
| --- | --- | --- | --- | --- |
| Porto / Jan 2014 | 17,100 | 5,605 | 8,006 | 551 |
| San Francisco / May–Jun 2008 | 41,358 | 12,757 | 10,202 | 286 |
| Chengdu / Aug 2014 author sample | 2,661 | 590 | 166 | 0 |

Chengdu is selected/resampled author data with minute-resolution clock reconstruction. **Its test set has no ≥20-minute remaining journeys**, so it cannot yet replicate long-trip reliability. Source/provider/year/season/selection differences prevent causal city rankings. See [source notes](../docs/SOURCE_NOTES.md).

## 2. Porto: weighting helps long-trip error but leaves probabilities unreliable

“Long” here means **at least 20 minutes remaining at the three-minute checkpoint**. The same natural test journeys evaluate every variant. Weighting changes loss influence during training; the corrected variant approximately divides forecast mass by the corresponding training-duration weight to restore a natural prior.

| Variant | All-trip MAE (min) | Long-trip MAE (min) | Long-trip 80% coverage | Long-trip interval width (min) | 10-min Brier |
| --- | --- | --- | --- | --- | --- |
| Natural | 2.973 | 14.16 | 31.4% | 14.41 | 0.1410 |
| Weighted | 3.057 | 12.48 | 51.0% | 18.13 | 0.1418 |
| Weighted + prior correction | 2.990 | 13.88 | 36.1% | 15.47 | 0.1422 |

Weighting reduces long-trip MAE by **11.9%** (14.16 → 12.48 min), while worsening the overall average (2.97 → 3.06 min). Its long-trip interval coverage is only **51.0%**, far below the advertised 80%. These are substantial remaining errors, not accurate real-time predictions already achieved.

Prior correction mostly moves point error back toward the natural model; it does not solve the tail. Negative signed errors show systematic underprediction. Larger adjusted intervals alone are not evidence of reliable probabilities.

| Comparison against natural | Population | MAE change (min) | Paired day-resampling 95% interval |
| --- | --- | --- | --- |
| Weighted | All trips | +0.084 | [+0.061, +0.117] |
| Weighted | ≥20 min remaining | -1.686 | [-1.923, -1.424] |
| Weighted + prior correction | All trips | +0.017 | [+0.004, +0.028] |
| Weighted + prior correction | ≥20 min remaining | -0.279 | [-0.387, -0.192] |

Negative MAE changes indicate improvement. Intervals resample the eight Porto test days with paired predictions. They are exploratory summaries from dates already examined in the original foundation; they do not capture every temporal/vehicle dependence or confirm another month's performance.

## 3. City replication: compare matched tasks and report source limitations

| City | Test episodes | MAE (min) | 80% coverage | CRPS (min) | 10-min Brier | Raw crossings |
| --- | --- | --- | --- | --- | --- | --- |
| Porto | 8,006 | 2.973 | 80.7% | 2.223 | 0.1410 | 21.7% |
| San Francisco | 10,202 | 1.874 | 80.5% | 1.394 | 0.0955 | 12.6% |
| Chengdu | 166 | 1.533 | 81.9% | 1.122 | 0.1248 | 68.1% |

MAE measures median ETA error; CRPS evaluates the raw finite time distribution; Brier evaluates the separately calibrated ten-minute event. Lower is better. Coverage is the fraction of actual outcomes inside the adjusted nominal 80% interval. None of these averages alone establishes conditional reliability.

Independent quantile fits cross before sorting, particularly on Chengdu. Sorting makes stored times ordered; it does not prove accuracy. Chengdu's small, short-trip test sample cannot establish easier city travel. Duration macro MAE averages observed bands only: its two-band score cannot be ranked against Porto/San Francisco's three-band scores. The charts leave missing bands unmeasured.

## 4. Source-only transfer exposes a calibration problem

| Source training / calibration → target | MAE (min) | 80% coverage |
| --- | --- | --- |
| Porto → Porto | 2.973 | 80.7% |
| Porto → San Francisco | 2.211 | 78.7% |
| Porto → Chengdu | 2.071 | 82.5% |
| San Francisco → Porto | 3.232 | 71.5% |
| San Francisco → San Francisco | 1.874 | 80.5% |
| San Francisco → Chengdu | 2.101 | 74.1% |
| Chengdu → Porto | 3.673 | 62.4% |
| Chengdu → San Francisco | 2.125 | 75.2% |
| Chengdu → Chengdu | 1.533 | 81.9% |

Off-diagonal predictions use the source city's training and calibration only. The target outcomes measure performance and do not fit that transfer model. Reasonable point error can coexist with weak interval coverage. This is development transfer across different source years, not the untouched fourth-city trial or a historical live deployment.

## 5. Pooling does not automatically improve this baseline

| City | Local MAE (min) | Pooled MAE (min) | Local 80% coverage | Pooled 80% coverage |
| --- | --- | --- | --- | --- |
| Porto | 2.973 | 3.034 | 80.7% | 79.7% |
| San Francisco | 1.874 | 1.919 | 80.5% | 79.8% |
| Chengdu | 1.533 | 1.676 | 81.9% | 69.3% |

Each city has equal total training influence in the pooled model. Calibration uses the natural pooled records, whose composition is uneven. The local model has lower point MAE in each city in this run; the pooled model's Chengdu interval coverage deteriorates. The reported pooled results concern **later trips in cities seen during training**. They provide no measured Xi’an result.

The predeclared natural pooled model is saved for a later zero-shot evaluation. We retain every experiment and do not choose a winner using these test scores.

## 6. The probability objects support a clear database demo

For thirteen times tⱼ with normalized masses pⱼ, a raw deadline query sums **pⱼ where tⱼ ≤ deadline**. SQLite contains 18,374 forecast states and 238,862 time atoms. Its raw ten-minute sums agree with direct array calculation to a maximum difference of **0.00e+00**.

The application can select forecasts whose separately calibrated ten-minute arrival probability is at least 80%:

| City | Selected journeys | Mean predicted P(arrive ≤10 min) | Actual arrival share |
| --- | --- | --- | --- |
| Porto | 3,310 | 92.8% | 91.0% |
| San Francisco | 6,637 | 95.3% | 93.9% |
| Chengdu | 104 | 96.2% | 94.2% |

This query makes the research tangible: compare advertised confidence with recorded arrivals, and always show selected counts. SQL agreement establishes arithmetic, not real-world forecast accuracy. Fixed-deadline calibration does not calibrate every possible threshold or the whole CDF. Time atoms are not linked street-route alternatives; connected joint path/time inference remains separate work.

## 7. More context must demonstrate value

On the same Porto test cohort, MAE is **2.956 min without weather**, **2.973 with weather**, and **2.953 with weather plus local road context**. The changes are small and mixed. This baseline does not establish that weather improves prediction or causally explains delays. Road context is excluded from the portable model until the sources' coordinate/vintage conventions are adequately qualified.

## 8. The next research steps

1. Obtain broader qualified Chengdu and Xi’an passenger-journey coverage, with documented clocks, coordinate conventions and source selection. Preserve Xi’an's unused-outcome status.
2. Investigate long-trip undercoverage using features available while travelling and source-only chronological calibration experiments. Confirm changes on new Porto dates rather than repeatedly treating this exploratory test as fresh evidence.
3. Freeze the source model, feature contract and calibration. Evaluate the qualified fourth city once, without target-label adaptation, and report all measures including failures and sparse bands.
4. Treat any target adaptation as a separate study. Integrate connected local-road candidates and time uncertainty explicitly before making joint route/time queries.
5. Build the Query Lab around observed prefix, supplied goal, ETA distribution, deadline probability, and a visible reliability explanation. Results Explorer compares durations/cities; Algorithm Walkthrough explains feature and SQL processing.

Fleet comparisons require real fleet labels; taxi IDs, request channels and occupancy are not verified fleet identities. Independent traffic feeds, operational weather forecasts, emissions and dispatch optimization follow a credible arrival-reliability study.

## Literature and contribution

Cross-city ETA and imbalanced regression already exist. Our class contribution is a reproducible **past-prefix probabilistic journey benchmark** linking duration imbalance/city shift to arrival-query reliability. The source contract, measured unsuccessful outcomes and reserved-city protocol are part of the research evidence. Published scores with different route inputs/splits are not directly comparable. See [survey connections and primary papers](../docs/SURVEY_CONNECTIONS.md).

## Execution evidence

- Experiment completed: 2026-10-10T22:24:49.832068+00:00.
- Protocol SHA-256: `8fcf303c75d0d3c18bdf9a32831151a59f576198de92069f12bdee97c953146a`.
- All 10 recorded analytical reconciliations passed; inspect `outputs/run_metadata.json` for feature/code hashes and scope.
- Fourth-city outcomes evaluated: **No**. Test-score model selection: **No**.
- Everything remains in scratch; no ZIP, publication or group-workspace replacement.
