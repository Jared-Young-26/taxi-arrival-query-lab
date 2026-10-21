# Implementation roadmap

The team/professor approval was reported by the owner on 2026-10-21. The direction is now implementation rather than choosing more architectures.

| Milestone | Concrete output | Acceptance evidence |
|---|---|---|
| M0: grounded shared repo | Baseline notebook, source data/manifests, refs, release assets, setup | Each partner can clone, restore evidence and read/run the same baseline |
| M1: shared processing/model code | Extract adapters, features, frozen inference and calibration APIs | Match notebook identities, past-only cutoffs, atom values and forecast contracts on the same inputs |
| M2: reliability intervention | Fixed limited-local experiment for selected advanced baseline, independent fitting/calibration/evaluation | MAE/CRPS, 80% coverage + width, Brier, selection promises, fixed long-trip groups, sample counts |
| M3: Query Lab | Recorded journey map/time slider, forecast distribution, deadline selection, version age | Same shared pipeline and query semantics; later GPS is only a labeled retrospective reveal |
| M4: processing study | Direct vs cached/incremental maintenance with explicit schedules | Exact answer agreement, writes, inference/update/query cost separately, stale-decision disagreement |
| M5: final report/demo | Reconciled findings, survey-format citations and reproduction guide | Supported conclusions, negative results, clear exploratory/confirmation boundary |

Workstreams can be assigned to data/provenance, models/calibration, database/benchmarks and GUI/report integration. Partners/owners remain unassigned until the team chooses them. The notebook's tree adaptation does not already prove the selected transformer/local-calibration combination.

Fresh confirmation outcomes must be reserved before tuning if available. If not, finish an explicitly exploratory class investigation. RL, U-Net/CBAM, route/dispatch optimization and emissions are not required milestones.
