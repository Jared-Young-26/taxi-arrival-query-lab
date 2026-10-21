# Spatial context, forecast-refresh RL, and the case for simplicity

## What is implemented

Four leave-one-city-out folds compare summary trees, simple spatial summaries, a prefix transformer, a small CNN, and a compact CBAM/U-Net branch. Every neural core model has three seeds. Xi’an additionally removes CBAM or the auxiliary task. The spatial decoder reconstructs masked **known past** movement fields; it does not invent future traffic or a road route. A separate small DQN learns when to refresh a frozen predictor at minute 5/8, compared with six simple policies. RL does not tune transformer attention or control vehicle routes.

## Spatial results at minute 8

The new bounded fitting/calibration budgets and paired training population differ from section 27. Compare models within this table rather than attributing differences from old scores to a spatial improvement. Seed means are initialization averages, not independent datasets.

| Held city | Model | MAE (min) | 80% coverage | Width (min) | Brier |
|---|---|---:|---:|---:|---:|
| Chengdu | Prefix + CBAM U-Net | 2.02 | 87.2% | 7.48 | 0.137 |
| Chengdu | Prefix + CNN | 1.91 | 82.9% | 7.80 | 0.134 |
| Chengdu | Prefix transformer | 2.31 | 81.0% | 7.94 | 0.159 |
| Chengdu | Spatial-summary trees | 2.13 | 69.7% | 6.86 | 0.152 |
| Chengdu | Summary trees | 2.47 | 62.4% | 7.35 | 0.158 |
| Porto | Prefix + CBAM U-Net | 2.61 | 74.4% | 6.16 | 0.129 |
| Porto | Prefix + CNN | 2.68 | 74.0% | 5.97 | 0.145 |
| Porto | Prefix transformer | 2.74 | 76.0% | 7.23 | 0.135 |
| Porto | Spatial-summary trees | 2.63 | 68.6% | 5.08 | 0.128 |
| Porto | Summary trees | 2.61 | 71.3% | 5.74 | 0.129 |
| San Francisco | Prefix + CBAM U-Net | 1.83 | 79.5% | 5.96 | 0.096 |
| San Francisco | Prefix + CNN | 1.73 | 82.4% | 5.91 | 0.093 |
| San Francisco | Prefix transformer | 1.79 | 72.6% | 4.80 | 0.098 |
| San Francisco | Spatial-summary trees | 1.69 | 82.6% | 6.49 | 0.094 |
| San Francisco | Summary trees | 1.68 | 82.5% | 6.90 | 0.099 |
| Xi'an | Prefix + CBAM U-Net | 3.86 | 73.2% | 9.77 | 0.085 |
| Xi'an | Prefix + CBAM U-Net without auxiliary | 3.99 | 72.0% | 9.56 | 0.086 |
| Xi'an | Prefix + CNN | 3.90 | 74.5% | 10.04 | 0.086 |
| Xi'an | Prefix + U-Net without CBAM | 3.92 | 74.7% | 9.79 | 0.085 |
| Xi'an | Prefix transformer | 4.06 | 74.4% | 10.04 | 0.088 |
| Xi'an | Spatial-summary trees | 4.45 | 63.2% | 8.13 | 0.092 |
| Xi'an | Summary trees | 4.48 | 65.0% | 8.51 | 0.094 |


**Declared spatial-complexity gate:** not passed. At least three cities must gain 3% in MAE, no city may worsen by more than 5%, long-trip coverage must not lose more than 5 percentage points where defined, and batch inference may cost at most three times the plain transformer. This is a project retention rule, not a statistical theorem or publication criterion. The larger architecture is not justified as the application default by this experiment; preserve a simpler predictor while retaining the ablation evidence.

Blank and shuffled fields test whether useful information is correctly located. Relative coordinates, fixed physical cell sizes and fitting-only normalizers prevent explicit city IDs/absolute positions from becoming model features. They cannot eliminate every dataset-specific shortcut. Three-city source pooling within each fold is retrospective across independent calendars, not a globally chronological operational replay. Earlier held-city GPS is unlabelled environmental access; blank history removes it. Existing road lines and Xi’an road centres remain different sources and do not masquerade as a common connected network.

## RL results at minute 5/8

