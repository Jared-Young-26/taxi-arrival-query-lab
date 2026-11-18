"""Read the outcome-free, pinned prefix-transformer forecast snapshot."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .contracts import CHECKPOINTS, IssuedForecast
from .probability import ArrivalDistribution


MODEL_VERSION = "prefix-63810"
STEM = "Prefix_transformer_63810"
ISSUED_PATH = Path("outputs/attention/issued") / f"{STEM}.parquet"
ATOMS_PATH = ISSUED_PATH.with_name(f"{STEM}_atoms.npz")
XIAN_CITY = "Xi'an"
XIAN_JOURNEY_PATH = "data/final/Xi_an_trips.parquet"
XIAN_CONTEXT_PATH = "data/adaptive/Xi_an_checkpoints.parquet"
SOURCE_CALIBRATOR_PATH = "outputs/attention/models/source_calibrators.joblib"


def source_calibration_version(checkpoint):
    return f"source-isotonic-{MODEL_VERSION}-checkpoint{checkpoint}-start13"


def load_event_calibrators(root: Path):
    """Load trusted, manifest-pinned event mappings keyed by issued version."""
    import joblib

    path = root / SOURCE_CALIBRATOR_PATH
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    expected = next(item["sha256"] for bundle in manifest["bundles"] if bundle["group"] == "evidence"
                    for item in bundle["files"] if item["path"] == SOURCE_CALIBRATOR_PATH)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Source calibrators do not match the pinned evidence release")
        stream.seek(0)
        calibrators = joblib.load(stream)
    return {source_calibration_version(point): calibrators[("Prefix transformer", 63810, point)][1].predict
            for point in CHECKPOINTS}


def load_forecasts(root: Path, city: str, checkpoint_min: int | None = None,
                   *, trip_id: str | None = None) -> list[IssuedForecast]:
    filters = [("city", "==", city)]
    if checkpoint_min is not None:
        filters.append(("elapsed_min", "==", checkpoint_min))
    if trip_id is not None:
        filters.append(("trip_id", "==", trip_id))
    selected = pd.read_parquet(root / ISSUED_PATH, filters=filters)
    if selected.empty:
        return []
    keys = pd.MultiIndex.from_frame(selected[["trip_id", "elapsed_min"]])
    if not keys.is_unique:
        raise ValueError("Duplicate issued forecast identities")
    with np.load(root / ATOMS_PATH, allow_pickle=False) as atoms:
        atom_keys = pd.MultiIndex.from_arrays([atoms["trip_id"], atoms["checkpoint"]])
        indices = atom_keys.get_indexer(keys)
        if (indices < 0).any():
            raise ValueError("Evidence forecast/atom identities do not agree")
        # Decompress each array once per request.
        times = atoms["times"][indices]
        masses = atoms["probabilities"][indices]

    forecasts = []
    for row, time_atoms, probability_masses in zip(selected.itertuples(), times, masses, strict=True):
        version = f"{MODEL_VERSION}-checkpoint{row.elapsed_min}"
        forecasts.append(IssuedForecast(
            trip_id=row.trip_id, city=row.city, checkpoint_min=row.elapsed_min,
            issued_at_utc=row.prediction_utc.to_pydatetime(), model_version=MODEL_VERSION,
            version=version, calibration_version=source_calibration_version(row.elapsed_min),
            distribution=ArrivalDistribution(tuple(map(float, time_atoms)), tuple(map(float, probability_masses))),
            median_min=float(row.eta_min), interval_low_min=float(row.low),
            interval_high_min=float(row.high), calibrated_probability=float(row.prob),
        ))
    return forecasts
