"""Pinned Xi'an cohort selection and observed-prefix inputs for protocol v1."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from ..baseline import XIAN_CONTEXT_PATH, XIAN_JOURNEY_PATH
from ..contracts import CHECKPOINTS
from ..features import prefix_tokens


LOCAL_ZONE = "Asia/Shanghai"
SEED = 63810
FIT_LIMIT = 1200
CALIBRATION_LIMIT = 800
KEY = ["trip_id", "elapsed_min"]


def choose_ids(ids, limit):
    def rank(trip_id):
        return hashlib.blake2b(f"{SEED}:{trip_id}".encode(), digest_size=8).hexdigest(), trip_id

    if len(ids) < limit:
        raise ValueError(f"Need {limit} eligible journeys, found {len(ids)}")
    return sorted(ids, key=rank)[:limit]


def select_cohorts(root: Path, portable):
    """Read earlier outcomes for completion eligibility, with test outcomes excluded."""
    contexts = pd.read_parquet(
        root / XIAN_CONTEXT_PATH,
        columns=[*KEY, "split", "prediction_utc", "max_observation_s", *portable],
    )
    if (contexts.duplicated(KEY).any() or not contexts.elapsed_min.isin(CHECKPOINTS).all()
            or not contexts.max_observation_s.between(0, contexts.elapsed_min * 60).all()):
        raise ValueError("Invalid or duplicated checkpoint context")
    role_counts = contexts.groupby("trip_id")["split"].nunique()
    if not role_counts.eq(1).all():
        raise ValueError("Checkpoint split differs within a journey")
    counts = contexts.groupby("trip_id").size()
    paired = contexts[contexts.trip_id.isin(counts[counts.eq(len(CHECKPOINTS))].index)]
    journeys = pd.read_parquet(
        root / XIAN_JOURNEY_PATH, columns=["trip_id", "start_utc", "split"],
    ).set_index("trip_id")
    if not journeys.index.is_unique:
        raise ValueError("Duplicate qualified journey IDs")
    context_starts = journeys.loc[paired.trip_id, "start_utc"].reset_index(drop=True)
    context_splits = journeys.loc[paired.trip_id, "split"].reset_index(drop=True)
    expected_issue = context_starts + pd.to_timedelta(paired.elapsed_min.reset_index(drop=True), unit="min")
    if (not expected_issue.eq(paired.prediction_utc.reset_index(drop=True)).all()
            or not context_splits.eq(paired.split.reset_index(drop=True)).all()):
        raise ValueError("Checkpoint identity disagrees with its journey")

    earlier = pd.read_parquet(
        root / XIAN_JOURNEY_PATH, columns=["trip_id", "start_utc", "split", "duration_min"],
        filters=[("split", "in", ["train", "calibration"])],
    ).set_index("trip_id")
    earlier = earlier.loc[earlier.index.intersection(counts[counts.eq(len(CHECKPOINTS))].index)]
    local_start = earlier.start_utc.dt.tz_convert(LOCAL_ZONE)
    completion = local_start + pd.to_timedelta(earlier.duration_min, unit="min")
    calibration_start = pd.Timestamp("2018-10-09", tz=LOCAL_ZONE)
    test_start = pd.Timestamp("2018-10-12", tz=LOCAL_ZONE)
    test_end = pd.Timestamp("2018-10-16", tz=LOCAL_ZONE)
    fit_pool = earlier.index[earlier.split.eq("train") & completion.lt(calibration_start)]
    cal_pool = earlier.index[
        earlier.split.eq("calibration") & local_start.ge(calibration_start) & completion.lt(test_start)
    ]
    test_ids = sorted(paired.loc[paired.split.eq("test"), "trip_id"].unique())
    test_dates = journeys.loc[test_ids, "start_utc"].dt.tz_convert(LOCAL_ZONE)
    if not test_ids or not (test_dates.ge(test_start) & test_dates.lt(test_end)).all():
        raise ValueError("Evaluation journeys fall outside the pinned local dates")
    ids = {
        "fitting": choose_ids(fit_pool, FIT_LIMIT),
        "calibration": choose_ids(cal_pool, CALIBRATION_LIMIT),
        "evaluation": test_ids,
    }
    if len(set().union(*ids.values())) != sum(map(len, ids.values())):
        raise ValueError("Journey roles overlap")
    counts = {"fitting": len(fit_pool), "calibration": len(cal_pool), "evaluation": len(test_ids)}
    return ids, counts, paired, earlier.duration_min


def prepare_local_inputs(root: Path, ids, contexts):
    """Build model inputs with the supplied endpoint separate from GPS movement."""
    trajectories = pd.read_parquet(
        root / XIAN_JOURNEY_PATH, columns=["trip_id", "times", "x", "y"],
        filters=[("trip_id", "in", ids)],
    ).set_index("trip_id")
    if not trajectories.index.is_unique or set(trajectories.index) != set(ids):
        raise ValueError("A selected trajectory is missing or duplicated")
    paths = {key: (row.times, np.column_stack([row.x, row.y]))
             for key, row in trajectories.iterrows()}
    for checkpoint in CHECKPOINTS:
        rows = contexts.loc[contexts.elapsed_min.eq(checkpoint)].set_index("trip_id").loc[ids]
        vectors, masks = [], []
        for trip_id in ids:
            times, xy = paths[trip_id]
            observed = times <= checkpoint * 60
            try:
                tokens, valid = prefix_tokens(times[observed], xy[observed], xy[-1], checkpoint)
            except ValueError as exc:
                raise ValueError(f"Missing eligible prefix for {trip_id} at minute {checkpoint}") from exc
            vectors.append(tokens)
            masks.append(valid)
        yield checkpoint, rows, np.stack(vectors), np.stack(masks)
