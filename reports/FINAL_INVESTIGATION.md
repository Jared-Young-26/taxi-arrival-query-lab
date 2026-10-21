# Final investigation: trustworthy arrival queries across cities

## Decision and thesis

**Use `00_complete_investigation.ipynb` as the group’s main project investigation.** It connects the data contract, probability model, imbalance experiment, fourth-city transfer test and SQL processing measurements in one reproducible sequence. Previous notebooks are supporting appendices, not competing project proposals.

The original thesis was: **“We study whether taxi arrival probabilities remain trustworthy across trip lengths and cities, and whether a model can work somewhere it has never seen before.”** The result is qualified: the model transfers useful information beyond an unconditional prior, but its source calibration is not trustworthy in the tested fourth-city cohort. Duration weighting improves a tail error measure without resolving long-trip reliability. Efficient queries preserve numerical answers; they do not make inaccurate forecasts trustworthy.

This is a completed empirical baseline and course-project direction. It is not evidence that a universal taxi forecasting system has been solved, nor a demonstrated new state-of-the-art route algorithm.

## 1. What was actually evaluated

Each forecast observes at most the first three minutes of a complete recorded trajectory and assumes its endpoint is supplied. It uses portable goal-distance, past-motion, local-clock and same-city historical weather features. The outcome is remaining time to the **recorded endpoint**, not total fare duration or a predicted full future path.

Porto, San Francisco and Chengdu train the source model on their own earlier historical periods. The source model/protocol/calibration artifacts were hashed before Xi’an errors were opened. The accessible full UniTE-format Xi’an file contains 110,000 released trajectory segments and 9,514,287 GPS rows. Sequential cleaning retains **77,531** trajectories; **21,523** later trajectories on **2018-10-12, 2018-10-13, 2018-10-14, 2018-10-15** form the common final comparison cohort. Earlier Xi’an data is used only by the separately labelled local reference after recording the frozen source evaluation.

These cities occupy different years/seasons. Weather joins use each journey’s own UTC prediction hour. Combining the source examples learns a feature–outcome relationship; it does not merge unrelated calendar records probabilistically. Sensor cadence, sampling regime, episode boundaries and coordinate/time conventions differ and are part of the measured source shift.

## 2. H1 — Can duration weighting improve imbalanced long-trip prediction?

In Porto’s 8,006 natural test journeys, overall MAE changes from **2.973 to 3.057 minutes**. In the **551** journeys with at least twenty minutes remaining, MAE falls from **14.163 to 12.476 minutes**. The paired day-bootstrap difference is **-1.686 minutes**, with empirical 95% resampling interval **[-1.923, -1.424]** across 8 test dates.

**Verdict: supported for this Porto tail-error intervention, with a tradeoff.** The test population is unchanged and the loss weighting uses training labels only. The observed tail improvement is not an improvement on every metric: weighted long-trip 80% interval coverage is only **51.0%**, versus **31.4%** naturally trained. Higher tail weight also slightly worsens overall MAE. Chengdu has no ≥20-minute test episodes, so a three-city replication of the long-trip claim is incomplete. Source-city tests are exploratory because they were inspected previously.

The findings motivate studying imbalance and calibration together. They do not justify choosing models by actual duration at prediction time, duplicating long trips into test data, or claiming that balancing solves probabilistic reliability.

## 3. H2 — Do source-calibrated probabilities stay reliable in a new city?

The frozen source model’s nominal 80% interval covers **44.6%** of Xi’an outcomes, with mean width **7.89 minutes**. Across the four individual test dates, coverage ranges from **38.5% to 51.5%**. Coverage for the **5,323** ≥20-minute remaining journeys is only **3.2%**. Mean signed error is **-5.98 minutes**, meaning the model is systematically too optimistic.

The ten-minute event has Brier score **0.237**. The query selecting source-calibrated probability ≥80% returns **7,641** Xi’an forecast states. Their mean promised probability is **93.9%**, but only **64.1%** actually arrive in ten minutes. Selection is assessed on its own returned population; it is not inferred from the overall coverage number.

**Verdict: not supported in this fourth-city evaluation.** Neither a low average ETA error nor source-city calibration certifies trustworthy target probabilities. The discrepancy is large in the selected cohort, and the duration audit exposes severe tail undercoverage. The local reference reaches **77.0%** overall coverage, but only **56.3%** for longer remaining journeys, showing that local learning alone does not resolve every conditional reliability issue.

Interval expansion and ten-minute isotonic calibration are separate adjustments. We do not claim a calibrated full CDF, all-deadline guarantee or joint route/time posterior. Chronological dependence and city shift undermine the assumptions required for standard exchangeability-based coverage guarantees.

## 4. H3 — Does a three-city model work somewhere it has never learned from?

