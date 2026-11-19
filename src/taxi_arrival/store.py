"""Atomic versioned state/atom/cache storage for a fixed deadline contract."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import sqlite3
from .contracts import DEFAULT_MINIMUM_PROBABILITY, THRESHOLD_TOLERANCE, IssuedForecast
from .probability import ArrivalDistribution


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MICROSECOND = timedelta(microseconds=1)
ACTIVE = """
    FROM states s JOIN cache c ON s.trip_id=c.trip_id AND s.version=c.version
    JOIN replay_clock r ON s.trip_id=r.trip_id AND s.version=r.version
"""


def utc_microseconds(value: datetime) -> int:
    if value.utcoffset() != timedelta(0):
        raise ValueError("Replay clocks and events must use UTC")
    return (value - EPOCH) // MICROSECOND


@dataclass(frozen=True)
class ReplayAnswer:
    trip_id: str
    city: str
    checkpoint_min: int
    forecast_version: str
    calibration_version: str
    issued_at_utc: datetime
    deadline_at_utc: datetime
    forecast_age_seconds: float
    raw_probability: float
    probability: float


class ArrivalStore:
    def __init__(self, path=':memory:'):
        self.connection = sqlite3.connect(path)
        self.connection.executescript('''
        CREATE TABLE IF NOT EXISTS states(
            trip_id TEXT PRIMARY KEY, city TEXT, version TEXT, checkpoint_min INTEGER);
        CREATE TABLE IF NOT EXISTS atoms(
            trip_id TEXT, version TEXT, remaining_min REAL, mass REAL);
        CREATE TABLE IF NOT EXISTS cache(
            trip_id TEXT PRIMARY KEY, version TEXT, deadline_min REAL,
            raw_probability REAL, calibrated_probability REAL, calibration_version TEXT);
        CREATE TABLE IF NOT EXISTS replay_clock(
            trip_id TEXT PRIMARY KEY, version TEXT, issued_us INTEGER, deadline_us INTEGER);
        CREATE INDEX IF NOT EXISTS atom_lookup ON atoms(trip_id,version,remaining_min);
        CREATE INDEX IF NOT EXISTS deadline_lookup ON cache(deadline_min,calibrated_probability);
        CREATE INDEX IF NOT EXISTS replay_deadline_lookup ON replay_clock(deadline_us);
        ''')

    def replace(self, *, trip_id, city, version, checkpoint_min, distribution,
                deadline_min, calibrated_probability, calibration_version):
        """Replace a journey forecast transactionally, preserving version agreement.

        The caller must use the calibrator for this checkpoint/deadline contract.
        Outcomes are not stored here and do not enter the selection query.
        """
        if not isinstance(distribution, ArrivalDistribution):
            raise TypeError('Expected ArrivalDistribution')
        if not math.isfinite(calibrated_probability) or not 0 <= calibrated_probability <= 1:
            raise ValueError('Calibrated probability must be in [0,1]')
        with self.connection:
            self._replace(trip_id, city, version, checkpoint_min, distribution, deadline_min,
                          calibrated_probability, calibration_version)
            self.connection.execute("DELETE FROM replay_clock WHERE trip_id=?", (trip_id,))

    def _replace(self, trip_id, city, version, checkpoint_min, distribution, deadline_min,
                 calibrated_probability, calibration_version):
        self.connection.execute("DELETE FROM atoms WHERE trip_id=?", (trip_id,))
        self.connection.execute("INSERT OR REPLACE INTO states VALUES(?,?,?,?)",
                                (trip_id, city, version, checkpoint_min))
        self.connection.executemany("INSERT INTO atoms VALUES(?,?,?,?)",
                                    [(trip_id, version, t, w) for t, w in zip(distribution.times, distribution.masses)])
        self.connection.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?,?,?,?)",
                                (trip_id, version, deadline_min, distribution.cdf(deadline_min),
                                 float(calibrated_probability), calibration_version))

    def replace_forecast(self, forecast: IssuedForecast):
        """Store a forecast using the event contract attached to its type."""
        self.apply_tick((forecast,))

    def apply_tick(self, forecasts=(), retire=()):
        """Commit the supplied replacements and retirements together."""
        ids = [(trip_id,) for trip_id in retire]
        with self.connection:
            for table in ("replay_clock", "cache", "atoms", "states"):
                self.connection.executemany(f"DELETE FROM {table} WHERE trip_id=?", ids)
            for forecast in forecasts:
                self._replace(forecast.trip_id, forecast.city, forecast.version, forecast.checkpoint_min,
                              forecast.distribution, forecast.remaining_deadline_min,
                              forecast.calibrated_probability, forecast.calibration_version)
                self.connection.execute("INSERT OR REPLACE INTO replay_clock VALUES(?,?,?,?)", (
                    forecast.trip_id, forecast.version, utc_microseconds(forecast.issued_at_utc),
                    utc_microseconds(forecast.deadline_at_utc),
                ))

    def select(self, deadline_min, minimum_probability=DEFAULT_MINIMUM_PROBABILITY):
        if not 0 <= minimum_probability <= 1:
            raise ValueError('Minimum probability must be in [0,1]')
        return self.connection.execute('''
            SELECT s.trip_id,s.city,c.raw_probability,c.calibrated_probability,s.version
            FROM states s JOIN cache c ON s.trip_id=c.trip_id AND s.version=c.version
            WHERE c.deadline_min=? AND c.calibrated_probability>=?
            ORDER BY c.calibrated_probability DESC,s.trip_id
            ''', (deadline_min, minimum_probability - THRESHOLD_TOLERANCE)).fetchall()

    def select_raw_snapshot(self, checkpoint_min, horizon_min, minimum_probability=DEFAULT_MINIMUM_PROBABILITY):
        """Sum version-matched atoms for a cohort sharing an elapsed checkpoint."""
        if not math.isfinite(horizon_min) or horizon_min < 0 or not 0 <= minimum_probability <= 1:
            raise ValueError("Raw queries require a nonnegative horizon and a probability in [0,1]")
        return self.connection.execute("""
            SELECT s.trip_id, COALESCE(SUM(a.mass), 0) AS probability
            FROM states s
            LEFT JOIN atoms a ON a.trip_id=s.trip_id AND a.version=s.version AND a.remaining_min<=?
            WHERE s.checkpoint_min=?
            GROUP BY s.trip_id
            HAVING probability>=?
            ORDER BY probability DESC,s.trip_id
        """, (horizon_min, checkpoint_min, minimum_probability - THRESHOLD_TOLERANCE)).fetchall()

    def close(self):
        self.connection.close()

    def query_at(self, clock_utc: datetime, minimum_probability=DEFAULT_MINIMUM_PROBABILITY, *,
                 mode="calibrated", cached=True, calibrators=None, raw_horizon_min=None):
        """Query active forecasts for the fixed event or a direct raw CDF horizon."""
        if not 0 <= minimum_probability <= 1:
            raise ValueError("Minimum probability must be in [0,1]")
        if mode not in {"calibrated", "raw"}:
            raise ValueError("Query mode must be calibrated or raw")
        if raw_horizon_min is not None and (mode != "raw" or cached
                or not math.isfinite(raw_horizon_min) or raw_horizon_min < 0):
            raise ValueError("A custom horizon requires a nonnegative duration and a direct raw query")
        if not cached and mode == "calibrated" and calibrators is None:
            raise ValueError("Direct calibrated queries require the issued calibration mappings")
        clock = utc_microseconds(clock_utc)
        cutoff = minimum_probability - THRESHOLD_TOLERANCE
        columns = ("s.trip_id, s.city, s.checkpoint_min, s.version, c.calibration_version, "
                   "r.issued_us, r.deadline_us")
        active = "WHERE r.issued_us <= ? AND r.deadline_us > ?"
        if cached:
            probability = "c.calibrated_probability" if mode == "calibrated" else "c.raw_probability"
            rows = self.connection.execute(
                f"SELECT {columns}, c.raw_probability, {probability} {ACTIVE} {active} AND {probability} >= ?",
                (clock, clock, cutoff),
            ).fetchall()
        else:
            horizon = "c.deadline_min" if raw_horizon_min is None else "(? - r.issued_us)/60000000.0 + ?"
            params = () if raw_horizon_min is None else (clock, raw_horizon_min)
            direct = self.connection.execute(f"""
                SELECT {columns}, COALESCE(SUM(a.mass), 0) {ACTIVE}
                LEFT JOIN atoms a ON a.trip_id=s.trip_id AND a.version=s.version AND a.remaining_min <= {horizon}
                {active} GROUP BY s.trip_id
            """, (*params, clock, clock)).fetchall()
            groups = defaultdict(list)
            for row in direct:
                groups[row[4]].append(row)
            rows = []
            for version, group in groups.items():
                raw = [row[-1] for row in group]
                probabilities = raw if mode == "raw" else calibrators[version](raw)
                rows.extend((*row, float(prob)) for row, prob in zip(group, probabilities, strict=True) if prob >= cutoff)
        answers = [
            ReplayAnswer(trip, city, checkpoint, version, calibration, EPOCH + issued * MICROSECOND,
                         EPOCH + deadline * MICROSECOND, (clock - issued) / 1_000_000, raw, probability)
            for trip, city, checkpoint, version, calibration, issued, deadline, raw, probability in rows
        ]
        return sorted(answers, key=lambda answer: (-answer.probability, answer.trip_id))
