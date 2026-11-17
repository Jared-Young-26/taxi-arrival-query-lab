import unittest

import numpy as np
import pandas as pd

from taxi_arrival.calibration.metrics import score_rows, summarize


class CalibrationScoresTests(unittest.TestCase):
    def test_finite_crps_and_inclusive_deadline(self):
        issued = pd.DataFrame({
            "trip_id": ["deadline", "long"], "local_start_day": ["2018-10-12"] * 2,
            "checkpoint_min": [8, 8], "method": ["source", "source"],
            "time_atoms_min": [(3, 7), (3, 7)], "atom_masses": [(0.5, 0.5)] * 2,
            "median_min": [3, 3], "interval_low_min": [3, 3], "interval_high_min": [7, 7],
            "calibrated_probability": [0.8, 0.79],
        })
        duration = pd.Series({"deadline": 13.0, "long": 24.0})
        scored = score_rows(issued, duration)
        self.assertAlmostEqual(scored.crps.iat[0], 1.0)
        self.assertAlmostEqual(scored.brier.iat[0], 0.04)
        self.assertTrue(scored.selected_arrival.iat[0])
        summary = summarize(scored).set_index("cohort")
        self.assertEqual(summary.loc["all", "selected"], 1)
        self.assertEqual(summary.loc["long", "journeys"], 1)
        self.assertEqual(summary.loc["long", "selected"], 0)
        self.assertTrue(np.isnan(summary.loc["long", "observed_success"]))
