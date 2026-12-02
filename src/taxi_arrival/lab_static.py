"""Export the database-backed lab as a static site that needs no server.

    python -m taxi_arrival.lab_db build --inference     # once, after restoring the evidence release
    python -m taxi_arrival.lab_static                   # writes outputs/lab-site/
    python -m http.server -d outputs/lab-site 8020      # optional local check

Every answer the lab page asks ``/api/...`` for is computed here, from ``outputs/lab.db``, through the same
``Api`` the local lab server uses, and written as compressed JSON under ``lab-data/``. The page is the lab
server's page plus ``app/lab_static.js``, which answers those requests from the files. Bars are stored for
every whole percent from 0% to 100% (the sliders' steps) and raw deadlines for every whole minute from 9 to
30 (the grid slider). Journey search filters a stored list in the browser with the same tolerance.

The export also writes ``outputs/lab-static-parity.json``, a set of requests answered by the live ``Api``,
that ``tests/lab_static.test.cjs`` replays through the static page to check every route gives the same answer.
Nothing is retrained or refitted, and the fixed start-plus-13-minute event and 80% default are unchanged.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import shutil
import subprocess
from urllib.parse import parse_qs, quote, urlencode

from .city_data import CITIES
from .contracts import (CHECKPOINTS, DEADLINE_AFTER_START_MIN, DEFAULT_MINIMUM_PROBABILITY,
                        THRESHOLD_TOLERANCE)
from .lab_db import DEFAULT_OUTPUT, MODEL_VERSION, LabDB
from .lab_server import Api, lab_page

DEFAULT_SITE = Path("outputs/lab-site")
DEFAULT_PARITY = Path("outputs/lab-static-parity.json")
BARS = range(0, 101)
RAW_DEADLINES = range(9, 31)
TRIPS_PER_BUCKET = 150
TRIP_ROUTES = ("replay", "outcome", "weather", "attention", "whatif")
SHIM_MARKER = "<head>"


def bar(percent):
    """The float the page sends for a whole-percent slider value (Number(value) / 100 in JavaScript)."""
    return percent / 100


def fnv1a(text):
    value = 0x811C9DC5
    for byte in text.encode("utf-8"):
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def dumps(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), ensure_ascii=False)


class Writer:
    """Writes files under the site folder and remembers their hashes for the manifest."""

    def __init__(self, site):
        self.site = site
        self.files = {}

    def write(self, relative, payload):
        path = self.site / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        self.files[relative] = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

    def json(self, relative, value, compress=True):
        payload = dumps(value).encode("utf-8")
        self.write(relative, gzip.compress(payload, compresslevel=9, mtime=0) if compress else payload)


def call(api, route, **params):
    return api("/api/" + route, {key: [str(value)] for key, value in params.items()})


def raw_probabilities(lab, city, minute, deadline, order):
    """Every journey's raw atom sum before the deadline, by the same SQL expression as ``LabDB.query``.

    Returned in ``order`` (the journeys list) to keep the file small; the page re-sorts by (p desc, trip id),
    the SQL order, which matches because every trip id is ASCII.
    """
    found = dict(lab.connection.execute("""
        SELECT j.trip_id, COALESCE(SUM(CASE WHEN a.remaining_min<=? THEN a.mass END), 0) AS p
        FROM atoms a JOIN journeys j USING(jid)
        WHERE j.city=? AND a.model=? AND a.checkpoint_min=? GROUP BY j.trip_id
        ORDER BY p DESC, j.trip_id""", (deadline - minute, city, MODEL_VERSION, minute)))
    if set(found) != set(order):
        raise ValueError(f"{city} minute {minute}: atoms and forecasts cover different journeys")
    return [found[trip] for trip in order]


def all_journeys(api, city, minute):
    rows, offset = [], 0
    while True:
        page = call(api, "journeys", city=city, checkpoint=minute, p_min=0.0, p_max=1.0, limit=500, offset=offset)
        rows += [[r["trip_id"], r["split"], r["start_at_utc"], r["raw"], r["probability"], r["median_min"]]
                 for r in page["rows"]]
        offset += 500
        if offset >= page["total"]:
            return rows


def city_part(api, lab, city, minute, log):
    journeys = all_journeys(api, city, minute)
    if not all(row[0].isascii() for row in journeys):
        raise ValueError("Trip ids must be ASCII so the browser sorts them as SQLite does")
    arrivals, weather, whatif = {}, {}, {}
    for percent in BARS:
        arrivals[str(percent)] = call(api, "arrivals", city=city, checkpoint=minute, threshold=bar(percent), actual=1)
        weather[str(percent)] = call(api, "weather", city=city, checkpoint=minute, threshold=bar(percent))
        whatif[str(percent)] = call(api, "whatif", city=city, checkpoint=minute, threshold=bar(percent))
    log(f"  {city} minute {minute}: {len(journeys):,} journeys")
    return {
        "journeys": journeys,
        "histogram": call(api, "histogram", city=city, checkpoint=minute),
        "reliability": call(api, "reliability", city=city, checkpoint=minute),
        "sweep": call(api, "sweep", city=city, checkpoint=minute),
        "attention": call(api, "attention", city=city, checkpoint=minute),
        "arrivals": arrivals, "weather": weather, "whatif": whatif,
        "raw": {str(d): raw_probabilities(lab, city, minute, d, [r[0] for r in journeys])
                for d in RAW_DEADLINES if d > minute},
    }


def grid(parts):
    """The heatmap's counts for every bar, from each part's stored probabilities (the /api/grid rule)."""
    def counts(threshold, rows_for):
        return [{"city": city, "checkpoint_min": minute, "eligible": len(parts[city, minute]["journeys"]),
                 "selected": sum(p >= threshold - THRESHOLD_TOLERANCE for p in rows_for(city, minute))}
                for city in CITIES for minute in CHECKPOINTS]

    calibrated = {str(percent): {"threshold": bar(percent), "mode": "calibrated",
                                 "deadline": float(DEADLINE_AFTER_START_MIN),
                                 "rows": counts(bar(percent), lambda c, m: [r[4] for r in parts[c, m]["journeys"]])}
                  for percent in BARS}
    raw = {str(d): {str(percent): {"threshold": bar(percent), "mode": "raw", "deadline": float(d),
                                   "rows": counts(bar(percent), lambda c, m: parts[c, m]["raw"][str(d)])}
                    for percent in BARS}
           for d in RAW_DEADLINES}
    return {"calibrated": calibrated, "raw": raw}


def csv_text(lab, city, minute, outcomes):
    header, rows = lab.export_rows(city, minute, outcomes=outcomes)
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue()


def trip_ids(lab):
    return [row[0] for row in lab.connection.execute(
        "SELECT DISTINCT j.trip_id FROM forecasts f JOIN journeys j USING(jid) WHERE f.model=? ORDER BY j.trip_id",
        (MODEL_VERSION,))]


def per_trip(api, trips, route):
    answers = {}
    for trip in trips:
        try:
            answers[trip] = call(api, route, trip=trip)
        except LookupError:
            pass  # the server answers 404 for this journey; leaving it out does the same
    return answers


def source_commit(root):
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def static_page(root, lab):
    html = lab_page(root, lab).decode("utf-8")
    shim = (root / "app" / "lab_static.js").read_text(encoding="utf-8")
    if html.count(SHIM_MARKER) != 1:
        raise ValueError(f"Expected one {SHIM_MARKER} in the lab page")
    html = html.replace(SHIM_MARKER, SHIM_MARKER + "\n  <script>" + shim + "</script>", 1)
    return html.replace('<body data-backend="lab">', '<body data-backend="lab" data-static="1">', 1)


def parity_cases(api, lab, trips, rng):
    """Requests the page can make, with the live Api's answers, for tests/lab_static.test.cjs."""
    cases = []

    def add(route, **params):
        query = urlencode(params, quote_via=quote)
        path = "/api/" + route + ("?" + query if query else "")
        try:
            body, status = api("/api/" + route, parse_qs(query)), 200
        except LookupError:
            body, status = {"error": "Unknown journey, source or route"}, 404
        except ValueError as error:
            body, status = {"error": str(error)}, 400
        cases.append({"path": path, "status": status, "csv": isinstance(body, str), "body": body})

    for route in ("meta", "cities", "models", "calibration", "minutes", "results"):
        add(route)
    for source in lab.result_sources():
        add("results", source=source["source"])
    bars = sorted({0, 7, 29, 50, 79, 80, 81, 95, 100, *rng.sample(range(101), 4)})
    for city in CITIES:
        for minute in CHECKPOINTS:
            for route in ("histogram", "reliability", "sweep", "attention"):
                add(route, city=city, checkpoint=minute)
            for percent in bars:
                for actual in (0, 1):
                    add("arrivals", city=city, checkpoint=minute, threshold=bar(percent), actual=actual)
                add("weather", city=city, checkpoint=minute, threshold=bar(percent))
                add("whatif", city=city, checkpoint=minute, threshold=bar(percent))
                add("query", city=city, checkpoint=minute, threshold=bar(percent))
            for deadline in (9, 13, 20, 30):
                if deadline > minute:
                    add("query", city=city, checkpoint=minute, threshold=0.8, mode="raw", deadline=deadline, page=1)
            for b in (None, 0, 9, 15, 16, 19):  # the page's histogram bins (20 bins)
                low, high = (0, 1) if b is None else (b / 20, (b + 1) / 20 - (1e-9 if b + 1 < 20 else 0))
                for page in (0, 1):
                    add("journeys", city=city, checkpoint=minute, p_min=low, p_max=high, limit=8, offset=8 * page)
            for outcomes in (0, 1):
                add("export.csv", city=city, checkpoint=minute, outcomes=outcomes)
    for percent in bars:
        add("grid", threshold=bar(percent), mode="calibrated", deadline=13)
        add("grid", threshold=bar(percent), mode="raw", deadline=rng.choice(list(RAW_DEADLINES)))
    sample = sorted(set(rng.sample(trips, min(40, len(trips)))))
    for trip in sample:
        for route in TRIP_ROUTES:
            add(route, trip=trip)
    for route in TRIP_ROUTES:
        add(route, trip="Nowhere:0")
    add("histogram", city="Atlantis", checkpoint=8)
    add("nothing")
    return cases


