"""Build and read the local Query Lab database from the pinned, hash-checked evidence release.

``python -m taxi_arrival.lab_db build`` writes ``outputs/lab.db``. Nothing is refitted or re-run:
every forecast, atom, calibrator knot and metric row comes from the v0.1.0 evidence files, and
the build refuses to run if any file it reads differs from its manifest hash. Outcomes (arrival
time and the GPS after the last checkpoint) live in their own tables, so a replay query that
reads only the forecast tables cannot see them.

The database is derived from source datasets without redistribution rights. Keep it under the
ignored ``outputs/`` folder and share it only through the private release or OneDrive.
"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from .baseline import (ATOMS_PATH, ISSUED_PATH, MODEL_VERSION, SOURCE_CALIBRATOR_PATH, STEM,
                       load_event_calibrators, load_forecasts, source_calibration_version)
from .city_data import CITIES
from .contracts import (CHECKPOINTS, DEADLINE_AFTER_START_MIN, DEFAULT_MINIMUM_PROBABILITY, EVENT_ID,
                        THRESHOLD_TOLERANCE)
from .features import prefix_tokens
from .lab_inference import GROUPS, HEADS, SCHEMA as INFERENCE_SCHEMA
from .store import ArrivalStore


SCHEMA_VERSION = 4
# Exploratory weather-on/off retrains (two seeds each). Not part of the pinned release, so their hashes are
# recorded rather than verified, and every view built on them is labelled exploratory.
WEATHER_RUN_DIR = Path("outputs/transformer-weather-v2-final")
WEATHER_FIELDS = ("temperature_2m", "precipitation", "wind_speed_10m")
DEFAULT_OUTPUT = Path("outputs/lab.db")
TOKEN_COLUMNS = ("along_km", "across_km", "to_goal_km", "speed_kmh", "fix_age_s", "time_min")
LAST_CHECKPOINT_S = CHECKPOINTS[-1] * 60
BATCH = 2000
# Aggregate results shipped in the evidence release. They are stored row for row; there are no
# per-journey forecasts behind them in the release, which the models table records.
RESULT_PATHS = (
    "outputs/attention/metrics.csv",
    "outputs/spatial_rl/spatial_metrics.csv",
    "outputs/spatial_rl/component_complexity_gates.csv",
    "outputs/adaptive/adaptation_metrics.csv",
    "outputs/adaptive/replay_metrics.csv",
    "outputs/adaptive/countdown_comparison.csv",
    "outputs/final/query_benchmarks.csv",
)

SCHEMA = f"""
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, rows INTEGER);
CREATE TABLE cities(
    city TEXT PRIMARY KEY, timezone TEXT, epsg INTEGER, episode TEXT, caveat TEXT,
    first_local_day TEXT, last_local_day TEXT, cadence_median_s REAL);
CREATE TABLE journeys(
    jid INTEGER PRIMARY KEY, trip_id TEXT NOT NULL UNIQUE, city TEXT NOT NULL REFERENCES cities,
    split TEXT NOT NULL, start_utc TEXT NOT NULL, start_local TEXT, cadence_median_s REAL,
    goal_lon REAL, goal_lat REAL, goal_x REAL, goal_y REAL,
    tracked INTEGER NOT NULL DEFAULT 0, paired INTEGER NOT NULL DEFAULT 0);
-- Observed fixes up to the last checkpoint ({LAST_CHECKPOINT_S} s). A replay at minute m reads elapsed_s <= 60m.
CREATE TABLE prefix_fixes(
    jid INTEGER NOT NULL, seq INTEGER NOT NULL, elapsed_s REAL NOT NULL,
    lon REAL NOT NULL, lat REAL NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
    PRIMARY KEY(jid, seq)) WITHOUT ROWID;
CREATE TABLE models(
    model TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL, seeds INTEGER,
    held_out_city TEXT, per_journey INTEGER NOT NULL, note TEXT);
CREATE TABLE forecasts(
    jid INTEGER NOT NULL, model TEXT NOT NULL REFERENCES models, checkpoint_min INTEGER NOT NULL,
    version TEXT NOT NULL, calibration_version TEXT NOT NULL,
    issued_utc TEXT NOT NULL, deadline_utc TEXT NOT NULL, remaining_deadline_min REAL NOT NULL,
    median_min REAL NOT NULL, low_min REAL NOT NULL, high_min REAL NOT NULL,
    raw_probability REAL NOT NULL, calibrated_probability REAL NOT NULL,
    PRIMARY KEY(jid, model, checkpoint_min)) WITHOUT ROWID;
CREATE TABLE atoms(
    jid INTEGER NOT NULL, model TEXT NOT NULL, checkpoint_min INTEGER NOT NULL, k INTEGER NOT NULL,
    remaining_min REAL NOT NULL, mass REAL NOT NULL,
    PRIMARY KEY(jid, model, checkpoint_min, k)) WITHOUT ROWID;
-- The transformer's input rows: one per minute on the 60-second grid, valid rows only.
CREATE TABLE tokens(
    jid INTEGER NOT NULL, checkpoint_min INTEGER NOT NULL, row INTEGER NOT NULL,
    {", ".join(f"{name} REAL NOT NULL" for name in TOKEN_COLUMNS)},
    PRIMARY KEY(jid, checkpoint_min, row)) WITHOUT ROWID;
CREATE TABLE calibrators(
    calibration_version TEXT NOT NULL, checkpoint_min INTEGER NOT NULL, k INTEGER NOT NULL,
    raw REAL NOT NULL, calibrated REAL NOT NULL, PRIMARY KEY(calibration_version, k)) WITHOUT ROWID;
-- Historical weather at each forecast's issue hour: an input the model reads, not an outcome.
CREATE TABLE weather_obs(
    jid INTEGER NOT NULL, checkpoint_min INTEGER NOT NULL, hour_utc TEXT NOT NULL,
    temperature_2m REAL, precipitation REAL, wind_speed_10m REAL,
    PRIMARY KEY(jid, checkpoint_min)) WITHOUT ROWID;
-- Exploratory matched retrains with and without the weather inputs.
CREATE TABLE weather_runs(
    jid INTEGER NOT NULL, checkpoint_min INTEGER NOT NULL, method TEXT NOT NULL, seed INTEGER NOT NULL,
    median_min REAL NOT NULL, raw_probability REAL NOT NULL, calibrated_probability REAL NOT NULL,
    PRIMARY KEY(jid, checkpoint_min, method, seed)) WITHOUT ROWID;
CREATE TABLE results(source TEXT NOT NULL, row INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(source, row));
-- Retrospective records. Only /api/outcome and scoring read these.
CREATE TABLE outcomes(
    jid INTEGER PRIMARY KEY, arrival_elapsed_s REAL NOT NULL, arrival_utc TEXT NOT NULL,
    arrived_by_deadline INTEGER NOT NULL);
