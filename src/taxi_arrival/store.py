"""Atomic versioned state/atom/cache storage for a fixed deadline contract."""
import math
import sqlite3
from .contracts import DEFAULT_MINIMUM_PROBABILITY, THRESHOLD_TOLERANCE, IssuedForecast
from .probability import ArrivalDistribution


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
        CREATE INDEX IF NOT EXISTS atom_lookup ON atoms(trip_id,version,remaining_min);
        CREATE INDEX IF NOT EXISTS deadline_lookup ON cache(deadline_min,calibrated_probability);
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
        raw = distribution.cdf(deadline_min)
        with self.connection:
            self.connection.execute('DELETE FROM atoms WHERE trip_id=?', (trip_id,))
            self.connection.execute('INSERT OR REPLACE INTO states VALUES(?,?,?,?)',
                                    (trip_id,city,version,checkpoint_min))
            self.connection.executemany('INSERT INTO atoms VALUES(?,?,?,?)',
                [(trip_id,version,t,w) for t,w in zip(distribution.times,distribution.masses)])
            self.connection.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?,?,?,?)',
                (trip_id,version,deadline_min,raw,float(calibrated_probability),calibration_version))

    def replace_forecast(self, forecast: IssuedForecast):
        """Store a forecast using the event contract attached to its type."""
        self.replace(
            trip_id=forecast.trip_id, city=forecast.city, version=forecast.version,
            checkpoint_min=forecast.checkpoint_min, distribution=forecast.distribution,
            deadline_min=forecast.remaining_deadline_min,
            calibrated_probability=forecast.calibrated_probability,
            calibration_version=forecast.calibration_version,
        )

    def select(self, deadline_min, minimum_probability=DEFAULT_MINIMUM_PROBABILITY):
        if not 0 <= minimum_probability <= 1:
            raise ValueError('Minimum probability must be in [0,1]')
        return self.connection.execute('''
            SELECT s.trip_id,s.city,c.raw_probability,c.calibrated_probability,s.version
            FROM states s JOIN cache c ON s.trip_id=c.trip_id AND s.version=c.version
            WHERE c.deadline_min=? AND c.calibrated_probability>=?
            ORDER BY c.calibrated_probability DESC,s.trip_id
            ''', (deadline_min, minimum_probability - THRESHOLD_TOLERANCE)).fetchall()

    def close(self):
        self.connection.close()
