from datetime import datetime, timezone
import unittest

import numpy as np

from taxi_arrival.contracts import IssuedForecast
from taxi_arrival.features import prefix_tokens
from taxi_arrival.probability import ArrivalDistribution
from taxi_arrival.store import ArrivalStore


class FixedDeadlineTests(unittest.TestCase):
    def test_checkpoint_replacements_keep_one_absolute_deadline(self):
        store = ArrivalStore()
        self.addCleanup(store.close)
        for checkpoint, probability, selected in [(3, 0.88, True), (5, 0.63, False), (8, 0.8, True)]:
            forecast = IssuedForecast(
                trip_id="fixture:1", city="fixture", checkpoint_min=checkpoint,
                issued_at_utc=datetime(2018, 10, 15, 13, checkpoint, tzinfo=timezone.utc),
                model_version="fixture-model", version=f"v{checkpoint}",
                calibration_version=f"c{checkpoint}",
                distribution=ArrivalDistribution((3.0, 5.0, 9.0), (0.2, 0.5, 0.3)),
                median_min=5, interval_low_min=3, interval_high_min=9,
                calibrated_probability=probability,
            )
            self.assertEqual(forecast.deadline_at_utc.minute, 13)
            self.assertEqual(forecast.raw_probability, 1.0 if checkpoint == 3 else 0.7)
            store.replace_forecast(forecast)
            rows = store.select(forecast.remaining_deadline_min)
            self.assertEqual(bool(rows), selected)
            if selected:
                self.assertEqual(rows[0][-1], forecast.version)
        self.assertEqual(store.select(10), [])

    def test_prefix_grid_uses_last_past_observation_and_separate_destination(self):
        tokens, mask = prefix_tokens(
            [0, 45, 75, 150], [(0, 0), (45, 0), (75, 0), (150, 0)], (1000, 0), 3,
        )
        np.testing.assert_array_equal(mask, [True] * 4 + [False] * 5)
        np.testing.assert_allclose(tokens[:4, 4], [0, 15, 45, 30])
        np.testing.assert_allclose(tokens[:4, 2], [1, 0.955, 0.925, 0.85])
        np.testing.assert_array_equal(tokens[4:], 0)
        with self.assertRaisesRegex(ValueError, "through the checkpoint"):
            prefix_tokens([0, 45, 75, 181], [(0, 0), (45, 0), (75, 0), (181, 0)], (1000, 0), 3)
