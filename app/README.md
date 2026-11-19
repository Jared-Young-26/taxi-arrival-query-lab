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

1. Open the file fresh at **minute 3**. The map shows 16 recorded fixes and the supplied destination. The calibrated probability is **86.30%**, so the trip is included at the 80% threshold.
2. Press **Play** or select **minute 5**. The observed prefix expands to 26 fixes. The probability drops to **64.90%** and the trip is excluded. The deadline remains 13:52:55 UTC.
3. Advance to **minute 8**. The path has 41 fixes and the probability rises to **92.19%**, returning the trip to the query.
4. Select **Reveal recorded outcome**. It shows the later GPS overlay and the recorded arrival 8 min 7 s after start, which met the deadline. Reset returns to the first checkpoint, restores the 80% threshold and hides the outcome.
5. Use **Evidence** to connect the single-journey example to the measured Xi’an calibration and SQLite refresh results. Distinguish the raw CDF from the versioned calibrated event probability.

The embedded outcome is a separate retrospective record. The page reads it on reveal, and the builder generates the forecast fixture before loading it. Keep the bundled evidence within the permitted course distribution.

## Verification and scope

```sh
node --test tests/classroom_demo.test.cjs
python -m unittest discover -s tests -v
```

The Node checks run the exported scripts with fresh DOM and timer stubs. They verify the 3 → 5 → 8 sequence, selection changes, threshold changes, outcome gating and reset. The browser tool blocked navigation to the local file during build verification. The [reproduction log](../docs/provenance/FIRST_REPLAY_VERIFICATION.md) covers the underlying pipeline. The demonstration uses one journey and the fixed deadline. The [historical tree replay](../docs/JOURNEY_REPLAY.html) remains an independent classroom fallback.
