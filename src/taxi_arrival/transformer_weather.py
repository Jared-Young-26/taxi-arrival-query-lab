"""Retrain matched weather-on and weather-off prefix transformers."""
import argparse
from dataclasses import dataclass
from datetime import timedelta
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.preprocessing import StandardScaler
import torch

from .baseline import ISSUED_PATH
from .calibration.metrics import score_rows, summarize
from .city_data import CITIES, WEATHER_FIELDS, load_journeys, load_weather, portable_context
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN
from .features import prefix_tokens
from .frozen_model import PrefixArrivalTransformer


@dataclass
class Cohort:
    tokens: np.ndarray
    mask: np.ndarray
    context: np.ndarray
    rows: pd.DataFrame

    @classmethod
    def combine(cls, parts):
        return cls(*(np.concatenate([getattr(part, name) for part in parts])
                     for name in ("tokens", "mask", "context")),
                   pd.concat([part.rows for part in parts], ignore_index=True))


def prepare_city(root, city, portable, expected_test):
    paths = load_journeys(root, city, columns=["times", "x", "y", "start_utc", "start_local", "split"])
    durations = pd.read_parquet(root / CITIES[city].journey_path, columns=["trip_id", "duration_min"],
                                filters=[("split", "in", ["train", "calibration"])]).set_index("trip_id").duration_min
    weather = load_weather(root, city)
    cutoffs = paths.groupby("split").start_utc.min()
    summary, cohorts = {}, {}
    for role, cap in (("train", 2000), ("calibration", 1500), ("test", len(expected_test))):
        pool = paths.loc[paths.split.eq(role)]
        if role != "test":
            finish = pool.start_utc + pd.to_timedelta(pool.trip_id.map(durations), unit="min")
            pool = pool.loc[finish.lt(cutoffs["calibration" if role == "train" else "test"])]
        else:
            pool = pool.loc[pool.trip_id.isin(expected_test)]
        ranks = pool.trip_id.map(lambda value: hashlib.blake2b(value.encode(), digest_size=8).hexdigest())
        pool = pool.loc[ranks.sort_values().index]
        tokens, masks, contexts, metadata = [], [], [], []
        rejected = {}
        for trip in pool.itertuples():
            if len(metadata) == cap * len(CHECKPOINTS):
                break
            xy = np.column_stack((trip.x, trip.y))
            trial = []
            try:
                for point in CHECKPOINTS:
                    past = trip.times <= point * 60
                    values, valid = prefix_tokens(trip.times[past], xy[past], xy[-1], point)
                    available = portable_context(city, trip.start_utc, trip.times[past], xy[past], xy[-1], point, weather)
                    trial.append((point, values, valid, [available[key] for key in portable]))
            except ValueError as error:
                reason = str(error).split(" at ")[0]
                rejected[reason] = rejected.get(reason, 0) + 1
                continue
            for point, values, valid, context in trial:
                tokens.append(values)
                masks.append(valid)
                contexts.append(context)
                metadata.append((trip.trip_id, city, trip.start_local.date().isoformat(), point,
                                 trip.start_utc + timedelta(minutes=point)))
        rows = pd.DataFrame(metadata, columns=["trip_id", "city", "local_start_day", "checkpoint_min", "issued_at_utc"])
        if rows.empty or (role == "test" and set(rows.trip_id) != expected_test):
            raise ValueError(f"{city} {role}: could not reconstruct required paired journeys: {rejected}")
        summary[role] = {"journeys": rows.trip_id.nunique(), "rejected_while_sampling": rejected,
                         "first_day": rows.local_start_day.min(), "last_day": rows.local_start_day.max(),
                         "ids_sha256": hashlib.sha256("\n".join(sorted(set(rows.trip_id))).encode()).hexdigest()}
        if role != "test":
            rows = rows.assign(duration_min=durations.loc[rows.trip_id].to_numpy())
        cohorts[role] = Cohort(np.stack(tokens), np.stack(masks), np.asarray(contexts), rows)
    return cohorts, summary


def tensors(cohort, columns, token_scaler, context_scaler):
    tokens = token_scaler.transform(cohort.tokens.reshape(-1, 6)).reshape(cohort.tokens.shape)
    tokens[~cohort.mask] = 0
    context = context_scaler.transform(cohort.context[:, columns])
    return (torch.from_numpy(np.clip(tokens, -10, 10).astype(np.float32)), torch.from_numpy(cohort.mask),
            torch.from_numpy(np.clip(context, -10, 10).astype(np.float32)))


def train_predict(train, calibration, test, config, quantiles, columns, seed):
    token_scaler = StandardScaler().fit(train.tokens[train.mask])
    context_scaler = StandardScaler().fit(train.context[:, columns])
    inputs = tensors(train, columns, token_scaler, context_scaler)
    duration = (train.rows.duration_min - train.rows.checkpoint_min).to_numpy()
    target = torch.tensor(duration / 57, dtype=torch.float32)
    counts = train.rows.city.value_counts()
    weight = torch.tensor(1 / train.rows.city.map(counts).to_numpy(), dtype=torch.float32)
    weight /= weight.mean()
    quantile = torch.tensor(quantiles, dtype=torch.float32)
    torch.manual_seed(seed)
    batches = torch.Generator().manual_seed(seed)
    full = PrefixArrivalTransformer(config, train.context.shape[1], len(quantiles))
    if len(columns) == train.context.shape[1]:
        model = full
    else:
        model = PrefixArrivalTransformer(config, len(columns), len(quantiles))
        weights = full.state_dict()
        weights["context_projection.0.weight"] = weights["context_projection.0.weight"][:, columns]
        model.load_state_dict(weights)
    torch.manual_seed(seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["learning_rate"], weight_decay=config["weight_decay"])
    batch_size = config["batch_size"]
    for _ in range(6):
        for index in torch.randperm(len(target), generator=batches).split(batch_size):
            error = target[index, None] - model(*(feature[index] for feature in inputs))
            loss = (torch.maximum(quantile * error, (quantile - 1) * error).mean(1) * weight[index]).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), config["gradient_clip"])
            optimizer.step()

    model.eval()
    results = []
    with torch.inference_mode():
        for pool in (calibration, test):
            batches = zip(*(feature.split(batch_size) for feature in tensors(pool, columns, token_scaler, context_scaler)),
                          strict=True)
            raw = torch.cat([model(*batch) for batch in batches]).numpy() * 57
            results.append(np.sort(np.clip(raw, 0, (60 - pool.rows.checkpoint_min.to_numpy())[:, None]), axis=1))
    return results


