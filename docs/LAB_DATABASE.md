# Lab database and local lab server

The lab database puts every stored forecast from the v0.1.0 evidence release in one SQLite file, so the
lab page can replay any journey in any city instead of a fixed set of examples. Nothing is retrained or
re-run: the builder copies issued forecasts, atoms, calibrator knots and metric rows from the pinned files
and refuses to build if any of them differs from its manifest hash.

## Build and serve

```sh
python scripts/fetch_data.py --bundle evidence   # or --from-dir <OneDrive folder>
python -m taxi_arrival.lab_db build              # writes outputs/lab.db and prints the build report
python -m taxi_arrival.lab_server                # http://127.0.0.1:8010
python -m taxi_arrival.lab_db info               # print the stored build report
```

`--all-fixes` also stores GPS and outcomes for journeys without issued forecasts. The default keeps GPS
only for the paired journeys that have forecasts at minutes 3, 5 and 8.

## What the build checks

- SHA-256 of every evidence file it reads against `data/manifest.json`.
- Every journey has forecasts at all three checkpoints, and each issue time equals pickup plus the checkpoint.
- The sum of atom masses at or below the remaining deadline equals the stored raw probability (1e-12).
- The source-only isotonic calibrator reproduces the stored calibrated probability (1e-10).
- The 80% selection for every city and checkpoint equals `ArrivalStore` loaded through `load_forecasts`.
- Tokens are recomputed with `prefix_tokens` from the stored past-only fixes.

The build writes to `lab.db.partial` and renames it only after every check passes.

## Tables

| Table | Contents |
| --- | --- |
| `meta`, `sources` | Schema version, evidence release, build report, and the hash and size of each source file |
| `cities`, `journeys` | Every qualified journey with its role (split), pickup time, goal and whether it has forecasts |
| `prefix_fixes` | Observed GPS up to minute 8 (lon/lat and projected x/y) |
| `models` | The frozen transformer (per-journey) and the city-rotation folds (aggregate metrics only) |
| `forecasts`, `atoms` | Issued median, 80% interval, raw and calibrated probability, and the 13 remaining-time atoms |
| `tokens` | The transformer's input rows, one per minute |
| `calibrators` | Isotonic knots per checkpoint |
| `results` | Every metric CSV in the release and in `experiments/results`, row for row as JSON |
| `outcomes`, `later_fixes` | Arrival time, deadline met, and GPS after minute 8. Only `/api/outcome` and exports with `outcomes=1` read these |

## API (loopback only)

| Route | Returns |
| --- | --- |
| `/api/journeys?city=&checkpoint=&p_min=&p_max=&limit=&offset=` | Journeys ranked by calibrated chance at a checkpoint, no outcomes |
| `/api/replay?trip=` | Everything known at each checkpoint, in the classroom trip shape, no outcomes |
| `/api/outcome?trip=` | Recorded arrival and the rest of the GPS track |
| `/api/query?city=&checkpoint=&threshold=&mode=&deadline=&page=` | Cohort selection; calibrated needs the 13-minute deadline, raw sums atoms for any deadline |
| `/api/grid?threshold=&mode=&deadline=` | Selected and eligible counts for every city and checkpoint |
| `/api/export.csv?city=&checkpoint=&outcomes=0\|1` | Forecast rows as CSV, optionally joined to outcomes |
| `/api/meta`, `/api/cities`, `/api/models`, `/api/calibration`, `/api/results[?source=]` | Build report and stored evidence |

## Sharing

The database and its exports derive from datasets without redistribution rights. Share them only through
the private release or the project OneDrive, never at a public link. Partners can rebuild the identical file
from the evidence bundle with the two commands above.