CREATE TABLE later_fixes(
    jid INTEGER NOT NULL, seq INTEGER NOT NULL, elapsed_s REAL NOT NULL, lon REAL NOT NULL, lat REAL NOT NULL,
    PRIMARY KEY(jid, seq)) WITHOUT ROWID;
""" + INFERENCE_SCHEMA
INDEXES = """
CREATE INDEX journeys_city ON journeys(city, split, paired);
CREATE INDEX forecasts_query ON forecasts(model, checkpoint_min, calibrated_probability);
"""


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest_entries(root):
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    entries = {item["path"]: item for bundle in manifest["bundles"] if bundle["group"] == "evidence"
               for item in bundle["files"]}
    return manifest, entries


def verified(root, entries, relative):
    """Return the path after checking it against the pinned manifest hash."""
    relative = Path(relative).as_posix()
    if relative not in entries:
        raise ValueError(f"{relative} is not in the pinned evidence manifest")
    path = root / relative
    digest = sha256(path)
    if digest != entries[relative]["sha256"]:
        raise ValueError(f"{relative} does not match the pinned evidence release; refusing to build")
    return path, digest


def iso(value):
    return pd.Timestamp(value).isoformat()


def build(root, output=DEFAULT_OUTPUT, *, all_fixes=False, inference=None, strict_inference=True, log=print):
    """Write the lab database atomically and return the build report.

    ``inference`` is an optional frozen predictor. When given, every state is reissued on CPU and the
    exploratory attention and what-if tables are filled (see ``lab_inference``).
    """
    root = Path(root)
    output = Path(output) if Path(output).is_absolute() else root / output
    manifest, entries = manifest_entries(root)
    sources = {}

    def check(relative):
        relative = Path(relative).as_posix()
        if relative not in sources:
            path, digest = verified(root, entries, relative)
            sources[relative] = [relative, digest, path.stat().st_size, None]
        return root / relative

    for relative in (ISSUED_PATH, ATOMS_PATH, SOURCE_CALIBRATOR_PATH,
                     *(spec.journey_path for spec in CITIES.values())):
        check(relative)
    calibrators = load_event_calibrators(root)

    log("Reading issued forecasts and atoms")
    issued = pd.read_parquet(root / ISSUED_PATH, columns=[
        "city", "trip_id", "elapsed_min", "prediction_utc", "eta_min", "low", "high", "prob_raw", "prob"])
    issued = issued.sort_values(["city", "trip_id", "elapsed_min"], kind="stable").reset_index(drop=True)
    keys = pd.MultiIndex.from_frame(issued[["trip_id", "elapsed_min"]])
    if not keys.is_unique:
        raise ValueError("Duplicate issued forecast identities")
    with np.load(root / ATOMS_PATH, allow_pickle=False) as archive:
        atom_keys = pd.MultiIndex.from_arrays([archive["trip_id"], archive["checkpoint"]])
        indices = atom_keys.get_indexer(keys)
        if len(atom_keys) != len(issued) or (indices < 0).any():
            raise ValueError("Issued rows and saved atom keys differ")
        atom_times = archive["times"][indices].astype(float)
        atom_masses = archive["probabilities"][indices].astype(float)
    points = issued.elapsed_min.to_numpy()
    remaining = DEADLINE_AFTER_START_MIN - points
    raw = ((atom_times <= remaining[:, None]) * atom_masses).sum(axis=1)
    np.testing.assert_allclose(raw, issued.prob_raw, rtol=0, atol=1e-12,
                               err_msg="Atom sums differ from the stored raw probabilities")
    for minute in CHECKPOINTS:
        rows = points == minute
        np.testing.assert_allclose(calibrators[source_calibration_version(minute)](raw[rows]),
                                   issued.prob.to_numpy()[rows], rtol=0, atol=1e-10,
                                   err_msg=f"Calibrator does not reproduce the stored minute-{minute} probability")
    counts = issued.groupby("trip_id").elapsed_min.agg(lambda values: tuple(sorted(values)))
    unpaired = counts[counts != CHECKPOINTS]
    if len(unpaired):
        raise ValueError(f"{len(unpaired)} journeys lack one of the checkpoints {CHECKPOINTS}")
    if not all(trip.startswith(city + ":") for trip, city in zip(issued.trip_id, issued.city, strict=True)):
        raise ValueError("Issued forecasts carry unqualified journey identities")

    partial = output.with_name(output.name + ".partial")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial.unlink(missing_ok=True)
    connection = sqlite3.connect(partial)
    try:
        connection.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
        report = _fill(root, connection, issued, atom_times, atom_masses, calibrators, check, all_fixes, log)
        for relative, rows in report["results"].items():
            if relative in sources:
                sources[relative][3] = rows
        connection.executemany("INSERT INTO sources VALUES(?,?,?,?)", sources.values())
        parity = _selection_parity(root, connection)
        report["selection"] = parity
        if inference is not None:
            from .lab_inference import fill_inference

            for relative in ("outputs/attention/models/normalization.joblib",
                             "outputs/attention/models/source_calibrators.joblib",
                             f"outputs/attention/models/{STEM}.pt"):
                _optional(root, check, relative)
            log("Reissuing every state through the frozen model (attention and what-ifs)")
            report["inference"] = fill_inference(root, connection, inference, strict=strict_inference, log=log)
        meta = {
            "schema_version": SCHEMA_VERSION, "evidence_release": manifest["release_tag"],
            "model_version": MODEL_VERSION, "event_id": EVENT_ID,
            "deadline_after_start_min": DEADLINE_AFTER_START_MIN,
            "default_minimum_probability": DEFAULT_MINIMUM_PROBABILITY,
            "threshold_tolerance": THRESHOLD_TOLERANCE, "checkpoints": list(CHECKPOINTS),
            "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fixes_scope": "all journeys" if all_fixes else "journeys with issued forecasts",
            "inference_scope": ("exploratory CPU reissue of the frozen model, no training" if inference is not None
                                else None),
        }
        connection.executemany("INSERT INTO meta VALUES(?,?)",
                               [(key, json.dumps(value)) for key, value in {**meta, "report": report}.items()])
        connection.executescript(INDEXES + "ANALYZE;")
        connection.commit()
    except BaseException:
        connection.close()
        partial.unlink(missing_ok=True)
        raise
    connection.close()
    os.replace(partial, output)
    report["bytes"] = output.stat().st_size
    return report


def _fill(root, connection, issued, atom_times, atom_masses, calibrators, check, all_fixes, log):
    from .city_data import load_journeys

    report = {"cities": {}}
    forecast_ids = set(issued.trip_id)
    jid_of = {}
    next_jid = 1
    for city, spec in CITIES.items():
        catalog = load_journeys(root, city, columns=["split", "start_utc", "start_local", "gps_cadence_median_s"])
        catalog = catalog.sort_values("trip_id", kind="stable")
        connection.execute("INSERT INTO cities VALUES(?,?,?,?,?,?,?,?)", (
            city, spec.timezone, spec.epsg, spec.episode, spec.caveat,
            catalog.start_local.min().date().isoformat(), catalog.start_local.max().date().isoformat(),
            float(catalog.gps_cadence_median_s.median())))
        rows = []
        for row in catalog.itertuples(index=False):
            jid_of[row.trip_id] = next_jid
            paired = row.trip_id in forecast_ids
            rows.append((next_jid, row.trip_id, city, row.split, iso(row.start_utc), iso(row.start_local),
                         float(row.gps_cadence_median_s), int(paired)))
            next_jid += 1
        connection.executemany(
            "INSERT INTO journeys(jid,trip_id,city,split,start_utc,start_local,cadence_median_s,paired) "
            "VALUES(?,?,?,?,?,?,?,?)", rows)
        missing = {trip for trip in forecast_ids if trip.startswith(city + ":")} - set(catalog.trip_id)
        if missing:
            raise ValueError(f"{len(missing)} {city} forecasts have no qualified journey")
        tracked = catalog.trip_id.tolist() if all_fixes else sorted(
            trip for trip in forecast_ids if trip.startswith(city + ":"))
        log(f"{city}: {len(catalog)} journeys, tracking {len(tracked)}")
        report["cities"][city] = {"journeys": len(catalog), "tracked": len(tracked),
                                  "roles": {key: int(n) for key, n in catalog.split.value_counts().items()}}
        for start in range(0, len(tracked), BATCH):
            _track(root, connection, city, tracked[start:start + BATCH], jid_of)

    log("Writing forecasts, atoms and tokens")
    model = MODEL_VERSION
    connection.executemany("INSERT INTO models VALUES(?,?,?,?,?,?,?)", _models(root, check))
    goals, starts = {}, {}
    for jid, x, y, start in connection.execute("SELECT jid, goal_x, goal_y, start_utc FROM journeys WHERE paired=1"):
        goals[jid], starts[jid] = np.array([x, y]), pd.Timestamp(start)
    prefixes = {}
    for jid, t, x, y in connection.execute(
            "SELECT f.jid, f.elapsed_s, f.x, f.y FROM prefix_fixes f JOIN journeys j USING(jid) "
            "WHERE j.paired=1 ORDER BY f.jid, f.seq"):
        prefixes.setdefault(jid, []).append((t, x, y))
    prefixes = {jid: np.asarray(rows, dtype=float) for jid, rows in prefixes.items()}
    forecast_rows, atom_rows, token_rows = [], [], []
    for index, row in enumerate(issued.itertuples(index=False)):
        jid, minute = jid_of[row.trip_id], int(row.elapsed_min)
        start = starts[jid]
        if row.prediction_utc != start + timedelta(minutes=minute):
            raise ValueError(f"Unaligned GPS and issue clocks for {row.trip_id}")
        forecast_rows.append((
            jid, model, minute, f"{model}-checkpoint{minute}", source_calibration_version(minute),
            iso(row.prediction_utc), iso(start + timedelta(minutes=DEADLINE_AFTER_START_MIN)),
            DEADLINE_AFTER_START_MIN - minute, float(row.eta_min), float(row.low), float(row.high),
            float(row.prob_raw), float(row.prob)))
        atom_rows.extend((jid, model, minute, k, float(t), float(w))
                         for k, (t, w) in enumerate(zip(atom_times[index], atom_masses[index], strict=True)))
        fixes = prefixes[jid]
        fixes = fixes[fixes[:, 0] <= minute * 60]
        tokens, valid = prefix_tokens(fixes[:, 0], fixes[:, 1:], goals[jid], minute)
        token_rows.extend((jid, minute, r, *map(float, tokens[r])) for r in np.flatnonzero(valid))
        if len(forecast_rows) >= 20000:
            _flush(connection, forecast_rows, atom_rows, token_rows)
    _flush(connection, forecast_rows, atom_rows, token_rows)

    for minute in CHECKPOINTS:
        version = source_calibration_version(minute)
        fitted = calibrators[version].__self__
        connection.executemany("INSERT INTO calibrators VALUES(?,?,?,?,?)", [
            (version, minute, k, float(x), float(y))
            for k, (x, y) in enumerate(zip(fitted.X_thresholds_, fitted.y_thresholds_, strict=True))])

    report["weather_obs"] = _weather_obs(root, connection, check, jid_of, issued)
    report["weather_runs"] = _weather_runs(root, connection, jid_of, log)
    report["results"] = _results(root, connection, check)
    report["journeys_with_forecasts"] = len(forecast_ids)
    report["states"] = len(issued)
    return report


def _weather_obs(root, connection, check, jid_of, issued):
    from .city_data import load_weather

    rows = []
    for city, spec in CITIES.items():
        check(Path("data/raw") / f"{spec.stem}_weather.json")
        weather = load_weather(root, city)
        block = issued[issued.city == city]
        hours = block.prediction_utc.dt.floor("h")
        values = weather.reindex(hours)
        for trip, minute, hour, record in zip(block.trip_id, block.elapsed_min, hours, values.itertuples(index=False),
                                              strict=True):
            rows.append((jid_of[trip], int(minute), iso(hour), *(None if pd.isna(v) else float(v) for v in record)))
    connection.executemany("INSERT INTO weather_obs VALUES(?,?,?,?,?,?)", rows)
    return sum(row[3] is not None for row in rows)


def _weather_runs(root, connection, jid_of, log):
    """Load the exploratory weather-on/off forecasts when the run folder is present; return the row count."""
    folder = root / WEATHER_RUN_DIR
    if not folder.is_dir():
        log("No exploratory weather run folder; skipping the weather comparison")
        return 0
    total = 0
    for city, spec in CITIES.items():
        path = folder / f"{spec.stem}-issued.parquet"
        if not path.exists():
            continue
        frame = pd.read_parquet(path, columns=["trip_id", "checkpoint_min", "method", "seed", "time_atoms_min",
                                               "atom_masses", "median_min", "calibrated_probability"])
        rows = []
        for row in frame.itertuples(index=False):
            if row.trip_id not in jid_of or row.method not in ("weather_on", "weather_off"):
                raise ValueError(f"Unexpected weather run row for {row.trip_id}")
            times, masses = np.asarray(row.time_atoms_min, float), np.asarray(row.atom_masses, float)
            raw = float(masses[times <= DEADLINE_AFTER_START_MIN - row.checkpoint_min].sum())
            rows.append((jid_of[row.trip_id], int(row.checkpoint_min), row.method, int(row.seed),
                         float(row.median_min), raw, float(row.calibrated_probability)))
        connection.executemany("INSERT INTO weather_runs VALUES(?,?,?,?,?,?,?)", rows)
        connection.execute("INSERT INTO sources VALUES(?,?,?,?)",
                           ((WEATHER_RUN_DIR / path.name).as_posix() + " (exploratory, unpinned)",
                            sha256(path), path.stat().st_size, len(rows)))
        total += len(rows)
    return total


def _flush(connection, forecast_rows, atom_rows, token_rows):
    connection.executemany(f"INSERT INTO forecasts VALUES({','.join('?' * 13)})", forecast_rows)
    connection.executemany("INSERT INTO atoms VALUES(?,?,?,?,?,?)", atom_rows)
    connection.executemany(f"INSERT INTO tokens VALUES({','.join('?' * 9)})", token_rows)
    for rows in (forecast_rows, atom_rows, token_rows):
        rows.clear()


def _track(root, connection, city, ids, jid_of):
    from .city_data import load_journeys

    journeys = load_journeys(root, city, ids=ids, columns=["start_utc", "times", "lon", "lat", "x", "y"])
    prefix, later, outcomes, goals = [], [], [], []
    for row in journeys.itertuples(index=False):
        jid = jid_of[row.trip_id]
        times = np.asarray(row.times, dtype=float)
        if not len(times) or times[0] != 0 or (np.diff(times) <= 0).any():
            raise ValueError(f"Expected increasing fix times from zero for {row.trip_id}")
        lon, lat = np.asarray(row.lon, dtype=float), np.asarray(row.lat, dtype=float)
        x, y = np.asarray(row.x, dtype=float), np.asarray(row.y, dtype=float)
        goals.append((float(lon[-1]), float(lat[-1]), float(x[-1]), float(y[-1]), jid))
        for seq, values in enumerate(zip(times, lon, lat, x, y, strict=True)):
            if values[0] <= LAST_CHECKPOINT_S:
                prefix.append((jid, seq, *map(float, values)))
            else:
                later.append((jid, seq, *map(float, values[:3])))
        start = pd.Timestamp(row.start_utc)
        arrival = start + timedelta(seconds=float(times[-1]))
        outcomes.append((jid, float(times[-1]), iso(arrival),
                         int(arrival <= start + timedelta(minutes=DEADLINE_AFTER_START_MIN))))
    connection.executemany("UPDATE journeys SET goal_lon=?, goal_lat=?, goal_x=?, goal_y=?, tracked=1 WHERE jid=?",
                           goals)
    connection.executemany("INSERT INTO prefix_fixes VALUES(?,?,?,?,?,?,?)", prefix)
    connection.executemany("INSERT INTO later_fixes VALUES(?,?,?,?,?)", later)
    connection.executemany("INSERT INTO outcomes VALUES(?,?,?,?)", outcomes)


def _optional(root, check, relative):
    if not (root / relative).exists():
        return None
    return check(relative)


def _models(root, check):
    rows = [(MODEL_VERSION, "Prefix transformer", "Prefix transformer (seed 63810)", 1, None, 1,
             "Frozen classroom model; source-only isotonic calibration per checkpoint")]
    path = _optional(root, check, "outputs/spatial_rl/spatial_metrics.csv")
    if path is None:
        return rows
    folds = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["context"] == "Normal context" and row["scope"] == "All paired journeys":
                key = (row["model"], row["held_city"], row["checkpoint_min"])
                folds[key] = folds.get(key, 0) + 1
    seeds = {}
    for (model, city, _), count in folds.items():
        seeds[(model, city)] = max(seeds.get((model, city), 0), count)
    for (model, city), count in sorted(seeds.items()):
        rows.append((f"rotation:{model}:{city}", model, f"{model}, {city} held out", count, city, 0,
                     "Leave-one-city-out fold; only aggregate metrics are in the evidence release"))
    return rows


def _results(root, connection, check):
    stored = {}
    candidates = [*RESULT_PATHS, *sorted(p.relative_to(root).as_posix()
                                         for p in (root / "experiments/results").glob("*/*.csv"))]
    for relative in candidates:
        if relative.startswith("outputs/"):
            path = _optional(root, check, relative)
        else:
            path = root / relative
        if path is None:
            continue
        with path.open(encoding="utf-8", newline="") as stream:
            rows = [(relative, index, json.dumps(row, allow_nan=False))
                    for index, row in enumerate(csv.DictReader(stream))]
        connection.executemany("INSERT INTO results VALUES(?,?,?)", rows)
        stored[relative] = len(rows)
    return stored


def _selection_parity(root, connection):
    """Compare the database's 80% selections to ArrivalStore loaded from the same evidence."""
    lab = LabDB.__new__(LabDB)
    lab.connection = connection
    output = []
    for city in CITIES:
        for minute in CHECKPOINTS:
            store = ArrivalStore()
            try:
                forecasts = load_forecasts(root, city, minute)
                store.apply_tick(forecasts)
                expected = [row[0] for row in store.select(DEADLINE_AFTER_START_MIN - minute)]
            finally:
                store.close()
            selected = lab.select_ids(city, minute)
            if selected != expected:
                raise ValueError(f"Database and ArrivalStore selections differ for {city}, minute {minute}")
            output.append({"city": city, "checkpoint_min": minute, "eligible": len(forecasts),
                           "selected": len(selected)})
    return output