def issue(calibration, test, atoms_cal, atoms_test, masses, method):
    low, median, high = np.searchsorted(masses.cumsum(), [0.1, 0.5, 0.9])
    pieces = []
    for point in CHECKPOINTS:
        cal = calibration.rows.checkpoint_min.eq(point)
        heldout = test.rows.checkpoint_min.eq(point)
        duration = calibration.rows.loc[cal, "duration_min"].to_numpy()
        cal_atoms = atoms_cal[cal]
        actual = duration - point
        score = np.maximum(np.maximum(cal_atoms[:, low] - actual, actual - cal_atoms[:, high]), 0)
        rank = min(len(score), int(np.ceil((len(score) + 1) * .8)))
        expansion = np.partition(score, rank - 1)[rank - 1]
        cutoff = DEADLINE_AFTER_START_MIN - point
        isotonic = IsotonicRegression(out_of_bounds="clip").fit((masses * (cal_atoms <= cutoff)).sum(1),
                                                                duration <= DEADLINE_AFTER_START_MIN)
        atoms = atoms_test[heldout]
        pieces.append(test.rows.loc[heldout].assign(
            method=method, time_atoms_min=list(atoms), atom_masses=[masses] * len(atoms), median_min=atoms[:, median],
            interval_low_min=np.maximum(0, atoms[:, low] - expansion),
            interval_high_min=np.minimum(60 - point, atoms[:, high] + expansion),
            calibrated_probability=isotonic.predict((masses * (atoms <= cutoff)).sum(1)),
        ))
    return pd.concat(pieces, ignore_index=True)


def run(root, output):
    output.mkdir(parents=True, exist_ok=False)
    protocol = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
    config = json.loads((root / "attention_protocol.json").read_text(encoding="utf-8"))
    portable = [*protocol["portable_features"], "elapsed_min"]
    quantiles = np.asarray(protocol["quantile_levels"])
    masses = np.diff(np.r_[0, (quantiles[:-1] + quantiles[1:]) / 2, 1])
    torch.set_num_threads(config["torch_cpu_threads"])
    torch.use_deterministic_algorithms(True)
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    evidence = {item["path"]: item["sha256"] for bundle in manifest["bundles"]
                if bundle["group"] == "evidence" for item in bundle["files"]}
    assets = [ISSUED_PATH, *(city.journey_path for city in CITIES.values()),
              *(Path("data/raw") / (city.stem + "_weather.json") for city in CITIES.values())]
    hashes = {}
    for asset in assets:
        with (root / asset).open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != evidence.get(asset.as_posix()):
            raise ValueError(f"Input does not match the pinned evidence release: {asset}")
        hashes[asset.as_posix()] = checksum
    issued = pd.read_parquet(root / ISSUED_PATH, columns=["city", "trip_id"])
    cities, summaries = {}, {}
    for city in CITIES:
        cities[city], summaries[city] = prepare_city(root, city, portable, set(issued.loc[issued.city.eq(city), "trip_id"]))
        print(city, {role: row["journeys"] for role, row in summaries[city].items()}, flush=True)
    (output / "cohorts.json").write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")
    metrics = []
    for city, cohorts in cities.items():
        source = [pool for other, pool in cities.items() if other != city]
        train = Cohort.combine([pool["train"] for pool in source])
        calibration = Cohort.combine([pool["calibration"] for pool in source])
        test = cohorts["test"]
        forecasts = []
        for seed in (63810, 63811):
            for label, columns in (("weather_on", list(range(len(portable)))),
                                   ("weather_off", [i for i, name in enumerate(portable) if name not in WEATHER_FIELDS])):
                atoms = train_predict(train, calibration, test, config, quantiles, columns, seed)
                forecasts.append(issue(calibration, test, *atoms, masses, label).assign(seed=seed))
                print(f"{city} {seed} {label}: issued {len(test.rows):,} forecasts", flush=True)
        frozen = pd.concat(forecasts, ignore_index=True)
        # Persist forecasts before reading labels for this held-out fold.
        frozen.to_parquet(output / (CITIES[city].stem + "-issued.parquet"), index=False)
        labels = load_journeys(root, city, ids=frozen.trip_id, columns=["duration_min"]).set_index("trip_id").duration_min
        metrics.extend(summarize(score_rows(frame, labels)).assign(city=city, seed=seed)
                       for seed, frame in frozen.groupby("seed"))
        pd.concat(metrics, ignore_index=True).to_csv(output / "metrics.csv", index=False)
    receipt = {"release": manifest["release_tag"], "status": "exploratory", "seeds": [63810, 63811],
               "epochs": 6, "input_hashes": hashes}
    (output / "run.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/transformer-weather-v2"))
    run(Path.cwd(), parser.parse_args().output)


if __name__ == "__main__":
    main()
