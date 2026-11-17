"""Run the frozen v1 exploratory Xi'an local-calibration study."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import pandas as pd
import sklearn
from sklearn.isotonic import IsotonicRegression
import torch

from ..baseline import (ATOMS_PATH, ISSUED_PATH, MODEL_VERSION, XIAN_CITY, XIAN_CONTEXT_PATH,
                        XIAN_JOURNEY_PATH, load_forecasts)
from ..contracts import (CHECKPOINTS, DEADLINE_AFTER_START_MIN, DEFAULT_MINIMUM_PROBABILITY,
                         EVENT_ID, THRESHOLD_TOLERANCE, remaining_deadline_minutes)
from ..frozen_model import FrozenPrefixPredictor
from .cohorts import LOCAL_ZONE, SEED, prepare_local_inputs, select_cohorts
from .metrics import paired_day_audit, score_rows, summarize


SOURCE = "frozen_source"
LOCAL = "local_calibration"
SHIFTED = "shift_and_local_calibration"
PROTOCOL = "experiments/transformer-local-calibration-v1.md"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_inputs(root):
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    evidence = {item["path"]: item["sha256"] for bundle in manifest["bundles"]
                if bundle["group"] == "evidence" for item in bundle["files"]}
    paths = [XIAN_JOURNEY_PATH, XIAN_CONTEXT_PATH, ISSUED_PATH.as_posix(), ATOMS_PATH.as_posix(),
             "outputs/attention/models/normalization.joblib",
             "outputs/attention/models/source_calibrators.joblib",
             "outputs/attention/models/Prefix_transformer_63810.pt"]
    hashes = {p: digest(root / p) for p in paths}
    if any(hashes[p] != evidence[p] for p in paths):
        raise ValueError("Input artifacts must match the pinned evidence release")
    hashes.update({p: digest(root / p) for p in (PROTOCOL, "protocol.json", "attention_protocol.json")})
    return manifest["release_tag"], hashes


def source_by_checkpoint(root, ids, contexts):
    forecasts = load_forecasts(root, XIAN_CITY)
    by_minute = {}
    for minute in CHECKPOINTS:
        rows = sorted((f for f in forecasts if f.checkpoint_min == minute), key=lambda f: f.trip_id)
        expected = contexts.loc[contexts.elapsed_min.eq(minute)].set_index("trip_id").loc[ids]
        if ([f.trip_id for f in rows] != ids
                or not pd.Series([f.issued_at_utc for f in rows]).eq(expected.prediction_utc.reset_index(drop=True)).all()):
            raise ValueError("Evaluation keys do not match the pinned issued forecasts")
        by_minute[minute] = rows
    return by_minute


def raw_event_probability(atoms, masses, checkpoint):
    return (masses * (atoms <= remaining_deadline_minutes(checkpoint))).sum(axis=1)


def fit_method(fitting_atoms, local_atoms, fitting_duration, local_duration, masses, checkpoint, method):
    """Fit without access to evaluation outcomes."""
    low, median, high = np.searchsorted(masses.cumsum(), [0.1, 0.5, 0.9])
    local_remaining = local_duration - checkpoint
    residual_shift = 0.0
    if method == SHIFTED:
        residual_shift = float(np.median(fitting_duration - checkpoint - fitting_atoms[:, median]))
    adjusted = np.clip(local_atoms.astype(float) + residual_shift, 0, 60 - checkpoint)
    score = np.maximum(np.maximum(adjusted[:, low] - local_remaining, local_remaining - adjusted[:, high]), 0)
    level = min(1, np.ceil((len(score) + 1) * 0.8) / len(score))
    expansion = float(np.quantile(score, level, method="higher"))
    calibrated_event = IsotonicRegression(out_of_bounds="clip").fit(
        raw_event_probability(adjusted, masses, checkpoint), local_duration <= DEADLINE_AFTER_START_MIN,
    )
    return residual_shift, expansion, calibrated_event


def issue_checkpoint(rows, masses, local_fits):
    checkpoint = rows[0].checkpoint_min
    baseline = np.array([r.distribution.times for r in rows])
    if not np.allclose([r.distribution.masses for r in rows], masses, rtol=0, atol=1e-12):
        raise ValueError("Evaluation and local probability masses differ")
    low, median, high = np.searchsorted(masses.cumsum(), [0.1, 0.5, 0.9])
    identity = pd.DataFrame({
        "trip_id": [r.trip_id for r in rows], "city": XIAN_CITY, "checkpoint_min": checkpoint,
        "issued_at_utc": [r.issued_at_utc for r in rows], "deadline_at_utc": [r.deadline_at_utc for r in rows],
        "event_id": EVENT_ID, "model_version": MODEL_VERSION, "atom_masses": [masses] * len(rows),
    })
    start = identity.issued_at_utc - pd.Timedelta(minutes=checkpoint)
    identity["local_start_day"] = start.dt.tz_convert(LOCAL_ZONE).dt.strftime("%Y-%m-%d")
    yield identity.assign(
        method=SOURCE, forecast_version=[r.version for r in rows],
        calibration_version=[r.calibration_version for r in rows], time_atoms_min=list(baseline),
        median_min=[r.median_min for r in rows], interval_low_min=[r.interval_low_min for r in rows],
        interval_high_min=[r.interval_high_min for r in rows],
        raw_probability=raw_event_probability(baseline, masses, checkpoint),
        calibrated_probability=[r.calibrated_probability for r in rows],
    )
    for method, (shift, expansion, isotonic) in local_fits.items():
        atoms = np.clip(baseline + shift, 0, 60 - checkpoint)
        probability = raw_event_probability(atoms, masses, checkpoint)
        version = f"local-v1-{method}-{checkpoint}m"
        yield identity.assign(
            method=method, forecast_version=f"{MODEL_VERSION}-{version}", calibration_version=version,
            time_atoms_min=list(atoms), median_min=atoms[:, median],
            interval_low_min=np.maximum(0, atoms[:, low] - expansion),
            interval_high_min=np.minimum(60 - checkpoint, atoms[:, high] + expansion),
            raw_probability=probability, calibrated_probability=isotonic.predict(probability),
        )


def assess_guardrails(metrics):
    rows = metrics.loc[metrics.checkpoint_min.eq(8)].set_index(["method", "cohort"])
    base, intervention = (rows.loc[(method, "all")] for method in (SOURCE, SHIFTED))
    base_long, intervention_long = (rows.loc[(method, "long")] for method in (SOURCE, SHIFTED))
    return {
        "overall_coverage_closer_to_80_percent": bool(abs(intervention.coverage_80 - 0.8) < abs(base.coverage_80 - 0.8)),
        "overall_brier_no_higher": bool(intervention.brier <= base.brier),
        "long_coverage_loss_at_most_two_points": bool(intervention_long.coverage_80 >= base_long.coverage_80 - 0.02),
        "both_widths_at_most_ten_percent_wider": bool(intervention.width_min <= 1.1 * base.width_min
                                                     and intervention_long.width_min <= 1.1 * base_long.width_min),
        "nonempty_selection_at_least_half_of_source": bool(0 < intervention.selected and intervention.selected >= base.selected / 2),
    }


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def run(root: Path, destination: Path, *, batch_size: int):
    if destination.exists():
        raise FileExistsError(f"Use a fresh output directory: {destination}")
    release, input_hashes = verify_inputs(root)
    predictor = FrozenPrefixPredictor(root)
    if predictor.seed != SEED:
        raise ValueError("Unexpected model seed for protocol v1")
    ids, candidates, contexts, earlier_duration = select_cohorts(root, predictor.context_features[:-1])
    source = source_by_checkpoint(root, ids["evaluation"], contexts)
    fitting = earlier_duration.loc[ids["fitting"]].to_numpy()
    calibration = earlier_duration.loc[ids["calibration"]].to_numpy()
    local_ids = ids["fitting"] + ids["calibration"]
    inference_seconds, fitting_seconds = 0.0, 0.0
    parameters, pieces = [], []
    print(f"Verified {len(local_ids):,} local and {len(ids['evaluation']):,} paired evaluation journeys.", flush=True)
    feature_started = perf_counter()
    for checkpoint, rows, vectors, valid in prepare_local_inputs(root, local_ids, contexts):
        started = perf_counter()
        atoms = predictor.predict_atoms(checkpoint, vectors, valid, rows, batch_size=batch_size)
        inference_seconds += perf_counter() - started
        started = perf_counter()
        fits = {method: fit_method(atoms[:len(fitting)], atoms[len(fitting):], fitting, calibration,
                                   predictor.masses, checkpoint, method) for method in (LOCAL, SHIFTED)}
        fitting_seconds += perf_counter() - started
        for method, (shift, expansion, isotonic) in fits.items():
            parameters.append({
                "method": method, "checkpoint_min": checkpoint, "event_id": EVENT_ID,
                "calibration_version": f"local-v1-{method}-{checkpoint}m",
                "label_count": len(calibration) + (len(fitting) if method == SHIFTED else 0),
                "residual_shift_min": shift, "interval_expansion_min": expansion,
                "isotonic_x": isotonic.X_thresholds_.tolist(), "isotonic_y": isotonic.y_thresholds_.tolist(),
            })
        pieces.extend(issue_checkpoint(source[checkpoint], predictor.masses, fits))
        print(f"Issued all three methods at minute {checkpoint}.", flush=True)
    preparation_seconds = perf_counter() - feature_started
    issued = pd.concat(pieces, ignore_index=True)

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".calibration-", dir=destination.parent, ignore_cleanup_errors=True) as temporary:
        staged = Path(temporary)
        issued.to_parquet(staged / "issued.parquet", index=False)
        write_json(staged / "split.json", {"candidate_counts": candidates, "selected_ids": ids})
        write_json(staged / "calibration.json", parameters)

        evaluation = pd.read_parquet(
            root / XIAN_JOURNEY_PATH, columns=["trip_id", "duration_min"],
            filters=[("split", "==", "test"), ("trip_id", "in", ids["evaluation"])],
        ).set_index("trip_id")
        if not evaluation.index.is_unique or set(evaluation.index) != set(ids["evaluation"]):
            raise ValueError("Evaluation outcomes do not match the issued journeys")
        scores = score_rows(issued, evaluation.duration_min)
        metrics = summarize(scores)
        daily, intervals = paired_day_audit(scores, SOURCE, SHIFTED, SEED)
        for name, table in (("metrics", metrics), ("paired_days", daily), ("bootstrap", intervals)):
            table.to_csv(staged / f"{name}.csv", index=False, lineterminator="\n")
        guards = assess_guardrails(metrics)
        manifest = {
            "protocol": PROTOCOL, "evaluation_status": "exploratory_historical", "input_sha256": input_hashes,
            "output_sha256": {file.name: digest(file) for file in staged.iterdir()},
            "evidence_release": release, "seed": SEED, "batch_size": batch_size, "threads": torch.get_num_threads(),
            "platform": platform.platform(), "python": platform.python_version(), "numpy": np.__version__,
            "pandas": pd.__version__, "scikit_learn": sklearn.__version__, "torch": torch.__version__,
            "batch_inference_seconds": inference_seconds, "local_fitting_seconds": fitting_seconds,
            "preparation_through_issuance_seconds": preparation_seconds, "candidate_counts": candidates,
            "journeys_by_role": {role: len(keys) for role, keys in ids.items()}, "issued_rows": len(issued),
            "event_id": EVENT_ID, "query_threshold": DEFAULT_MINIMUM_PROBABILITY,
            "threshold_tolerance": THRESHOLD_TOLERANCE, "guardrails": guards,
            "all_guardrails_pass": all(guards.values()),
        }
        write_json(staged / "run.json", manifest)
        if destination.exists():
            raise FileExistsError(f"Use a fresh output directory: {destination}")
        staged.rename(destination)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("outputs/transformer-local-calibration-v1"))
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if min(args.batch_size, args.threads) <= 0:
        parser.error("Batch size and thread count must be positive.")
    torch.set_num_threads(args.threads)
    output = args.root / args.output
    manifest = run(args.root, output, batch_size=args.batch_size)
    print(f"Saved {manifest['issued_rows']:,} outcome-free forecasts and paired metrics to {output}.")
    print(f"All primary intervention guardrails passed: {manifest['all_guardrails_pass']}")


if __name__ == "__main__":
    main()