| City | Policy | Optional refreshes | MAE (min) | Brier | Fresh-query disagreement |
|---|---|---:|---:|---:|---:|
| Chengdu | Always | 100.0% | 3.33 | 0.200 | 0.0% |
| Chengdu | DQN penalty 0.25 | 92.2% | 3.28 | 0.197 | 0.9% |
| Chengdu | DQN penalty 1.0 | 85.2% | 3.31 | 0.201 | 2.8% |
| Chengdu | DQN penalty 3.0 | 52.6% | 3.76 | 0.222 | 9.9% |
| Chengdu | Hash-random half | 50.0% | 4.60 | 0.252 | 9.2% |
| Chengdu | Minute 5 only | 50.0% | 4.55 | 0.262 | 17.0% |
| Chengdu | Minute 8 only | 50.0% | 4.17 | 0.240 | 0.5% |
| Chengdu | Never after minute 3 | 0.0% | 6.23 | 0.342 | 17.9% |
| Chengdu | Observable threshold | 92.7% | 3.35 | 0.203 | 0.0% |
| Porto | Always | 100.0% | 3.04 | 0.146 | 0.0% |
| Porto | DQN penalty 0.25 | 61.2% | 3.21 | 0.170 | 4.6% |
| Porto | DQN penalty 1.0 | 36.0% | 3.29 | 0.174 | 7.9% |
| Porto | DQN penalty 3.0 | 16.1% | 3.45 | 0.177 | 14.0% |
| Porto | Hash-random half | 50.0% | 3.55 | 0.169 | 9.4% |
| Porto | Minute 5 only | 50.0% | 3.52 | 0.167 | 9.2% |
| Porto | Minute 8 only | 50.0% | 3.42 | 0.164 | 7.5% |
| Porto | Never after minute 3 | 0.0% | 4.28 | 0.202 | 20.7% |
| Porto | Observable threshold | 84.9% | 3.06 | 0.151 | 1.8% |
| San Francisco | Always | 100.0% | 2.34 | 0.124 | 0.0% |
| San Francisco | DQN penalty 0.25 | 63.2% | 2.42 | 0.136 | 5.2% |
| San Francisco | DQN penalty 1.0 | 32.6% | 2.55 | 0.142 | 10.5% |
| San Francisco | DQN penalty 3.0 | 8.1% | 2.93 | 0.157 | 19.7% |
| San Francisco | Hash-random half | 50.7% | 2.74 | 0.144 | 10.3% |
| San Francisco | Minute 5 only | 50.0% | 2.71 | 0.145 | 10.7% |
| San Francisco | Minute 8 only | 50.0% | 2.64 | 0.140 | 7.8% |
| San Francisco | Never after minute 3 | 0.0% | 3.30 | 0.176 | 22.9% |
| San Francisco | Observable threshold | 87.5% | 2.35 | 0.125 | 1.2% |
| Xi'an | Always | 100.0% | 4.39 | 0.121 | 0.0% |
| Xi'an | DQN penalty 0.25 | 40.1% | 5.52 | 0.179 | 8.6% |
| Xi'an | DQN penalty 1.0 | 11.5% | 5.96 | 0.212 | 15.3% |
| Xi'an | DQN penalty 3.0 | 0.4% | 6.13 | 0.223 | 18.0% |
| Xi'an | Hash-random half | 50.1% | 5.14 | 0.164 | 8.5% |
| Xi'an | Minute 5 only | 50.0% | 5.02 | 0.159 | 7.1% |
| Xi'an | Minute 8 only | 50.0% | 4.95 | 0.153 | 8.5% |
| Xi'an | Never after minute 3 | 0.0% | 6.13 | 0.223 | 18.1% |
| Xi'an | Observable threshold | 72.0% | 4.81 | 0.142 | 0.6% |


**Declared RL-complexity gates across every city:** {"DQN penalty 0.25": false, "DQN penalty 1.0": false, "DQN penalty 3.0": false}. Retain a learned policy only if it saves at least 20% of optional calls, adds at most 0.25 minute MAE and 0.01 Brier in each city, and no simple policy weakly dominates its calls/error. Every penalty is reported; no held-city score picks a winning penalty. A point below/left of another is better in that measured tradeoff, not globally optimal.

Rewards use only completed source controller episodes, disjoint from predictor fitting and probability calibration. The current action sees observed lightweight features and stored forecast state, never hypothetical fresh forecasts or current outcomes. Offline counterfactuals are valid for the declared cache action because refresh does not change the vehicle's recorded path. They do not establish dispatch/routing counterfactuals, online policy learning or deployed traffic response. The discount/refresh penalty is an explicit modeling choice rather than a measured dollar cost.

## How we guard against overengineering

