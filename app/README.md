# Query Lab

See the [UI concept and demo sequence](../docs/ROADMAP.md#query-lab-classroom-concept) and the [forecast contract](../docs/DATA_CONTRACT.md). The first data adapter can use real, outcome-free replay JSON. Create it under the ignored `outputs/` directory from the repo root:

```sh
python -m taxi_arrival.replay_fixture > outputs/query-lab-fixture.json
```

The command returns three checkpoints for the same fixed event, including observed GPS, forecast atoms, raw and calibrated probabilities, versions and SQL-backed membership. Use the supplied destination marker and reveal the outcome only through a separate evaluation adapter. The existing animation and mockup use trees. The JSON uses the prefix transformer.

Implement one connected demonstration backed by shared `taxi_arrival` modules:

1. Historical journey selector and time slider: only the observed GPS prefix and supplied endpoint are inputs.
2. Remaining-time median/interval/CDF, fixed deadline probability and model/calibration version age.
3. Probability query results for journeys exceeding a selected threshold, with the deadline/calibration contract visible.
4. Results explorer for error, coverage, promised-vs-observed success, long-trip groups and processing cost.

The existing `docs/JOURNEY_REPLAY.html` is a prototype illustration, not this completed app. Keep later actual GPS separate as retrospective evidence. Framework selection and UI implementation remain team work; no live service or future street-route predictor is implied.
