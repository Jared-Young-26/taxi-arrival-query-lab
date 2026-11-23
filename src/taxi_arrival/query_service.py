"""Serve the built Query Lab with live SQLite cohort queries on local loopback."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

from .baseline import MODEL_VERSION, XIAN_CITY, load_forecasts
from .calibration.curves import CURVE_VERSION, DEADLINES, DeadlineCurve
from .city_data import CITIES
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN, THRESHOLD_TOLERANCE
from .store import ArrivalStore


class CohortQueries:
    """Keep one published checkpoint snapshot open across related queries."""

    def __init__(self, root, *, loader=load_forecasts, research_curve=None):
        self.root = root
        self.loader = loader
        self.key = None
        self.store = None
        self.research_curve = research_curve
        self.research_grid = None

    def close(self):
        if self.store is not None:
            self.store.close()
            self.store, self.key = None, None
            self.research_grid = None

    def query(self, city, point, deadline, mode, threshold, page):
        if city not in CITIES or point not in CHECKPOINTS or mode not in {"raw", "calibrated", "research"}:
            raise ValueError("Choose a supported city, checkpoint, and probability mode")
        if not 9 <= deadline <= 60 or not 0 <= threshold <= 1 or page < 0:
            raise ValueError("Unsupported deadline, probability threshold or page")
        if mode == "calibrated" and deadline != DEADLINE_AFTER_START_MIN:
            raise ValueError("Calibrated queries require the start-plus-13-minute deadline")
        if mode == "research" and (self.research_curve is None or city != XIAN_CITY
                                   or not DEADLINES[0] <= deadline <= DEADLINES[-1]):
            raise ValueError("Research calibration requires the Xi'an curve and a deadline in its fitted range")
        key = (city, point)
        if self.key != key:
            forecasts = self.loader(self.root, city, point)
            if not forecasts:
                raise FileNotFoundError("No published forecasts for this city and checkpoint")
            new_store = ArrivalStore()
            research_grid = None
            try:
                new_store.apply_tick(forecasts)
                if self.research_curve is not None and city == XIAN_CITY:
                    if any(row.model_version != MODEL_VERSION for row in forecasts):
                        raise ValueError("Research curve and snapshot model versions differ")
                    atoms = np.asarray([row.distribution.times for row in forecasts])
                    masses = np.asarray([row.distribution.masses for row in forecasts])
                    research_grid = ([row.trip_id for row in forecasts], self.research_curve.grid(atoms, masses[:, None, :], point))
            except BaseException:
                new_store.close()
                raise
            self.close()
            self.store, self.key = new_store, key
            self.research_grid = research_grid
        elapsed_budget = deadline - point
        if mode == "raw":
            matches = [(trip, p, p) for trip, p in self.store.select_raw_snapshot(point, elapsed_budget, threshold)]
        elif mode == "calibrated":
            matches = [(trip, raw, p) for trip, _, raw, p, _ in self.store.select(elapsed_budget, threshold)]
        else:
            identities, grid = self.research_grid
            probabilities = self.research_curve.at(grid, deadline)
            raw = dict(self.store.select_raw_snapshot(point, elapsed_budget, 0))
            matches = sorted(((trip, raw[trip], float(p)) for trip, p in zip(identities, probabilities, strict=True)
                              if p >= threshold - THRESHOLD_TOLERANCE), key=lambda row: (-row[2], row[0]))
        start = page * 12
        response = {"total": len(matches), "rows": [{"id": trip, "raw": raw, "probability": p}
                    for trip, raw, p in matches[start:start + 12]]}
        if mode == "research":
            response["calibration_version"] = CURVE_VERSION
        return response


def make_handler(queries, html):
    online_html = html.replace(b"<body>", b'<body data-query-backend="sqlite">', 1).replace(
        b"img-src data:", b"connect-src 'self'; img-src data:", 1,
    )

    class Handler(BaseHTTPRequestHandler):
        def send_payload(self, status, content_type, payload):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            allowed_hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.headers.get("Host") not in allowed_hosts:
                self.send_error(400, "Expected a loopback Host header")
                return
            request = urlsplit(self.path)
            if request.path == "/":
                self.send_payload(200, "text/html; charset=utf-8", online_html)
                return
            if request.path != "/api/query":
                self.send_error(404)
                return
            try:
                params = parse_qs(request.query, strict_parsing=True, max_num_fields=6)
                names = ("city", "checkpoint", "deadline", "mode", "threshold", "page")
                if set(params) != set(names) or any(len(values) != 1 for values in params.values()):
                    raise ValueError("Specify each query parameter once")
                city, checkpoint, deadline, mode, threshold, page = (params[key][0] for key in names)
                payload = queries.query(city, int(checkpoint), float(deadline), mode, float(threshold), int(page))
                status = 200
            except ValueError as error:
                payload, status = {"error": str(error)}, 400
            except FileNotFoundError:
                payload, status = {"error": "Pinned city forecasts are unavailable"}, 503
            self.send_payload(status, "application/json", json.dumps(payload, allow_nan=False).encode())

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--html", type=Path, default=Path("outputs/query-lab.html"))
    parser.add_argument("--research-calibration", type=Path, help="Enable research mode in the API")
    args = parser.parse_args()
    curve = DeadlineCurve.load(args.research_calibration) if args.research_calibration else None
    queries = CohortQueries(Path.cwd(), research_curve=curve)
    handler = make_handler(queries, args.html.read_bytes())
    with HTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Query Lab with SQLite at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            queries.close()


if __name__ == "__main__":
    main()
