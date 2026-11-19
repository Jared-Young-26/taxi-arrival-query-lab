# Matched four-city weather ablation

The [frozen protocol](../../weather-ablation-v1.md) trains separate weather-on and weather-off tree models for each held-out city. Both arms use the same fit, calibration, and evaluation identities. All qualified minute-three rows matched their city and UTC issue hour. The weather-off arm omits all three weather columns during fitting, calibration, and inference.

| Held-out city | Test journeys | MAE with / without weather (min) | Brier with / without weather |
| --- | ---: | ---: | ---: |
| Porto | 8,006 | 3.466 / 3.643 | 0.16641 / 0.16337 |
| San Francisco | 10,202 | 2.455 / 2.217 | 0.12299 / 0.11403 |
| Chengdu | 166 | 6.000 / 2.299 | 0.33850 / 0.14019 |
| Xi'an | 21,523 | 6.749 / 6.754 | 0.24582 / 0.24398 |

Aggregate Brier worsened in every evaluated fold with weather. Results for interval coverage, width, selected-query observations and the long-trip subgroup are in [metrics.csv](metrics.csv). Chengdu has no test journeys of at least 23 minutes here, so its long-trip metrics are undefined. This exploratory comparison uses point weather measured on each city's historical calendar. Provider, season, period and city differ together across releases.

Run from the repository root with pinned inputs and Python dependencies:

```sh
python -m taxi_arrival.weather_ablation
```

[Cohort and weather match counts](cohorts.json) record the four fit/calibration/test sizes and qualified cache coverage.
