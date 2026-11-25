"""Re-run the frozen prefix model on CPU to show what it attends to and how its inputs move the probability.

    python -m taxi_arrival.lab_db build --inference

Nothing is trained or refitted. Every state is reissued through the pinned weights, normaliser and
source calibrator, and the fresh atoms are checked against the stored release before anything is kept.
Two exploratory records are then stored next to the pinned forecasts:

* ``attention``: the encoder's attention from the last observed minute row (the one the head reads)
  to every observed row, per head. Attention shows where the encoder pooled information. It is not
  a causal attribution.
* ``whatif``: the same state re-scored with one input group changed. Weather scenarios use values
  seen in that city's own issue hours, so nothing is extrapolated; "typical" scenarios set one
  context group to its source-training average. Each row is compared with the fresh observed run.
"""
import json
import time

import numpy as np
import pandas as pd

from .city_data import CITIES, WEATHER_FIELDS, load_weather, portable_context
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN, EXPLORATORY_MINUTES
from .features import prefix_tokens


ATOM_TOLERANCE_MIN = 2e-4  # the same tolerance the classroom build uses for reissued atoms
HEADS = 4
GROUPS = {
    "route": ("remaining_straight_km", "origin_goal_km", "progress_km", "heading_to_goal"),
    "motion": ("prefix_speed_kmh", "speed_last_kmh", "speed_variation_kmh", "stop_fraction", "observation_age_s"),
    "clock": ("hour_sin", "hour_cos", "weekday_sin", "weekday_cos"),
    "weather": WEATHER_FIELDS,
}
GROUP_LABELS = {"route": "Distance and heading to goal", "motion": "Speed and stops so far",
                "clock": "Time of day and weekday", "weather": "All weather"}
MIN_WET_STATES = 20

SCHEMA = f"""
-- Exploratory CPU reissues of the frozen model. Empty unless the build ran with --inference.
CREATE TABLE attention(
    jid INTEGER NOT NULL, checkpoint_min INTEGER NOT NULL, row INTEGER NOT NULL,
    {", ".join(f"h{head} REAL NOT NULL" for head in range(HEADS))},
    PRIMARY KEY(jid, checkpoint_min, row)) WITHOUT ROWID;
CREATE TABLE whatif_scenarios(
    city TEXT NOT NULL, scenario TEXT NOT NULL, kind TEXT NOT NULL, label TEXT NOT NULL,
    temperature_2m REAL, precipitation REAL, wind_speed_10m REAL, PRIMARY KEY(city, scenario));
CREATE TABLE whatif(
    jid INTEGER NOT NULL, checkpoint_min INTEGER NOT NULL, scenario TEXT NOT NULL,
    median_min REAL NOT NULL, raw_probability REAL NOT NULL, calibrated_probability REAL NOT NULL,
    PRIMARY KEY(jid, checkpoint_min, scenario)) WITHOUT ROWID;
-- Exploratory forecasts at the whole minutes between checkpoints. Never issued; no calibrator was fitted there,
-- so calibrated_probability passes the raw chance through the previous checkpoint's calibrator (calibrator_min).
CREATE TABLE minute_runs(
    jid INTEGER NOT NULL, minute INTEGER NOT NULL, calibrator_min INTEGER NOT NULL, median_min REAL NOT NULL,
    raw_probability REAL NOT NULL, calibrated_probability REAL NOT NULL, atoms TEXT NOT NULL,
    PRIMARY KEY(jid, minute)) WITHOUT ROWID;
-- How every minute's chance scored against the recorded outcome, checkpoints and exploratory minutes alike.
CREATE TABLE minute_scores(
    city TEXT NOT NULL, minute INTEGER NOT NULL, kind TEXT NOT NULL, states INTEGER NOT NULL,
    brier REAL NOT NULL, brier_raw REAL NOT NULL, selected INTEGER NOT NULL, promised REAL, observed REAL,
    PRIMARY KEY(city, minute)) WITHOUT ROWID;
"""


def weather_scenarios(observed):
    """Single-factor weather scenarios from one city's observed issue-hour weather.

    ``observed`` holds the weather at every state's issue hour. Values are percentiles of that
    record, so a scenario never leaves the range the city actually saw.
    """
    temperature, rain, wind = (observed[field].dropna() for field in WEATHER_FIELDS)
    scenarios = [("dry_calm", "Dry and calm", {"precipitation": 0.0, "wind_speed_10m": float(wind.quantile(.1))})]
    wet = rain[rain > 0]
    if len(wet) >= MIN_WET_STATES:
        scenarios.append(("heavy_rain", "Wettest hour for this city", {"precipitation": float(wet.quantile(.95))}))
    scenarios += [
        ("strong_wind", "Windiest hour for this city", {"wind_speed_10m": float(wind.quantile(.95))}),
        ("cold", "Coldest hour for this city", {"temperature_2m": float(temperature.quantile(.05))}),
        ("hot", "Warmest hour for this city", {"temperature_2m": float(temperature.quantile(.95))}),
    ]
    return scenarios


