"""Build a self-contained classroom replay from the pinned Xi'an evidence."""
import argparse
import csv
from datetime import timedelta
import json
from pathlib import Path

import pandas as pd

from .baseline import XIAN_JOURNEY_PATH
from .contracts import THRESHOLD_TOLERANCE
from .replay_fixture import replay_fixture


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
    return {"reliability": reliability, "policies": policies, "selection": selection}


def inline_json(value):
    """Keep '<' out of script data so embedded text cannot close its element."""
    return json.dumps(value, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")


def build_demo(root, output, *, verify_inference=False):
    fixture = replay_fixture(root, verify_inference=verify_inference)
    # Export only the inputs and results consumed by the classroom interface.
    for checkpoint in fixture["checkpoints"]:
        del checkpoint["token_values"], checkpoint["token_valid"]
    fixture["threshold_tolerance"] = THRESHOLD_TOLERANCE
    data = {"fixture": fixture, "evidence": evidence_for(root)}
    retrospective = outcome_for(root, fixture)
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