| Xi’an comparison on identical test records | ETA MAE (min) | CRPS (min) | 80% interval coverage | Width (min) | Ten-minute Brier |
|---|---:|---:|---:|---:|---:|
| Equal-city source prior; no trip features | 8.691 | 6.552 | 55.4% | 11.45 | 0.373 |
| Frozen three-city source model | 6.594 | 5.215 | 44.6% | 7.89 | 0.237 |
| Xi’an local reference; earlier target labels | 4.483 | 3.277 | 77.0% | 12.68 | 0.143 |

Transfer reduces MAE by **2.097 minutes (24.1%)** relative to the source prior. Its paired day-resampling interval for this difference is **[-2.158, -2.022] minutes**. The local reference reduces MAE a further **2.111 minutes**; it is not an unseen-city model.

**Verdict: useful predictive transfer is supported in this cohort; trustworthy universal transfer is not.** The finite distribution and event score also improve over the prior, but the source model remains much less reliable than advertised. Four dates from one target city cannot prove generalization to arbitrary cities or seasons. The local reference benefits from local labels and a larger local training cohort, so the gap is not a pure measure of geography.

Under the unselected −8-hour clock/weather sensitivity, frozen-model MAE is **7.004 minutes** and coverage **42.5%**. The large transfer reliability deficit persists under both conventions. This supports the robustness of that descriptive observation to this clock assumption, not proof that the primary timezone interpretation is correct.

## 5. H4 — Can probability queries be faster without changing their answers?

The full query prototype stores **39,897** forecast states, **518,661** time atoms and **159,588** exact cached deadline sums. Direct atom aggregation and cached SQL queries return the same IDs and probabilities, with maximum observed difference **0**.

For the ten-minute raw-CDF query over all **21,523** Xi’an states, complete execute+fetch median latency is **291.23 ms** directly and **90.51 ms** with the indexed cache (**3.22×** median speed ratio). P95 is **320.07 versus 98.32 ms**; both fetch **7,641** results. The full database/cache build takes **1.98 seconds** and occupies **63.61 MB**. Per-scale build costs, all four deadlines and result counts are saved alongside the notebook.

**Verdict: exact-answer preservation is demonstrated; the measured acceleration applies to this workload.** Cached fixed-deadline sums trade computation during queries for build/storage cost and must be invalidated when forecasts change. These are warm local SQLite measurements with fifteen repeats, no concurrency/network, and fetch cost included. They are not production throughput or a benchmark against specialized probabilistic indexes. Frozen model prediction plus scoring takes **0.63 seconds** for the target cohort, measured separately from SQL.

The cache is exact for the 13-atom approximation at its four materialized deadlines. It does not eliminate approximation/model error and does not imply faster arbitrary-deadline, update, joint spatial uncertainty or routing queries. Query speed and promised-arrival reliability answer different parts of the same system evaluation.

## 6. What the project establishes, and what remains inconclusive

**Established for these retained historical cohorts:** a transparent pipeline can normalize real heterogeneous trajectories into one prefix-only arrival-time contract; training-label weighting changes tail error; source calibration can fail substantially in an unseen city; local learning improves but does not eliminate long-trip uncertainty problems; explicit finite probability objects support reproducible exact SQL threshold queries and a measurable cache tradeoff.

**Not established:** causal effects of weather or road conditions; comparable fleet-business behaviour; accuracy for omitted very short/long/poorly observed trips; verified passenger-trip duration for Xi’an; operational availability of ERA5 inputs; unseen-driver generalization; precise future street-route prediction; universal coverage guarantees; new state-of-the-art accuracy or a novel specialized trajectory index. Porto’s earlier weather ablation did not establish a benefit, and correlated seasons/cities cannot replace a controlled weather-effect study.

The public mirror is compatible with the author format and its sample matches the author sample, but full upstream provenance/checksum, timezone and coordinate conventions remain partially unresolved. Occupied-run endpoints and provider segments are not identical labels. Filtering, region restriction, resampling and selected release windows change the populations. Only four Xi’an test dates and a small Chengdu pilot limit inference. Maps expose observed geography and error patterns; they do not identify why a road, weather event or city caused a failure.

## 7. Lock-in direction and open research questions

Approve one direction: **reliable probability-based arrival queries under trip-length imbalance and cross-city source shift.** Use observed trajectories to explain the motion-to-probability pipeline, and query latency plus selected-outcome reliability to connect it directly to probabilistic data management.

Next, predefine an adaptation experiment and freeze a fresh evaluation period before inspecting it. Questions include: can small target calibration sets restore ten-minute query reliability; can group/conditional calibration improve long-trip coverage without excessive width; do source weighting or sampling-rate controls explain part of the transfer gap; and how do forecast updates affect cache/index maintenance cost? Strengthen Chengdu’s long-trip cohort and validate episode/time/coordinate conventions before attributing differences to cities or fleets.

The application should replay historical prefixes, display a known goal and time distribution, expose deadline/confidence queries, and show how returned probabilities performed. Future route posteriors, traffic ingestion, dispatch, emissions and AI assistance require additional ground truth and separately scoped hypotheses. They can extend this foundation without obscuring the current empirical conclusion.
