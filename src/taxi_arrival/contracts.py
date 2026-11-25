"""Shared contract for the baseline's issued, outcome-free forecasts."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import math

from .probability import ArrivalDistribution


CHECKPOINTS = (3, 5, 8)
DEADLINE_AFTER_START_MIN = 13
EVENT_ID = "arrival_by_start_plus_13m"
EVENT_LABEL = "Arrival by recorded start + 13 minutes"
DEFAULT_MINIMUM_PROBABILITY = 0.8
THRESHOLD_TOLERANCE = 1e-12


# Exploratory re-runs of the frozen model may use any whole minute the nine-row prefix grid can hold. They are
# never issued forecasts: no calibrator was fitted there and the baseline only reports CHECKPOINTS.
EXPLORATORY_MINUTES = (3, 4, 5, 6, 7, 8)


def check_minute(minute: int, exploratory: bool = False) -> None:
    if exploratory:
        if minute not in EXPLORATORY_MINUTES:
            raise ValueError(f"Expected an exploratory minute in {EXPLORATORY_MINUTES}")
        return
    remaining_deadline_minutes(minute)


def remaining_deadline_minutes(checkpoint_min: int) -> int:
    if checkpoint_min not in CHECKPOINTS:
        raise ValueError(f"Expected a baseline checkpoint in {CHECKPOINTS}")
    return DEADLINE_AFTER_START_MIN - checkpoint_min


@dataclass(frozen=True)
class ForecastIdentity:
    trip_id: str
    city: str
    checkpoint_min: int
    issued_at_utc: datetime
    model_version: str
    version: str
    calibration_version: str
    def __post_init__(self):
        remaining_deadline_minutes(self.checkpoint_min)
        if self.issued_at_utc.utcoffset() != timedelta(0):
            raise ValueError("Forecast issuance must use a UTC timestamp")
        if not all((self.trip_id, self.city, self.model_version, self.version, self.calibration_version)):
            raise ValueError("Forecast identity and all versions are required")

    @property
    def remaining_deadline_min(self) -> int:
        return remaining_deadline_minutes(self.checkpoint_min)

    @property
    def deadline_at_utc(self) -> datetime:
        return self.issued_at_utc + timedelta(minutes=self.remaining_deadline_min)


@dataclass(frozen=True)
class IssuedForecast(ForecastIdentity):
    distribution: ArrivalDistribution
    median_min: float
    interval_low_min: float
    interval_high_min: float
    calibrated_probability: float

    def __post_init__(self):
        super().__post_init__()
        interval = (self.interval_low_min, self.median_min, self.interval_high_min)
        if not all(map(math.isfinite, interval)) or not 0 <= interval[0] <= interval[1] <= interval[2]:
            raise ValueError("Expected a nonnegative interval containing the median")
        if not 0 <= self.calibrated_probability <= 1:
            raise ValueError("Calibrated probability must be in [0, 1]")

    @property
    def raw_probability(self) -> float:
        return self.distribution.cdf(self.remaining_deadline_min)