1. Give each added component a defined role and a control: scalar spatial summaries, small CNN, no-CBAM, no-auxiliary, simple refresh schedules and observable threshold.
2. Rotate the held city, keep whole-journey partitions and source-only normalization/calibration, and report all seeds, cities and negative results. Existing periods remain exploratory.
3. Measure overall error, fixed long-trip coverage/width, deadline Brier and selected-query promises separately. City macro means and worst-city behavior complement pooled counts.
4. Record parameters, fitting cost, historical-field preparation, forward inference and optional refresh counts. Forward benchmarks assume prebuilt fields; saved calls are counterfactual inference counts, not measured end-to-end live service savings. The controller's own action cost and field/feature preparation remain separate.
5. Apply the declared simplicity gates. If a component fails, keep its research evidence and simplify the application. Do not keep a block merely because its architecture sounds advanced.
6. Reserve a genuinely fresh period/city before choosing/tuning the final method. Add verified road graph/live context only when it supports a defined scientific question. Broader matched baselines, repeated periods and uncertainty over independent datasets are required for publication.

## Limits and next decision

The spatial input is a historical movement/road-use proxy. It is not validated road topology or measured contemporaneous traffic. Current GPS, supplied destination and retrospective own-hour weather preserve the prior benchmark assumptions. The 6–60-minute completed-journey filter plus survival to minute 8 excludes operational cases. Chengdu's pilot has little long-trip evidence; missing groups are not scored as zero. Four previously inspected cities cannot prove universal generalization.

U-Net and CBAM are established components [58, 59]; refresh RL already has close prior work in RLER-TTE [57]. DQN follows the value-learning principle in [60], using a small vector-state network rather than reproducing Atari experiments. Domain-generalization controls [61] and shortcut-learning concerns [62] motivate these comparisons. Combining components is not an algorithmic novelty claim. The publishable direction would be a verified improvement in tail-reliable probabilistic arrival queries under new-city/time shift at a defensible computation budget.

All 14 declared partition, timing, probability and preservation checks pass. Full model settings, field availability, fold membership, source policy IDs, parameters, outcome-free spatial forecasts, controller decision ledger and per-seed scores are retained under `outputs/spatial_rl`. Model/calibrator/data versions remain explicit.

## Practical verdict

**Spatial context helps some point forecasts, but the larger machinery fails the joint criteria.** In the matched Xi’an fold, minute-8 mean error is 4.06 minutes for the prefix transformer, 3.90 for the small CNN and 3.86 for CBAM/U-Net. CBAM/U-Net improves MAE in three city folds and worsens it slightly in San Francisco. It costs approximately 8.5 times the prefix forward pass in Xi’an, while Porto long-trip coverage falls by 9.7 percentage points. Overall accuracy alone would have hidden that loss.

Applying the same predeclared rule to each addition gives: {"Spatial-summary trees": false, "Prefix + CNN": false, "Prefix + CBAM U-Net": false}. Spatial-summary trees are compared with their tree parent; CNN/U-Net branches are compared with their temporal parent. The smaller CNN meets the cost constraint but loses long-trip coverage in Porto too. Chengdu has no long-trip evaluation group, so its tail guard is unassessed rather than demonstrated safe. Keep the prefix model as the current advanced baseline; simpler trees remain useful city-specific controls.

**RL saves calls without meeting the quality constraints.** In Xi’an, the lowest-penalty DQN uses 40.1% of optional refresh opportunities, compared with 100% for Always. Its mean 5/8-minute error rises from 4.39 to 5.52 minutes and Brier rises from 0.121 to 0.179. Refreshing only at minute 8 uses 50% of optional opportunities and gives 4.95-minute error. This is a useful simple alternative to examine at the appropriate budget; it is not selected as universally optimal. None of the declared DQN penalties passes every-city retention criteria. The bounded two-decision, small-source-controller prototype does not prove RL cannot work in a richer setting, but it does not justify RL in the current application.

**What prevents dataset-specific overengineering:** matched fitting/calibration IDs, common physical spatial units, held-city rotation, fitting-only normalization, blank/shuffled context, removed-component controls, simple policy competitors and explicit cost/tail guards. We cannot guarantee generalization from these four already examined releases. The next serious research step is fresh reserved outcomes and a reliability intervention that fixes long-trip probability failures; additional architectures must improve that evidence rather than replace it.

**The project remains one direction:** observed journey → uncertain remaining time → probability-based arrival query → reliability and cost audit. The spatial/RL branches are controlled alternatives inside that investigation. Their negative or mixed findings strengthen the research report and help us choose a smaller application. Established U-Net/CBAM/DQN components and architecture stacking are not themselves a publication contribution.
