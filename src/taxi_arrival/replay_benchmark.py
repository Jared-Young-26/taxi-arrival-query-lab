"""Benchmark recorded Xi'an forecasts on fresh and delayed SQLite replay."""
import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np
import pandas as pd

from .baseline import (ATOMS_PATH, ISSUED_PATH, SOURCE_CALIBRATOR_PATH, XIAN_CITY,
                       XIAN_CONTEXT_PATH, XIAN_JOURNEY_PATH, load_event_calibrators, load_forecasts)
from .contracts import DEFAULT_MINIMUM_PROBABILITY, EVENT_ID, THRESHOLD_TOLERANCE
from .replay import ReplayClock
from .store import ArrivalStore


POLICIES = {"bulk_1m": 1, "incremental_1m": 1, "incremental_2m": 2, "incremental_5m": 5}
ONE_MINUTE = timedelta(minutes=1)


def packed(answers):
    return {a.trip_id: (a.checkpoint_min, a.forecast_version, a.calibration_version, a.raw_probability, a.probability)
            for a in answers}


def build_ticks(forecasts, completions):
    issues, finished = defaultdict(list), defaultdict(list)
    for row in forecasts:
        issues[pd.Timestamp(row.issued_at_utc).ceil("min")].append(row)
    for trip, completed in completions.items():
        finished[completed.ceil("min")].append(trip)
    first = min(issues)
    last = pd.Timestamp(max(row.deadline_at_utc for row in forecasts)).ceil("min")
    for offset in range(int((last - first) / ONE_MINUTE) + 1):
        clock = first + offset * ONE_MINUTE
        yield clock.to_pydatetime(), tuple(issues[clock]), tuple(finished[clock])


@dataclass
class Reference:
    all_rows: dict
    selected: set


def replay_trial(ticks, calibrators, policy, expected=None):
    reference = [] if expected is None else expected
    store = ArrivalStore()
    replay = ReplayClock(store)
    cache_ns, direct_ns, writes_ns = [], [], []
    counts = dict.fromkeys(("forecast_writes", "retirements", "sqlite_row_changes", "eligible_journey_ticks",
                           "published_journey_ticks", "missing_journey_ticks", "stale_version_ticks",
                           "extra_selections", "missed_selections", "overlap_journey_ticks"), 0)
    absolute_probability_gap = max_probability_gap = max_path_gap = 0.0
    refresh_minutes = POLICIES[policy]
    threshold = DEFAULT_MINIMUM_PROBABILITY
    try:
        for i, (clock, issues, finished) in enumerate(ticks):
            refresh = "bulk" if policy == "bulk_1m" else "incremental" if i % refresh_minutes == 0 else "defer"
            written = replay.advance(clock, issues, finished, refresh=refresh)
            counts["forecast_writes"] += written.forecast_versions
            counts["retirements"] += written.retired_journeys
            counts["sqlite_row_changes"] += written.sqlite_row_changes
            if written.update_commit_ns:
                writes_ns.append(written.update_commit_ns)

            started = perf_counter_ns()
            selected = {a.trip_id for a in replay.query(threshold)}
            cache_ns.append(perf_counter_ns() - started)
            started = perf_counter_ns()
            direct = {a.trip_id for a in replay.query(threshold, cached=False, calibrators=calibrators)}
            direct_ns.append(perf_counter_ns() - started)
            if direct != selected:
                raise ValueError(f"Direct and cached selections disagree for {policy} at {clock}")
            cached_rows = packed(replay.query(0))
            direct_rows = packed(replay.query(0, cached=False, calibrators=calibrators))
            if cached_rows.keys() != direct_rows.keys() or cached_rows.keys() != replay.published.keys():
                raise ValueError(f"Path populations differ for {policy} at {clock}")
            # Compare even unselected probabilities and the exact issued versions.
            for trip, cached in cached_rows.items():
                direct_row = direct_rows[trip]
                gap = max(abs(cached[-2] - direct_row[-2]), abs(cached[-1] - direct_row[-1]))
                max_path_gap = max(gap, max_path_gap)
                if cached[:3] != direct_row[:3] or gap > THRESHOLD_TOLERANCE:
                    raise ValueError(f"Direct and cached probabilities differ for {trip} at {clock}")

            if expected is None:
                if cached_rows.keys() != replay.latest.keys():
                    raise ValueError("Fresh bulk replay omitted an eligible journey")
                reference.append(Reference(cached_rows, selected))
            latest = reference[i]
            if latest.all_rows.keys() != replay.latest.keys() or not cached_rows.keys() <= latest.all_rows.keys():
                raise ValueError("Replay policies have different underlying eligible journeys")
            if refresh_minutes == 1 and (cached_rows != latest.all_rows or selected != latest.selected):
                raise ValueError(f"Fresh policies disagree at {clock}")
            counts["eligible_journey_ticks"] += len(latest.all_rows)
            counts["published_journey_ticks"] += len(cached_rows)
            counts["missing_journey_ticks"] += len(latest.all_rows) - len(cached_rows)
            counts["extra_selections"] += len(selected - latest.selected)
            counts["missed_selections"] += len(latest.selected - selected)
            counts["overlap_journey_ticks"] += len(cached_rows)
            for trip, forecast in cached_rows.items():
                fresh = latest.all_rows[trip]
                counts["stale_version_ticks"] += forecast[:3] != fresh[:3]
                difference = abs(forecast[-1] - fresh[-1])
                absolute_probability_gap += difference
                max_probability_gap = max(max_probability_gap, difference)
        pages = store.connection.execute("PRAGMA page_count").fetchone()[0]
        page_size = store.connection.execute("PRAGMA page_size").fetchone()[0]
    finally:
        store.close()
    counts.update({
        "ticks": len(ticks), "transactions": len(writes_ns), "allocated_sqlite_bytes": pages * page_size,
        "decision_disagreement": (counts["extra_selections"] + counts["missed_selections"]) / counts["eligible_journey_ticks"],
        "mean_abs_probability_gap_over_overlap": absolute_probability_gap / counts["overlap_journey_ticks"],
        "max_probability_gap": max_probability_gap, "max_direct_cache_gap": max_path_gap,
    })
    return counts, (cache_ns, direct_ns, writes_ns), reference


