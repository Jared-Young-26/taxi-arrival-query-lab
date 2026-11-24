"""Build a self-contained classroom replay from the pinned Xi'an evidence."""
import argparse
import csv
from datetime import timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline import XIAN_JOURNEY_PATH, load_event_calibrators, source_calibration_version
from .contracts import CHECKPOINTS, THRESHOLD_TOLERANCE
from .features import prefix_tokens
from .replay_fixture import TRIP_ID, replay_fixture

# Contrasting test-role journeys drawn from the four-city Query Lab's hash-sampled examples. Each one is
# shown with its own stored forecasts; the population result is the selected-set reliability above.
EXAMPLE_TRIPS = (
    "San Francisco:new_udguic:1212738448",
    "San Francisco:new_ifanfadd:1212854801",
    "Xi'an:28281",
    "Xi'an:20086",
    "Porto:1390668121620000529",
)


def outcome_for(root, fixture):
    """Read retrospective evidence after the shared forecast fixture is complete."""
    rows = pd.read_parquet(
        root / XIAN_JOURNEY_PATH, columns=["start_utc", "times", "lon", "lat"],
        filters=[("trip_id", "==", fixture["trip_id"])],
    )
    if len(rows) != 1:
        raise ValueError("Expected one recorded outcome for the classroom trip")
    row = rows.iloc[0]
    arrival = row.start_utc + timedelta(seconds=int(row.times[-1]))
    final_cutoff = fixture["checkpoints"][-1]["checkpoint_min"] * 60
    return {
        "arrived_by_deadline": arrival <= pd.Timestamp(fixture["deadline_at_utc"]),
        "elapsed_seconds": int(row.times[-1]),
        "arrival_at_utc": arrival.isoformat(),
        "later_gps": [
            {"lon": float(lon), "lat": float(lat)}
            for t, lon, lat in zip(row.times, row.lon, row.lat, strict=True) if t > final_cutoff
        ],
    }


def evidence_for(root):
    results = root / "experiments/results"
    with (results / "transformer-local-calibration-v1/metrics.csv").open(encoding="utf-8", newline="") as stream:
        reliability = [
            {
                "method": row["method"], "cohort": row["cohort"],
                "coverage": float(row["coverage_80"]), "width_min": float(row["width_min"]),
                "brier": float(row["brier"]), "journeys": int(row["journeys"]),
            }
            for row in csv.DictReader(stream) if row["checkpoint_min"] == "8"
        ]
    with (results / "replay-benchmark-v1/policies.csv").open(encoding="utf-8", newline="") as stream:
        policies = [
            {"policy": row["policy"], "writes": int(row["forecast_writes"]),
             "disagreement": float(row["decision_disagreement"])}
            for row in csv.DictReader(stream)
        ]
    # Selected-set reliability at the 80% classroom threshold for the displayed model and city.
    with (results / "paired-evaluation-v1/metrics.csv").open(encoding="utf-8", newline="") as stream:
        selection = [
            {"checkpoint_min": int(row["checkpoint_min"]), "journeys": int(row["journeys"]),
             "selected": int(row["selected"]), "mean_promise": float(row["mean_promise"]),
             "observed_success": float(row["observed_success"])}
            for row in csv.DictReader(stream)
            if row["city"] == "Xi'an" and row["cohort"] == "all" and row["method"] == "prefix-63810"
        ]
    return {"reliability": reliability, "policies": policies, "selection": selection,
            "rotation": rotation_for(root)}


ROTATION_MODELS = ("Prefix transformer", "Summary trees")


def rotation_for(root):
    """Pool the existing leave-one-city-out folds over their training seeds; nothing is refitted here."""
    groups = {}
    with (root / "outputs/spatial_rl/spatial_metrics.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if (row["context"] == "Normal context" and row["scope"] == "All paired journeys"
                    and row["model"] in ROTATION_MODELS):
                groups.setdefault((row["held_city"], row["model"], int(row["checkpoint_min"])), []).append(row)
    output = []
    for (city, model, minute), rows in sorted(groups.items()):
        journeys = {int(row["journeys"]) for row in rows}
        if len(journeys) != 1:
            raise ValueError("Rotation seeds disagree on the held-out cohort")
        mean = lambda key: sum(float(row[key]) for row in rows) / len(rows)
        chosen = [row for row in rows if float(row["selected"]) > 0]
        weight = sum(float(row["selected"]) for row in chosen)
        pooled = lambda key: sum(float(row["selected"]) * float(row[key]) for row in chosen) / weight if weight else None
        output.append({
            "held_city": city, "model": model, "checkpoint_min": minute, "seeds": len(rows),
            "journeys": journeys.pop(), "selected": weight / len(rows), "promised": pooled("promised"),
            "observed": pooled("observed"), "mae_min": mean("MAE_min"), "coverage_80": mean("coverage_80"),
            "brier": mean("Brier"),
        })
    return output


def cities_for(root):
    """Trip counts by role and GPS cadence for each released city."""
    from .city_data import CITIES
    from .query_lab import city_catalog
    return {city: {key: value for key, value in city_catalog(root, city).items() if key in ("roles", "cadence")}
            for city in CITIES}


def calibration_knots(root):
    """Isotonic thresholds of the source-only calibrator used at each checkpoint."""
    mappings = load_event_calibrators(root)
    knots = {}
    for minute in CHECKPOINTS:
        fitted = mappings[source_calibration_version(minute)].__self__
        knots[str(minute)] = [fitted.X_thresholds_.tolist(), fitted.y_thresholds_.tolist()]
    return knots


