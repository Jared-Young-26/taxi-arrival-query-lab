"""Paired historical scoring for the fixed arrival event."""
import numpy as np
import pandas as pd

from ..contracts import DEADLINE_AFTER_START_MIN, DEFAULT_MINIMUM_PROBABILITY, THRESHOLD_TOLERANCE


ADDITIVE = ["journeys", "absolute_error", "crps", "covered", "interval_width", "brier",
            "selected", "selected_promise", "selected_arrival"]
MEASURES = ["mae_min", "crps_min", "coverage_80", "width_min", "brier", "selected_share",
            "mean_promise", "observed_success", "promise_gap"]


def score_rows(issued, duration_min):
    """Join outcomes after issuance and compute additive score components."""
    duration = duration_min.loc[issued.trip_id].to_numpy()
    actual = duration - issued.checkpoint_min.to_numpy()
    if not np.isfinite(actual).all() or (actual < 0).any():
        raise ValueError("Invalid remaining time in the scoring cohort")
    event = duration <= DEADLINE_AFTER_START_MIN
    atoms = np.stack(issued.time_atoms_min)
    masses = np.stack(issued.atom_masses)
    probability = issued.calibrated_probability.to_numpy()
    selected = probability >= DEFAULT_MINIMUM_PROBABILITY - THRESHOLD_TOLERANCE
    pair_distance = np.abs(atoms[:, :, None] - atoms[:, None, :])
    crps = (masses * np.abs(atoms - actual[:, None])).sum(axis=1)
    crps -= 0.5 * (pair_distance * masses[:, :, None] * masses[:, None, :]).sum(axis=(1, 2))
    return issued[["trip_id", "local_start_day", "checkpoint_min", "method"]].assign(
        long_trip=duration >= 23, journeys=1, absolute_error=np.abs(issued.median_min - actual),
        crps=crps, covered=(actual >= issued.interval_low_min) & (actual <= issued.interval_high_min),
        interval_width=issued.interval_high_min - issued.interval_low_min, brier=(probability - event) ** 2,
        selected=selected, selected_promise=selected * probability, selected_arrival=selected & event,
    )


def rates(totals):
    n, absolute_error, crps, covered, width, brier, selected, promise, arrival = totals.T
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.column_stack([
            absolute_error / n, crps / n, covered / n, width / n, brier / n, selected / n,
            promise / selected, arrival / selected, (promise - arrival) / selected,
        ])


def summarize(scores):
    groups = ["method", "checkpoint_min"]
    parts = []
    for name, rows in (("all", scores), ("long", scores.loc[scores.long_trip])):
        totals = rows.groupby(groups)[ADDITIVE].sum().reindex(
            pd.MultiIndex.from_frame(scores[groups].drop_duplicates()), fill_value=0,
        )
        values = pd.DataFrame(rates(totals.to_numpy(float)), index=totals.index, columns=MEASURES)
        parts.append(values.assign(cohort=name, journeys=totals.journeys, selected=totals.selected).reset_index())
    return pd.concat(parts, ignore_index=True)


def paired_day_audit(scores, source, intervention, seed):
    """Resample the same local days for both methods and recompute ratios."""
    primary = scores.loc[scores.checkpoint_min.eq(8) & scores.method.isin([source, intervention])]
    days = sorted(primary.local_start_day.unique())
    draws = np.random.default_rng(seed).integers(len(days), size=(2000, len(days)))
    comparisons, intervals = [], []
    for name, rows in (("all", primary), ("long", primary.loc[primary.long_trip])):
        by_day = rows.groupby(["method", "local_start_day"])[ADDITIVE].sum()
        day_totals = [by_day.reindex(pd.MultiIndex.from_product([[method], days]), fill_value=0).to_numpy(float)
                      for method in (source, intervention)]
        base, changed = day_totals
        if not np.array_equal(base[:, 0], changed[:, 0]):
            raise ValueError("Case counts differ between paired methods")
        ratios = rates(changed) - rates(base)
        comparisons.append(pd.DataFrame(ratios, columns=MEASURES).assign(
            cohort=name, local_start_day=days, journeys=base[:, 0].astype(int),
        ))
        boot = rates(changed[draws].sum(axis=1)) - rates(base[draws].sum(axis=1))
        observed = (rates(changed.sum(axis=0, keepdims=True)) - rates(base.sum(axis=0, keepdims=True)))[0]
        for metric, estimate, sampled in zip(MEASURES, observed, boot.T, strict=True):
            valid = sampled[np.isfinite(sampled)]
            low, high = np.quantile(valid, [0.025, 0.975]) if len(valid) else (None, None)
            intervals.append({"cohort": name, "metric": metric, "difference": estimate,
                              "lower": low, "upper": high, "local_days": len(days),
                              "valid_resamples": len(valid)})
    return pd.concat(comparisons, ignore_index=True), pd.DataFrame(intervals)
