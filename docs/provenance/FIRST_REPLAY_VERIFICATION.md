# Query Lab foundation verification

November 17, 2026 · Windows x64 · Python 3.12.14

The local check used the existing project environment and cached pinned packages. Key versions were NumPy 2.5.3, pandas 3.0.6, PyArrow 25.0.1, PyTorch 2.14.1 CPU, scikit-learn 1.9.1 and pyproj 3.8.0. Clean teammate installations and a fresh private release download are still covered by [issue #1](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/1).

| Check | Observed result |
| --- | --- |
| `python scripts/fetch_data.py --bundle evidence --verify-only` | All 29 pinned local inputs matched the v0.1.0 manifest. |
| Approved notebook code cells, executed sequentially in one Python process | 20 completed, with 11 figure files regenerated. Source SHA-256 remained `397cc3d61e72eb5a617df917f5f878da5c7ca03ec5d4d0e12d3a7c8530402530`. |
| `python scripts/run_notebook.py --export-only` | Produced the HTML under ignored `outputs/reproduction/`. The notebook-client execution path stalled opening an asyncio loopback socket in the Windows sandbox, so the cell check used in-process execution. |
| `python -m taxi_arrival --city "Xi'an" --checkpoint 8 --minimum-probability 0.8 --limit 1` | 19,730 forecasts stored, 3,198 selected. |
| `python -m taxi_arrival.replay_fixture --verify-inference` | Matched saved atoms, medians, intervals and event probabilities at minutes 3/5/8. Observed-prefix and weather provenance checks passed. SQL membership was yes, no, yes for the same absolute deadline. |
| `python -m unittest discover -s tests -v` | Both the past-only feature and fixed-deadline replacement regression tests passed. |
| [Local-calibration protocol preflight](../../experiments/transformer-local-calibration-v1.md#cohort-and-label-budget) | 39,666 fitting candidates, 11,816 calibration candidates and 19,730 matching paired evaluation IDs. These checks ran before new intervention scoring. |

The [contract](../DATA_CONTRACT.md#recorded-fixture) contains the expected replay outputs and numerical tolerances.
