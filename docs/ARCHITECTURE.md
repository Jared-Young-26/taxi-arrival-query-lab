# Architecture rooted in the notebook

Recorded source adapters + own-date weather → qualified journeys → past-only checkpoint observations → source-fitted remaining-time quantiles → finite time atoms → checkpoint/event calibration → versioned probability records → arrival-deadline query → reliability and cost audit.

## Existing implementation

- `notebooks/00_final_project.ipynb` preserves the complete approved analysis and baseline code.
- `src/taxi_arrival/probability.py` defines the raw finite CDF, sum of masses at atoms no later than a deadline.
- `src/taxi_arrival/store.py` transactionally updates state, atoms and cached event probability with version agreement. Outcomes are not stored as predictor inputs.
- `python -m taxi_arrival` consumes real saved outcome-free issued forecasts and matching time atoms for one fixed event contract. It performs no new fitting and does not claim live observations.
- `scripts/fetch_data.py` restores content-hashed evidence/raw inputs without adding them to Git history.

## Next extraction boundaries

1. `data/adapters`: source-specific episode creation, quality rules and chronological journey roles.
2. `features`: metric projection, backward-only GPS grids, fitting-only normalization and weather joins.
3. `models`: exact prefix transformer/tree baseline definitions, fixed training and source-model serialization.
4. `calibration`: independent interval expansion/event calibrators, local residual adjustment and version metadata.
5. `replay`: fixed clock, new-observation checkpoints and explicit deadline expiry/freshness.
6. `app`: Query Lab calling these modules rather than duplicating notebook calculations.

The initial reusable modules are intentionally small. Model fitting/calibration is still implemented in the preserved notebook/legacy source; extraction remains work. Event calibration is not whole-CDF calibration. Exact query arithmetic is not a forecast accuracy guarantee.
