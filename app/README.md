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

The page asks one question, "Will this taxi arrive within 13 minutes of pickup?", and walks six steps with **Next** (or the numbered chips):

1. **Minute 3.** 16 GPS fixes, 86.30% calibrated probability, so the trip is in the 80% query.
2. **Minute 5.** The taxi moved about 26 m in two minutes. The probability falls to 64.90% and the trip leaves the query.
3. **Minute 8.** The taxi reaches the drop-off area. 92.19% returns it to the query.
4. **What happened.** The recorded arrival, 8 min 7 s after pickup, is read only now. The deadline was met.
5. **All Xi’an trips.** Selected-set reliability at the 80% threshold for the 19,730 paired Xi’an test trips (`experiments/results/paired-evaluation-v1/metrics.csv`): promised 91.99%, 92.04%, 92.51% versus observed 58.96%, 73.17%, 89.74% at minutes 3, 5, 8.
6. **Takeaway.** The query is exact relative to the stored distribution. The probability still has to be checked against outcomes, and later checkpoints are better calibrated.

**Play** steps through minutes 3, 5 and 8. **Reset** returns to minute 3, restores the 80% threshold and hides the outcome. The threshold slider changes the query result live. "Show the math" holds the raw CDF, median, nominal 80% interval and versions. Raw CDF, calibrated event probability and nominal interval remain distinct outputs.

The embedded outcome is a separate retrospective record. Keep the bundled evidence within the permitted course distribution.

## Verification and scope

```sh
node --test tests/classroom_demo.test.cjs
python -m unittest discover -s tests -v
```

The Node checks run the exported scripts with fresh DOM and timer stubs. They verify the 3 → 5 → 8 sequence, the six story steps, the cohort numbers, selection changes, threshold changes, outcome gating and reset. The browser tool blocked navigation to the local file during build verification. The [reproduction log](../docs/provenance/FIRST_REPLAY_VERIFICATION.md) covers the underlying pipeline. The demonstration uses one journey and the fixed deadline. The [historical tree replay](../docs/JOURNEY_REPLAY.html) remains an independent classroom fallback.
