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
