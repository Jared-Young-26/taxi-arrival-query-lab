# Observed-prefix attention experiment: measured findings

## Question and evidence

Can a temporal transformer use all observed prefix tokens and earlier completed journeys to improve reliable arrival queries? This section implements supervised sequence encoding, a uniform-history control, and learned historical cross-attention. It does not implement CBAM, U-Net or RL. No qualified traffic raster or connected Xi’an road graph is currently available to justify those branches.

The source fitting budget is at most 6,000 hash-selected whole journeys per city, identical across models. Source-city and whole-journey weights prevent the largest source and repeated checkpoints from dominating the loss. Twelve fixed epochs and three seeds are used without test-based selection. All previously inspected test periods remain exploratory. The existing source checkpoint model was trained on more journeys, so this newly matched tree control is the primary comparator for architecture claims.

## Fourth-city results

Numbers average the three neural initializations; the tree control is deterministic. All models evaluate identical Xi’an journeys at each checkpoint.

| Model | Checkpoint | MAE (min) | CRPS (min) | 80% coverage | Width (min) | Event Brier |
|---|---:|---:|---:|---:|---:|---:|
| Checkpoint trees | 3 | 7.17 | 5.54 | 46.4% | 9.23 | 0.254 |
| Checkpoint trees | 5 | 5.92 | 4.55 | 54.9% | 8.85 | 0.174 |
| Checkpoint trees | 8 | 4.43 | 3.34 | 62.3% | 7.88 | 0.091 |
| Prefix transformer | 3 | 6.70 | 5.10 | 52.9% | 9.95 | 0.238 |
| Prefix transformer | 5 | 5.34 | 4.02 | 65.2% | 10.41 | 0.152 |
| Prefix transformer | 8 | 3.98 | 2.94 | 74.2% | 9.76 | 0.084 |
| Transformer + history attention | 3 | 6.71 | 5.13 | 51.5% | 9.77 | 0.244 |
| Transformer + history attention | 5 | 5.47 | 4.12 | 62.4% | 10.40 | 0.160 |
| Transformer + history attention | 8 | 3.99 | 2.97 | 71.7% | 9.71 | 0.085 |
| Transformer + uniform history | 3 | 6.72 | 5.14 | 52.3% | 9.82 | 0.241 |
| Transformer + uniform history | 5 | 5.48 | 4.11 | 63.8% | 10.21 | 0.157 |
| Transformer + uniform history | 8 | 4.05 | 2.97 | 73.7% | 9.65 | 0.085 |


At minute 8, historical attention does not improve MAE relative to the prefix transformer (3.98 → 3.99 minutes) and improves it relative to uniform historical fusion (4.05 → 3.99). The matched tree control has MAE 4.43 minutes. These results do not establish that attention helps beyond supplying historical labels unless the uniform-history comparison also supports that conclusion.

For fixed long journeys, minute-8 MAE is 10.83 minutes for trees and 8.97 for historical attention; 80% interval coverage is 30.4% versus 47.9%. Aggregate improvements cannot substitute for this tail audit. Source-only calibration has no conditional or cross-city coverage guarantee.

## Probability and database interpretation

Thirteen sorted predicted quantiles become finite time atoms with fixed normalized masses. The exact atom CDF is separate from the source-calibrated deadline probability and the expanded interval; calibration does not transform the whole distribution. Quantile crossing before sorting is recorded. The query event remains arrival by start + 13 minutes at all checkpoints. Empty selections have undefined observed success, never a fabricated zero success rate.

Direct atom sums and cached probabilities agree within 1e-12 for every model/seed at the minute-8 Xi’an query. This establishes arithmetic/cache agreement, not predictive correctness. Forward-pass timings exclude historical retrieval; retrieval took 21.62 seconds including daily index construction. SQLite timings are warm in-memory execute-plus-fetch measurements, excluding inference and insertion. They are not an end-to-end live service benchmark.

## What this proves and what remains open

The experiment is an executed feasibility and ablation study: observed-prefix tokens, known endpoint, weather and available historical outcomes can be fused into normalized remaining-time objects and queried reproducibly. Three seeds quantify initialization sensitivity, not independent datasets. Complete-day resampling quantifies descriptive paired error differences without retraining the models or establishing independence. Only one target city was evaluated; this is not leave-one-city-out replication.

Historical matching uses relative geometry and portable features. Source queries search earlier same-city fitting trips; Xi’an searches earlier source-city fitting trips. This domain change must be considered when interpreting transfer. The archive excludes same-day outcomes and never contains target labels. Historical attention weights are internal diagnostics, not probabilities of route identity or causal feature explanations. Full-prefix 60-second sampling can miss brief stops; duplicated backward observations have explicit age/time features. Selection still requires completed 6–60-minute trajectories and survival to minute 8, limiting deployment claims. Historical hourly weather is retrospective reanalysis, not demonstrated live input availability.

Publication requires a fresh prospective protocol, additional target periods/cities, verified road/traffic inputs, matched literature implementations, stronger sequence baselines, and budget-matched tuning chosen only with development data. If a spatial branch is pursued, first define the field it predicts and validate that field’s labels. If RL is pursued, define a refresh/computation action and compare with fixed schedules and simple thresholds; RLER-TTE [57] already studies RL-triggered en-route prediction. Attention construction follows [56]; proposed CBAM and U-Net branches are contextual references [58, 59], not executed methods.

