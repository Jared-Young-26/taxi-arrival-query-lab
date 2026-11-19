from datetime import datetime, timezone
from pathlib import Path
import unittest

from taxi_arrival.contracts import IssuedForecast
from taxi_arrival.probability import ArrivalDistribution
from taxi_arrival.query_service import CohortQueries


class CohortQueryTests(unittest.TestCase):
    def test_raw_boundary_and_calibrated_cache_use_same_published_snapshot(self):
        loads = []

        def loader(root, city, point):
            loads.append((root, city, point))
            return [IssuedForecast(
                trip_id="Porto:1", city="Porto", checkpoint_min=point, model_version="test",
                issued_at_utc=datetime(2026, 1, 1, 0, point, tzinfo=timezone.utc),
                version=f"v-{point}", calibration_version="test-cal",
                distribution=ArrivalDistribution((1, 5, 12), (.2, .6, .2)), median_min=5,
                interval_low_min=1, interval_high_min=12, calibrated_probability=.7,
            )]

        service = CohortQueries(Path("."), loader=loader)
        self.addCleanup(service.close)
        self.assertEqual(service.query("Porto", 8, 13, "calibrated", .8, 0)["total"], 0)
        self.assertEqual(service.query("Porto", 8, 13, "raw", .8, 0)["rows"],
                         [{"id": "Porto:1", "raw": .8, "probability": .8}])
        self.assertEqual(service.query("Porto", 8, 12.99, "raw", .8, 0)["total"], 0)
        self.assertEqual(service.query("Porto", 8, 13, "raw", .8, 1)["rows"], [])
        self.assertEqual(len(loads), 1)
        with self.assertRaisesRegex(ValueError, "start-plus-13"):
            service.query("Porto", 8, 14, "calibrated", .8, 0)
        service.query("Porto", 5, 13, "calibrated", .8, 0)
        self.assertEqual(len(loads), 2)


if __name__ == "__main__":
    unittest.main()