def attention_from_last(model, tokens, mask):
    """Per-head attention from each sequence's last observed row, from the final encoder layer.

    ``tokens`` and ``mask`` are the normalised float tensor and boolean validity mask the model reads.
    Returns an array of shape (batch, heads, 9) whose valid entries sum to one per head.
    """
    import torch

    hidden = model.token_projection(tokens) + model.positions
    weights = None
    for layer in model.temporal_encoder.layers:
        source = layer.norm1(hidden) if layer.norm_first else hidden
        _, weights = layer.self_attn(source, source, source, key_padding_mask=~mask,
                                     need_weights=True, average_attn_weights=False)
        hidden = layer(hidden, src_key_padding_mask=~mask)
    last = mask.sum(1) - 1
    return weights[torch.arange(len(tokens)), :, last, :].numpy()


def normalised_tokens(predictor, sequences, valid):
    tokens = predictor.normalization["tokens"].transform(sequences.reshape(-1, 6))
    tokens = np.clip(tokens.astype(np.float32).reshape(-1, 9, 6), -10, 10)
    tokens[~valid] = 0
    return tokens


def _paired_tracks(connection):
    journeys = pd.DataFrame(connection.execute(
        "SELECT jid, city, start_utc, goal_x, goal_y FROM journeys WHERE paired=1 ORDER BY jid").fetchall(),
        columns=["jid", "city", "start_utc", "goal_x", "goal_y"]).set_index("jid")
    fixes = np.asarray(connection.execute(
        "SELECT f.jid, f.elapsed_s, f.x, f.y FROM prefix_fixes f JOIN journeys j USING(jid) "
        "WHERE j.paired=1 ORDER BY f.jid, f.seq").fetchall(), dtype=float)
    starts_at = np.flatnonzero(np.r_[True, np.diff(fixes[:, 0]) != 0])
    bounds = {int(fixes[lo, 0]): (lo, hi) for lo, hi in zip(starts_at, np.r_[starts_at[1:], len(fixes)])}
    return journeys, fixes, bounds


