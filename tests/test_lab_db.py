"""Build the lab database from a small synthetic evidence tree and check it against the pinned contract."""
from datetime import datetime, timedelta, timezone
import hashlib
import shutil
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import numpy as np
import pandas as pd

from taxi_arrival.baseline import ATOMS_PATH, ISSUED_PATH, SOURCE_CALIBRATOR_PATH
from taxi_arrival.city_data import CITIES
from taxi_arrival.contracts import CHECKPOINTS, THRESHOLD_TOLERANCE
from taxi_arrival.features import prefix_tokens
from taxi_arrival.lab_db import LabDB, build

MASSES = np.full(13, 1 / 13)
REPO = Path(__file__).resolve().parents[1]


def write_evidence(root, rng):
    import joblib
    from sklearn.isotonic import IsotonicRegression

    calibrators = {}
    for point in CHECKPOINTS:
        raw = rng.uniform(0, 1, 200)
        fitted = IsotonicRegression(out_of_bounds="clip").fit(raw, np.clip(raw + rng.normal(0, .15, 200), 0, 1))
        calibrators[("Prefix transformer", 63810, point)] = (None, fitted)
    issued, atoms = [], []
    start = datetime(2018, 10, 15, 13, tzinfo=timezone.utc)
    for c, (city, spec) in enumerate(CITIES.items()):
        rows = []
        for n in range(4):
            trip_id = f"{city}:{c}{n}"
            split = "train" if n == 3 else "test"
            seconds = int(rng.integers(9 * 60, 20 * 60))
            times = np.arange(0, seconds + 1, 15)
            heading = rng.uniform(0, 2 * np.pi)
            x = 500000 + np.cumsum(np.r_[0, rng.uniform(40, 160, len(times) - 1)]) * np.cos(heading)
            y = 4000000 + np.cumsum(np.r_[0, rng.uniform(40, 160, len(times) - 1)]) * np.sin(heading)
            began = start + timedelta(hours=c, minutes=17 * n)
            rows.append({"trip_id": trip_id, "split": split, "start_utc": pd.Timestamp(began),
                         "start_local": pd.Timestamp(began).tz_convert(spec.timezone), "gps_cadence_median_s": 15.0,
                         "times": times, "lon": 8.6 + (x - 500000) / 8e4, "lat": 41.1 + (y - 4e6) / 1.1e5,
                         "x": x, "y": y})
            if split == "train":
                continue
            for point in CHECKPOINTS:
                remaining = np.sort(rng.uniform(0, 14, 13))
                raw = float(((remaining <= 13 - point) * MASSES).sum())
                calibrated = float(calibrators[("Prefix transformer", 63810, point)][1].predict([raw])[0])
                issued.append({"city": city, "trip_id": trip_id, "elapsed_min": point,
                               "prediction_utc": pd.Timestamp(began + timedelta(minutes=point)),
                               "eta_min": float(np.median(remaining)), "low": float(remaining[1]),
                               "high": float(remaining[-2]), "prob_raw": raw, "prob": calibrated})
                atoms.append((trip_id, point, remaining))
        path = root / spec.journey_path
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_parquet(path)
    (root / ISSUED_PATH).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(issued).to_parquet(root / ISSUED_PATH)
    order = rng.permutation(len(atoms))  # saved atoms are aligned by key, not by row order
    np.savez(root / ATOMS_PATH, trip_id=np.array([atoms[i][0] for i in order]),
             checkpoint=np.array([atoms[i][1] for i in order]),
             times=np.array([atoms[i][2] for i in order]), probabilities=np.tile(MASSES, (len(atoms), 1)))
    (root / SOURCE_CALIBRATOR_PATH).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(calibrators, root / SOURCE_CALIBRATOR_PATH)
    spatial = root / "outputs/spatial_rl/spatial_metrics.csv"
    spatial.parent.mkdir(parents=True, exist_ok=True)
    lines = ["context,scope,model,held_city,checkpoint_min,journeys,selected,promised,observed,MAE_min,coverage_80,Brier"]
    for city in CITIES:
        for point in CHECKPOINTS:
            for model, seeds in (("Prefix transformer", 2), ("Summary trees", 1)):
                lines += [f"Normal context,All paired journeys,{model},{city},{point},90,{40 + seed},0.88,0.8,2.4,0.8,0.12"
                          for seed in range(seeds)]
    lines.append("Rush context,All paired journeys,Summary trees,Porto,3,9,4,0.9,0.75,2.5,0.8,0.1")
    spatial.write_text("\n".join(lines) + "\n")
    shutil.copytree(REPO / "experiments/results", root / "experiments/results")
    hours = [f"2018-10-15T{h:02d}:00" for h in range(10, 23)]
    (root / "data/raw").mkdir(parents=True, exist_ok=True)
    for c, spec in enumerate(CITIES.values()):
        weather = root / "data/raw" / f"{spec.stem}_weather.json"
        weather.write_text(json.dumps({"hourly": {"time": hours, "temperature_2m": [10.0 + c + i for i in range(13)],
                                                  "precipitation": [0.5 * (i % 3) for i in range(13)],
                                                  "wind_speed_10m": [3.0 + i for i in range(13)]}}))
    runs = root / "outputs/transformer-weather-v2-final"
    runs.mkdir(parents=True)
    frame = pd.DataFrame(issued)
    for city, spec in CITIES.items():
        rows = []
        for row in frame[frame.city == city].itertuples():
            for method, nudge in (("weather_on", .03), ("weather_off", 0.0)):
                for seed in (63810, 63811):
                    rows.append({"trip_id": row.trip_id, "city": city, "checkpoint_min": row.elapsed_min, "method": method,
                                 "seed": seed, "time_atoms_min": list(np.linspace(1, 14, 13)), "atom_masses": list(MASSES),
                                 "median_min": 7.5, "calibrated_probability": min(1.0, row.prob + nudge)})
        pd.DataFrame(rows).to_parquet(runs / f"{spec.stem}-issued.parquet")
    files = [p for p in root.rglob("*") if p.is_file() and not p.is_relative_to(root / "experiments")]
    manifest = {"release_tag": "test-evidence", "bundles": [{"group": "evidence", "files": [
        {"path": p.relative_to(root).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
         "bytes": p.stat().st_size} for p in files]}]}
    (root / "data/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return pd.DataFrame(issued)


class LabDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.issued = write_evidence(cls.root, np.random.default_rng(7))
        cls.report = build(cls.root, "outputs/lab.db", log=lambda *_: None)
        cls.lab = LabDB(cls.root / "outputs/lab.db")

    @classmethod
    def tearDownClass(cls):
        cls.lab.close()
        cls.temp.cleanup()

    def test_counts_and_selection_parity_with_arrival_store(self):
        self.assertEqual(self.report["journeys_with_forecasts"], 12)
        self.assertEqual(self.report["states"], 36)
        self.assertEqual(len(self.report["selection"]), 12)
        for row in self.report["selection"]:
            expected = self.issued[(self.issued.city == row["city"]) & (self.issued.elapsed_min == row["checkpoint_min"])]
            self.assertEqual(row["eligible"], len(expected))
            self.assertEqual(row["selected"], int((expected.prob >= .8 - THRESHOLD_TOLERANCE).sum()))
        porto = next(city for city in self.lab.cities() if city["city"] == "Porto")
        self.assertEqual((porto["roles"], porto["paired"]), ({"test": 3, "train": 1}, 3))
        self.assertEqual(self.report["results"]["outputs/spatial_rl/spatial_metrics.csv"], 37)
        rotation = {m["model"]: m for m in self.lab.models()}
        self.assertEqual(rotation["rotation:Prefix transformer:Porto"]["seeds"], 2)
        self.assertEqual(rotation["prefix-63810"]["per_journey"], 1)

    def test_replay_reconstructs_tokens_atoms_and_calibration_without_outcomes(self):
        knots = self.lab.calibration()
        trip = self.issued.trip_id.iloc[0]
        journey = pd.read_parquet(self.root / CITIES[trip.split(":")[0]].journey_path).set_index("trip_id").loc[trip]
        connection = self.lab.connection
        connection.set_authorizer(lambda action, table, *_: sqlite3.SQLITE_DENY
                                  if table in {"outcomes", "later_fixes"} else sqlite3.SQLITE_OK)
        try:
            replay = self.lab.replay(trip)
        finally:
            connection.set_authorizer(None)
        self.assertEqual([c["checkpoint_min"] for c in replay["checkpoints"]], list(CHECKPOINTS))
        self.assertNotIn("arrived_by_deadline", json.dumps(replay))
        self.assertEqual(replay["supplied_destination"], {"lon": journey.lon[-1], "lat": journey.lat[-1]})
        for state in replay["checkpoints"]:
            minute = state["checkpoint_min"]
            self.assertLessEqual(state["observed_gps"][-1]["elapsed_seconds"], minute * 60)
            mask = journey.times <= minute * 60
            tokens, valid = prefix_tokens(journey.times[mask], np.column_stack([journey.x, journey.y])[mask],
                                          [journey.x[-1], journey.y[-1]], minute)
            np.testing.assert_allclose(state["token_values"], tokens, rtol=0, atol=1e-4)
            self.assertEqual(state["token_valid"], valid.tolist())
            atoms, masses = np.array(state["remaining_time_atoms_min"]), np.array(state["probability_masses"])
            self.assertAlmostEqual(masses[atoms <= 13 - minute].sum(), state["raw_deadline_probability"], places=12)
            curve = knots[str(minute)]
            self.assertAlmostEqual(np.interp(state["raw_deadline_probability"], curve["raw"], curve["calibrated"]),
                                   state["calibrated_deadline_probability"], places=10)
            self.assertEqual(state["selected"], state["calibrated_deadline_probability"] >= .8 - THRESHOLD_TOLERANCE)

    def test_outcome_is_served_separately(self):
        trip = self.issued.trip_id.iloc[0]
        journey = pd.read_parquet(self.root / CITIES[trip.split(":")[0]].journey_path).set_index("trip_id").loc[trip]
        outcome = self.lab.outcome(trip)
        self.assertEqual(outcome["elapsed_seconds"], journey.times[-1])
        self.assertEqual(outcome["arrived_by_deadline"], bool(journey.times[-1] <= 13 * 60))
        self.assertGreater(outcome["later_gps"][0]["elapsed_seconds"], 8 * 60)
        with self.assertRaises(KeyError):
            self.lab.replay(trip.split(":")[0] + ":03")  # train journey: no forecasts, no stored track

    def test_queries_match_stored_probabilities(self):
        for city in CITIES:
            for minute in CHECKPOINTS:
                block = self.issued[(self.issued.city == city) & (self.issued.elapsed_min == minute)]
                result = self.lab.query(city, minute, .5)
                self.assertEqual(result["eligible"], len(block))
                self.assertEqual(result["total"], int((block.prob >= .5 - THRESHOLD_TOLERANCE).sum()))
                raw = self.lab.query(city, minute, 0, mode="raw")
                np.testing.assert_allclose(sorted(r["probability"] for r in raw["rows"]), sorted(block.prob_raw),
                                           rtol=0, atol=1e-12)
        with self.assertRaisesRegex(ValueError, "start-plus-13"):
            self.lab.query("Porto", 8, .8, deadline_min=20)
        listing = self.lab.journeys("Porto", 3, p_min=0, p_max=1)
        self.assertEqual(listing["total"], 3)
        self.assertNotIn("arrived", json.dumps(listing))

    def test_probabilistic_scoring_and_weather(self):
        city, minute = "Porto", 3
        block = self.issued[(self.issued.city == city) & (self.issued.elapsed_min == minute)]
        result = self.lab.arrivals(city, minute, 0, actual=True)
        self.assertEqual(result["selected"], 3)
        self.assertAlmostEqual(result["expected"], block.prob.sum(), places=10)
        self.assertAlmostEqual(sum(result["pmf"]), 1, places=5)
        arrived = sum(self.lab.outcome(trip)["arrived_by_deadline"] for trip in block.trip_id)
        self.assertEqual(result["actual"], arrived)
        self.assertNotIn("actual", self.lab.arrivals(city, minute, 0))
        reliability = self.lab.reliability(city, minute)
        self.assertEqual(sum(row["count"] for row in reliability["rows"]), 3)
        trip = block.trip_id.iloc[0]
        weather = self.lab.weather_trip(trip)
        self.assertEqual([len(c["runs"]) for c in weather["checkpoints"]], [4, 4, 4])
        self.assertIsNotNone(weather["checkpoints"][0]["weather"]["temperature_2m"])
        self.assertEqual(self.lab.replay(trip)["checkpoints"][0]["weather"],
                         {k: v for k, v in weather["checkpoints"][0]["weather"].items() if k != "hour_utc"})
        shift = self.lab.weather_shift(city, minute)
        self.assertEqual((shift["journeys"], sum(shift["counts"])), (3, 3))
        self.assertLessEqual(shift["mean_shift"], 0.03 + 1e-12)
        self.assertGreaterEqual(self.report["weather_runs"], 36 * 4)

    def test_threshold_sweep_matches_query_and_outcomes(self):
        for city in CITIES:
            for minute in CHECKPOINTS:
                sweep = self.lab.sweep(city, minute, thresholds=[0.0, 0.3, 0.5, 0.8, 0.95, 1.0])
                block = self.issued[(self.issued.city == city) & (self.issued.elapsed_min == minute)]
                self.assertEqual(sweep["eligible"], len(block))
                counts = [row["selected"] for row in sweep["rows"]]
                self.assertEqual(counts, sorted(counts, reverse=True))
                for row in sweep["rows"]:
                    ids = self.lab.select_ids(city, minute, row["threshold"])
                    self.assertEqual(row["selected"], len(ids))
                    self.assertEqual(row["selected"], self.lab.query(city, minute, row["threshold"])["total"])
                    if not ids:
                        self.assertIsNone(row["promised"]); self.assertIsNone(row["gap"])
                        continue
                    kept = block[block.trip_id.isin(ids)]
                    arrived = [self.lab.outcome(trip)["arrived_by_deadline"] for trip in ids]
                    self.assertEqual(row["scored"], len(ids))
                    self.assertAlmostEqual(row["promised"], kept.prob.mean(), places=10)
                    self.assertAlmostEqual(row["observed"], sum(arrived) / len(arrived), places=10)
                    self.assertAlmostEqual(row["gap"], row["promised"] - row["observed"], places=12)
        default = self.lab.sweep("Porto", 8)
        self.assertEqual([row["threshold"] for row in default["rows"]],
                         [0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95])
        self.assertEqual(default["default_threshold"], 0.8)
        with self.assertRaisesRegex(ValueError, "Thresholds"):
            self.lab.sweep("Porto", 8, thresholds=[1.5])

    def test_refuses_to_build_from_changed_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_evidence(root, np.random.default_rng(3))
            path = root / CITIES["Chengdu"].journey_path
            path.write_bytes(path.read_bytes() + b"\0")
            with self.assertRaisesRegex(ValueError, "does not match the pinned evidence"):
                build(root, "outputs/lab.db", log=lambda *_: None)
            self.assertFalse((root / "outputs/lab.db").exists())


if __name__ == "__main__":
    unittest.main()
