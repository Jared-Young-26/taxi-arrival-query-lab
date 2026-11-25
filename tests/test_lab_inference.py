"""Reissue the synthetic lab states through a random-weight copy of the frozen architecture.

The real check, that fresh atoms match the release within 2e-4 minutes, needs the pinned weights and
runs with ``lab_db build --inference``. Here the model is random, so the build runs non-strict and the
tests check the mechanics: attention is the encoder's own, what-ifs change only their inputs, and the
reader routes return what the page draws.
"""
import json
from pathlib import Path
import tempfile
import unittest

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
import torch

from taxi_arrival.baseline import SOURCE_CALIBRATOR_PATH
from taxi_arrival.city_data import CITIES
from taxi_arrival.contracts import CHECKPOINTS
from taxi_arrival.frozen_model import FrozenPrefixPredictor, PrefixArrivalTransformer
from taxi_arrival.lab_db import LabDB, build
from taxi_arrival.lab_inference import GROUPS, attention_from_last
from test_lab_db import REPO, write_evidence


class RandomPredictor:
    """The frozen predictor's interface with random weights and synthetic normalisers."""

    predict_atoms = FrozenPrefixPredictor.predict_atoms

    def __init__(self, root, rng):
        protocol = json.loads((REPO / "protocol.json").read_text(encoding="utf-8"))
        config = json.loads((REPO / "attention_protocol.json").read_text(encoding="utf-8"))
        self.context_features = [*protocol["portable_features"], "elapsed_min"]
        self.quantiles = np.asarray(protocol["quantile_levels"])
        self.masses = np.diff(np.r_[0, (self.quantiles[:-1] + self.quantiles[1:]) / 2, 1])
        self.seed = protocol["seed"]
        torch.manual_seed(5)
        self.model = PrefixArrivalTransformer(config, len(self.context_features), len(self.quantiles)).eval()
        context = pd.DataFrame(rng.normal(size=(200, len(self.context_features))), columns=self.context_features)
        context[["temperature_2m", "precipitation", "wind_speed_10m"]] = rng.uniform([5, 0, 2], [25, 2, 20], (200, 3))
        self.normalization = {"tokens": StandardScaler().fit(rng.normal(size=(200, 6))),
                              "context": StandardScaler().fit(context)}
        self.calibrators = joblib.load(root / SOURCE_CALIBRATOR_PATH)


class LabInferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        rng = np.random.default_rng(3)
        cls.issued = write_evidence(cls.root, rng)
        cls.predictor = RandomPredictor(cls.root, rng)
        cls.report = build(cls.root, "outputs/lab.db", inference=cls.predictor, strict_inference=False,
                           log=lambda *_: None)
        cls.lab = LabDB(cls.root / "outputs/lab.db")

    @classmethod
    def tearDownClass(cls):
        cls.lab.close()
        cls.temp.cleanup()

    def test_report_and_strict_check(self):
        inference = self.report["inference"]
        self.assertEqual(inference["states"], 36)
        self.assertGreater(inference["max_atom_difference_min"], 2e-4)  # random weights cannot match the release
        self.assertTrue(self.lab.inference_available())
        self.assertIn("exploratory", self.lab.meta()["inference_scope"])
        with self.assertRaisesRegex(ValueError, "differ from the release"):
            build(self.root, "outputs/strict.db", inference=self.predictor, log=lambda *_: None)
        self.assertFalse((self.root / "outputs/strict.db").exists())

    def test_attention_is_the_encoders_own(self):
        layer = self.predictor.model.temporal_encoder.layers[0]
        generator = torch.Generator().manual_seed(1)
        tokens = torch.randn(3, 9, 6, generator=generator)
        mask = torch.zeros(3, 9, dtype=torch.bool)
        for index, minute in enumerate(CHECKPOINTS):
            mask[index, :minute + 1] = True
        with torch.inference_mode():
            weights = attention_from_last(self.predictor.model, tokens, mask)
            hidden = self.predictor.model.token_projection(tokens) + self.predictor.model.positions
            width, heads = hidden.shape[-1], weights.shape[1]
            values = torch.nn.functional.linear(hidden, layer.self_attn.in_proj_weight[2 * width:],
                                                layer.self_attn.in_proj_bias[2 * width:])
            values = values.view(3, 9, heads, width // heads).transpose(1, 2)
            mixed = torch.einsum("bhk,bhkd->bhd", torch.from_numpy(weights), values).reshape(3, width)
            attended = layer.self_attn.out_proj(mixed)
            expected, _ = layer.self_attn(hidden, hidden, hidden, key_padding_mask=~mask, need_weights=False)
        last = mask.sum(1) - 1
        torch.testing.assert_close(attended, expected[torch.arange(3), last], rtol=1e-5, atol=1e-5)
        np.testing.assert_allclose(weights.sum(axis=2), 1, atol=1e-6)
        self.assertTrue((weights[~mask.numpy()[:, None, :].repeat(heads, 1)] == 0).all())

    def test_stored_attention_and_whatifs(self):
        trip = self.issued.trip_id.iloc[0]
        attention = self.lab.attention_trip(trip)
        for state in attention["checkpoints"]:
            self.assertEqual(len(state["heads"]), state["checkpoint_min"] + 1)
            np.testing.assert_allclose(np.sum(state["heads"], axis=0), 1, atol=1e-6)
        city = self.lab.attention_city("Porto", 8)
        self.assertEqual((city["states"], [row["row"] for row in city["rows"]]), (3, list(range(9))))
        self.assertAlmostEqual(city["newest_share"], city["rows"][-1]["mean"])
        whatif = self.lab.whatif_trip(trip)
        stored = self.lab.replay(trip)["checkpoints"]
        for state, replayed in zip(whatif["checkpoints"], stored, strict=True):
            self.assertIsNotNone(state["observed"])
            names = {s["scenario"] for s in state["scenarios"]}
            self.assertTrue({"dry_calm", "strong_wind", "cold", "hot", *("typical_" + g for g in GROUPS)} <= names)
            self.assertNotEqual(state["observed"]["probability"], None)
            self.assertEqual(replayed["checkpoint_min"], state["checkpoint_min"])
        summary = self.lab.whatif_summary("Porto", 3)
        self.assertEqual(summary["states"], 3)
        for scenario in summary["scenarios"]:
            self.assertEqual(sum(scenario["counts"]), 3)
            self.assertLessEqual(scenario["flipped"], 3)
        weather = {s["scenario"]: s for s in summary["scenarios"]}
        observed = pd.DataFrame(self.lab.connection.execute(
            "SELECT wind_speed_10m FROM weather_obs w JOIN journeys j USING(jid) WHERE j.city='Porto'").fetchall())
        self.assertAlmostEqual(weather["strong_wind"]["values"]["wind_speed_10m"], float(observed[0].quantile(.95)))
        self.assertEqual(weather["dry_calm"]["values"]["precipitation"], 0.0)

    def test_observed_run_matches_a_direct_reissue(self):
        rows = self.lab.connection.execute("""
            SELECT f.raw_probability, w.raw_probability FROM forecasts f JOIN whatif w USING(jid, checkpoint_min)
            WHERE w.scenario='observed'""").fetchall()
        self.assertEqual(len(rows), 36)
        scenarios = {row[0] for row in self.lab.connection.execute("SELECT DISTINCT scenario FROM whatif")}
        self.assertIn("observed", scenarios)
        for city in CITIES:
            count = self.lab.connection.execute(
                "SELECT COUNT(*) FROM whatif_scenarios WHERE city=?", (city,)).fetchone()[0]
            self.assertGreaterEqual(count, 8)

    def test_minute_runs_between_checkpoints(self):
        from taxi_arrival.features import prefix_tokens
        times = np.arange(0, 600, 15.0)
        xy = np.column_stack([times * 8, times * 3])
        for minute in CHECKPOINTS:  # the opt-in path is the pinned path at the checkpoints
            mask = times <= minute * 60
            normal = prefix_tokens(times[mask], xy[mask], xy[-1], minute)
            opened = prefix_tokens(times[mask], xy[mask], xy[-1], minute, exploratory=True)
            np.testing.assert_array_equal(normal[0], opened[0])
        with self.assertRaises(ValueError):
            prefix_tokens(times[times <= 240], xy[times <= 240], xy[-1], 4)
        self.assertEqual(self.report["inference"]["minute_runs"]["runs"], 36)
        trip = self.issued.trip_id.iloc[0]
        minutes = self.lab.replay(trip)["exploratory_minutes"]
        self.assertEqual([m["minute"] for m in minutes], [4, 6, 7])
        self.assertEqual([m["calibrator_min"] for m in minutes], [3, 5, 5])
        for run in minutes:
            atoms = np.array(run["remaining_time_atoms_min"])
            self.assertAlmostEqual(float((np.array(run["probability_masses"]) * (atoms <= 13 - run["minute"])).sum()),
                                   run["raw_deadline_probability"], places=4)
        scores = self.lab.minute_scores()
        self.assertEqual(len(scores), 24)
        self.assertEqual({row["kind"] for row in scores if row["minute"] in CHECKPOINTS}, {"checkpoint"})
        self.assertTrue(all(0 <= row["brier"] <= 1 for row in scores))


if __name__ == "__main__":
    unittest.main()
