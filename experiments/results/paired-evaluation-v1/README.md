# Paired cross-city forecast evaluation

Recomputed MAE, finite CRPS, interval coverage and width, Brier, and selected promise and success directly from atom arrays, issued values and separately joined journey labels. The 24 city/checkpoint/cohort rows cover 99,042 forecasts, one frozen seed (63810), four cities, three checkpoints, and all/long subgroups. Long membership uses actual total duration of at least 23 minutes throughout. Missing subgroups and empty selections produce undefined rates.

[Metrics](metrics.csv) reproduce the approved matched transformer evidence within an absolute tolerance of 1e-5. The approved notebook's multi-model tables retain their own original seeds and cohorts. One city release contributes one historical cohort regardless of the number of model seeds.

- [Error and interval coverage](accuracy-coverage.svg) shows how all-trip scores differ from long-trip scores at minute 8.
- [Deadline reliability](deadline-reliability.svg) shows populated probability bins and subgroup sizes. The diagonal describes ideal agreement of mean promise and mean observed arrival within each bin.

```sh
python -m taxi_arrival.evaluation
```