def measure_source_batch(root, trip_ids, warmups, repeats):
    import torch

    from .calibration.cohorts import prepare_local_inputs
    from .frozen_model import FrozenPrefixPredictor

    torch.set_num_threads(4)
    predictor = FrozenPrefixPredictor(root)
    contexts = pd.read_parquet(
        root / XIAN_CONTEXT_PATH, columns=["trip_id", *predictor.context_features],
        filters=[("trip_id", "in", trip_ids)],
    )
    samples = []
    for trial in range(warmups + repeats):
        preparation = inference = 0
        started = perf_counter_ns()
        for checkpoint, rows, sequences, valid in prepare_local_inputs(root, trip_ids, contexts):
            ready = perf_counter_ns()
            preparation += ready - started
            predictor.predict_atoms(checkpoint, sequences, valid, rows)
            started = perf_counter_ns()
            inference += started - ready
        if trial >= warmups:
            samples.append([preparation / 1e6, inference / 1e6])
    return {
        "sample_journeys": len(trip_ids), "checkpoint_forecasts_per_pass": len(contexts),
        "feature_load_and_prepare_ms_p50": float(np.median(np.array(samples)[:, 0])),
        "batch_inference_ms_p50": float(np.median(np.array(samples)[:, 1])),
        "feature_load_and_prepare_ms_trials": [r[0] for r in samples],
        "batch_inference_ms_trials": [r[1] for r in samples],
        "torch": torch.__version__, "torch_threads": torch.get_num_threads(),
    }