## Reproduction and audit

`attention_protocol.json` fixes all settings. `helpers/attention_investigation.py` is embedded verbatim in notebook section 27. Outputs include cohort membership, retrieval audit, model parameters, normalization, training curves, outcome-free issued forecasts, atoms, separate scored results, per-seed metrics, paired day differences, costs and SQL agreement. All 17 declared timing, partition, probability and preservation checks pass.

## Deadline-query reliability by initialization

At minute 8, select forecasts promising at least an 80% chance of arrival within five more minutes (the same start + 13-minute event). Each row is one model initialization on the same journeys; repeated seeds are not independent datasets. An empty selection has undefined success and promise rates.

| Model | Seed | Selected journeys | Mean promised chance | Recorded success | Promise minus success |
|---|---:|---:|---:|---:|---:|
| Checkpoint trees | 63810 | 3,962 | 92.5% | 86.3% | +6.2 pp |
| Prefix transformer | 63810 | 3,198 | 92.5% | 89.7% | +2.8 pp |
| Prefix transformer | 63811 | 3,132 | 91.5% | 90.0% | +1.5 pp |
| Prefix transformer | 63812 | 3,360 | 92.3% | 89.7% | +2.6 pp |
| Transformer + uniform history | 63810 | 3,205 | 92.6% | 90.0% | +2.5 pp |
| Transformer + uniform history | 63811 | 2,997 | 92.1% | 90.8% | +1.3 pp |
| Transformer + uniform history | 63812 | 3,336 | 93.7% | 89.4% | +4.3 pp |
| Transformer + history attention | 63810 | 3,488 | 91.8% | 87.7% | +4.1 pp |
| Transformer + history attention | 63811 | 3,082 | 91.5% | 90.5% | +1.0 pp |
| Transformer + history attention | 63812 | 3,771 | 92.0% | 87.9% | +4.2 pp |

**Read this table:** positive gaps indicate overconfident promises among returned journeys; negative gaps indicate conservative promises. Different models select different journeys, so selected success alone is not a paired comparison. Brier scores evaluate all common journeys, while this table evaluates the query-selected population. Exact SQL agreement cannot repair an unreliable forecast.

## Research decision after the attention experiment

**The prefix transformer is a useful next baseline.** On the same 19,730 Xi’an journeys at minute 8, its three-seed mean MAE is 3.98 versus 4.43 minutes for matched trees, a 10.2% reduction. Overall interval coverage rises from 62.3% to 74.2%, accompanied by wider intervals (7.88 → 9.76 minutes). Coverage remains below the advertised 80%; this is improvement rather than a solved reliability problem. The transformer adds the whole observed prefix to checkpoint summaries, so this comparison does not isolate architecture alone from the added sequence information.

**Historical attention has not established an additional overall benefit.** Its mean MAE is 3.99, compared with 3.98 for the plain prefix transformer and 4.05 for uniform historical fusion. The absolute attention-versus-prefix difference is only 0.009 minutes (0.56 seconds), while the prefix seed range is 3.88–4.16 and the attention range is 3.85–4.15 minutes. Mean Brier is 0.084 for the prefix model versus 0.085 for attention. A small average advantage over uniform fusion is not evidence that adding historical attention generally improves reliability. Consult the per-seed and long-trip results before making a narrower claim.

**The long-trip problem still determines the project.** Membership is fixed at total recorded duration ≥23 minutes, rather than redefining “long” at each checkpoint. These values average neural seeds; each seed evaluates the same journeys.

| Model at minute 8 | Fixed long journeys | MAE (min) | 80% coverage | Width (min) |
|---|---:|---:|---:|---:|
| Checkpoint trees | 5,309 | 10.83 | 30.4% | 11.59 |
| Prefix transformer | 5,309 | 9.34 | 47.2% | 13.89 |
| Transformer + history attention | 5,309 | 8.97 | 47.9% | 14.41 |
| Transformer + uniform history | 5,309 | 9.56 | 47.1% | 13.70 |


**A narrower attention signal is worth investigating:** historical attention lowers long-trip MAE from 9.34 to 8.97 minutes, a 4.0% reduction, with improvement in 3 of the three declared seeds. This is an exploratory subgroup finding on the same historical journeys, not three independent replications. Long-trip interval coverage remains only 47.9%. The useful next hypothesis is whether historical attention can preserve this tail-error benefit while improving calibrated long-trip probabilities on fresh data.

**What we can propose to the group:** “We investigate whether using the observed journey sequence improves probabilistic arrival queries across cities, and where long-trip or query-selected reliability still fails.” The notebook now supplies an executed architecture comparison, probability math, chronological historical retrieval, actual prefix maps and processing measurements. It does not yet establish a publishable algorithmic novelty.

**Next research decisions:** preserve the prefix transformer as a baseline; compare GRU/temporal-convolution and equal-input summary models; test duration-aware losses and reliability interventions using development data; then reserve genuinely fresh city/time outcomes. Historical attention deserves a focused investigation only if its benefit survives those controls. Add a spatial encoder when verified road/traffic fields and their prediction-time availability are established. A U-Net decoder needs a spatial target. RL needs a concrete refresh/compute decision and a comparison to simple schedules; RLER-TTE already supplies close prior work. Adding more components before resolving these controls would make the contribution harder to identify.
