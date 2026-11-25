"""Serve the interactive Query Lab from the local lab database on loopback.

    python -m taxi_arrival.lab_db build      # once, after restoring the evidence release
    python -m taxi_arrival.lab_server        # http://127.0.0.1:8010

The page is the classroom replay with its trips, calibrators and results read from ``outputs/lab.db``,
plus a lab panel that searches every stored journey, reruns the cohort query for each city and
checkpoint, and exports rows as CSV or JSON. Replay endpoints read only the forecast tables. What
happened comes only from ``/api/outcome`` and the scoring routes (``reliability``, ``sweep``,
``arrivals?actual=1`` and ``export.csv?outcomes=1``).
"""
import argparse
import csv
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlsplit

from .city_data import CITIES
from .contracts import CHECKPOINTS, DEADLINE_AFTER_START_MIN
from .lab_db import DEFAULT_OUTPUT, LabDB


EXTRA_SLOTS = 5
PAGE_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'")


def page_data(root, lab):
    """The classroom page's data, read from the lab database instead of the evidence files."""
    from .classroom_demo import EXAMPLE_TRIPS, evidence_for
    from .replay_fixture import TRIP_ID

    meta = lab.meta()
    default = TRIP_ID if lab.tracked(TRIP_ID) else lab.journeys("Xi'an", 8, limit=1)["rows"][0]["trip_id"]
    fixture = lab.replay(default)
    fixture["minimum_probability"] = meta["default_minimum_probability"]
    fixture["threshold_tolerance"] = meta["threshold_tolerance"]
    chosen = [trip for trip in EXAMPLE_TRIPS if trip != default and lab.tracked(trip)]
    for city in CITIES:  # without the usual examples, fill the picker from each city in turn
        for row in lab.journeys(city, 8, limit=EXTRA_SLOTS)["rows"]:
            if len(chosen) < EXTRA_SLOTS and row["trip_id"] not in (default, *chosen):
                chosen.append(row["trip_id"])
    evidence = evidence_for(root, rows=lab.results)
    evidence["cities"] = {city["city"]: {"roles": city["roles"], "cadence": city["cadence"]} for city in lab.cities()}
    calibration = {minute: [curve["raw"], curve["calibrated"]] for minute, curve in lab.calibration().items()}
    return {"fixture": fixture, "trips": [lab.replay(trip) for trip in chosen[:EXTRA_SLOTS]],
            "evidence": evidence, "calibration": calibration}


def lab_page(root, lab):
    from .classroom_demo import inline_json

    source = root / "app"
    html = (source / "classroom.html").read_text(encoding="utf-8")
    slots = {
        "<!-- CLASSROOM_CSS -->": (source / "classroom.css").read_text(encoding="utf-8") + "\n" +
                                  (source / "lab.css").read_text(encoding="utf-8"),
        "<!-- CLASSROOM_JS -->": (source / "classroom.js").read_text(encoding="utf-8"),
        "<!-- FORECAST_DATA -->": inline_json(page_data(root, lab)),
        "<!-- OUTCOME_DATA -->": "{}",
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'":
            PAGE_CSP,
        "<body>": '<body data-backend="lab">',
        '      <nav class="story" aria-label="Story steps">':
            (source / "lab-explorer.html").read_text(encoding="utf-8") + '      <nav class="story" aria-label="Story steps">',
        '      <section class="card query" aria-labelledby="query-title">':
            (source / "lab-trip.html").read_text(encoding="utf-8") + '      <section class="card query" aria-labelledby="query-title">',
        "    </div>\n  </main>": (source / "lab-panels.html").read_text(encoding="utf-8") + "    </div>\n  </main>",
        "</body>": "<script>" + (source / "lab.js").read_text(encoding="utf-8") + "</script>\n</body>",
    }
    for marker, content in slots.items():
        if html.count(marker) != 1:
            raise ValueError(f"Expected one template slot {marker}")
        html = html.replace(marker, content)
    return html.encode("utf-8")


