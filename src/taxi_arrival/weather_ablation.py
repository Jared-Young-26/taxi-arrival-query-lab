"""Run the frozen exploratory weather-on/off ablation on qualified minute-3 caches."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from threadpoolctl import threadpool_limits

from .calibration.metrics import score_rows, summarize
from .city_data import CITIES, WEATHER_FIELDS, load_weather


def load_inputs(root, features):
    frames = {}
    for city, source in CITIES.items():
        path = root / "data/final" / (source.stem + "_features.parquet")
        rows = pd.read_parquet(path, columns=["city", "trip_id", "split", "day", "remaining_min",
                                              "duration_min", "hour_utc", *features])
        if not rows.trip_id.is_unique or not rows.city.eq(city).all():
            raise ValueError(f"Invalid minute-3 cache for {city}")
        weather = load_weather(root, city).reindex(rows.hour_utc)
        np.testing.assert_allclose(rows[list(WEATHER_FIELDS)], weather, atol=1e-6, rtol=0)
        if rows[features].isna().any().any():
            raise ValueError(f"Missing predictor in matched {city} ablation")
        frames[city] = rows
    return frames


def chosen_fit(rows):
    hashes = rows.trip_id.map(lambda identity: hashlib.blake2b(identity.encode(), digest_size=8).hexdigest())
    return rows.loc[hashes.sort_values().index[:4000]]


def evaluate(train, calibration, test, columns, quantiles, seed, label):
    fit_values = train[columns]
    weights = 1 / train.city.map(train.city.value_counts()).to_numpy()
    weights /= weights.mean()
    models = [
        HistGradientBoostingRegressor(loss="quantile", quantile=float(q), max_iter=55,
                                      max_leaf_nodes=15, min_samples_leaf=35, learning_rate=0.08,
                                      l2_regularization=1, early_stopping=False, random_state=seed)
        .fit(fit_values, train.remaining_min, sample_weight=weights) for q in quantiles
    ]
    atoms_cal, atoms_test = [np.sort(np.clip(np.column_stack([model.predict(rows[columns])
                                for model in models]), 0, 57), axis=1) for rows in (calibration, test)]
    masses = np.diff(np.r_[0, (quantiles[:-1] + quantiles[1:]) / 2, 1])
    low, median, high = np.searchsorted(quantiles, [0.1, 0.5, 0.9])
    target = calibration.remaining_min.to_numpy()
    scores = np.maximum.reduce([atoms_cal[:, low] - target, target - atoms_cal[:, high], np.zeros(len(target))])
    expansion = np.quantile(scores, min(1, np.ceil((len(scores) + 1) * 0.8) / len(scores)), method="higher")
    raw = lambda values: ((values <= 10) * masses).sum(axis=1)
    isotonic = IsotonicRegression(out_of_bounds="clip").fit(raw(atoms_cal), target <= 10)
    issued = pd.DataFrame({
        "trip_id": test.trip_id, "local_start_day": test.day, "checkpoint_min": 3, "method": label,
        "time_atoms_min": atoms_test.tolist(), "atom_masses": [masses] * len(test),
        "median_min": atoms_test[:, median], "interval_low_min": np.maximum(0, atoms_test[:, low] - expansion),
        "interval_high_min": np.minimum(57, atoms_test[:, high] + expansion),
        "calibrated_probability": isotonic.predict(raw(atoms_test)),
    })
    return summarize(score_rows(issued, test.set_index("trip_id").duration_min))


def run(root, output):
    protocol = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
    features, quantiles, seed = protocol["portable_features"], np.asarray(protocol["quantile_levels"]), protocol["seed"]
    frames = load_inputs(root, features)
    output.mkdir(parents=True, exist_ok=True)
    results, receipt = [], {}
    with threadpool_limits(limits=1):
        for target, frame in frames.items():
            source = [rows for city, rows in frames.items() if city != target]
            train = pd.concat([chosen_fit(rows.loc[rows.split.eq("train")]) for rows in source])
            calibration = pd.concat([rows.loc[rows.split.eq("calibration")] for rows in source])
            test = frame.loc[frame.split.eq("test")]
            receipt[target] = {"fit": len(train), "calibration": len(calibration), "test": len(test),
                               "weather_matched": int(frame[list(WEATHER_FIELDS)].notna().all(axis=1).sum()),
                               "qualified": len(frame)}
            for label, columns in (("weather_on", features), ("weather_off", [x for x in features if x not in WEATHER_FIELDS])):
                results.append(evaluate(train, calibration, test, columns, quantiles, seed, label).assign(city=target))
            print(target, receipt[target], flush=True)
    pd.concat(results, ignore_index=True).to_csv(output / "metrics.csv", index=False, lineterminator="\n")
    (output / "cohorts.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/weather-ablation-v1"))
    args = parser.parse_args()
    run(Path.cwd(), args.output)


if __name__ == "__main__":
    main()