class LabDB:
    """Read-only access for the lab server. Replay methods never touch the outcome tables."""

    def __init__(self, path):
        self.connection = sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro", uri=True,
                                          check_same_thread=False)
        version = self.meta().get("schema_version")
        if version != SCHEMA_VERSION:
            raise ValueError(f"Expected lab database schema {SCHEMA_VERSION}, found {version}")

    def close(self):
        self.connection.close()

    def meta(self):
        return {key: json.loads(value) for key, value in self.connection.execute("SELECT key, value FROM meta")}

    def cities(self):
        rows = self.connection.execute("""
            SELECT c.city, c.timezone, c.epsg, c.episode, c.caveat, c.first_local_day, c.last_local_day,
                   c.cadence_median_s, j.split, COUNT(*), SUM(j.paired)
            FROM cities c JOIN journeys j USING(city) GROUP BY c.city, j.split ORDER BY c.rowid, j.split""")
        output = {}
        for city, tz, epsg, episode, caveat, first, last, cadence, split, count, paired in rows:
            entry = output.setdefault(city, {"city": city, "timezone": tz, "epsg": epsg, "episode": episode,
                                             "caveat": caveat, "first": first, "last": last,
                                             "cadence": cadence, "roles": {}, "paired": 0})
            entry["roles"][split] = count
            entry["paired"] += paired
        return list(output.values())

    def select_ids(self, city, checkpoint_min, threshold=DEFAULT_MINIMUM_PROBABILITY, model=MODEL_VERSION):
        return [row[0] for row in self.connection.execute("""
            SELECT j.trip_id FROM forecasts f JOIN journeys j USING(jid)
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=? AND f.calibrated_probability>=?
            ORDER BY f.calibrated_probability DESC, j.trip_id""",
            (city, model, checkpoint_min, threshold - THRESHOLD_TOLERANCE))]

    def journeys(self, city, checkpoint_min=CHECKPOINTS[-1], *, p_min=0.0, p_max=1.0, limit=50, offset=0,
                 model=MODEL_VERSION):
        """Journeys with forecasts in a city, filtered on the calibrated probability at one checkpoint."""
        _check_checkpoint(checkpoint_min)
        if not 0 <= p_min <= p_max <= 1 or not 1 <= limit <= 500 or offset < 0:
            raise ValueError("Expected 0 <= p_min <= p_max <= 1, 1 <= limit <= 500 and offset >= 0")
        where = ("FROM forecasts f JOIN journeys j USING(jid) WHERE j.city=? AND f.model=? AND f.checkpoint_min=? "
                 "AND f.calibrated_probability>=? AND f.calibrated_probability<=?")
        params = (city, model, checkpoint_min, p_min - THRESHOLD_TOLERANCE, p_max + THRESHOLD_TOLERANCE)
        total, = self.connection.execute(f"SELECT COUNT(*) {where}", params).fetchone()
        rows = self.connection.execute(
            f"SELECT j.trip_id, j.split, j.start_utc, f.raw_probability, f.calibrated_probability, f.median_min "
            f"{where} ORDER BY f.calibrated_probability DESC, j.trip_id LIMIT ? OFFSET ?",
            (*params, limit, offset)).fetchall()
        cutoff = DEFAULT_MINIMUM_PROBABILITY - THRESHOLD_TOLERANCE
        return {"total": total, "rows": [
            {"trip_id": trip, "split": split, "start_at_utc": start, "raw": raw, "probability": p,
             "median_min": median, "selected": p >= cutoff}
            for trip, split, start, raw, p, median in rows]}

    def histogram(self, city, checkpoint_min, bins=20, model=MODEL_VERSION):
        """Counts of calibrated probabilities in equal-width bins over [0, 1] (the last bin includes 1)."""
        _check_checkpoint(checkpoint_min)
        if not 2 <= bins <= 100:
            raise ValueError("Choose between 2 and 100 bins")
        counts = [0] * bins
        for index, n in self.connection.execute("""
                SELECT MIN(CAST(f.calibrated_probability * ? AS INTEGER), ? - 1), COUNT(*)
                FROM forecasts f JOIN journeys j USING(jid)
                WHERE j.city=? AND f.model=? AND f.checkpoint_min=? GROUP BY 1""",
                (bins, bins, city, model, checkpoint_min)):
            counts[index] = n
        return {"bins": bins, "counts": counts, "total": sum(counts)}

    def _probabilities(self, city, checkpoint_min, threshold, model):
        return self.connection.execute("""
            SELECT f.jid, f.calibrated_probability FROM forecasts f JOIN journeys j USING(jid)
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=? AND f.calibrated_probability>=?""",
            (city, model, checkpoint_min, threshold - THRESHOLD_TOLERANCE)).fetchall()

    def reliability(self, city, checkpoint_min, bins=10, model=MODEL_VERSION):
        """Scoring: stated probability against the observed on-time rate, in equal-width bins."""
        _check_checkpoint(checkpoint_min)
        rows = self.connection.execute("""
            SELECT MIN(CAST(f.calibrated_probability * ? AS INTEGER), ? - 1) AS b, COUNT(*),
                   AVG(f.calibrated_probability), AVG(o.arrived_by_deadline)
            FROM forecasts f JOIN journeys j USING(jid) JOIN outcomes o USING(jid)
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=? GROUP BY b ORDER BY b""",
            (bins, bins, city, model, checkpoint_min)).fetchall()
        brier, = self.connection.execute("""
            SELECT AVG((f.calibrated_probability - o.arrived_by_deadline) * (f.calibrated_probability - o.arrived_by_deadline))
            FROM forecasts f JOIN journeys j USING(jid) JOIN outcomes o USING(jid)
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=?""", (city, model, checkpoint_min)).fetchone()
        return {"bins": bins, "brier": brier, "rows": [
            {"bin": b, "count": n, "stated": stated, "observed": observed} for b, n, stated, observed in rows]}

    def arrivals(self, city, checkpoint_min, threshold=DEFAULT_MINIMUM_PROBABILITY, *, actual=False,
                 model=MODEL_VERSION):
        """How many selected taxis arrive on time, if each arrives independently with its stated probability.

        The count of successes among independent trials with different probabilities follows the
        Poisson-binomial distribution, computed exactly here by convolution.
        """
        _check_checkpoint(checkpoint_min)
        rows = self._probabilities(city, checkpoint_min, threshold, model)
        probabilities = np.array([p for _, p in rows], dtype=float)
        pmf = np.ones(1)
        for p in probabilities:
            pmf = np.concatenate([pmf * (1 - p), [0.0]]) + np.concatenate([[0.0], pmf * p])
        cumulative = np.cumsum(pmf)
        low, high = int(np.searchsorted(cumulative, 0.05)), int(np.searchsorted(cumulative, 0.95))
        start, stop = int(np.searchsorted(cumulative, 1e-6)), int(np.searchsorted(cumulative, 1 - 1e-6)) + 1
        result = {"selected": len(rows), "expected": float(probabilities.sum()), "interval_90": [low, high],
                  "start": start, "pmf": pmf[start:stop].tolist()}
        if actual:
            jids = [jid for jid, _ in rows]
            arrived = 0
            for offset in range(0, len(jids), 900):
                chunk = jids[offset:offset + 900]
                arrived += self.connection.execute(
                    f"SELECT COALESCE(SUM(arrived_by_deadline), 0) FROM outcomes WHERE jid IN ({','.join('?' * len(chunk))})",
                    chunk).fetchone()[0]
            result["actual"] = arrived
        return result

    def sweep(self, city, checkpoint_min, thresholds=None, model=MODEL_VERSION):
        """Scoring: for each bar, how many taxis pass, what they were promised on average and how many arrived.

        Uses the same calibrated probability and tolerance as the threshold query, so the row at the
        default bar matches what the query selects. Only selected forecasts with a recorded outcome are
        scored; ``scored`` says how many that is.
        """
        _check_checkpoint(checkpoint_min)
        if thresholds is None:
            thresholds = [round(0.50 + 0.05 * i, 2) for i in range(10)]
        if not thresholds or any(not 0 <= t <= 1 for t in thresholds):
            raise ValueError("Thresholds must lie in [0, 1]")
        data = np.array(self.connection.execute("""
            SELECT f.calibrated_probability, o.arrived_by_deadline FROM forecasts f JOIN journeys j USING(jid)
            LEFT JOIN outcomes o USING(jid) WHERE j.city=? AND f.model=? AND f.checkpoint_min=?""",
            (city, model, checkpoint_min)).fetchall(), dtype=float).reshape(-1, 2)
        probability, arrived = data[:, 0], data[:, 1]
        rows = []
        for threshold in sorted(thresholds):
            keep = probability >= threshold - THRESHOLD_TOLERANCE
            known = keep & ~np.isnan(arrived)
            promised = float(probability[known].mean()) if known.any() else None
            observed = float(arrived[known].mean()) if known.any() else None
            rows.append({"threshold": float(threshold), "selected": int(keep.sum()), "scored": int(known.sum()),
                         "promised": promised, "observed": observed,
                         "gap": None if promised is None else promised - observed})
        return {"city": city, "checkpoint_min": checkpoint_min, "eligible": int(len(probability)),
                "default_threshold": DEFAULT_MINIMUM_PROBABILITY, "rows": rows}

    def weather_available(self):
        return self.connection.execute("SELECT EXISTS(SELECT 1 FROM weather_runs)").fetchone()[0] == 1

    def weather_trip(self, trip_id):
        """Weather at each issue hour plus the exploratory with/without-weather forecasts for one journey."""
        jid = self._jid(trip_id)[0]
        output = []
        for minute in CHECKPOINTS:
            obs = self.connection.execute(
                f"SELECT hour_utc, {', '.join(WEATHER_FIELDS)} FROM weather_obs WHERE jid=? AND checkpoint_min=?",
                (jid, minute)).fetchone()
            frozen = self.connection.execute(
                "SELECT calibrated_probability FROM forecasts WHERE jid=? AND checkpoint_min=? AND model=?",
                (jid, minute, MODEL_VERSION)).fetchone()
            runs = self.connection.execute(
                "SELECT method, seed, calibrated_probability, raw_probability, median_min FROM weather_runs "
                "WHERE jid=? AND checkpoint_min=? ORDER BY method, seed", (jid, minute)).fetchall()
            output.append({
                "checkpoint_min": minute, "frozen": frozen[0] if frozen else None,
                "weather": None if obs is None else {"hour_utc": obs[0], **dict(zip(WEATHER_FIELDS, obs[1:]))},
                "runs": [{"method": m, "seed": seed, "probability": p, "raw": raw, "median_min": median}
                         for m, seed, p, raw, median in runs],
            })
        return {"trip_id": trip_id, "checkpoints": output}

    def weather_shift(self, city, checkpoint_min, bins=21, threshold=DEFAULT_MINIMUM_PROBABILITY):
        """Per journey, the weather-on minus weather-off calibrated probability, averaged over seeds."""
        _check_checkpoint(checkpoint_min)
        rows = self.connection.execute("""
            SELECT w.jid, w.seed,
                   MAX(CASE WHEN w.method='weather_on' THEN w.calibrated_probability END),
                   MAX(CASE WHEN w.method='weather_off' THEN w.calibrated_probability END)
            FROM weather_runs w JOIN journeys j USING(jid)
            WHERE j.city=? AND w.checkpoint_min=? GROUP BY w.jid, w.seed""", (city, checkpoint_min)).fetchall()
        if not rows:
            return {"journeys": 0}
        frame = pd.DataFrame(rows, columns=["jid", "seed", "on", "off"]).dropna()
        cutoff = threshold - THRESHOLD_TOLERANCE
        per_seed = frame.groupby("seed").agg(on=("on", lambda v: int((v >= cutoff).sum())),
                                             off=("off", lambda v: int((v >= cutoff).sum())))
        shift = (frame.on - frame.off).groupby(frame.jid).mean().to_numpy()
        edges = np.linspace(-0.5, 0.5, bins + 1)
        counts, _ = np.histogram(np.clip(shift, -0.5, 0.5), bins=edges)
        flips = frame.assign(a=frame.on >= cutoff, b=frame.off >= cutoff).query("a != b").groupby("seed").size()
        return {"journeys": int(len(shift)), "seeds": sorted(int(s) for s in per_seed.index),
                "edges": edges.tolist(), "counts": counts.tolist(),
                "mean_shift": float(shift.mean()), "mean_abs_shift": float(np.abs(shift).mean()),
                "share_over_5pts": float((np.abs(shift) > 0.05).mean()),
                "selected_on": float(per_seed.on.mean()), "selected_off": float(per_seed.off.mean()),
                "flipped": float(flips.reindex(per_seed.index, fill_value=0).mean())}

    def inference_available(self):
        return self.connection.execute("SELECT EXISTS(SELECT 1 FROM attention)").fetchone()[0] == 1

    def attention_trip(self, trip_id):
        """Per-head attention from the newest minute row at each checkpoint of one journey."""
        jid = self._jid(trip_id)[0]
        heads = ", ".join(f"h{head}" for head in range(HEADS))
        output = []
        for minute in CHECKPOINTS:
            rows = self.connection.execute(
                f"SELECT {heads} FROM attention WHERE jid=? AND checkpoint_min=? ORDER BY row",
                (jid, minute)).fetchall()
            output.append({"checkpoint_min": minute, "heads": [list(row) for row in rows],
                           "mean": [sum(row) / HEADS for row in rows]})
        return {"trip_id": trip_id, "checkpoints": output}

    def attention_city(self, city, checkpoint_min):
        """Average attention from the newest row to each minute row, over every state of a city and checkpoint."""
        _check_checkpoint(checkpoint_min)
        averages = ", ".join(f"AVG(a.h{head})" for head in range(HEADS))
        rows = self.connection.execute(f"""
            SELECT a.row, {averages}, COUNT(*) FROM attention a JOIN journeys j USING(jid)
            WHERE j.city=? AND a.checkpoint_min=? GROUP BY a.row ORDER BY a.row""", (city, checkpoint_min)).fetchall()
        newest = self.connection.execute(f"""
            SELECT AVG(({' + '.join(f'a.h{head}' for head in range(HEADS))}) / {HEADS}.0)
            FROM attention a JOIN journeys j USING(jid)
            WHERE j.city=? AND a.checkpoint_min=? AND a.row=?""", (city, checkpoint_min, checkpoint_min)).fetchone()[0]
        return {"city": city, "checkpoint_min": checkpoint_min, "states": rows[0][-1] if rows else 0,
                "rows": [{"row": r[0], "heads": list(r[1:-1]), "mean": sum(r[1:-1]) / HEADS} for r in rows],
                "newest_share": newest}

    def whatif_trip(self, trip_id):
        """Each scenario's forecast for one journey beside the fresh observed-input run."""
        jid, city = self._jid(trip_id)[:2]
        labels = self._scenarios(city)
        output = []
        for minute in CHECKPOINTS:
            rows = self.connection.execute(
                "SELECT scenario, median_min, raw_probability, calibrated_probability FROM whatif "
                "WHERE jid=? AND checkpoint_min=?", (jid, minute)).fetchall()
            by_name = {name: {"median_min": m, "raw": r, "probability": p} for name, m, r, p in rows}
            output.append({"checkpoint_min": minute, "observed": by_name.pop("observed", None),
                           "scenarios": [{**labels[name], **values} for name, values in by_name.items()
                                         if name in labels]})
        return {"trip_id": trip_id, "city": city, "checkpoints": output}

    def _scenarios(self, city):
        return {name: {"scenario": name, "kind": kind, "label": label,
                       "values": {field: value for field, value in zip(WEATHER_FIELDS, values) if value is not None}}
                for name, kind, label, *values in self.connection.execute(
                    f"SELECT scenario, kind, label, {', '.join(WEATHER_FIELDS)} FROM whatif_scenarios "
                    "WHERE city=? ORDER BY rowid", (city,))}

    def whatif_summary(self, city, checkpoint_min, bins=21, threshold=DEFAULT_MINIMUM_PROBABILITY):
        """For each scenario, how far the calibrated probability moves from the observed-input run."""
        _check_checkpoint(checkpoint_min)
        frame = pd.DataFrame(self.connection.execute("""
            SELECT w.jid, w.scenario, w.calibrated_probability FROM whatif w JOIN journeys j USING(jid)
            WHERE j.city=? AND w.checkpoint_min=?""", (city, checkpoint_min)).fetchall(),
            columns=["jid", "scenario", "p"])
        if frame.empty:
            return {"states": 0, "scenarios": []}
        table = frame.pivot(index="jid", columns="scenario", values="p")
        base = table.pop("observed")
        cutoff = threshold - THRESHOLD_TOLERANCE
        edges = np.linspace(-0.5, 0.5, bins + 1)
        output = []
        for name, meta in self._scenarios(city).items():
            if name not in table:
                continue
            shift = (table[name] - base).to_numpy()
            counts, _ = np.histogram(np.clip(shift, -0.5, 0.5), bins=edges)
            output.append({**meta, "mean_shift": float(shift.mean()), "mean_abs_shift": float(np.abs(shift).mean()),
                           "share_over_5pts": float((np.abs(shift) > 0.05).mean()),
                           "flipped": int(((table[name] >= cutoff) != (base >= cutoff)).sum()),
                           "selected": int((table[name] >= cutoff).sum()), "counts": counts.tolist()})
        return {"city": city, "checkpoint_min": checkpoint_min, "states": int(len(base)),
                "selected_observed": int((base >= cutoff).sum()), "edges": edges.tolist(), "scenarios": output}

    def _jid(self, trip_id):
        row = self.connection.execute(
            "SELECT jid, city, split, start_utc, goal_lon, goal_lat FROM journeys WHERE trip_id=? AND tracked=1",
            (trip_id,)).fetchone()
        if row is None:
            raise KeyError(trip_id)
        return row

    def tracked(self, trip_id):
        return self.connection.execute("SELECT 1 FROM journeys WHERE trip_id=? AND tracked=1 AND paired=1",
                                       (trip_id,)).fetchone() is not None

    def export_rows(self, city, checkpoint_min, *, outcomes=False, model=MODEL_VERSION):
        """Forecast rows for one city and checkpoint as flat records, optionally joined to outcomes."""
        _check_checkpoint(checkpoint_min)
        extra = (", o.arrival_elapsed_s, o.arrival_utc, o.arrived_by_deadline" if outcomes else "")
        join = " LEFT JOIN outcomes o USING(jid)" if outcomes else ""
        cursor = self.connection.execute(f"""
            SELECT j.trip_id, j.city, j.split, j.start_utc, f.checkpoint_min, f.issued_utc, f.deadline_utc,
                   f.median_min, f.low_min, f.high_min, f.raw_probability, f.calibrated_probability,
                   f.version, f.calibration_version{extra}
            FROM forecasts f JOIN journeys j USING(jid){join}
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=? ORDER BY j.trip_id""", (city, model, checkpoint_min))
        return [column[0] for column in cursor.description], cursor.fetchall()

    def replay(self, trip_id, model=MODEL_VERSION):
        """Everything known at each checkpoint, in the classroom trip shape. No outcome fields."""
        jid, city, split, start, goal_lon, goal_lat = self._jid(trip_id)
        forecasts = self.connection.execute("""
            SELECT checkpoint_min, version, calibration_version, issued_utc, deadline_utc, remaining_deadline_min,
                   median_min, low_min, high_min, raw_probability, calibrated_probability
            FROM forecasts WHERE jid=? AND model=? ORDER BY checkpoint_min""", (jid, model)).fetchall()
        if not forecasts:
            raise KeyError(trip_id)
        cutoff = DEFAULT_MINIMUM_PROBABILITY - THRESHOLD_TOLERANCE
        checkpoints = []
        for minute, version, calibration, issued, deadline, remaining, median, low, high, raw, p in forecasts:
            gps = self.connection.execute(
                "SELECT elapsed_s, lon, lat FROM prefix_fixes WHERE jid=? AND elapsed_s<=? ORDER BY seq",
                (jid, minute * 60)).fetchall()
            atoms = self.connection.execute(
                "SELECT remaining_min, mass FROM atoms WHERE jid=? AND model=? AND checkpoint_min=? ORDER BY k",
                (jid, model, minute)).fetchall()
            tokens = self.connection.execute(
                f"SELECT {', '.join(TOKEN_COLUMNS)} FROM tokens WHERE jid=? AND checkpoint_min=? ORDER BY row",
                (jid, minute)).fetchall()
            padded = [list(row) for row in tokens] + [[0.0] * len(TOKEN_COLUMNS)] * (9 - len(tokens))
            weather = self.connection.execute(
                f"SELECT {', '.join(WEATHER_FIELDS)} FROM weather_obs WHERE jid=? AND checkpoint_min=?",
                (jid, minute)).fetchone()
            checkpoints.append({
                "checkpoint_min": minute, "issued_at_utc": issued, "deadline_remaining_min": remaining,
                "forecast_version": version, "calibration_version": calibration,
                "observed_gps": [{"elapsed_seconds": _whole(t), "lon": lon, "lat": lat} for t, lon, lat in gps],
                "token_values": padded, "token_valid": [r < len(tokens) for r in range(9)],
                "weather": dict(zip(WEATHER_FIELDS, weather)) if weather else None,
                "remaining_time_atoms_min": [t for t, _ in atoms], "probability_masses": [w for _, w in atoms],
                "median_min": median, "interval_80_min": [low, high],
                "raw_deadline_probability": raw, "calibrated_deadline_probability": p, "selected": p >= cutoff,
            })
        minutes = [{"minute": minute, "calibrator_min": calibrator_min, "median_min": median, "raw_deadline_probability": raw,
                    "calibrated_deadline_probability": p, "remaining_time_atoms_min": json.loads(atoms),
                    "probability_masses": self._minute_masses()}
                   for minute, calibrator_min, median, raw, p, atoms in self.connection.execute(
                       "SELECT minute, calibrator_min, median_min, raw_probability, calibrated_probability, atoms "
                       "FROM minute_runs WHERE jid=? ORDER BY minute", (jid,))] if model == MODEL_VERSION else []
        output = {"trip_id": trip_id, "city": city, "historical_split": split, "start_at_utc": start,
                  "deadline_at_utc": forecasts[0][4], "model_version": model,
                  "supplied_destination": {"lon": goal_lon, "lat": goal_lat}, "checkpoints": checkpoints}
        if minutes:
            output["exploratory_minutes"] = minutes
        return output

    def _minute_masses(self):
        if not hasattr(self, "_masses"):
            self._masses = self.meta()["report"]["inference"]["minute_runs"]["masses"]
        return self._masses

    def minute_scores(self):
        """Brier score and the 80% selection's promise against outcomes, at every minute from 3 to 8."""
        cursor = self.connection.execute("SELECT * FROM minute_scores ORDER BY city, minute")
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor]

    def outcome(self, trip_id):
        jid = self._jid(trip_id)[0]
        row = self.connection.execute(
            "SELECT arrival_elapsed_s, arrival_utc, arrived_by_deadline FROM outcomes WHERE jid=?", (jid,)).fetchone()
        if row is None:
            raise KeyError(trip_id)
        later = self.connection.execute(
            "SELECT elapsed_s, lon, lat FROM later_fixes WHERE jid=? ORDER BY seq", (jid,)).fetchall()
        return {"trip_id": trip_id, "arrived_by_deadline": bool(row[2]), "elapsed_seconds": _whole(row[0]),
                "arrival_at_utc": row[1],
                "later_gps": [{"elapsed_seconds": _whole(t), "lon": lon, "lat": lat} for t, lon, lat in later]}

    def query(self, city, checkpoint_min, threshold=DEFAULT_MINIMUM_PROBABILITY, *, mode="calibrated",
              deadline_min=DEADLINE_AFTER_START_MIN, page=0, model=MODEL_VERSION):
        """Cohort selection at one checkpoint: the cached calibrated event or a direct raw atom sum."""
        _check_checkpoint(checkpoint_min)
        if mode not in {"calibrated", "raw"} or not 0 <= threshold <= 1 or page < 0:
            raise ValueError("Choose calibrated or raw mode, a threshold in [0,1] and a page >= 0")
        if not checkpoint_min < deadline_min <= 60:
            raise ValueError("The deadline must fall after the checkpoint and within 60 minutes of the start")
        if mode == "calibrated" and deadline_min != DEADLINE_AFTER_START_MIN:
            raise ValueError("Calibrated queries require the start-plus-13-minute deadline")
        cutoff = threshold - THRESHOLD_TOLERANCE
        if mode == "calibrated":
            rows = self.connection.execute("""
                SELECT j.trip_id, f.raw_probability, f.calibrated_probability FROM forecasts f JOIN journeys j USING(jid)
                WHERE j.city=? AND f.model=? AND f.checkpoint_min=? AND f.calibrated_probability>=?
                ORDER BY f.calibrated_probability DESC, j.trip_id""", (city, model, checkpoint_min, cutoff)).fetchall()
        else:
            rows = [(trip, p, p) for trip, p in self.connection.execute("""
                SELECT j.trip_id, COALESCE(SUM(CASE WHEN a.remaining_min<=? THEN a.mass END), 0) AS p
                FROM atoms a JOIN journeys j USING(jid)
                WHERE j.city=? AND a.model=? AND a.checkpoint_min=? GROUP BY j.trip_id HAVING p>=?
                ORDER BY p DESC, j.trip_id""", (deadline_min - checkpoint_min, city, model, checkpoint_min, cutoff))]
        eligible, = self.connection.execute("""
            SELECT COUNT(*) FROM forecasts f JOIN journeys j USING(jid)
            WHERE j.city=? AND f.model=? AND f.checkpoint_min=?""", (city, model, checkpoint_min)).fetchone()
        start = page * 12
        return {"eligible": eligible, "total": len(rows),
                "rows": [{"id": trip, "raw": raw, "probability": p} for trip, raw, p in rows[start:start + 12]]}

    def calibration(self):
        output = {}
        for version, minute, x, y in self.connection.execute(
                "SELECT calibration_version, checkpoint_min, raw, calibrated FROM calibrators ORDER BY checkpoint_min, k"):
            entry = output.setdefault(str(minute), {"version": version, "raw": [], "calibrated": []})
            entry["raw"].append(x)
            entry["calibrated"].append(y)
        return output

    def models(self):
        columns = ("model", "kind", "label", "seeds", "held_out_city", "per_journey", "note")
        return [dict(zip(columns, row)) for row in self.connection.execute(
            f"SELECT {', '.join(columns)} FROM models ORDER BY per_journey DESC, model")]

    def results(self, source):
        rows = self.connection.execute("SELECT data FROM results WHERE source=? ORDER BY row", (source,)).fetchall()
        if not rows:
            raise KeyError(source)
        return [json.loads(data) for data, in rows]

    def result_sources(self):
        return [{"source": source, "rows": rows} for source, rows in self.connection.execute(
            "SELECT source, COUNT(*) FROM results GROUP BY source ORDER BY source")]


