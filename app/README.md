# Query Lab — next application milestone

Implement one connected demonstration backed by shared `taxi_arrival` modules:

1. Historical journey selector and time slider: only the observed GPS prefix and supplied endpoint are inputs.
2. Remaining-time median/interval/CDF, fixed deadline probability and model/calibration version age.
3. Probability query results for journeys exceeding a selected threshold, with the deadline/calibration contract visible.
4. Results explorer for error, coverage, promised-vs-observed success, long-trip groups and processing cost.

The existing `docs/JOURNEY_REPLAY.html` is a prototype illustration, not this completed app. Keep later actual GPS separate as retrospective evidence. Framework selection and UI implementation remain team work; no live service or future street-route predictor is implied.
