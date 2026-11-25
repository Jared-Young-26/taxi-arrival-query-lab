"""Qualified journey access and past-only portable context for four cities."""
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .contracts import CHECKPOINTS, check_minute


@dataclass(frozen=True)
class City:
    stem: str
    timezone: str
    epsg: int
    episode: str
    caveat: str

    @property
    def journey_path(self):
        return Path("data/final") / (self.stem + "_trips.parquet")


CITIES = {
    "Porto": City("Porto", "Europe/Lisbon", 32629, "Released taxi trajectory",
                  "January 2014 subset. Recorded endpoints are supplied as goals."),
    "San Francisco": City("San_Francisco", "America/Los_Angeles", 32610, "Contiguous occupied episode",
                          "Cabspotting observations from May–June 2008."),
    "Chengdu": City("Chengdu", "Asia/Shanghai", 32648, "Contiguous occupied episode",
                    "August 2014 pilot. Minute-clock ambiguity excludes eligible checkpoints near hour boundaries."),
    "Xi'an": City("Xi_an", "Asia/Shanghai", 32649, "Retained provider segment",
                  "September–October 2018 mirror. Source timezone and external-map alignment are qualified assumptions."),
}
WEATHER_FIELDS = ("temperature_2m", "precipitation", "wind_speed_10m")


def load_journeys(root, city, *, ids=None, columns=None):
    """Read the pinned qualified population, optionally retaining specific IDs."""
    spec = CITIES[city]
    filters = None if ids is None else [("trip_id", "in", sorted(set(ids)))]
    requested = None if columns is None else list(dict.fromkeys(["trip_id", *columns]))
    rows = pd.read_parquet(root / spec.journey_path, columns=requested, filters=filters)
    if rows.trip_id.duplicated().any() or not rows.trip_id.str.startswith(city + ":").all():
        raise ValueError(f"Invalid qualified journey identities for {city}")
    return rows


def load_weather(root, city):
    path = root / "data/raw" / (CITIES[city].stem + "_weather.json")
    hourly = pd.DataFrame(pd.read_json(path, typ="series")["hourly"])
    hourly["hour_utc"] = pd.to_datetime(hourly.pop("time"), utc=True)
    indexed = hourly.set_index("hour_utc")
    if not indexed.index.is_unique:
        raise ValueError(f"Duplicate weather hours for {city}")
    return indexed.loc[:, list(WEATHER_FIELDS)]


def portable_context(city, start_utc, elapsed_seconds, observed_xy, goal_xy, minute, weather, *, exploratory=False):
    """Build the pinned rolling three-minute context with explicit support errors."""
    if not exploratory and minute not in CHECKPOINTS:
        raise ValueError("Unsupported checkpoint")
    check_minute(minute, exploratory)
    if minute * 60 < elapsed_seconds[-1]:
        raise ValueError("Portable context received a future observation")
    if city == "Chengdu" and not 60 <= (int(start_utc.timestamp()) + minute * 60) % 3600 < 3540:
        raise ValueError("Chengdu weather issue hour is ambiguous")
    grid = np.arange(minute * 60 - 180, minute * 60 + 1, 60)
    indices = np.searchsorted(elapsed_seconds, grid, side="right") - 1
    if (indices < 0).any() or len(np.unique(indices)) < 3 or (grid - elapsed_seconds[indices] > 90).any():
        raise ValueError("Insufficient observed rolling-window support")
    positions, seconds = observed_xy[indices], elapsed_seconds[indices]
    delta = np.diff(positions, axis=0)
    steps, dt = np.linalg.norm(delta, axis=1), np.diff(seconds)
    speeds = np.divide(3.6 * steps, dt, out=np.zeros(3), where=dt > 0)
    goal = goal_xy - positions[-1]
    goal_norm = np.linalg.norm(goal)
    origin = np.linalg.norm(goal_xy - observed_xy[0])
    issued = start_utc + pd.Timedelta(minutes=minute)
    hour = issued.floor("h")
    if hour not in weather.index or weather.loc[hour].isna().any():
        raise ValueError(f"Missing {city} weather at {hour.isoformat()}")
    clock = issued.tz_convert(ZoneInfo(CITIES[city].timezone))
    hour_angle = 2 * np.pi * (clock.hour + clock.minute / 60) / 24
    day_angle = 2 * np.pi * clock.weekday() / 7
    context = {
        "elapsed_min": minute, "remaining_straight_km": goal_norm / 1000,
        "origin_goal_km": origin / 1000, "progress_km": (origin - goal_norm) / 1000,
        "prefix_speed_kmh": steps.sum() / 50, "speed_last_kmh": speeds[-1],
        "speed_variation_kmh": np.std(speeds), "stop_fraction": np.mean(speeds < 2),
        "heading_to_goal": np.dot(delta[-1], goal) / max(steps[-1] * goal_norm, 1),
        "observation_age_s": minute * 60 - seconds[-1],
        "hour_sin": np.sin(hour_angle), "hour_cos": np.cos(hour_angle),
        "weekday_sin": np.sin(day_angle), "weekday_cos": np.cos(day_angle),
    }
    return {**context, **weather.loc[hour].to_dict()}
