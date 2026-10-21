# Adaptive probabilistic arrival queries: implemented project proposal

## Thesis

We study whether arrival probabilities remain reliable when a model moves to a new city, how limited local labels and new GPS observations change them, and how efficiently a database can maintain the resulting queries. The implemented contribution is a reproducible integration and evaluation. We do not claim a new general-purpose forecasting or probabilistic database algorithm.

## Evidence and hypothesis verdicts

1. **Source transfer supplies information but reliable probabilities do not transfer automatically.** The frozen Xi’an baseline has MAE 6.59 min and 80% interval coverage 44.6%. It improves on the unconditional source prior, but its selected-query promises fail. These original results remain intact.
2. **Limited local calibration can repair aggregate reliability, with a width and selection tradeoff.** With 2,000 earlier local journeys, calibration-only coverage is 85.1%, mean width 21.42 min, and point MAE 6.59 min. It selects 0 journeys at the 80% event threshold; when this is zero the selected promise/outcome rate is undefined, not evidence of reliable usable query results. The residual-plus-calibration method obtains MAE 5.38 min, coverage 79.7%, width 16.85 min and Brier 0.144. Among 1,690 selected journeys, the mean promise is 88.4% and observed arrival fraction 84.0%. Read the complete budget curves; the largest budget is a predefined comparison, not a test-selected winner.

   Paired complete-day resampling intervals for error, CRPS, Brier, coverage and width are in `outputs/adaptive/adaptation_paired_metric_intervals.csv` and displayed beside the experiment. They measure variation across only four inspected dates; they are not a fresh-city confirmation or a conditional reliability guarantee.
3. **Overall coverage does not settle the long-trip problem.** For 5,323 journeys with at least 20 minutes remaining, the adapted method covers 62.3%; MAE is 9.53 min. The residual is a single shift, so it cannot represent every spatial, traffic or duration-dependent change. Actual duration is an audit variable, never an online input or routing gate.
4. **New observations are useful only if they outperform passing-time baselines.** On 19,730 identical journeys still observable at all checkpoints, the eight-minute fresh adapted forecast has MAE 4.22 versus 5.16 for translating the old forecast; fixed-event Brier is 0.094 versus 0.150. The fixed event is arrival by start + 13 minutes. At eight minutes, the source-only checkpoint Brier is 0.092, so local adaptation does not improve every checkpoint/metric. The earlier paired surviving cohort also has a different query promise gap from the all-active cohort; aggregate calibration cannot establish reliability for every selected subgroup. This does not isolate causal effects of GPS or weather.
5. **Incremental maintenance reduces repeated work without changing fresh query semantics.** In the historical stream, bulk replacement writes 16,784 forecast versions per replay versus 3,564 for fresh incremental updates. Measured total update time is 2817.0 versus 1977.2 ms; cached query p50 is 0.086 ms. Both return the same freshest answers at every minute tick. With five-minute refresh, 2.69% of eligible journey-tick decisions disagree with the freshest reference. Eligibility requires the fixed deadline still be in the future; an active journey after its deadline cannot qualify, even with stale probability values. Internal direct/cache agreement remains exact for stored versions; that does not make stale forecasts current.

## Learning through completed-trip experience

The new daily replay warms up on October 1–2, then predicts 67,107 identical journeys per policy on October 3–15. The source trees remain immutable. A feature-dependent ridge residual correction starts with 10,371 completed local labels. The frozen learner retains this warm start; expanding and three-day rolling learners refit daily, using only earlier completed labels. Each policy holds out its latest available day for interval/event calibration. Outcome-free forecasts are saved before scoring and retained as versioned evidence.

- **Expanding history:** late-stream MAE 4.72 min versus frozen 5.25; 80% interval coverage 80.7%, width 14.84 min, Brier 0.151. The regional ≥80% query selects 1,487 journeys; mean promise 86.9%, observed fraction 85.2%.
- **Rolling 3 days:** late-stream MAE 5.17 min versus frozen 5.25; 80% interval coverage 76.3%, width 15.14 min, Brier 0.165. The regional ≥80% query selects 2,508 journeys; mean promise 87.2%, observed fraction 74.7%.

**The important tradeoff:** on 5,323 late-stream journeys with at least 20 minutes remaining, expanding-history MAE is 8.48 versus frozen 5.96 min, and interval coverage is 61.4% versus 84.2%. Its average improvement does not repair long-trip reliability. The frozen learner selects zero regional queries, so its selected-promise rate is undefined. The predefined goal box contains every retained goal in this replay; the observed selections therefore come from the probability threshold, not spatial narrowing.

