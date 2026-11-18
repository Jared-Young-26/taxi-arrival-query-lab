from datetime import datetime, timedelta, timezone
import sqlite3
import unittest

from taxi_arrival.contracts import IssuedForecast
from taxi_arrival.probability import ArrivalDistribution
from taxi_arrival.replay import ReplayClock
from taxi_arrival.store import ArrivalStore


START = datetime(2018, 10, 15, 13, tzinfo=timezone.utc)


def forecast(trip_id, minute, probability=0.8):
    return IssuedForecast(
        trip_id=trip_id, city="Xi'an", checkpoint_min=minute,
        issued_at_utc=START + timedelta(minutes=minute), model_version="test",
        version=f"v{minute}", calibration_version=f"c{minute}",
        distribution=ArrivalDistribution((2.0, 7.0, 10.0), (0.1, 0.3, 0.6)),
        median_min=10, interval_low_min=2, interval_high_min=11, calibrated_probability=probability,
    )


class ReplayClockTests(unittest.TestCase):
    def setUp(self):
        self.store = ArrivalStore()
        self.addCleanup(self.store.close)
        self.replay = ReplayClock(self.store)

    def tick(self, minute, *rows, **kwargs):
        return self.replay.advance(START + timedelta(minutes=minute), rows, **kwargs)

    def test_deferred_refresh_reuses_original_event_and_exposes_forecast_age(self):
        first, later = forecast("trip", 3), forecast("trip", 5, 0.7)
        self.tick(3, first)
        self.assertEqual(self.tick(5, later, refresh="defer").forecast_versions, 0)
        self.tick(6, refresh="defer")
        cached, = self.replay.query()
        direct, = self.replay.query(cached=False, calibrators={"c3": lambda raw: [0.8] * len(raw)})
        self.assertEqual(cached, direct)
        self.assertEqual(cached.forecast_version, "v3")
        self.assertEqual(cached.forecast_age_seconds, 180)
        self.assertEqual(cached.raw_probability, 1.0)
        raw, = self.replay.query(0, mode="raw", cached=False, raw_horizon_min=4)
        self.assertAlmostEqual(raw.probability, 0.4)
        with self.assertRaises(ValueError):
            self.replay.query(raw_horizon_min=4)
        self.assertEqual(self.tick(7).forecast_versions, 1)
        self.assertEqual(self.replay.query(), [])
        fresh, = self.replay.query(0)
        self.assertEqual(fresh.forecast_version, "v5")
        self.assertEqual(fresh.deadline_at_utc, cached.deadline_at_utc)

    def test_expiry_and_completion_retire_even_during_defer(self):
        self.tick(3, forecast("complete", 3), forecast("expire", 3))
        self.assertEqual(self.tick(4, completed_ids=["complete"], refresh="defer").retired_journeys, 1)
        self.tick(5, forecast("complete", 5), refresh="defer")
        self.assertEqual([row.trip_id for row in self.replay.query()], ["expire"])
        self.assertEqual(self.tick(13, refresh="defer").retired_journeys, 1)
        self.assertEqual(self.replay.query(0), [])
        for table in ("states", "atoms", "cache", "replay_clock"):
            self.assertEqual(self.store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_invalid_future_issue_cannot_advance_the_clock(self):
        self.tick(3, forecast("trip", 3))
        with self.assertRaises(ValueError):
            self.tick(4, forecast("trip", 5, 0.1))
        self.assertEqual(self.replay.now, START + timedelta(minutes=3))
        self.assertEqual(self.replay.query()[0].forecast_version, "v3")

    def test_failed_sqlite_write_rolls_back_the_whole_tick(self):
        self.tick(3, forecast("retire", 3))
        self.store.connection.executescript("""
            CREATE TRIGGER fail_test_trip BEFORE INSERT ON atoms WHEN NEW.trip_id = 'bad'
            BEGIN SELECT RAISE(ABORT, 'failed atom write'); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.tick(5, forecast("good", 5), forecast("bad", 5), completed_ids=["retire"])
        self.assertEqual(self.replay.now, START + timedelta(minutes=3))
        self.assertEqual([row.trip_id for row in self.replay.query(0)], ["retire"])
