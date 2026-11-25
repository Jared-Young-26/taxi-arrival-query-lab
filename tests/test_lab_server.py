"""Serve a synthetic lab database on loopback and check the page and every API route."""
from http.client import HTTPConnection
from http.server import HTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest

import numpy as np

from taxi_arrival.lab_db import LabDB, build
from taxi_arrival.lab_server import Api, lab_page, make_handler, page_data
from test_lab_db import REPO, write_evidence


class LabServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.issued = write_evidence(root, np.random.default_rng(11))
        build(root, "outputs/lab.db", log=lambda *_: None)
        cls.lab = LabDB(root / "outputs/lab.db")
        cls.server = HTTPServer(("127.0.0.1", 0), make_handler(Api(cls.lab), lab_page(REPO, cls.lab)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.lab.close()
        cls.temp.cleanup()

    def get(self, path, host=None):
        port = self.server.server_port
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def json(self, path, status=200):
        response, body = self.get(path)
        self.assertEqual(response.status, status, body)
        return json.loads(body)

    def test_page_embeds_database_trips_and_no_outcomes(self):
        response, body = self.get("/")
        self.assertEqual(response.status, 200)
        html = body.decode()
        self.assertIn('<body data-backend="lab">', html)
        self.assertIn("connect-src 'self'", response.getheader("Content-Security-Policy"))
        self.assertIn('id="lab-explorer"', html)
        self.assertIn('id="grid-heat"', html)
        self.assertIn('id="sw-chart"', html)
        self.assertIn('<script type="application/json" id="outcome-data">{}</script>', html)
        data = page_data(REPO, self.lab)
        self.assertEqual(len(data["trips"]), 5)
        self.assertEqual(data["fixture"]["minimum_probability"], 0.8)
        self.assertEqual(set(data["evidence"]["cities"]), {"Porto", "San Francisco", "Chengdu", "Xi'an"})
        self.assertTrue(data["evidence"]["selection"])
        self.assertNotIn("arrived_by_deadline", json.dumps(data))

    def test_routes(self):
        trip = self.issued.trip_id.iloc[0]
        replay = self.json("/api/replay?trip=" + trip.replace(" ", "%20"))
        self.assertEqual(len(replay["checkpoints"]), 3)
        outcome = self.json("/api/outcome?trip=" + trip.replace(" ", "%20"))
        self.assertIn("arrived_by_deadline", outcome)
        listing = self.json("/api/journeys?city=Porto&checkpoint=8&p_min=0&p_max=1")
        self.assertEqual(listing["total"], 3)
        histogram = self.json("/api/histogram?city=Porto&checkpoint=8")
        self.assertEqual((len(histogram["counts"]), histogram["total"]), (20, 3))
        porto = self.issued[(self.issued.city == "Porto") & (self.issued.elapsed_min == 8)].prob
        self.assertEqual(histogram["counts"], np.bincount(np.minimum((porto * 20).astype(int), 19), minlength=20).tolist())
        self.assertNotIn("actual", self.json("/api/arrivals?city=Porto&checkpoint=3&threshold=0"))
        self.assertIn("actual", self.json("/api/arrivals?city=Porto&checkpoint=3&threshold=0&actual=1"))
        self.assertIn("brier", self.json("/api/reliability?city=Porto&checkpoint=3"))
        sweep = self.json("/api/sweep?city=Porto&checkpoint=3")
        self.assertEqual(len(sweep["rows"]), 10)
        self.assertEqual(sweep["rows"][6]["selected"], self.json("/api/query?city=Porto&checkpoint=3&threshold=0.8")["total"])
        self.assertTrue(self.json("/api/weather?city=Porto&checkpoint=3")["available"])
        self.assertEqual(len(self.json("/api/weather?trip=" + trip.replace(" ", "%20"))["checkpoints"]), 3)
        self.assertEqual(self.json("/api/attention?city=Porto&checkpoint=3"), {"available": False})
        self.assertEqual(self.json("/api/whatif?trip=" + trip.replace(" ", "%20")), {"available": False})
        grid = self.json("/api/grid?threshold=0.5&mode=raw&deadline=20")
        self.assertEqual(len(grid["rows"]), 12)
        self.assertEqual(self.json("/api/meta")["report"]["states"], 36)
        self.assertEqual(self.json("/api/models")[0]["model"], "prefix-63810")
        self.assertIn("3", self.json("/api/calibration"))
        sources = {row["source"] for row in self.json("/api/results")}
        self.assertIn("outputs/spatial_rl/spatial_metrics.csv", sources)
        response, body = self.get("/api/export.csv?city=Porto&checkpoint=3&outcomes=0")
        self.assertEqual(response.getheader("Content-Type"), "text/csv; charset=utf-8")
        lines = body.decode().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertNotIn("arrived_by_deadline", lines[0])
        _, body = self.get("/api/export.csv?city=Porto&checkpoint=3&outcomes=1")
        self.assertIn("arrived_by_deadline", body.decode().splitlines()[0])

    def test_rejections(self):
        self.assertIn("start-plus-13", self.json("/api/query?city=Porto&checkpoint=8&threshold=0.8&deadline=20", 400)["error"])
        self.assertIn("checkpoint", self.json("/api/journeys?city=Porto&checkpoint=4", 400)["error"])
        self.assertIn("checkpoint", self.json("/api/sweep?city=Porto&checkpoint=4", 400)["error"])
        self.json("/api/replay?trip=Porto:missing", 404)
        self.json("/api/nothing", 404)
        response, _ = self.get("/", host="example.com")
        self.assertEqual(response.status, 400)


if __name__ == "__main__":
    unittest.main()
