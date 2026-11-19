from datetime import datetime, timezone
from pathlib import Path
import unittest

import numpy as np
from scipy.optimize import isotonic_regression

from taxi_arrival.baseline import MODEL_VERSION, XIAN_CITY
from taxi_arrival.calibration.curves import DEADLINES, DeadlineCurve, project_rows
from taxi_arrival.calibration.reliability_v2 import apply_interval, cap_interval, fit_interval
from taxi_arrival.contracts import CHECKPOINTS, IssuedForecast
from taxi_arrival.probability import ArrivalDistribution
from taxi_arrival.query_service import CohortQueries


class DeadlineCurveTests(unittest.TestCase):
    def test_projection_and_interpolation(self):
        values = np.array([[.7, .1, .6, .4, .9, .8, 1], [.1, .2, .3, .4, .5, .6, .7]])
        projected = project_rows(values)
        oracle = [isotonic_regression(row).x for row in values]
        np.testing.assert_allclose(projected, oracle, rtol=0, atol=1e-12)
        np.testing.assert_allclose(DeadlineCurve.at(projected, 18), projected[:, 2:4].mean(1))
        np.testing.assert_array_equal(DeadlineCurve.at(projected, 40), projected[:, -1])
        with self.assertRaises(ValueError):
            DeadlineCurve.at(projected, 41)

    def test_query_research_has_its_own_mode_and_keeps_existing_threshold(self):
        row = IssuedForecast(
            trip_id="Xi'an:test", city=XIAN_CITY, checkpoint_min=8,
            issued_at_utc=datetime(2018, 10, 12, 0, 8, tzinfo=timezone.utc),
            model_version=MODEL_VERSION, version="model", calibration_version="event",
            distribution=ArrivalDistribution((2., 8.), (.5, .5)), median_min=5.,
            interval_low_min=2., interval_high_min=8., calibrated_probability=.42,
        )
        knots = {point: [([0.], [.4 + .1 * i]) for i in range(len(DEADLINES))] for point in CHECKPOINTS}
        queries = CohortQueries(Path("."), loader=lambda *_: [row], research_curve=DeadlineCurve(knots))
        self.addCleanup(queries.close)
        self.assertEqual(queries.query(XIAN_CITY, 8, 13, "calibrated", 0, 0)["rows"][0]["probability"], .42)
        result = queries.query(XIAN_CITY, 8, 18, "research", .65, 0)
        self.assertAlmostEqual(result["rows"][0]["probability"], .65)
        self.assertEqual(result["rows"][0]["raw"], 1)
        with self.assertRaises(ValueError):
            queries.query("Porto", 8, 18, "research", .8, 0)


class DifficultyIntervalTests(unittest.TestCase):
    def test_cap_preserves_asymmetry_and_never_expands(self):
        lower, upper = cap_interval(np.array([0., 5.]), np.array([10., 5.]), np.array([2., 5.]),
                                    np.array([5., 0.]))
        np.testing.assert_array_equal(lower, [1., 5.])
        np.testing.assert_array_equal(upper, [6., 5.])

    def test_groups_corrections_only_when_calibration_support_is_sufficient(self):
        atoms = np.repeat([[1., 3., 5.], [2., 8., 10.]], 100, axis=0)
        outcomes = np.repeat([4., 22.], 100)
        fit = fit_interval(atoms, outcomes, 8, [0, 1, 2])
        self.assertEqual(fit["calibration_group_counts"], [100, 100])
        lower, upper = apply_interval(atoms[[0, -1]], 8, [0, 1, 2], np.array(fit["corrections"]))
        np.testing.assert_array_equal(lower, [3., 8.])
        np.testing.assert_array_equal(upper, [4., 22.])
        sparse = fit_interval(atoms[1:], outcomes[1:], 8, [0, 1, 2])
        self.assertEqual(sparse["corrections"][0], sparse["pooled"])