def fill_minute_runs(root, connection, predictor, *, log=print, batch_size=1024, threshold=0.8):
    """Re-run the frozen model at the whole minutes between checkpoints, then score every minute against outcomes.

    The minutes 4, 6 and 7 were never trained, validated or calibrated as forecast points. They are stored as
    exploratory runs, and their scores sit beside the checkpoints' so a viewer can judge them.
    """
    from .contracts import THRESHOLD_TOLERANCE

    journeys, fixes, bounds = _paired_tracks(connection)
    masses = np.asarray(predictor.masses, dtype=float)
    median_at = int(np.searchsorted(predictor.quantiles, .5))
    report = {"minutes": [m for m in EXPLORATORY_MINUTES if m not in CHECKPOINTS], "runs": 0, "skipped": {},
              "masses": masses.tolist()}
    for city in CITIES:
        weather = load_weather(root, city)
        ids = journeys.index[journeys.city == city].to_numpy()
        for minute in report["minutes"]:
            calibrator_min = max(m for m in CHECKPOINTS if m < minute)
            calibrator = predictor.calibrators[("Prefix transformer", predictor.seed, calibrator_min)][1]
            kept, sequences, valid, contexts, skipped = [], [], [], [], 0
            for jid in ids:
                lo, hi = bounds[int(jid)]
                rows = fixes[lo:hi]
                rows = rows[rows[:, 1] <= minute * 60]
                journey = journeys.loc[jid]
                goal = np.array([journey.goal_x, journey.goal_y])
                try:
                    tokens, mask = prefix_tokens(rows[:, 1], rows[:, 2:], goal, minute, exploratory=True)
                    context = portable_context(city, pd.Timestamp(journey.start_utc), rows[:, 1], rows[:, 2:], goal,
                                               minute, weather, exploratory=True)
                except ValueError:
                    skipped += 1  # too little GPS support at this minute, or an ambiguous weather hour
                    continue
                kept.append(int(jid)); sequences.append(tokens); valid.append(mask); contexts.append(context)
            report["skipped"][f"{city}:{minute}"] = skipped
            if not kept:
                continue
            atoms = predictor.predict_atoms(minute, np.asarray(sequences), np.asarray(valid), pd.DataFrame(contexts),
                                            batch_size=batch_size, exploratory=True)
            raw = ((atoms <= DEADLINE_AFTER_START_MIN - minute) * masses).sum(axis=1)
            calibrated = calibrator.predict(raw)
            connection.executemany("INSERT INTO minute_runs VALUES(?,?,?,?,?,?,?)", [
                (jid, minute, calibrator_min, float(row[median_at]), float(r), float(p),
                 json.dumps([round(float(t), 5) for t in row]))
                for jid, row, r, p in zip(kept, atoms, raw, calibrated, strict=True)])
            report["runs"] += len(kept)
            log(f"{city} minute {minute}: {len(kept)} exploratory runs, {skipped} skipped")
    cutoff = threshold - THRESHOLD_TOLERANCE
    scores = []
    for city in CITIES:
        for minute in EXPLORATORY_MINUTES:
            if minute in CHECKPOINTS:
                rows = connection.execute("""
                    SELECT f.calibrated_probability, f.raw_probability, o.arrived_by_deadline FROM forecasts f
                    JOIN journeys j USING(jid) JOIN outcomes o USING(jid) WHERE j.city=? AND f.checkpoint_min=?""",
                    (city, minute)).fetchall()
            else:
                rows = connection.execute("""
                    SELECT m.calibrated_probability, m.raw_probability, o.arrived_by_deadline FROM minute_runs m
                    JOIN journeys j USING(jid) JOIN outcomes o USING(jid) WHERE j.city=? AND m.minute=?""",
                    (city, minute)).fetchall()
            if not rows:
                continue
            p, r, y = (np.asarray(column, dtype=float) for column in zip(*rows))
            chosen = p >= cutoff
            scores.append((city, minute, "checkpoint" if minute in CHECKPOINTS else "exploratory", len(p),
                           float(((p - y) ** 2).mean()), float(((r - y) ** 2).mean()), int(chosen.sum()),
                           float(p[chosen].mean()) if chosen.any() else None,
                           float(y[chosen].mean()) if chosen.any() else None))
    connection.executemany("INSERT INTO minute_scores VALUES(?,?,?,?,?,?,?,?,?)", scores)
    report["scores"] = len(scores)
    return report


