"""Build the offline four-city probability query lab from pinned research evidence."""
import argparse
import csv
from datetime import timedelta
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline import ATOMS_PATH, ISSUED_PATH, MODEL_VERSION, load_event_calibrators, load_forecasts
from .city_data import CITIES, WEATHER_FIELDS, load_journeys, load_weather, portable_context
from .classroom_demo import inline_json
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN, THRESHOLD_TOLERANCE
from .features import prefix_tokens
from .notebook_figures import notebook_figures
from .replay_fixture import TRIP_ID
from .store import ArrivalStore


def read_csv(root, relative):
    with (root / relative).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def browse_evidence(root):
    files = {
        "Model and city comparisons": "outputs/attention/metrics.csv",
        "Spatial architectures and refresh learning": "outputs/spatial_rl/spatial_metrics.csv",
        "Spatial and RL retention criteria": "outputs/spatial_rl/component_complexity_gates.csv",
        "Earlier local adaptation (trees)": "outputs/adaptive/adaptation_metrics.csv",
        "Earlier daily learning (trees)": "outputs/adaptive/stream_summary.csv",
        "Earlier within-journey countdown (trees)": "outputs/adaptive/countdown_comparison.csv",
        "Earlier replay and freshness (trees)": "outputs/adaptive/replay_metrics.csv",
        "Earlier SQLite query timings": "outputs/final/query_benchmarks.csv",
        "Xi’an limited local calibration (transformer)": "experiments/results/transformer-local-calibration-v1/metrics.csv",
        "Xi’an calibration paired-day intervals": "experiments/results/transformer-local-calibration-v1/bootstrap.csv",
        "Transformer weather ablation": "experiments/results/eta-reliability-v2/weather_metrics.csv",
        "Difficulty-aware intervals": "experiments/results/eta-reliability-v2/interval_metrics.csv",
        "Multi-deadline calibration": "experiments/results/eta-reliability-v2/deadline_metrics.csv",
        "Xi’an replay update and query benchmark (transformer)": "experiments/results/replay-benchmark-v1/policies.csv",
        "Weather-on/off matched ablation (trees)": "experiments/results/weather-ablation-v1/metrics.csv",
        "Paired forecast scoring audit (transformer)": "experiments/results/paired-evaluation-v1/metrics.csv",
    }
    return {label: {"path": path, "rows": read_csv(root, path)} for label, path in files.items()}


def city_catalog(root, city):
    rows = load_journeys(root, city, columns=["start_local", "split", "gps_cadence_median_s"])
    spec = CITIES[city]
    return {
        "first": rows.start_local.min().date().isoformat(), "last": rows.start_local.max().date().isoformat(),
        "roles": {key: int(count) for key, count in rows.split.value_counts().items()},
        "cadence": float(rows.gps_cadence_median_s.median()), "timezone": spec.timezone,
        "projection": spec.epsg, "episode": spec.episode, "caveat": spec.caveat,
    }


def load_cohorts(root, calibrators):
    """Align full paired snapshots to the issued atom keys and audit the fixed CDF."""
    columns = ["city", "trip_id", "elapsed_min", "prob_raw", "prob"]
    issued = pd.read_parquet(root / ISSUED_PATH, columns=columns).set_index(["trip_id", "elapsed_min"])
    if not issued.index.is_unique:
        raise ValueError("Duplicate checkpoint forecasts")
    with np.load(root / ATOMS_PATH, allow_pickle=False) as archive:
        keys = pd.MultiIndex.from_arrays([archive["trip_id"], archive["checkpoint"]])
        indices = keys.get_indexer(issued.index)
        if len(keys) != len(issued) or (indices < 0).any():
            raise ValueError("Issued rows and saved atom keys differ")
        atom_times = archive["times"][indices]
        atom_masses = archive["probabilities"][indices]
    masses = atom_masses[0]
    if (not np.allclose(atom_masses, masses, rtol=0, atol=1e-12)
            or not np.isclose(masses.sum(), 1) or (masses < 0).any()
            or not np.isfinite(atom_times).all() or (atom_times < 0).any()
            or (np.diff(atom_times, axis=1) < 0).any()):
        raise ValueError("Unexpected atom masses or unordered remaining times")
    points = issued.index.get_level_values("elapsed_min").to_numpy()
    raw = ((atom_times <= (DEADLINE_AFTER_START_MIN - points)[:, None]) * masses).sum(axis=1)
    np.testing.assert_allclose(raw, issued.prob_raw, rtol=0, atol=1e-12)
    cohorts = {}
    for city in CITIES:
        ids = None
        steps = {}
        for minute in CHECKPOINTS:
            selection = np.flatnonzero(issued.city.eq(city).to_numpy() & (points == minute))
            block = issued.iloc[selection]
            trip_ids = block.index.get_level_values("trip_id")
            order = trip_ids.argsort()
            ordered_ids = trip_ids[order].tolist()
            if not ordered_ids or (ids is not None and ordered_ids != ids):
                raise ValueError(f"Unpaired {city} checkpoint {minute}")
            ids = ordered_ids
            stored = block.prob.to_numpy()[order]
            np.testing.assert_allclose(calibrators[minute](raw[selection][order]), stored, rtol=0, atol=1e-10)
            steps[minute] = {"p": stored.tolist(), "a": atom_times[selection][order].tolist()}
        cohorts[city] = {"ids": ids, "steps": steps}
    return masses.tolist(), cohorts