def _whole(seconds):
    return int(seconds) if float(seconds).is_integer() else seconds


def _check_checkpoint(minute):
    if minute not in CHECKPOINTS:
        raise ValueError(f"Choose a checkpoint in {CHECKPOINTS}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build", help="Build the database from the restored evidence release")
    make.add_argument("--root", type=Path, default=Path.cwd())
    make.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    make.add_argument("--all-fixes", action="store_true",
                      help="Also store GPS and outcomes for journeys without issued forecasts (larger file)")
    make.add_argument("--inference", action="store_true",
                      help="Reissue every state on CPU to store attention weights and what-if scenarios (exploratory)")
    show = commands.add_parser("info", help="Print the build report of an existing database")
    show.add_argument("path", type=Path, nargs="?", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.command == "info":
        lab = LabDB(args.path)
        try:
            print(json.dumps(lab.meta(), indent=2))
        finally:
            lab.close()
        return
    try:
        predictor = None
        if args.inference:
            from .lab_inference import load_predictor

            predictor = load_predictor(args.root)
        report = build(args.root, args.output, all_fixes=args.all_fixes, inference=predictor)
    except FileNotFoundError as exc:
        parser.exit(1, f"Missing evidence file: {exc.filename}\n"
                       "Restore the v0.1.0 evidence first: python scripts/fetch_data.py --bundle evidence\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