def fill_inference(root, connection, predictor, *, strict=True, log=print, batch_size=1024):
    """Reissue every stored state, store attention and what-if rows, and return a report."""
    import torch

    started = time.perf_counter()
    features = list(predictor.context_features)
    averages = pd.Series(predictor.normalization["context"].inverse_transform(np.zeros((1, len(features))))[0],
                         index=features)
    masses = np.asarray(predictor.masses, dtype=float)
    journeys, fixes, bounds = _paired_tracks(connection)
    report = {"states": 0, "max_atom_difference_min": 0.0, "calibrated_mismatches": 0,
              "max_calibrated_difference": 0.0, "scenarios": {}, "torch": torch.__version__}
    for city in CITIES:
        weather = load_weather(root, city)
        observed = pd.DataFrame(connection.execute(
            f"SELECT {', '.join(WEATHER_FIELDS)} FROM weather_obs w JOIN journeys j USING(jid) WHERE j.city=?",
            (city,)).fetchall(), columns=list(WEATHER_FIELDS))
        scenarios = weather_scenarios(observed)
        connection.executemany("INSERT INTO whatif_scenarios VALUES(?,?,?,?,?,?,?)", [
            (city, name, "weather", label, *(values.get(field) for field in WEATHER_FIELDS))
            for name, label, values in scenarios] + [
            (city, "typical_" + group, "typical", GROUP_LABELS[group] + " at training average",
             *((float(averages[f]) if group == "weather" else None) for f in WEATHER_FIELDS))
            for group in GROUPS])
        report["scenarios"][city] = [name for name, _, _ in scenarios] + ["typical_" + g for g in GROUPS]
        ids = journeys.index[journeys.city == city]
        for minute in CHECKPOINTS:
            stored = connection.execute("""
                SELECT f.jid, f.remaining_deadline_min, f.calibrated_probability FROM forecasts f
                JOIN journeys j USING(jid) WHERE j.city=? AND f.checkpoint_min=? ORDER BY f.jid""",
                (city, minute)).fetchall()
            if not stored:
                continue
            jids = np.array([row[0] for row in stored])
            remaining = np.array([row[1] for row in stored], dtype=float)
            stored_probability = np.array([row[2] for row in stored], dtype=float)
            if not np.isin(jids, ids).all():
                raise ValueError(f"{city} forecasts point at journeys outside the city")
            stored_atoms = np.asarray(connection.execute("""
                SELECT a.remaining_min FROM atoms a JOIN journeys j USING(jid)
                WHERE j.city=? AND a.checkpoint_min=? ORDER BY a.jid, a.k""", (city, minute)).fetchall(),
                dtype=float).reshape(len(jids), -1)
            sequences = np.empty((len(jids), 9, 6), dtype=float)
            valid = np.empty((len(jids), 9), dtype=bool)
            contexts = []
            for index, jid in enumerate(jids):
                lo, hi = bounds[int(jid)]
                rows = fixes[lo:hi]
                rows = rows[rows[:, 1] <= minute * 60]
                journey = journeys.loc[jid]
                goal = np.array([journey.goal_x, journey.goal_y])
                sequences[index], valid[index] = prefix_tokens(rows[:, 1], rows[:, 2:], goal, minute)
                contexts.append(portable_context(city, pd.Timestamp(journey.start_utc), rows[:, 1], rows[:, 2:],
                                                 goal, minute, weather))
            context = pd.DataFrame(contexts)
            calibrator = predictor.calibrators[("Prefix transformer", predictor.seed, minute)][1]

            def score(frame):
                atoms = predictor.predict_atoms(minute, sequences, valid, frame, batch_size=batch_size)
                raw = ((atoms <= remaining[:, None]) * masses).sum(axis=1)
                median = atoms[:, np.searchsorted(predictor.quantiles, .5)]
                return atoms, raw, calibrator.predict(raw), median

            atoms, raw, calibrated, median = score(context)
            difference = float(np.abs(atoms - stored_atoms).max())
            mismatch = np.abs(calibrated - stored_probability)
            report["max_atom_difference_min"] = max(report["max_atom_difference_min"], difference)
            report["max_calibrated_difference"] = max(report["max_calibrated_difference"], float(mismatch.max()))
            report["calibrated_mismatches"] += int((mismatch > 1e-9).sum())
            if strict and difference > ATOM_TOLERANCE_MIN:
                raise ValueError(f"Fresh {city} minute-{minute} atoms differ from the release by {difference:.2e} min")
            rows = [(int(j), minute, "observed", float(m), float(r), float(p))
                    for j, m, r, p in zip(jids, median, raw, calibrated, strict=True)]
            for name, _, values in scenarios:
                changed = context.assign(**values)
                _, r2, p2, m2 = score(changed)
                rows.extend((int(j), minute, name, float(m), float(r), float(p))
                            for j, m, r, p in zip(jids, m2, r2, p2, strict=True))
            for group, columns in GROUPS.items():
                changed = context.assign(**{column: averages[column] for column in columns})
                _, r2, p2, m2 = score(changed)
                rows.extend((int(j), minute, "typical_" + group, float(m), float(r), float(p))
                            for j, m, r, p in zip(jids, m2, r2, p2, strict=True))
            connection.executemany("INSERT INTO whatif VALUES(?,?,?,?,?,?)", rows)

            tokens = normalised_tokens(predictor, sequences, valid)
            attention_rows = []
            with torch.inference_mode():
                for start in range(0, len(jids), batch_size):
                    part = slice(start, start + batch_size)
                    weights = attention_from_last(predictor.model, torch.from_numpy(tokens[part]),
                                                  torch.from_numpy(valid[part]))
                    if weights.shape[1] != HEADS:
                        raise ValueError(f"Expected {HEADS} attention heads, found {weights.shape[1]}")
                    for jid, head_rows, mask in zip(jids[part], weights, valid[part], strict=True):
                        attention_rows.extend((int(jid), minute, int(r), *map(float, head_rows[:, r]))
                                              for r in np.flatnonzero(mask))
            connection.executemany(f"INSERT INTO attention VALUES({','.join('?' * (3 + HEADS))})", attention_rows)
            report["states"] += len(jids)
            log(f"{city} minute {minute}: {len(jids)} states reissued, max atom difference {difference:.1e} min")
    report["minute_runs"] = fill_minute_runs(root, connection, predictor, log=log, batch_size=batch_size)
    report["seconds"] = round(time.perf_counter() - started, 1)
    report["deadline_after_start_min"] = DEADLINE_AFTER_START_MIN
    return report


def load_predictor(root):
    import torch

    from .frozen_model import FrozenPrefixPredictor

    torch.set_num_threads(4)
    return FrozenPrefixPredictor(root)