def export(root, db=DEFAULT_OUTPUT, site=DEFAULT_SITE, parity=DEFAULT_PARITY, log=print):
    root = Path(root)
    db, site, parity = (p if Path(p).is_absolute() else root / p for p in (db, site, parity))
    lab = LabDB(db)
    try:
        api = Api(lab)
        meta = lab.meta()
        if meta["deadline_after_start_min"] != DEADLINE_AFTER_START_MIN or \
                meta["default_minimum_probability"] != DEFAULT_MINIMUM_PROBABILITY:
            raise ValueError("The lab database does not use the fixed start-plus-13 event and 80% default")
        partial = site.with_name(site.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        out = Writer(partial)
        log("Aggregates per city and checkpoint")
        parts = {(city, minute): city_part(api, lab, city, minute, log) for city in CITIES for minute in CHECKPOINTS}
        names = {}
        for (city, minute), part in parts.items():
            name = f"part/{list(CITIES).index(city)}-{minute}.json.gz"
            out.json("lab-data/" + name, part)
            names[f"{city}|{minute}"] = name
        out.json("lab-data/grid.json.gz", grid(parts))
        exports = {}
        for city in CITIES:
            for minute in CHECKPOINTS:
                for outcomes in (0, 1):
                    name = f"export/{list(CITIES).index(city)}-{minute}-{outcomes}.csv"
                    out.write("lab-data/" + name, csv_text(lab, city, minute, bool(outcomes)).encode("utf-8"))
                    exports[f"{city}|{minute}|{outcomes}"] = name
        out.json("lab-data/core.json.gz", {
            "meta": call(api, "meta"), "cities": call(api, "cities"), "models": call(api, "models"),
            "calibration": call(api, "calibration"), "minutes": call(api, "minutes"),
            "result_sources": call(api, "results")})
        out.json("lab-data/results.json.gz", {s["source"]: lab.results(s["source"]) for s in lab.result_sources()})
        trips = trip_ids(lab)
        buckets = max(1, -(-len(trips) // TRIPS_PER_BUCKET))
        families = {}
        for route in TRIP_ROUTES:
            log(f"Per-journey {route} for {len(trips):,} journeys")
            available = {"weather": lab.weather_available, "attention": lab.inference_available,
                         "whatif": lab.inference_available}.get(route, lambda: True)()
            if not available:  # the server answers {"available": false} for any journey
                families[route] = {"constant": {"available": False}}
                continue
            answers = per_trip(api, trips, route)
            shards = [{} for _ in range(buckets)]
            for trip, body in answers.items():
                shards[fnv1a(trip) % buckets][trip] = body
            for number, shard in enumerate(shards):
                out.json(f"lab-data/trip/{route}/{number}.json.gz", shard)
            families[route] = {"prefix": f"trip/{route}/", "buckets": buckets, "journeys": len(answers)}
        out.json("lab-data/index.json", {
            "cities": list(CITIES), "checkpoints": list(CHECKPOINTS), "threshold_tolerance": THRESHOLD_TOLERANCE,
            "default_minimum_probability": DEFAULT_MINIMUM_PROBABILITY, "parts": names, "exports": exports,
            "trips": families}, compress=False)
        out.write("index.html", static_page(root, lab).encode("utf-8"))
        out.write(".nojekyll", b"")
        manifest = {"generator": "taxi_arrival.lab_static", "source_commit": source_commit(root),
                    "lab_db": {key: meta[key] for key in ("schema_version", "evidence_release", "model_version",
                                                          "event_id", "built_at_utc")},
                    "lab_db_sha256": hashlib.sha256(db.read_bytes()).hexdigest(),
                    "bars_percent": [BARS.start, BARS.stop - 1], "raw_deadlines_min": [RAW_DEADLINES.start,
                                                                                         RAW_DEADLINES.stop - 1],
                    "journeys": len(trips), "files": dict(sorted(out.files.items())),
                    "total_bytes": sum(f["bytes"] for f in out.files.values())}
        (partial / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        log("Parity cases from the live Api")
        cases = parity_cases(api, lab, trips, random.Random(63810))
        parity.parent.mkdir(parents=True, exist_ok=True)
        parity.write_text(dumps({"cases": cases}), encoding="utf-8")
        shutil.rmtree(site, ignore_errors=True)
        partial.rename(site)
        log(f"Wrote {site} ({manifest['total_bytes'] / 1e6:.1f} MB in {len(out.files)} files) and "
            f"{len(cases)} parity cases to {parity}")
        return manifest
    finally:
        lab.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--db", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--out", type=Path, default=DEFAULT_SITE)
    parser.add_argument("--parity", type=Path, default=DEFAULT_PARITY)
    args = parser.parse_args()
    export(args.root, args.db, args.out, args.parity)


if __name__ == "__main__":
    main()