def case_ids(city, ids):
    ordered = sorted(ids, key=lambda item: hashlib.blake2b(item.encode(), digest_size=8).digest())
    if city == "Xi'an":
        return [TRIP_ID, *(item for item in ordered[:5] if item != TRIP_ID)][:5]
    return ordered[:5]


def verify_fitting_roles(root, predictor):
    remaining = set(predictor.normalization["fit_trip_ids"])
    protocol = json.loads((root / "attention_protocol.json").read_text(encoding="utf-8"))
    for city in protocol["source_cities"]:
        ids = {trip for trip in remaining if trip.startswith(city + ":")}
        fitting = load_journeys(root, city, ids=ids, columns=["split"])
        if not ids or set(fitting.trip_id) != ids or not fitting.split.eq("train").all():
            raise ValueError(f"Normalizer fitting IDs are outside the declared {city} train role")
        remaining -= ids
    if remaining:
        raise ValueError("Normalizer uses IDs outside the declared source cities")


def export_cases(root, cohorts, predictor=None):
    cases, outcomes = {}, {}
    for city, cohort in cohorts.items():
        ids = case_ids(city, cohort["ids"])
        journeys = load_journeys(root, city, ids=ids).set_index("trip_id")
        weather = load_weather(root, city)
        for trip_id in ids:
            journey = journeys.loc[trip_id]
            forecasts = sorted(load_forecasts(root, city, trip_id=trip_id), key=lambda f: f.checkpoint_min)
            if tuple(f.checkpoint_min for f in forecasts) != CHECKPOINTS or journey.split != "test":
                raise ValueError(f"Unexpected example checkpoints or role for {trip_id}")
            xy = np.column_stack([journey.x, journey.y])
            goal = {"lon": float(journey.lon[-1]), "lat": float(journey.lat[-1])}
            steps = []
            for forecast in forecasts:
                minute = forecast.checkpoint_min
                mask = journey.times <= minute * 60
                elapsed, observed = journey.times[mask], xy[mask]
                tokens, valid = prefix_tokens(elapsed, observed, xy[-1], minute)
                context = portable_context(city, journey.start_utc, elapsed, observed, xy[-1], minute, weather)
                if forecast.issued_at_utc != journey.start_utc + timedelta(minutes=minute):
                    raise ValueError(f"Unaligned GPS and issue clocks for {trip_id}")
                if predictor is not None:
                    repeated = predictor.predict(forecast, elapsed, observed, xy[-1], pd.DataFrame([context]))
                    np.testing.assert_allclose(repeated.distribution.times, forecast.distribution.times, rtol=0, atol=2e-4)
                    np.testing.assert_allclose(repeated.calibrated_probability, forecast.calibrated_probability,
                                               rtol=0, atol=1e-10)
                    np.testing.assert_allclose(
                        [repeated.median_min, repeated.interval_low_min, repeated.interval_high_min],
                        [forecast.median_min, forecast.interval_low_min, forecast.interval_high_min], rtol=0, atol=2e-4)
                steps.append({
                    "point": minute, "issued": forecast.issued_at_utc.isoformat(),
                    "version": forecast.version, "calibration": forecast.calibration_version,
                    "weather": [context[key] for key in WEATHER_FIELDS], "tokens": tokens[valid].tolist(),
                    "gps": [[int(t), float(lon), float(lat)] for t, lon, lat in
                            zip(elapsed, journey.lon[mask], journey.lat[mask], strict=True)],
                    "median": forecast.median_min, "interval": [forecast.interval_low_min, forecast.interval_high_min],
                })
            cases[trip_id] = {"goal": goal, "steps": steps, "deadline": forecasts[0].deadline_at_utc.isoformat()}
            arrival_seconds = int(journey.times[-1])
            late = journey.times > (CHECKPOINTS[-1] * 60)
            outcomes[trip_id] = {
                "seconds": arrival_seconds, "arrival": (journey.start_utc + timedelta(seconds=arrival_seconds)).isoformat(),
                "gps": [[int(t), float(lon), float(lat)] for t, lon, lat in
                        zip(journey.times[late], journey.lon[late], journey.lat[late], strict=True)],
            }
    return cases, outcomes


