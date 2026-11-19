"""Rebuild qualified journeys from the original, checksum-pinned source releases."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile
import zipfile

import numpy as np
import pandas as pd
from pyproj import Transformer

from .city_data import CITIES, load_journeys

BOUNDS = {
    "Porto": (-8.70, 41.11, -8.53, 41.24),
    "San Francisco": (-122.55, 37.60, -122.30, 37.85),
    "Chengdu": (103.80, 30.45, 104.25, 30.90),
    "Xi'an": (108.70, 34.05, 109.20, 34.50),
}


def porto(raw, audit):
    with zipfile.ZipFile(raw / "train.csv.zip") as archive, archive.open("train.csv") as stream:
        for chunk in pd.read_csv(stream, chunksize=60000, dtype={"TRIP_ID": "str"}):
            audit["archive_rows"] += len(chunk)
            period = chunk.loc[chunk.TIMESTAMP.between(1388534400, 1391212799)]
            audit["period_rows"] += len(period)
            for row in period.itertuples(index=False):
                if row.MISSING_DATA:
                    audit["flagged_missing"] += 1
                    continue
                try:
                    geo = np.asarray(json.loads(row.POLYLINE), dtype=float)
                except (ValueError, TypeError):
                    audit["invalid_polyline"] += 1
                    continue
                yield row.TRIP_ID, row.TAXI_ID, row.TIMESTAMP + np.arange(len(geo)) * 15, geo


def occupied(times, geo, flags, taxi, city, audit):
    starts = np.flatnonzero(flags & ~np.r_[False, flags[:-1]])
    ends = np.flatnonzero(flags & ~np.r_[flags[1:], False])
    for a, b in zip(starts, ends, strict=True):
        if a == 0 or b == len(times) - 1:
            audit["censored_occupancy_runs"] += 1
            continue
        if times[a] - times[a - 1] > 120 or times[b + 1] - times[b] > 120:
            audit["uncertain_transition_gt120s"] += 1
            continue
        if city == "Chengdu" and not 60 <= int(times[a] + 180) % 3600 < 3540:
            audit["ambiguous_weather_hour_from_minute_clock"] += 1
            continue
        yield f"{taxi}:{int(times[a])}", taxi, times[a:b + 1], geo[a:b + 1]


def san_francisco(raw, audit):
    with tarfile.open(raw / "cabspottingdata.tar.gz", "r:gz") as archive:
        for member in archive:
            name = Path(member.name)
            if not (member.isfile() and name.name.startswith("new_") and name.suffix == ".txt"):
                continue
            with archive.extractfile(member) as stream:
                values = np.loadtxt(stream)
            if values.size == 0:
                continue
            if values.ndim != 2 or values.shape[1] != 4:
                raise ValueError("Unexpected Cabspotting schema")
            values = values[np.argsort(values[:, 3], kind="stable")]
            _, indices = np.unique(values[:, 3], return_index=True)
            audit["duplicate_timestamps_removed"] += len(values) - len(indices)
            values = values[np.sort(indices)]
            yield from occupied(values[:, 3], values[:, [1, 0]], values[:, 2] == 1,
                                name.stem, "San Francisco", audit)


def chengdu(raw, audit):
    for part in ("train_00", "train_01", "train_02", "train_03", "train_04", "test"):
        with (raw / f"DeepTTE_{part}.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                audit["release_path_windows"] += 1
                start = (pd.Timestamp(year=2014, month=8, day=int(row["dateID"]), tz="Asia/Shanghai")
                         + pd.Timedelta(minutes=int(row["timeID"])))
                if start.weekday() != row["weekID"]:
                    raise ValueError("Chengdu release weekday disagrees with reconstructed date")
                elapsed = np.asarray(row["time_gap"], dtype=float)
                if not len(elapsed) or elapsed[0] != 0 or abs(elapsed[-1] - float(row["time"])) > 1:
                    audit["inconsistent_elapsed_time"] += 1
                    continue
                times = int(start.timestamp()) + np.rint(elapsed).astype(np.int64)
                xy = np.column_stack([row["lngs"], row["lats"]])
                yield from occupied(times, xy, np.asarray(row["states"]) == 1, row["driverID"], "Chengdu", audit)


def numeric_table(handle, group, required):
    """Read only named plain numeric HDF arrays. Never access object-valued blocks."""
    output = {}
    for key, dataset in handle[group].items():
        if not key.endswith("_items") or dataset.dtype.kind != "S":
            continue
        names = [value.decode("utf-8") for value in dataset[:]]
        wanted = [(i, name) for i, name in enumerate(names) if name in required]
        values = handle[group][key.replace("_items", "_values")]
        if wanted and values.dtype.kind in "ifu":
            array = values[:]
            for i, name in wanted:
                output[name] = array[:, i]
    if set(output) != set(required):
        raise ValueError(f"Missing plain numeric columns in {group}")
    return pd.DataFrame(output)


def xian(raw, audit):
    import h5py

    with h5py.File(raw / "Xi_an_full_unite.h5", "r") as handle:
        gps = numeric_table(handle, "trips", {"time", "trip", "seq_i", "lng", "lat"})
        info = numeric_table(handle, "trip_info", {"trip", "driver"})
    gps["timestamp"] = gps.time // 1_000_000_000
    audit["gps_rows"] = len(gps)
    audit["released_trajectories"] = len(info)
    audit["nanosecond_remainders"] = int((gps.time % 1_000_000_000 != 0).sum())
    gps = gps.sort_values(["trip", "timestamp", "seq_i"], kind="stable")
    duplicates = gps.duplicated(["trip", "timestamp"])
    audit["duplicate_timestamps_removed"] = int(duplicates.sum())
    drivers = info.set_index("trip").driver
    for identifier, rows in gps.loc[~duplicates].groupby("trip", sort=False):
        yield str(identifier), drivers.get(identifier, "unknown"), rows.timestamp.to_numpy(), rows[["lng", "lat"]].to_numpy()


SOURCES = {
    "Porto": (porto, 3, ("train.csv.zip",)),
    "San Francisco": (san_francisco, 3, ("cabspottingdata.tar.gz",)),
    "Chengdu": (chengdu, 1, tuple(f"DeepTTE_{part}.jsonl" for part in ("train_00", "train_01", "train_02", "train_03", "train_04", "test"))),
    "Xi'an": (xian, 1, ("Xi_an_full_unite.h5",)),
}


def qualify(source, city, projection, modulus, audit):
    identifier, taxi, times, geo = source
    audit["source_journeys"] += 1
    if int.from_bytes(hashlib.blake2b(identifier.encode(), digest_size=8).digest(), "big") % modulus:
        audit["outside_hash_sample"] += 1
        return None
    if geo.ndim != 2 or geo.shape != (len(times), 2) or len(times) < 5 or not np.isfinite(geo).all():
        audit["malformed"] += 1
        return None
    duration = (times[-1] - times[0]) / 60
    if not 6 <= duration <= 60:
        audit["duration_outside_scope"] += 1
        return None
    gaps = np.diff(times)
    if ((gaps <= 0) | (gaps > 120)).any():
        audit["nonmonotone_or_gap_gt120s"] += 1
        return None
    low_lon, low_lat, high_lon, high_lat = BOUNDS[city]
    if not ((geo >= [low_lon, low_lat]) & (geo <= [high_lon, high_lat])).all():
        audit["outside_roi"] += 1
        return None
    x, y = projection.transform(geo[:, 0], geo[:, 1])
    distance = np.hypot(np.diff(x), np.diff(y))
    if (3.6 * distance / gaps > 150).any():
        audit["gps_jump_gt150kmh"] += 1
        return None
    elapsed = (times - times[0]).astype(np.int64)
    grid = np.arange(0, 181, 60)
    indexes = np.searchsorted(elapsed, grid, side="right") - 1
    if len(np.unique(indexes)) < 3 or (grid - elapsed[indexes] > 90).any():
        audit["insufficient_prefix"] += 1
        return None
    return {"city": city, "trip_id": city + ":" + identifier, "taxi_id": str(taxi), "timestamp": int(times[0]),
            "duration_min": duration, "distance_km": distance.sum() / 1000, "gps_cadence_median_s": float(np.median(gaps)),
            "lon": geo[:, 0], "lat": geo[:, 1], "times": elapsed, "x": x, "y": y}


def verify_raw(root, paths):
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    checksums = {item["path"]: item["sha256"] for bundle in manifest["bundles"] if bundle["group"] == "raw"
                 for item in bundle["files"]}
    for name in paths:
        path = Path("data/raw") / name
        with (root / path).open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != checksums[path.as_posix()]:
                raise ValueError(f"Raw source does not match the pinned manifest: {path}")


def rebuild(root, city):
    adapter, modulus, paths = SOURCES[city]
    verify_raw(root, paths)
    audit = Counter()
    projection = Transformer.from_crs(4326, CITIES[city].epsg, always_xy=True)
    rows = [row for source in adapter(root / "data/raw", audit)
            if (row := qualify(source, city, projection, modulus, audit)) is not None]
    trips = pd.DataFrame(rows).drop_duplicates("trip_id").sort_values(["timestamp", "trip_id"])
    audit["duplicate_episode_ids_removed"] = len(rows) - len(trips)
    timezone = CITIES[city].timezone
    trips["start_utc"] = pd.to_datetime(trips.timestamp, unit="s", utc=True)
    trips["start_local"] = trips.start_utc.dt.tz_convert(timezone)
    days = sorted(trips.start_local.dt.strftime("%Y-%m-%d").unique())
    boundaries = ["2014-01-18", "2014-01-24"] if city == "Porto" else [days[int(.6 * len(days))], days[int(.8 * len(days))]]
    first, second = (pd.Timestamp(day, tz=timezone) for day in boundaries)
    starts, ends = trips.start_local, trips.start_local + pd.to_timedelta(trips.duration_min, unit="m")
    trips["split"] = np.select([starts < first, starts < second], ["train", "calibration"], default="test")
    crossing = (trips.split.eq("train") & (ends >= first)) | (trips.split.eq("calibration") & (ends >= second))
    audit["split_boundary_excluded"] = int(crossing.sum())
    return trips.loc[~crossing].reset_index(drop=True), dict(audit)


def audit_cache(root, city, rebuild_rows):
    baseline = load_journeys(root, city, columns=["split", "start_utc", "duration_min"]).set_index("trip_id")
    fresh = rebuild_rows.set_index("trip_id")
    overlap = baseline.index.intersection(fresh.index)
    roles = int((baseline.loc[overlap, "split"] != fresh.loc[overlap, "split"]).sum())
    starts = int((baseline.loc[overlap, "start_utc"] != fresh.loc[overlap, "start_utc"]).sum())
    dur = int((~np.isclose(baseline.loc[overlap, "duration_min"], fresh.loc[overlap, "duration_min"],
                          rtol=0, atol=1e-9)).sum())
    return {"pinned": len(baseline), "rebuilt": len(fresh), "only_pinned": len(baseline.index.difference(fresh.index)),
            "only_rebuilt": len(fresh.index.difference(baseline.index)), "role_mismatches": roles,
            "start_mismatches": starts, "duration_mismatches": dur}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", choices=CITIES, action="append")
    parser.add_argument("--output", type=Path, default=Path("outputs/raw-audit"))
    args = parser.parse_args()
    root = Path.cwd()
    args.output.mkdir(parents=True, exist_ok=True)
    for city in args.city or CITIES:
        trips, exclusions = rebuild(root, city)
        result = {"city": city, "exclusions": exclusions, "parity": audit_cache(root, city, trips)}
        (args.output / (CITIES[city].stem + ".json")).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(result, flush=True)


if __name__ == "__main__":
    main()
