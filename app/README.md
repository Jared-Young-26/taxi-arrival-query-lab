# Query Lab

The four-city build covers Porto, San Francisco, Chengdu and Xi'an. It ranks whole paired cohorts, shows `P(T ≤ d)` through its atom contributions, evaluates an explicitly independent possible-world count query, and includes all eleven approved notebook figures. See the [classroom build and runbook](../docs/CLASSROOM_RELEASE.md).

```sh
python -m taxi_arrival.query_lab --verify-inference
```

Open `outputs/query-lab.html` in a browser.

## One-journey fallback

Build the standalone demo from the project root after restoring the v0.1.0 evidence and installing the [project environment](../docs/SETUP.md):

```sh
python -m taxi_arrival.classroom_demo --verify-inference
```

Open `outputs/query-lab-classroom.html` in a browser. The HTML runs offline with its data and scripts embedded. The build uses the shared pinned [forecast and replay contract](../docs/DATA_CONTRACT.md) for one recorded Xi’an journey. The CPU check independently verifies the saved forecasts before export. The page displays the same fixed event at every checkpoint, arrival by recorded start + 13 minutes.

## Classroom walkthrough

The page asks one question, "Will this taxi arrive within 13 minutes of pickup?", and walks seven steps with **Next** (or the numbered chips):

1. **Minute 3.** 16 GPS fixes, 86.30% calibrated probability, so the trip is in the 80% query.
2. **Minute 5.** The taxi moved about 26 m in two minutes. The probability falls to 64.90% and the trip leaves the query.
3. **Minute 8.** The taxi reaches the drop-off area. 92.19% returns it to the query.
4. **What happened.** The recorded arrival, 8 min 7 s after pickup, is read only now. The deadline was met.
5. **All Xi’an trips.** Selected-set reliability at the 80% threshold for the 19,730 paired Xi’an test trips (`experiments/results/paired-evaluation-v1/metrics.csv`): promised 91.99%, 92.04%, 92.51% versus observed 58.96%, 73.17%, 89.74% at minutes 3, 5, 8.
6. **Other cities.** Pick the held-out city (Porto, San Francisco, Chengdu, Xi’an) and the model (prefix transformer or summary trees). Each fold comes from the existing leave-one-city-out study (`outputs/spatial_rl/spatial_metrics.csv`, normal context, all paired journeys). Nothing is refitted in the build. Transformer folds pool their three seeds, weighting selected-set promise and outcome by the number selected. The page labels these runs as exploratory and separate from the frozen model. Chengdu has 109 test trips and is flagged as too small to judge.
7. **Takeaway.** The query is exact relative to the stored distribution. The probability still has to be checked against outcomes, later checkpoints are better calibrated, and the held-out city sets how honest early promises are.

**Pick a taxi** switches between six recorded test-role journeys: the Xi’an default plus five contrasting examples taken from the four-city Query Lab's hash-sampled examples (`EXAMPLE_TRIPS` in `classroom_demo.py`). Each uses its own stored forecasts, atoms and tokens. Outcomes stay in the separate outcome record and are read only on **What happened**. The badge on a revealed taxi says whether the minute-8 promise held. The query table lists all six taxis at the same minute since pickup. These six were chosen for contrast, so they are illustrations; step 5 is the representative result.

**Drive** animates the taxi along the recorded fixes from pickup. Between fixes the car is drawn on the straight line joining them, which is a display interpolation only. The probability changes only when a forecast is issued at minutes 3, 5 and 8. No forecast exists for other minutes, and calibrators exist only for those checkpoints.

**How the model got this number** links the five stages for the current checkpoint: (A) GPS fixes, (B) the transformer's input tokens, one row of six numbers per minute (along, across, distance to goal, speed, fix age, time), which fill in as the taxi drives, (C) the 13 remaining-time atoms whose mass before the deadline is the raw probability, (D) the source-only isotonic calibrator, drawn from its fitted thresholds, and (E) the query decision. The page checks on load that earlier checkpoints' tokens are the first rows of the minute-8 table. The tests check that the atom mass equals the stored raw probability and that the calibrator thresholds reproduce the stored calibrated probability.

The build also needs `outputs/spatial_rl/spatial_metrics.csv` and the source calibrator bundle. **Reset** returns to minute 3, restores the 80% threshold and hides the outcome. The threshold slider changes the query result live. "Show the math" holds the raw CDF, median, nominal 80% interval and versions. Raw CDF, calibrated event probability and nominal interval remain distinct outputs.

The embedded outcome is a separate retrospective record. Keep the bundled evidence within the permitted course distribution.

## Verification and scope

```sh
node --test tests/classroom_demo.test.cjs
python -m unittest discover -s tests -v
```

The Node checks run the exported scripts with fresh DOM and timer stubs. They verify the 3 → 5 → 8 sequence, the seven story steps, the drive animation, the city swap, the cohort numbers, selection changes, threshold changes, outcome gating and reset. The browser tool blocked navigation to the local file during build verification. The [reproduction log](../docs/provenance/FIRST_REPLAY_VERIFICATION.md) covers the underlying pipeline. The demonstration uses one journey and the fixed deadline. The [historical tree replay](../docs/JOURNEY_REPLAY.html) remains an independent classroom fallback.
