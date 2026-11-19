"""Recompute paired cross-city scores from issued atoms and separate recorded outcomes."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .baseline import ATOMS_PATH, ISSUED_PATH, MODEL_VERSION
from .calibration.metrics import score_rows, summarize
from .city_data import CITIES, load_journeys
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN


def score_all(root):
    issued = pd.read_parquet(root / ISSUED_PATH)
    keys = pd.MultiIndex.from_frame(issued[["trip_id", "elapsed_min"]])
    if not keys.is_unique:
        raise ValueError("Duplicate forecast keys")
    with np.load(root / ATOMS_PATH, allow_pickle=False) as data:
        positions = pd.MultiIndex.from_arrays([data["trip_id"], data["checkpoint"]]).get_indexer(keys)
        if (positions < 0).any():
            raise ValueError("Missing atom arrays for issued forecasts")
        issued["time_atoms_min"] = data["times"][positions].tolist()
        issued["atom_masses"] = data["probabilities"][positions].tolist()
    issued = issued.rename(columns={"elapsed_min": "checkpoint_min", "day": "local_start_day",
                                    "eta_min": "median_min", "low": "interval_low_min",
                                    "high": "interval_high_min", "prob": "calibrated_probability"})
    issued["method"] = MODEL_VERSION
    scores, reports = [], []
    for city in CITIES:
        rows = issued.loc[issued.city.eq(city)]
        coverage = rows.groupby("trip_id").checkpoint_min.nunique()
        if not coverage.eq(len(CHECKPOINTS)).all():
            raise ValueError(f"Unpaired {city} evaluation")
        outcome = load_journeys(root, city, ids=coverage.index,
                                columns=["duration_min", "split"]).set_index("trip_id")
        if set(coverage.index) != set(outcome.index) or not outcome.split.eq("test").all():
            raise ValueError(f"Unexpected historical evaluation population for {city}")
        scoring = score_rows(rows, outcome.duration_min)
        event = outcome.duration_min.loc[rows.trip_id].to_numpy() <= DEADLINE_AFTER_START_MIN
        scores.append(scoring.assign(city=city, probability=rows.calibrated_probability.to_numpy(), event=event))
        reports.append(summarize(scoring).assign(city=city))
    return pd.concat(reports, ignore_index=True), pd.concat(scores, ignore_index=True)


def verify_approved(root, observed):
    expected = pd.read_csv(root / "outputs/attention/metrics.csv")
    expected = expected.loc[expected.model.eq("Prefix transformer") & expected.seed.eq(63810)].copy()
    expected["cohort"] = np.where(expected.scope.eq("All paired journeys"), "all", "long")
    index = ["city", "checkpoint_min", "cohort"]
    observed, expected = (frame.set_index(index).sort_index() for frame in (observed, expected))
    if not observed.index.equals(expected.index):
        raise ValueError("Pinned evidence groups differ")
    columns = {"mae_min": "MAE_min", "crps_min": "CRPS_min", "coverage_80": "coverage_80",
               "width_min": "width_min", "brier": "Brier", "mean_promise": "promised",
               "observed_success": "observed", "promise_gap": "promise_gap", "journeys": "journeys",
               "selected": "selected"}
    for column, reference in columns.items():
        wanted = expected[reference].to_numpy(copy=True)
        if column == "selected":
            wanted = np.nan_to_num(wanted)
        np.testing.assert_allclose(observed[column], wanted, rtol=0, atol=1e-5, err_msg=column)


def write_figures(results, scores, output):
    minute = results.loc[results.checkpoint_min.eq(8)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    for axis, column, label in zip(axes, ("mae_min", "coverage_80"), ("Median ETA MAE (min)", "Nominal 80% interval coverage"), strict=True):
        for offset, cohort, color in ((-.18, "all", "#006e72"), (.18, "long", "#bc7c23")):
            rows = minute.loc[minute.cohort.eq(cohort)].set_index("city").loc[list(CITIES)]
            positions = np.arange(len(rows)) + offset
            axis.bar(positions, rows[column], width=.34, color=color, label=cohort)
            for pos, value, n in zip(positions, rows[column], rows.journeys, strict=True):
                axis.annotate(f"n={n:,}" if n else "absent", (pos, value if n else 0), xytext=(0, 5),
                              textcoords="offset points", ha="center", fontsize=7)
        axis.set(xticks=np.arange(len(CITIES)), xticklabels=list(CITIES), title=label)
        axis.margins(y=.18)
    axes[1].axhline(.8, color="#405e70", linestyle="--")
    axes[0].legend(loc="upper left")
    fig.suptitle("Held-out historical cohorts · minute 8 · prefix-63810")
    fig.savefig(output / "accuracy-coverage.svg")
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(8, 7), layout="constrained")
    for axis, city in zip(axes.flat, CITIES, strict=True):
        selected = scores.loc[scores.city.eq(city) & scores.checkpoint_min.eq(8)].copy()
        selected["bin"] = np.minimum((selected.probability * 10).astype(int), 9)
        for label, part, color in (("under 23 min", selected.loc[~selected.long_trip], "#006e72"),
                                   ("23+ min", selected.loc[selected.long_trip], "#bc7c23")):
            bins = part.groupby("bin").agg(p=("probability", "mean"), y=("event", "mean"), n=("event", "size"))
            axis.plot(bins.p, bins.y, "o-", color=color, label=f"{label} (n={len(part):,})")
        axis.plot([0, 1], [0, 1], "--", color="#405e70")
        axis.set(xlim=(0, 1.02), ylim=(-.02, 1.02), title=city, xlabel="Mean promised", ylabel="Recorded arrival fraction")
        axis.legend(fontsize=7)
    fig.savefig(output / "deadline-reliability.svg")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/paired-evaluation-v1"))
    args = parser.parse_args()
    root = Path.cwd()
    result, scores = score_all(root)
    verify_approved(root, result)
    args.output.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output / "metrics.csv", index=False, lineterminator="\n")
    write_figures(result, scores, args.output)
    print(json.dumps({"forecasts": len(scores), "groups": len(result), "pinned_parity": True}))


if __name__ == "__main__":
    main()
