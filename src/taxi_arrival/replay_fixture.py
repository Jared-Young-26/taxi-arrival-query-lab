"""Export the approved example as outcome-free replay JSON."""
import argparse
from datetime import timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline import (ATOMS_PATH, ISSUED_PATH, XIAN_CITY, XIAN_CONTEXT_PATH,
                       XIAN_JOURNEY_PATH, load_forecasts)
from .contracts import CHECKPOINTS, DEFAULT_MINIMUM_PROBABILITY, EVENT_ID
from .features import prefix_tokens
from .replay import ReplayClock
from .store import ArrivalStore


TRIP_ID = "Xi'an:95741"
WEATHER_PATH = "data/raw/Xi_an_weather.json"
WEATHER_FIELDS = ("temperature_2m", "precipitation", "wind_speed_10m")


def replay_fixture(root: Path, *, verify_inference: bool = False) -> dict:
    forecasts = sorted(load_forecasts(root, XIAN_CITY, trip_id=TRIP_ID), key=lambda f: f.checkpoint_min)
    if tuple(f.checkpoint_min for f in forecasts) != CHECKPOINTS:
        raise ValueError(f"Expected the fixture's checkpoints {CHECKPOINTS}")
    trip_filter = [("trip_id", "==", TRIP_ID)]
    journeys = pd.read_parquet(root / XIAN_JOURNEY_PATH, filters=trip_filter,
                               columns=["start_utc", "split", "times", "lon", "lat", "x", "y"])
    if len(journeys) != 1:
        raise ValueError("Expected exactly one qualified fixture journey")
    journey = journeys.iloc[0]
    portable = json.loads((root / "protocol.json").read_text(encoding="utf-8"))["portable_features"]
    contexts = pd.read_parquet(
        root / XIAN_CONTEXT_PATH, filters=trip_filter,
        columns=["elapsed_min", "prediction_utc", "hour_utc", "split", "goal_lon", "goal_lat", *portable],
    ).set_index("elapsed_min", drop=False)
    if not contexts.index.is_unique:
        raise ValueError("Duplicate fixture context checkpoints")
    weather = json.loads((root / WEATHER_PATH).read_text(encoding="utf-8"))["hourly"]
    weather_indices = {hour: index for index, hour in enumerate(weather["time"])}
    destination = [float(journey.lon[-1]), float(journey.lat[-1])]
    projected_destination = [journey.x[-1], journey.y[-1]]
    xy = np.column_stack([journey.x, journey.y])

    predictor = None
    if verify_inference:
        from .frozen_model import FrozenPrefixPredictor
        predictor = FrozenPrefixPredictor(root)

    output = []
    store = ArrivalStore()
    replay = ReplayClock(store)
    try:
        for forecast in forecasts:
            checkpoint = forecast.checkpoint_min
            context = contexts.loc[[checkpoint]]
            row = context.iloc[0]
            if (row.split != journey.split
                    or row.prediction_utc != forecast.issued_at_utc
                    or forecast.issued_at_utc != journey.start_utc + timedelta(minutes=checkpoint)
                    or [row.goal_lon, row.goal_lat] != destination):
                raise ValueError("Journey, context and forecast evidence disagree")
            hour = forecast.issued_at_utc.replace(minute=0, second=0, microsecond=0)
            if row.hour_utc != hour:
                raise ValueError("Context weather hour differs from the issue hour")
            weather_index = weather_indices[hour.isoformat(timespec="minutes").removesuffix("+00:00")]
            observed_weather = {key: weather[key][weather_index] for key in WEATHER_FIELDS}
            np.testing.assert_allclose([row[key] for key in WEATHER_FIELDS],
                                       list(observed_weather.values()), rtol=0, atol=1e-6)

            observed = journey.times <= checkpoint * 60
            times, positions = journey.times[observed], xy[observed]
            tokens, valid = prefix_tokens(times, positions, projected_destination, checkpoint)
            if predictor is not None:
                repeated = predictor.predict(forecast, times, positions, projected_destination, context)
                np.testing.assert_allclose(repeated.distribution.times, forecast.distribution.times,
                                           rtol=0, atol=2e-4)
                np.testing.assert_allclose(repeated.distribution.masses, forecast.distribution.masses,
                                           rtol=0, atol=1e-12)
                np.testing.assert_allclose(
                    [repeated.median_min, repeated.interval_low_min, repeated.interval_high_min],
                    [forecast.median_min, forecast.interval_low_min, forecast.interval_high_min],
                    rtol=0, atol=2e-4,
                )
                np.testing.assert_allclose(
                    [repeated.raw_probability, repeated.calibrated_probability],
                    [forecast.raw_probability, forecast.calibrated_probability],
                    rtol=0, atol=1e-10,
                )
            replay.advance(forecast.issued_at_utc, (forecast,))
            answer, = replay.query(0)
            selected = replay.query()
            output.append({
                "checkpoint_min": checkpoint,
                "issued_at_utc": forecast.issued_at_utc.isoformat(),
                "deadline_remaining_min": forecast.remaining_deadline_min,
                "forecast_age_seconds": answer.forecast_age_seconds,
                "forecast_version": forecast.version,
                "calibration_version": forecast.calibration_version,
                "observed_gps": [
                    {"elapsed_seconds": int(t), "lon": float(lon), "lat": float(lat)}
                    for t, lon, lat in zip(times, journey.lon[observed], journey.lat[observed], strict=True)
                ],
                "weather_utc_hour": hour.isoformat(),
                "weather": observed_weather,
                "token_values": tokens.tolist(),
                "token_valid": valid.tolist(),
                "remaining_time_atoms_min": forecast.distribution.times,
                "probability_masses": forecast.distribution.masses,
                "median_min": forecast.median_min,
                "interval_80_min": [forecast.interval_low_min, forecast.interval_high_min],
                "raw_deadline_probability": forecast.raw_probability,
                "calibrated_deadline_probability": forecast.calibrated_probability,
                "selected": bool(selected),
            })
    finally:
        store.close()
    return {
        "schema_version": 1, "mode": "saved_forecast_replay",
        "city": XIAN_CITY, "trip_id": TRIP_ID, "historical_split": journey.split,
        "start_at_utc": journey.start_utc.isoformat(),
        "source_coordinate_order": "longitude_latitude",
        "feature_projection_epsg": 32649,
        "supplied_destination": {"lon": destination[0], "lat": destination[1]},
        "model_version": forecasts[0].model_version,
        "event_id": EVENT_ID, "deadline_at_utc": forecasts[0].deadline_at_utc.isoformat(),
        "minimum_probability": DEFAULT_MINIMUM_PROBABILITY,
        "checkpoints": output,
        "provenance": {
            "evidence_release": "v0.1.0",
            "paths": [XIAN_JOURNEY_PATH, XIAN_CONTEXT_PATH, WEATHER_PATH, ISSUED_PATH.as_posix(), ATOMS_PATH.as_posix()],
            "frozen_inference_verified": verify_inference,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--verify-inference", action="store_true",
                        help="Compare a fresh CPU inference with the issued forecasts.")
    args = parser.parse_args()
    print(json.dumps(replay_fixture(args.root, verify_inference=args.verify_inference),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