def audit_sqlite(root, cohorts, masses):
    results = []
    for city, cohort in cohorts.items():
        store = ArrivalStore()
        try:
            for minute in CHECKPOINTS:
                forecasts = load_forecasts(root, city, minute)
                store.apply_tick(forecasts)
                selected = {row[0] for row in store.select(DEADLINE_AFTER_START_MIN - minute)}
                expected = {trip for trip, value in zip(cohort["ids"], cohort["steps"][minute]["p"], strict=True)
                            if value >= 0.8 - THRESHOLD_TOLERANCE}
                if selected != expected:
                    raise ValueError(f"SQLite and exported selection differ for {city}, minute {minute}")
                raw_counts = {}
                atoms = np.asarray(cohort["steps"][minute]["a"])
                for end in (13, 20):
                    values = ((atoms <= end - minute) * masses).sum(axis=1)
                    reference = {trip: value for trip, value in zip(cohort["ids"], values, strict=True)
                                 if value >= 0.8 - THRESHOLD_TOLERANCE}
                    direct = dict(store.select_raw_snapshot(minute, end - minute))
                    if direct.keys() != reference.keys():
                        raise ValueError(f"Raw SQLite selections differ for {city}, minute {minute}, deadline {end}")
                    np.testing.assert_allclose(list(direct.values()), [reference[trip] for trip in direct],
                                               rtol=0, atol=1e-12)
                    raw_counts[end] = len(direct)
                results.append({"city": city, "minute": minute, "eligible": len(forecasts),
                                "selected": len(selected), "raw_selected": raw_counts})
        finally:
            store.close()
    return results


def build(root, output, *, verify_inference=False, research_calibration=None):
    from .baseline import source_calibration_version

    mappings = load_event_calibrators(root)
    calibrators = {minute: mappings[source_calibration_version(minute)] for minute in CHECKPOINTS}
    knots = {minute: [mapping.__self__.X_thresholds_.tolist(), mapping.__self__.y_thresholds_.tolist()]
             for minute, mapping in calibrators.items()}
    masses, cohorts = load_cohorts(root, calibrators)
    predictor = None
    if verify_inference:
        from .frozen_model import FrozenPrefixPredictor
        predictor = FrozenPrefixPredictor(root)
        verify_fitting_roles(root, predictor)
    cases, outcomes = export_cases(root, cohorts, predictor)
    counts = audit_sqlite(root, cohorts, masses)
    payload = {
        "model": MODEL_VERSION, "defaultCase": TRIP_ID, "deadline": DEADLINE_AFTER_START_MIN,
        "tolerance": THRESHOLD_TOLERANCE, "checkpoints": CHECKPOINTS, "masses": masses,
        "quantiles": json.loads((root / "protocol.json").read_text(encoding="utf-8"))["quantile_levels"],
        "inferenceVerified": verify_inference, "knots": knots, "cities": {city: city_catalog(root, city) for city in CITIES},
        "cohorts": cohorts, "cases": cases, "tables": browse_evidence(root),
        "figures": {title: image for _, title, image in notebook_figures(root)}, "counts": counts,
    }
    if research_calibration is not None:
        from .calibration.curves import DeadlineCurve

        curve = DeadlineCurve.load(research_calibration)
        research = curve.payload()
        payload["researchCurve"] = {key: research[key] for key in ("city", "deadlines", "version")}
        for minute, block in cohorts[research["city"]]["steps"].items():
            block["research"] = curve.grid(np.asarray(block["a"]), np.asarray(masses), minute).tolist()
    source = root / "app"
    html = (source / "query_lab.html").read_text(encoding="utf-8")
    slots = {
        "<!-- STYLE -->": (source / "query_lab.css").read_text(encoding="utf-8"),
        "<!-- MATH -->": (source / "query_math.js").read_text(encoding="utf-8"),
        "<!-- SCRIPT -->": (source / "query_lab.js").read_text(encoding="utf-8"),
        "<!-- FORECASTS -->": inline_json(payload), "<!-- OUTCOMES -->": inline_json(outcomes),
    }
    for marker, content in slots.items():
        if html.count(marker) != 1:
            raise ValueError(f"Missing or repeated template marker {marker}")
        html = html.replace(marker, content)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(html.encode()).hexdigest()
    receipt = {"sha256": digest, "cpu_inference_verified": verify_inference,
               "replay_cases": len(cases), "counts_at_80_percent": counts}
    if research_calibration is not None:
        receipt["research_calibration_version"] = payload["researchCurve"]["version"]
    output.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("outputs/query-lab.html"))
    parser.add_argument("--verify-inference", action="store_true", help="Reissue every map checkpoint on CPU")
    parser.add_argument("--research-calibration", type=Path, help="Opt in to the Xi'an deadline curve")
    args = parser.parse_args()
    print(json.dumps(build(args.root, args.root / args.output, verify_inference=args.verify_inference,
                           research_calibration=args.research_calibration), indent=2))


if __name__ == "__main__":
    main()
