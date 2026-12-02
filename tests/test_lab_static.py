"""Export a synthetic lab database as a static site and check its layout, buckets and manifest."""
import gzip
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

from taxi_arrival.lab_db import LabDB, build
from taxi_arrival.lab_static import TRIP_ROUTES, export, fnv1a
from test_lab_db import REPO, write_evidence


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data)


class LabStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        write_evidence(cls.root, np.random.default_rng(11))
        build(cls.root, "outputs/lab.db", log=lambda *_: None)
        shutil.copytree(REPO / "app", cls.root / "app")
        cls.manifest = export(cls.root, log=lambda *_: None)
        cls.site = cls.root / "outputs/lab-site"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_manifest_lists_every_file_with_relative_paths(self):
        on_disk = {p.relative_to(self.site).as_posix() for p in self.site.rglob("*") if p.is_file()}
        self.assertEqual(on_disk - {"manifest.json"}, set(self.manifest["files"]))
        text = (self.site / "manifest.json").read_text(encoding="utf-8")
        self.assertNotIn(str(self.root), text)
        self.assertEqual(self.manifest["bars_percent"], [0, 100])

    def test_every_journey_sits_in_its_hash_bucket(self):
        index = read(self.site / "lab-data/index.json")
        lab = LabDB(self.root / "outputs/lab.db")
        try:
            replay = index["trips"]["replay"]
            for trip in lab.select_ids("Xi'an", 8, threshold=0.0):
                shard = read(self.site / "lab-data" / f"{replay['prefix']}{fnv1a(trip) % replay['buckets']}.json.gz")
                self.assertEqual(shard[trip], lab.replay(trip))
        finally:
            lab.close()
        self.assertEqual(set(index["trips"]), set(TRIP_ROUTES))

    def test_replays_carry_no_outcomes(self):
        index = read(self.site / "lab-data/index.json")
        for shard in (self.site / "lab-data" / index["trips"]["replay"]["prefix"]).glob("*.json.gz"):
            text = gzip.decompress(shard.read_bytes()).decode()
            self.assertNotIn("arrived_by_deadline", text)
            self.assertNotIn("later_gps", text)

    def test_page_keeps_the_fixed_event_and_default(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-static="1"', html)
        part = read(self.site / "lab-data/part/3-8.json.gz")
        self.assertEqual(len(part["arrivals"]), 101)
        self.assertEqual(sorted(map(int, part["raw"])), list(range(9, 31)))
        meta = read(self.site / "lab-data/core.json.gz")["meta"]
        self.assertEqual(meta["deadline_after_start_min"], 13)
        self.assertEqual(meta["default_minimum_probability"], 0.8)


if __name__ == "__main__":
    unittest.main()
