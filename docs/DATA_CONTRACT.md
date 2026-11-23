# Journey, forecast and deadline query

Contract v1 implements the fixed arrival event from sections 3 and 6 of the [approved notebook](../notebooks/00_final_project.ipynb). See the [roadmap](ROADMAP.md) for implementation status and [issue #2](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/2) for acceptance criteria.

## Journey and feature input

| Field | Meaning |
| --- | --- |
| `trip_id`, `city` | Stable city-qualified journey ID and exact source city name. Historical IDs already use the city prefix. Preserve both fields when joining or displaying rows. |
| `start_at_utc`, `issued_at_utc` | UTC timestamps. Use the documented city timezone for local-day partitions and display. The Xi'an source timezone and coordinate alignment remain qualified assumptions. |
| Observed GPS | Source longitude, latitude in degrees and strictly increasing elapsed seconds from recorded start. Include positions at or before the checkpoint. The model uses local projected x/y in metres, with Xi'an features in EPSG:32649. |
| Supplied destination | The recorded endpoint coordinate is supplied independently with each request. It defines the goal vector. Its arrival time and intervening positions remain retrospective. |
| Context | The ordered portable features in `protocol.json`, plus elapsed checkpoint minutes. Clock features follow the baseline calendar convention. Temperature, precipitation and wind come from the trip's own city and issue UTC hour. This is historical weather. |
| Checkpoint | Elapsed minute 3, 5 or 8. Sample backwards onto a 60-second grid, allowing up to 90 seconds of observation age and requiring at least three distinct observations. Pad to nine rows with a valid-row mask. |

The model input takes the observed coordinates, supplied destination and allowlisted context. Endpoint time, actual remaining/total duration, later GPS, event outcome, taxi ID and retrospective score belong to separate evaluation records. A duration-derived group can be attached during scoring. Loaders can use complete histories to define benchmark eligibility; the predictor receives a bounded prefix.

## Issued forecast

- Identity is `(trip_id, checkpoint_min, version)`. `ForecastIdentity` adds city, issue time, model version and calibration version. Version strings within the baseline denote that fixed model and checkpoint. A new model, adjustment or calibration needs an independently named version for future replay.
- `IssuedForecast` adds nonnegative remaining-time atoms in minutes with normalized masses, median, nominal 80% interval and the calibrated deadline probability. The raw CDF sums the atoms at or below the supplied duration. The expanded interval, raw CDF and isotonic event probability have distinct meanings.
- The event ID is `arrival_by_start_plus_13m`. The UTC deadline is the start time plus 13 minutes. At minutes 3, 5 and 8 the remaining budget is 10, 8 and 5 minutes. The absolute deadline is equal for all three versions of one journey. An arrival exactly at the deadline counts in the event.
- The calibration is conditional on the checkpoint and event used to fit it. The UI can display a raw CDF for other durations. Calibrated selection for another event requires a version explicitly fitted for that event.
- The optional `xian-prefix-63810-deadline-v2` research curve applies only to the frozen Xi'an distribution at the three checkpoints. Its separately fitted elapsed deadlines are 10, 13, 16, 20, 25, 30, and 40 minutes. An isotonic projection orders each journey's grid probabilities, and interpolation within the grid preserves order. The API calls this mode `research`. See the [measured calibration and limits](../experiments/results/eta-reliability-v2/README.md).

## Query and replay integration

| Boundary | Implementation and expected behavior |
| --- | --- |
| Qualified cache → feature module | Read a city/journey and the matching checkpoint context. Pass the bounded prefix and supplied endpoint into `prefix_tokens`. The first replay reads the pinned Xi'an caches. |
| Features → inference and calibration | `FrozenPrefixPredictor` loads the pinned CPU weights, normalizers and source calibrators, takes forecast identity plus past-only arrays/context, and returns an `IssuedForecast`. The saved-forecast reader returns the same type. |
| Issued forecast → SQLite | `ArrivalStore.replace_forecast` replaces state, atoms and the calibrated fixed-event cache in one transaction. The current store holds the latest supplied row per journey. |
| SQLite → UI | The snapshot CLI queries one cohort and checkpoint. The replay fixture returns observed GPS, versions, deadline, atoms, interval, forecast age and threshold membership per checkpoint in JSON. `ReplayClock.advance` and `ReplayClock.query` provide the recorder-facing API for a sequence of observed events. |

For identical versions and event semantics, direct and cached selection apply the same threshold tolerance of `1e-12`. The default minimum is 0.8. A published forecast is active from its issue time until the fixed deadline or an observed completion, whichever occurs first. Age is wall-clock elapsed replay time since issuance. A completion at the deadline counts in the retrospective event label; the live-style query expires at the deadline.

`ReplayClock.advance(clock_utc, issued, completed_ids, refresh=...)` accepts issues and completions observed by a monotone UTC clock. Bulk refresh writes all eligible versions, incremental refresh writes only new or replaced versions, and deferred ticks remove completed or expired journeys while delaying new writes. Reconstruct a replay to inspect an earlier clock position.

`ReplayClock.query(...)` returns sorted `ReplayAnswer` objects with the checkpoint, original issuance/deadline, forecast and calibration versions, age, raw CDF and displayed probability. The default uses the cached calibrated fixed-event probability. Direct calibrated queries independently sum the atoms and apply the mapping keyed by that issued calibration version. A custom `raw_horizon_min` requires `mode="raw", cached=False`; it evaluates the CDF at age plus the requested horizon. This countdown does not rerun inference or condition on survival. Even in raw mode the fixed-event replay population governs eligibility.

See [issue #9](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/9) and the [benchmark](../experiments/results/replay-benchmark-v1/README.md).

`ArrivalStore.select_raw_snapshot` selects version-matched atom sums for one common elapsed checkpoint. The snapshot cohorts compare different absolute clock times at the same point in each journey. The four-city HTML uses matching saved states and a direct finite sum for raw deadlines. Its optional exact count query uses independent journey arrival indicators. It also reports the expected count and bounds for all/any arrivals that follow from the marginals alone. See the [release walkthrough](CLASSROOM_RELEASE.md).

## Recorded fixture

Run from the repo root after restoring the evidence bundle and installing the package:

```sh
python -m taxi_arrival.replay_fixture --verify-inference
```

The fixture is the notebook's preselected journey `Xi'an:95741`. Its UTC start is `2018-10-15T13:39:55+00:00` and the fixed deadline is `2018-10-15T13:52:55+00:00`. The issue times are 13:42:55, 13:44:55 and 13:47:55 UTC.

| Checkpoint | Raw deadline probability | Calibrated probability | Selected at 0.8 |
| --- | --- | --- | --- |
| 3 | 0.850 | 0.863030 | Yes |
| 5 | 0.550 | 0.649022 | No |
| 8 | 0.925 | 0.921859 | Yes |

The verifier compares independent CPU inference and saved atoms/median/interval to absolute tolerance `2e-4` minutes, atom masses to `1e-12` and deadline probabilities to `1e-10`. The same command without `--verify-inference` emits the saved-data fixture without loading the model. Keep generated JSON under ignored `outputs/`. The fixture uses the [v0.1.0 evidence manifest](../data/manifest.json) and excludes observed outcomes. The design mockup uses the earlier tree replay for this trip. This fixture uses the frozen transformer.