def plot_tradeoff(rows, destination):
    from matplotlib.backends.backend_svg import FigureCanvasSVG
    from matplotlib.figure import Figure
    from matplotlib import rc_context

    labels = ["Bulk\n1 min", "Incremental\n1 min", "Incremental\n2 min", "Incremental\n5 min"]
    colors = ["#355f91", "#367d78", "#b46b36", "#965145"]
    with rc_context({"svg.fonttype": "none", "svg.hashsalt": "taxi-replay-v1", "font.size": 10}):
        figure = Figure(figsize=(10, 3.7), layout="constrained")
        FigureCanvasSVG(figure)
        counts, disagreement = figure.subplots(1, 2)
        for axis, values, title, unit, formatting in (
            (counts, [r["forecast_writes"] for r in rows], "Forecast versions written", "Versions per replay",
             lambda v: f"{int(v):,}"),
            (disagreement, [r["decision_disagreement"] * 100 for r in rows], "Query disagreement",
             "% of eligible journey-ticks", lambda v: f"{v:.2f}%"),
        ):
            bars = axis.bar(labels, values, color=colors, width=0.66)
            axis.set_title(title, loc="left", fontweight="bold")
            axis.set_ylabel(unit)
            axis.set_ylim(0, max(values) * 1.22)
            axis.bar_label(bars, labels=[formatting(v) for v in values], padding=4)
            axis.spines[["top", "right"]].set_visible(False)
            axis.grid(axis="y", alpha=0.20)
            axis.set_axisbelow(True)
        figure.suptitle("Xi’an historical replay at an 80% probability threshold", fontweight="bold")
        figure.savefig(destination, metadata={"Date": None})
        if destination.suffix == ".svg":
            destination.write_text(destination.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")


def run(root, output, warmups, repeats):
    if output.exists():
        raise FileExistsError(f"Use a fresh benchmark directory: {output}")
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    pins = {row["path"]: row["sha256"] for bundle in manifest["bundles"] if bundle["group"] == "evidence"
            for row in bundle["files"]}
    paths = [ISSUED_PATH.as_posix(), ATOMS_PATH.as_posix(), SOURCE_CALIBRATOR_PATH, XIAN_JOURNEY_PATH, XIAN_CONTEXT_PATH]
    hashes = {}
    for path in paths:
        with (root / path).open("rb") as stream:
            hashes[path] = hashlib.file_digest(stream, "sha256").hexdigest()
    if any(hashes[path] != pins[path] for path in paths):
        raise ValueError("Benchmark inputs must match the pinned release")
    forecasts = load_forecasts(root, XIAN_CITY)
    ids = sorted({row.trip_id for row in forecasts})
    if len(ids) != 19730 or len(forecasts) != 3 * len(ids):
        raise ValueError("Unexpected paired source journey or forecast count")
    calibrators = load_event_calibrators(root)
    arrivals = pd.read_parquet(
        root / XIAN_JOURNEY_PATH, columns=["trip_id", "start_utc", "duration_min", "times"],
        filters=[("split", "==", "test"), ("trip_id", "in", ids)],
    ).set_index("trip_id")
    if not arrivals.index.is_unique or set(arrivals.index) != set(ids):
        raise ValueError("Missing recorded completion events")
    for row in forecasts:
        start = arrivals.at[row.trip_id, "start_utc"]
        if start + timedelta(minutes=row.checkpoint_min) != row.issued_at_utc:
            raise ValueError("Recorded clock and forecast issue time disagree")
    elapsed_seconds = arrivals.times.map(lambda values: int(values[-1]))
    if not np.allclose(elapsed_seconds, arrivals.duration_min * 60, rtol=0, atol=1e-6):
        raise ValueError("Recorded endpoint seconds and journey duration disagree")
    completions = arrivals.start_utc + pd.to_timedelta(elapsed_seconds, unit="s")
    ticks = list(build_ticks(forecasts, completions))
    print(f"Prepared {len(ids):,} journeys and {len(ticks):,} UTC ticks.", flush=True)

    rows = []
    fresh = None
    for policy in POLICIES:
        all_timings = ([], [], [])
        first_counts = None
        for trial in range(warmups + repeats):
            # Only the first bulk trial constructs the independent saved reference.
            counts, timings, fresh = replay_trial(ticks, calibrators, policy, fresh)
            if first_counts is not None and counts != first_counts:
                raise ValueError(f"Non-timing metrics changed for {policy}")
            first_counts = counts
            if trial >= warmups:
                for pool, measures in zip(all_timings, timings, strict=True):
                    pool.extend(measures)
            print(f"{policy}: trial {trial + 1}/{warmups + repeats}", flush=True)
        row = {"policy": policy, **counts}
        for name, times in zip(("cache_query", "direct_query", "update_commit"), all_timings, strict=True):
            p50, p95 = np.quantile(times, [0.5, 0.95]) / 1e6
            row[f"{name}_p50_ms"], row[f"{name}_p95_ms"] = float(p50), float(p95)
        rows.append(row)
    model = measure_source_batch(root, ids[:256], warmups, repeats)
    run_details = {
        "event_id": EVENT_ID, "threshold": DEFAULT_MINIMUM_PROBABILITY, "tolerance": THRESHOLD_TOLERANCE,
        "input_sha256": hashes, "evidence_release": manifest["release_tag"], "journeys": len(ids),
        "issued_forecasts": len(forecasts), "tick_minutes": 1, "refresh_minutes": POLICIES,
        "first_tick_utc": ticks[0][0].isoformat(), "last_tick_utc": ticks[-1][0].isoformat(),
        "warmups": warmups, "repeats": repeats, "sqlite": sqlite3.sqlite_version,
        "python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
        "model_sample": model,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".replay-", dir=output.parent, ignore_cleanup_errors=True) as temporary:
        staged = Path(temporary)
        with (staged / "policies.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        plot_tradeoff(rows, staged / "refresh-tradeoff.svg")
        run_details["output_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in staged.iterdir()}
        (staged / "run.json").write_text(json.dumps(run_details, indent=2) + "\n", encoding="utf-8", newline="\n")
        if output.exists():
            raise FileExistsError(f"Use a fresh benchmark directory: {output}")
        staged.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("outputs/replay-benchmark-v1"))
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.warmups < 0 or args.repeats <= 0:
        parser.error("Warmups must be nonnegative and repeats must be positive.")
    run(args.root, args.root / args.output, args.warmups, args.repeats)


if __name__ == "__main__":
    main()
