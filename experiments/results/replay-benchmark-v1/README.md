# Xi’an historical replay and SQLite refresh

Fresh incremental refresh preserved every eligible forecast and selected journey while reducing forecast writes by 68.1% compared with fresh bulk replacement. The 2-minute policy saved 506 additional forecast writes and disagreed with the fresh query on 3.06% of eligible journey-ticks. The 5-minute policy disagreed on 9.96%. Use fresh incremental refresh as the replay default.

![Forecast writes and disagreement with fresh query results for four replay policies](refresh-tradeoff.svg)

## Replay policies at an 80% query threshold

| Policy | Forecast versions written | Missing journey-ticks | Stale version ticks | Disagreement with fresh | Mean absolute probability gap on overlap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bulk, 1 minute | 184,245 | 0 | 0 | 0.00% | 0.00 pp |
| Incremental, 1 minute | 58,722 | 0 | 0 | 0.00% | 0.00 pp |
| Incremental, 2 minutes | 58,216 | 9,997 | 19,507 | 3.06% | 1.92 pp |
| Incremental, 5 minutes | 36,876 | 39,408 | 60,309 | 9.96% | 7.60 pp |

An eligible journey-tick is one recorded journey with an issued forecast, a future fixed deadline and no observed completion at that tick. The denominator is 184,245 eligible journey-ticks across 19,730 journeys and 5,760 one-minute replay ticks. The delayed policies hold new admissions and replacement forecasts until the next scheduled refresh. Completions and expiry are applied at every tick. Missing forecasts count as unselected in the decision comparison.

At each policy/tick, direct SQL summed matching-version time atoms, then applied the original issued calibration mapping. The cache returned the stored probability for that same version. Active IDs, versions, threshold selections, raw probabilities and calibrated probabilities matched on every comparison. The maximum observed direct/cache probability difference was zero with a tolerance of `1e-12`. An independent journey-by-journey audit reproduced the counts for eligibility, publishes, stale versions, retirements, forecast writes and both disagreement directions.

## Measured local costs

| Policy | Update + commit p50 / p95 (ms) | Cached query p50 / p95 (ms) | Direct query p50 / p95 (ms) | Allocated SQLite (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Bulk, 1 minute | 0.795 / 1.612 | 0.033 / 0.062 | 0.250 / 0.423 | 236 |
| Incremental, 1 minute | 0.291 / 0.599 | 0.032 / 0.063 | 0.234 / 0.441 | 248 |
| Incremental, 2 minutes | 0.071 / 0.937 | 0.030 / 0.058 | 0.225 / 0.388 | 256 |
| Incremental, 5 minutes | 0.072 / 1.828 | 0.041 / 0.078 | 0.342 / 0.529 | 220 |

Update timings include the SQLite transaction body and commit for ticks that perform writes or retirements. Query timings cover the Python API, SQLite fetch, materialization and the selected-ID set. Direct queries also evaluate the original calibration mapping. Allocated bytes are SQLite pages, including reusable free pages, on an in-memory database. Windows x64, Python 3.12.14 and SQLite 3.53.1 were used for one warmup and three timed trials per policy.

The replay uses 59,190 pinned forecast issues. A separate four-thread CPU timing pass used 256 fixed journey IDs and 768 checkpoint forecasts per trial. Median trajectory load and prefix preparation was 151.97 ms, and median batched inference was 9.06 ms. Loading the model and checkpoint context was outside those timings. This is a local, exploratory benchmark on previously inspected historical journeys. It uses the fixed start-plus-13-minute event and does not estimate deployment latency or accuracy on new cities.

## Reproduce

Run from the repo root with the pinned evidence and requirements installed.

```sh
python -m taxi_arrival.replay_benchmark --output outputs/replay-benchmark-v1-rerun
python -m unittest discover -s tests -v
```

The implementation releases forecasts at the first minute tick at or after issuance. The endpoint feeds a completion event at its recorded time, reconstructed from integer elapsed GPS seconds. The clock consumes that event once observed; the store receives only the ID to retire.

- [Policy metrics](policies.csv) include both directions of decision disagreement, timing percentiles, SQLite changes and allocation.
- [Run manifest](run.json) records the source hashes, UTC tick boundaries, runtime, batch measurements and output hashes.
- [Query contract](../../../docs/DATA_CONTRACT.md#query-and-replay-integration), [replay task](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/9) and [benchmark task](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/10).