def example_trips(root):
    """Stored forecasts, GPS prefixes and tokens for the extra journeys, plus their outcomes kept separately."""
    from .baseline import load_forecasts
    from .city_data import load_journeys

    trips, outcomes = [], {}
    for trip_id in EXAMPLE_TRIPS:
        city = trip_id.split(":")[0]
        forecasts = sorted(load_forecasts(root, city, trip_id=trip_id), key=lambda f: f.checkpoint_min)
        rows = load_journeys(root, city, ids=[trip_id])
        if tuple(f.checkpoint_min for f in forecasts) != CHECKPOINTS or len(rows) != 1 or rows.iloc[0].split != "test":
            raise ValueError(f"Unexpected checkpoints or role for {trip_id}")
        journey = rows.iloc[0]
        xy = np.column_stack([journey.x, journey.y])
        checkpoints = []
        for forecast in forecasts:
            minute = forecast.checkpoint_min
            if forecast.issued_at_utc != journey.start_utc + timedelta(minutes=minute):
                raise ValueError(f"Unaligned GPS and issue clocks for {trip_id}")
            observed = journey.times <= minute * 60
            tokens, valid = prefix_tokens(journey.times[observed], xy[observed], xy[-1], minute)
            checkpoints.append({
                "checkpoint_min": minute, "issued_at_utc": forecast.issued_at_utc.isoformat(),
                "deadline_remaining_min": forecast.remaining_deadline_min,
                "forecast_version": forecast.version, "calibration_version": forecast.calibration_version,
                "observed_gps": [
                    {"elapsed_seconds": int(t), "lon": float(lon), "lat": float(lat)}
                    for t, lon, lat in zip(journey.times[observed], journey.lon[observed], journey.lat[observed], strict=True)
                ],
                "token_values": tokens.tolist(), "token_valid": valid.tolist(),
                "remaining_time_atoms_min": list(forecast.distribution.times),
                "probability_masses": list(forecast.distribution.masses),
                "median_min": forecast.median_min,
                "interval_80_min": [forecast.interval_low_min, forecast.interval_high_min],
                "raw_deadline_probability": forecast.raw_probability,
                "calibrated_deadline_probability": forecast.calibrated_probability,
            })
        trips.append({
            "trip_id": trip_id, "city": city, "start_at_utc": journey.start_utc.isoformat(),
            "deadline_at_utc": forecasts[0].deadline_at_utc.isoformat(),
            "supplied_destination": {"lon": float(journey.lon[-1]), "lat": float(journey.lat[-1])},
            "checkpoints": checkpoints,
        })
        arrival = journey.start_utc + timedelta(seconds=int(journey.times[-1]))
        late = journey.times > CHECKPOINTS[-1] * 60
        outcomes[trip_id] = {
            "arrived_by_deadline": bool(arrival <= forecasts[0].deadline_at_utc),
            "elapsed_seconds": int(journey.times[-1]), "arrival_at_utc": arrival.isoformat(),
            "later_gps": [{"lon": float(lon), "lat": float(lat)} for lon, lat in zip(journey.lon[late], journey.lat[late], strict=True)],
        }
    return trips, outcomes


def inline_json(value):
    """Keep '<' out of script data so embedded text cannot close its element."""
    return json.dumps(value, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")


def build_demo(root, output, *, verify_inference=False):
    fixture = replay_fixture(root, verify_inference=verify_inference)
    # The per-minute tokens stay in the export so the page can show what the transformer reads.
    fixture["threshold_tolerance"] = THRESHOLD_TOLERANCE
    evidence = evidence_for(root)
    evidence["cities"] = cities_for(root)
    trips, others = example_trips(root)
    if fixture["trip_id"] != TRIP_ID or TRIP_ID in EXAMPLE_TRIPS:
        raise ValueError("The default replay journey must stay first and appear once")
    data = {"fixture": fixture, "trips": trips, "evidence": evidence, "calibration": calibration_knots(root)}
    retrospective = outcome_for(root, fixture)
    retrospective["others"] = others
    source = root / "app"
    html = (source / "classroom.html").read_text(encoding="utf-8")
    slots = {
        "<!-- CLASSROOM_CSS -->": (source / "classroom.css").read_text(encoding="utf-8"),
        "<!-- CLASSROOM_JS -->": (source / "classroom.js").read_text(encoding="utf-8"),
        "<!-- FORECAST_DATA -->": inline_json(data),
        "<!-- OUTCOME_DATA -->": inline_json(retrospective),
    }
    for marker, content in slots.items():
        if html.count(marker) != 1:
            raise ValueError(f"Expected one template slot {marker}")
        html = html.replace(marker, content)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("outputs/query-lab-classroom.html"))
    parser.add_argument("--verify-inference", action="store_true", help="Check fresh CPU inference against the pinned issues.")
    args = parser.parse_args()
    output = (args.root / args.output).resolve()
    if output.suffix.lower() != ".html":
        parser.error("The output path must end in .html")
    try:
        build_demo(args.root, output, verify_inference=args.verify_inference)
    except FileNotFoundError as exc:
        parser.exit(1, f"Missing classroom input: {exc.filename}\n"
                       "Check the repository root and restore the v0.1.0 evidence in docs/SETUP.md.\n")
    print(output)


if __name__ == "__main__":
    main()