class Api:
    """Validate parameters and answer each route from the read-only database."""

    def __init__(self, lab):
        self.lab = lab
        self.lock = threading.Lock()

    def __call__(self, route, params):
        handler = getattr(self, "route_" + route.strip("/").removeprefix("api/").replace(".", "_"), None)
        if handler is None:
            raise LookupError(route)
        with self.lock:
            return handler(params)

    @staticmethod
    def one(params, name, cast=str, default=None):
        values = params.get(name)
        if values is None:
            if default is None:
                raise ValueError(f"Missing parameter {name}")
            return default
        if len(values) != 1:
            raise ValueError(f"Specify {name} once")
        return cast(values[0])

    def city(self, params):
        city = self.one(params, "city")
        if city not in CITIES:
            raise ValueError("Choose Porto, San Francisco, Chengdu or Xi'an")
        return city

    def checkpoint(self, params, default=None):
        minute = self.one(params, "checkpoint", int, default)
        if minute not in CHECKPOINTS:
            raise ValueError(f"Choose a checkpoint in {CHECKPOINTS}")
        return minute

    def route_meta(self, params):
        meta = self.lab.meta()
        return {key: meta[key] for key in ("schema_version", "evidence_release", "model_version", "event_id",
                                            "deadline_after_start_min", "default_minimum_probability",
                                            "checkpoints", "built_at_utc", "fixes_scope", "report")} | {
            "inference_scope": meta.get("inference_scope")}

    def route_cities(self, params):
        return self.lab.cities()

    def route_models(self, params):
        return self.lab.models()

    def route_calibration(self, params):
        return self.lab.calibration()

    def route_journeys(self, params):
        return self.lab.journeys(self.city(params), self.checkpoint(params, 8),
                                 p_min=self.one(params, "p_min", float, 0.0), p_max=self.one(params, "p_max", float, 1.0),
                                 limit=self.one(params, "limit", int, 25), offset=self.one(params, "offset", int, 0))

    def route_histogram(self, params):
        return self.lab.histogram(self.city(params), self.checkpoint(params, 8))

    def route_reliability(self, params):
        return self.lab.reliability(self.city(params), self.checkpoint(params, 8))

    def route_arrivals(self, params):
        actual = self.one(params, "actual", int, 0)
        if actual not in (0, 1):
            raise ValueError("actual must be 0 or 1")
        return self.lab.arrivals(self.city(params), self.checkpoint(params, 8),
                                 self.one(params, "threshold", float, 0.8), actual=bool(actual))

    def route_sweep(self, params):
        """Scoring: kept count, mean promise and on-time rate at each bar from 50% to 95%."""
        return self.lab.sweep(self.city(params), self.checkpoint(params, 8))

    def route_weather(self, params):
        if not self.lab.weather_available():
            return {"available": False}
        if "trip" in params:
            return {"available": True, **self.lab.weather_trip(self.one(params, "trip"))}
        return {"available": True, **self.lab.weather_shift(self.city(params), self.checkpoint(params, 8),
                                                             threshold=self.one(params, "threshold", float, 0.8))}

    def route_attention(self, params):
        """Exploratory: where the frozen encoder looked, for one journey or averaged over a city and checkpoint."""
        if not self.lab.inference_available():
            return {"available": False}
        if "trip" in params:
            return {"available": True, **self.lab.attention_trip(self.one(params, "trip"))}
        return {"available": True, **self.lab.attention_city(self.city(params), self.checkpoint(params, 8))}

    def route_whatif(self, params):
        """Exploratory: the frozen model re-scored with one input group changed."""
        if not self.lab.inference_available():
            return {"available": False}
        if "trip" in params:
            return {"available": True, **self.lab.whatif_trip(self.one(params, "trip"))}
        return {"available": True, **self.lab.whatif_summary(self.city(params), self.checkpoint(params, 8),
                                                             threshold=self.one(params, "threshold", float, 0.8))}

    def route_minutes(self, params):
        """Exploratory: how the in-between minute re-runs scored beside the checkpoints."""
        rows = self.lab.minute_scores()
        return {"available": bool(rows), "rows": rows}

    def route_replay(self, params):
        return self.lab.replay(self.one(params, "trip"))

    def route_outcome(self, params):
        return self.lab.outcome(self.one(params, "trip"))

    def route_query(self, params):
        return self.lab.query(self.city(params), self.checkpoint(params), self.one(params, "threshold", float),
                              mode=self.one(params, "mode", str, "calibrated"),
                              deadline_min=self.one(params, "deadline", float, float(DEADLINE_AFTER_START_MIN)),
                              page=self.one(params, "page", int, 0))

    def route_grid(self, params):
        """Selected and eligible counts for every city and checkpoint at one threshold."""
        threshold, mode = self.one(params, "threshold", float), self.one(params, "mode", str, "calibrated")
        deadline = self.one(params, "deadline", float, float(DEADLINE_AFTER_START_MIN))
        rows = []
        for city in CITIES:
            for minute in CHECKPOINTS:
                result = self.lab.query(city, minute, threshold, mode=mode, deadline_min=deadline)
                rows.append({"city": city, "checkpoint_min": minute, "eligible": result["eligible"],
                             "selected": result["total"]})
        return {"threshold": threshold, "mode": mode, "deadline": deadline, "rows": rows}

    def route_results(self, params):
        if "source" not in params:
            return self.lab.result_sources()
        return self.lab.results(self.one(params, "source"))

    def route_export_csv(self, params):
        outcomes = self.one(params, "outcomes", int, 0)
        if outcomes not in (0, 1):
            raise ValueError("outcomes must be 0 or 1")
        header, rows = self.lab.export_rows(self.city(params), self.checkpoint(params), outcomes=bool(outcomes))
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
        return stream.getvalue()


def make_handler(api, html):
    class Handler(BaseHTTPRequestHandler):
        def send_payload(self, status, content_type, payload, extra=()):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

        def do_GET(self):
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.headers.get("Host") not in allowed:
                self.send_error(400, "Expected a loopback Host header")
                return
            request = urlsplit(self.path)
            if request.path == "/":
                self.send_payload(200, "text/html; charset=utf-8", html, [("Content-Security-Policy", PAGE_CSP)])
                return
            if not request.path.startswith("/api/"):
                self.send_error(404)
                return
            try:
                params = parse_qs(request.query, strict_parsing=bool(request.query), max_num_fields=12)
                payload, status = api(request.path, params), 200
            except LookupError:
                payload, status = {"error": "Unknown journey, source or route"}, 404
            except ValueError as error:
                payload, status = {"error": str(error)}, 400
            if isinstance(payload, str):
                name = request.path.rsplit("/", 1)[-1]
                self.send_payload(status, "text/csv; charset=utf-8", payload.encode("utf-8"),
                                  [("Content-Disposition", f'attachment; filename="{name}"')])
                return
            self.send_payload(status, "application/json", json.dumps(payload, allow_nan=False).encode("utf-8"))

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--db", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    path = args.db if args.db.is_absolute() else args.root / args.db
    if not path.exists():
        parser.exit(1, f"No lab database at {path}. Build it first: python -m taxi_arrival.lab_db build\n")
    lab = LabDB(path)
    try:
        handler = make_handler(Api(lab), lab_page(args.root, lab))
        with HTTPServer(("127.0.0.1", args.port), handler) as server:
            print(f"Query Lab at http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        lab.close()


if __name__ == "__main__":
    main()
