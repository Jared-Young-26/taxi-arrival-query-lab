# Experiment workflow

Record question, data hashes, city/date roles, long-trip definition, model/calibration IDs, fixed budgets/seeds, query event and quality/cost criteria before running an experiment. Store compact designs here; generated predictions/models belong under ignored `outputs/` and immutable release snapshots when shared.

The root protocol JSONs preserve historical definitions used by the approved notebook. Their historical statements about holdouts/architecture plans are provenance, not the current project status; the notebook, decision log and roadmap control the active scope. New protocols should use separate files here instead of rewriting baseline definitions.

Current protocol: [Xi'an local calibration of the frozen prefix transformer](transformer-local-calibration-v1.md).

The [v1 results and reproduction command](results/transformer-local-calibration-v1/README.md) include all three checkpoints, paired-day estimates, fitted parameters and artifact hashes.

The [recorded replay benchmark](results/replay-benchmark-v1/README.md) compares fresh bulk, fresh incremental and delayed SQLite refresh using the source-only transformer forecasts.
# Recent cross-city evidence

- [Four raw-source reconstruction audits](results/raw-audit-v1/)
- [Paired evaluation rebuilt from issued distributions](results/paired-evaluation-v1/)
- [Weather ablation protocol](weather-ablation-v1.md) and [results](results/weather-ablation-v1/)
- [ETA reliability follow-up protocol](eta-reliability-v2.md) and [results](results/eta-reliability-v2/) cover transformer weather, difficulty-aware intervals, and opt-in multi-deadline calibration.

