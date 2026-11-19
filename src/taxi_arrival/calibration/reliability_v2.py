"""Evaluate difficulty-aware intervals and deadline curves on pinned Xi'an replay."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from ..contracts import CHECKPOINTS, THRESHOLD_TOLERANCE
from ..frozen_model import FrozenPrefixPredictor
from .__main__ import digest, source_by_checkpoint, verify_inputs
from .cohorts import LOCAL_ZONE, prepare_local_inputs, select_cohorts
from .curves import DEADLINES, DeadlineCurve, cdf_grid, fit_knots
from .metrics import paired_day_audit, score_rows, summarize


SOURCE = "frozen_source"
POOLED = "pooled_signed"
ADAPTIVE = "difficulty_signed"
CAPPED = "difficulty_signed_width_cap"


def rank_quantile(values, level):
    if not len(values) or not np.isfinite(values).all():
        raise ValueError("Need finite nonempty calibration scores")
    index = min(len(values), int(np.ceil((len(values) + 1) * level))) - 1
    return float(np.partition(values, index)[index])


def fit_interval(cal_atoms, remaining, minute, indices):
    lo, med, hi = indices
    predicted_duration = cal_atoms[:, med] + minute
    boundary = float(np.median(predicted_duration))
    hard = predicted_duration >= boundary
    scores = np.column_stack((cal_atoms[:, lo] - remaining, remaining - cal_atoms[:, hi]))

    def fit(scores):
        return [rank_quantile(scores[:, i], .9) for i in range(2)]

    pooled = fit(scores)
    corrections = [fit(scores[mask]) if mask.sum() >= 100 else pooled for mask in (~hard, hard)]
    return {"boundary": boundary, "pooled": pooled, "corrections": corrections,
            "calibration_group_counts": [int((~hard).sum()), int(hard.sum())]}


def apply_interval(atoms, minute, indices, corrections):
    lo, med, hi = indices
    lower = np.clip(atoms[:, lo] - corrections[..., 0], 0, atoms[:, med])
    upper = np.clip(atoms[:, hi] + corrections[..., 1], atoms[:, med], 60 - minute)
    return lower, upper


def cap_interval(lower, upper, median, width_limit):
    """Shrink toward the forecast median when the interval exceeds its budget."""
    width = upper - lower
    scale = np.divide(width_limit, width, out=np.ones_like(width), where=width > 0)
    scale = np.minimum(1, scale)
    return median - (median - lower) * scale, median + (upper - median) * scale


def score_deadlines(raw, pooled, curve, fixed, labels, hard, minute, evaluation_deadlines):
    for i, deadline in enumerate(evaluation_deadlines):
        options = {"raw": raw[:, i], "shared_isotonic": pooled[:, i], "projected": curve[:, i]}
        if deadline == 13:
            options["frozen_event"] = fixed
        actual = labels <= deadline
        for method, probability in options.items():
            for cohort, mask in (("all", np.ones(len(labels), dtype=bool)), ("actual_long", labels >= 23),
                                 ("predicted_difficult", hard)):
                p, y = probability[mask], actual[mask]
                selected = p >= .8 - THRESHOLD_TOLERANCE
                yield {
                    "checkpoint_min": minute, "deadline_min": deadline,
                    "deadline_type": "fitted_grid" if deadline in DEADLINES else "interpolated_midpoint",
                    "cohort": cohort, "method": method, "journeys": len(p), "brier": ((p-y)**2).mean(),
                    "mean_probability": p.mean(), "observed_rate": y.mean(), "mean_bias": (p-y).mean(),
                    "selected": int(selected.sum()),
                    "selected_promise": p[selected].mean() if selected.any() else None,
                    "selected_success": y[selected].mean() if selected.any() else None,
                }


def run(root, output):
    output.mkdir(parents=True, exist_ok=False)
    release, hashes = verify_inputs(root)
    protocol = "experiments/eta-reliability-v2.md"
    hashes[protocol] = digest(root / protocol)
    torch.set_num_threads(4)
    predictor = FrozenPrefixPredictor(root)
    ids, _, contexts, earlier = select_cohorts(root, predictor.context_features[:-1])
    source = source_by_checkpoint(root, ids["evaluation"], contexts)
    calibration_ids = ids["calibration"]
    cal_duration = earlier.loc[calibration_ids].to_numpy()
    masses = predictor.masses
    indices = np.searchsorted(predictor.quantiles, [.1, .5, .9])
    intervals, knots, shared = {}, {}, {}
    for minute, rows, tokens, mask in prepare_local_inputs(root, calibration_ids, contexts):
        atoms = predictor.predict_atoms(minute, tokens, mask, rows)
        intervals[minute] = fit_interval(atoms, cal_duration - minute, minute, indices)
        raw = cdf_grid(atoms, masses, minute, DEADLINES)
        event = cal_duration[:, None] <= DEADLINES
        knots[minute] = [fit_knots(raw[:, i], event[:, i]) for i in range(len(DEADLINES))]
        shared[minute] = fit_knots(raw, event)
    model = DeadlineCurve(knots)
    artifact = output / "deadline_curve.json"
    artifact.write_text(json.dumps(model.payload(), indent=2) + "\n", encoding="utf-8")
    model = DeadlineCurve.load(artifact)
    (output / "interval_parameters.json").write_text(json.dumps(intervals, indent=2) + "\n", encoding="utf-8")
    deadlines = sorted(set(DEADLINES) | {(a+b)/2 for a, b in zip(DEADLINES, DEADLINES[1:])})
    interval_forecasts, deadline_forecasts, issue_blocks = [], [], []
    violations = 0
    for minute in CHECKPOINTS:
        rows = source[minute]
        atoms = np.asarray([item.distribution.times for item in rows])
        fixed = np.asarray([item.calibrated_probability for item in rows])
        day = pd.DatetimeIndex([item.issued_at_utc for item in rows]) - pd.Timedelta(minutes=minute)
        meta = pd.DataFrame({"trip_id": [item.trip_id for item in rows],
                             "local_start_day": day.tz_convert(LOCAL_ZONE).strftime("%Y-%m-%d"),
                             "checkpoint_min": minute, "median_min": atoms[:, indices[1]],
                             "time_atoms_min": list(atoms), "atom_masses": [masses] * len(rows),
                             "calibrated_probability": fixed})
        fitted = intervals[minute]
        hard = atoms[:, indices[1]] + minute >= fitted["boundary"]
        baseline_low = np.asarray([r.interval_low_min for r in rows])
        baseline_high = np.asarray([r.interval_high_min for r in rows])
        adaptive = apply_interval(atoms, minute, indices, np.asarray(fitted["corrections"])[hard.astype(int)])
        bounds = {
            SOURCE: (baseline_low, baseline_high),
            POOLED: apply_interval(atoms, minute, indices, np.asarray(fitted["pooled"])),
            ADAPTIVE: adaptive,
            CAPPED: cap_interval(*adaptive, atoms[:, indices[1]], 1.1 * (baseline_high - baseline_low)),
        }
        interval_forecasts.extend(meta.assign(method=name, interval_low_min=lower, interval_high_min=upper,
                                              predicted_difficult=hard)
                                  for name, (lower, upper) in bounds.items())
        grid = model.grid(atoms, masses, minute)
        calibrated = np.column_stack([model.at(grid, deadline) for deadline in deadlines])
        violations += int((np.diff(calibrated, axis=1) < -1e-12).sum())
        raw = cdf_grid(atoms, masses, minute, deadlines)
        pooled = np.interp(raw, *shared[minute])
        deadline_forecasts.append((minute, fixed, raw, pooled, calibrated, hard))
        issue_blocks.append(meta[["trip_id", "checkpoint_min"]].assign(raw=list(raw), pooled=list(pooled),
                                                                       calibrated=list(calibrated)))
    if violations:
        raise ValueError("Deadline curve is not monotone")
    issued = pd.concat(interval_forecasts, ignore_index=True)
    issued.to_parquet(output / "interval_issued.parquet", index=False)
    pd.concat(issue_blocks, ignore_index=True).to_parquet(output / "deadline_issued.parquet", index=False)
    outcomes = pd.read_parquet(root / "data/final/Xi_an_trips.parquet", columns=["trip_id", "duration_min"],
                               filters=[("trip_id", "in", ids["evaluation"])]).set_index("trip_id").duration_min
    labels = outcomes.loc[ids["evaluation"]].to_numpy()
    scores = score_rows(issued, outcomes)
    difficulty = issued.predicted_difficult
    metrics = pd.concat([summarize(scores), summarize(scores.loc[difficulty]).query("cohort == 'all'")
                         .assign(cohort="predicted_difficult")], ignore_index=True)
    metrics.to_csv(output / "interval_metrics.csv", index=False)
    audit = [paired_day_audit(scores, SOURCE, method, predictor.seed)[1].assign(method=method)
             for method in (ADAPTIVE, CAPPED)]
    pd.concat(audit, ignore_index=True).to_csv(output / "interval_paired_days.csv", index=False)
    values = [row for minute, fixed, raw, pooled, curve, hard in deadline_forecasts
              for row in score_deadlines(raw, pooled, curve, fixed, labels, hard, minute, deadlines)]
    pd.DataFrame(values).to_csv(output / "deadline_metrics.csv", index=False)
    receipt = {"release": release, "status": "exploratory", "calibration_journeys": len(calibration_ids),
               "evaluation_journeys": len(labels), "interval_forecasts": len(issued),
               "deadline_forecasts": sum(len(block) for block in issue_blocks), "evaluated_deadlines": deadlines,
               "monotonicity_violations": violations, "input_hashes": hashes}
    (output / "run.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in receipt.items() if key != "input_hashes"}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/eta-calibration-v2"))
    run(Path.cwd(), parser.parse_args().output)


if __name__ == "__main__":
    main()