Across all 13 replay days, MAE is 5.19 / 5.08 / 5.00 min for frozen / expanding / rolling. Rolling has the lowest observed whole-stream error, while expanding performs better in the predefined late block. We do not select or tune a policy from either result. Daily matched comparisons quantify whether an update improves future predictions relative to staying frozen. Time trends alone cannot identify learning, because trip mix and conditions also change.

### Hypothesis verdicts

- **H5, completed experience improves future forecasts:** both updating policies reduce observed mean error over the whole replay. Expanding also improves late-block Brier and reduces width from 18.61 to 14.84 min while aggregate coverage approaches 80%. However, whole-stream error-difference intervals include zero and long-trip outcomes worsen. This is mixed exploratory evidence, not proof of uniformly trustworthy continual improvement.
- **H6, recent memory outperforms all-history memory:** the ordering reverses between the whole replay and late block, and rolling query promises are overconfident in the late block. The data do not establish a generally superior memory policy. Retain all fixed comparisons and confirm on fresh data.

| Policy / period | Paired MAE change vs frozen (min) | Descriptive day-resampling 95% interval | Days |
|---|---:|---:|---:|
| Expanding history / Entire adaptive stream | -0.113 | [-0.385, 0.170] | 13 |
| Expanding history / Late-stream audit | -0.529 | [-0.914, -0.173] | 4 |
| Rolling 3 days / Entire adaptive stream | -0.194 | [-0.573, 0.154] | 13 |
| Rolling 3 days / Late-stream audit | -0.077 | [-0.645, 0.508] | 4 |

These intervals resample saved paired forecast errors across complete days; they do not refit the evolving learners in each resample. Training histories overlap and dates are dependent, so the intervals are descriptive conditional on this recorded run. The late block has only four dates. Statistical independence, causal learning mechanisms and a fresh evaluation population are not established.

### Processing cost and audit trail

Frozen / expanding / rolling perform 1 / 13 / 13 refits, costing 23.3 / 382.8 / 300.4 ms in this run. These local residual/scaler/calibration costs exclude shared source inference, output-file writes and integrity checks. Issuance timing is saved separately. One run does not establish a production latency or repeated performance guarantee. Each policy predicts the same 67,107 journeys; the version ledger and fitting/calibration memberships show which completed labels were actually available.

This implements scheduled online adaptation, not a reward-trained policy, reinforcement learning or adaptive conformal inference. New GPS updates within one journey remain a separate experiment. October 12–15 is a late-stream audit with predict-before-learn feedback, not a permanently untouched holdout. Every historical outcome was already available to this project; confirmation needs genuinely fresh data and a locked protocol. Learning is not required to improve monotonically, and these results do not establish causal weather effects or general performance across cities.


## What the findings establish

The notebook now implements the full research chain: audited trajectories and same-date weather → past-only checkpoint features → source distributions → local residual/event/interval calibration → evolving arrival queries → accuracy, reliability, width, query-selection and update-cost evidence. It gives a concrete intervention and an operational tradeoff to discuss with the class. Negative results and remaining tail errors are retained.

## What remains inconclusive

All new target results are **exploratory** because October 12–15, 2018 was inspected in the previous investigation. The original target evaluation has four dates; the completed-label replay spans 13 previously inspected dates from the same release. Neither establishes universal transfer or statistically independent replication. Before a final confirmatory claim, acquire a genuinely new later period or reserve another city; lock sampling, budgets, features and interventions before outcome inspection. Weather is retrospective reanalysis, the endpoint is assumed supplied, and occupancy/coordinate/clock conventions differ between sources. The fresh stream reference means the latest issued checkpoint forecast; it does not compute an additional survival-conditioned posterior between checkpoints. Expired deadlines are excluded deterministically. No live availability, traffic causality, passenger booking, fleet business comparison, or deployment performance is established.

## Scope of the proposal

The core implementation is local adaptation, checkpoint replay, completed-label learning over time, and transactional incremental probabilistic query maintenance. Connected candidate routes and joint route/time queries remain a specified stretch experiment: Porto needs validated connected directed geometry and map matching before that result is defensible. The AI interface is an optional layer for explaining stored evidence or translating allowed predicates; it is not a source of probabilities. Online conformal adaptation with delayed completed-trip feedback is a separate future experiment, not an algorithm implemented or guaranteed here.

## Classroom demonstration

Show the original target promise gap; show the local-label budget curves; replay one illustrative journey at 3/5/8 minutes with its observed map and probability distribution; show query membership; then compare fresh incremental storage to delayed refresh. The demonstration is hash-selected among journeys with observed motion and changing predicted query membership, without using arrival labels or errors. It illustrates behavior, not representative accuracy. Finish with long-trip undercoverage and the fresh-evaluation requirement. The notebook contains all processing/model/query code and a survey-ready bibliography.
