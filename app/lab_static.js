"use strict";
// Static lab: answers the page's /api/... requests from files exported by `python -m taxi_arrival.lab_static`
// instead of the local lab server. Every answer was computed from lab.db by the same LabDB queries; the only
// work done here is looking it up, filtering a stored list by probability, and paging it.
(() => {
  const BASE = new URL("lab-data/", document.baseURI).href;
  const realFetch = window.fetch.bind(window);
  const cache = new Map();
  let manifest = null;

  async function gunzipJson(buffer) {
    const bytes = new Uint8Array(buffer);
    if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return JSON.parse(new TextDecoder().decode(bytes));
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return JSON.parse(await new Response(stream).text());
  }

  function load(file) {
    if (!cache.has(file)) {
      cache.set(file, realFetch(BASE + file).then((response) => {
        if (!response.ok) throw new Error("Missing static file " + file);
        return response.arrayBuffer();
      }).then(gunzipJson).catch((error) => { cache.delete(file); throw error; }));
    }
    return cache.get(file);
  }

  const index = () => manifest || (manifest = load("index.json"));

  // FNV-1a over UTF-8 bytes; lab_static.py uses the same function to place each journey in a bucket.
  function bucket(tripId, count) {
    let hash = 0x811c9dc5;
    for (const byte of new TextEncoder().encode(tripId)) hash = Math.imul(hash ^ byte, 0x01000193) >>> 0;
    return hash % count;
  }

  class HttpError extends Error {
    constructor(status, message) { super(message); this.status = status; }
  }
  const notFound = () => new HttpError(404, "Unknown journey, source or route");
  const bad = (message) => new HttpError(400, message);

  function one(params, name, fallback) {
    const values = params.getAll(name);
    if (!values.length) {
      if (fallback === undefined) throw bad("Missing parameter " + name);
      return fallback;
    }
    if (values.length !== 1) throw bad("Specify " + name + " once");
    return values[0];
  }

  function number(text) {
    const value = Number(text);
    if (text === "" || !Number.isFinite(value)) throw bad("Expected a number, got " + text);
    return value;
  }

  // The page's sliders move in whole percent; the export holds every bar from 0% to 100%.
  function percent(params, fallback) {
    const value = number(one(params, "threshold", fallback));
    const key = Math.round(value * 100);
    if (key < 0 || key > 100 || key / 100 !== value) throw bad("The static lab holds whole-percent bars from 0 to 1");
    return String(key);
  }

  async function cityPart(params, defaultMinute) {
    const meta = await index();
    const city = one(params, "city");
    if (!meta.cities.includes(city)) throw bad("Choose Porto, San Francisco, Chengdu or Xi'an");
    const minute = Number(one(params, "checkpoint", defaultMinute === undefined ? undefined : String(defaultMinute)));
    if (!meta.checkpoints.includes(minute)) throw bad("Choose a checkpoint in (" + meta.checkpoints.join(", ") + ")");
    return [meta, city, minute, await load(meta.parts[city + "|" + minute])];
  }

  async function perTrip(route, params) {
    const meta = await index();
    const trip = one(params, "trip");
    const family = meta.trips[route];
    if (!family) throw notFound();
    if (family.constant) return family.constant;
    const shard = await load(family.prefix + bucket(trip, family.buckets) + ".json.gz");
    if (!Object.prototype.hasOwnProperty.call(shard, trip)) throw notFound();
    return shard[trip];
  }

  const routes = {
    async meta() { return (await load("core.json.gz")).meta; },
    async cities() { return (await load("core.json.gz")).cities; },
    async models() { return (await load("core.json.gz")).models; },
    async calibration() { return (await load("core.json.gz")).calibration; },
    async minutes() { return (await load("core.json.gz")).minutes; },
    async results(params) {
      const core = await load("core.json.gz");
      if (!params.has("source")) return core.result_sources;
      const source = one(params, "source");
      const rows = (await load("results.json.gz"))[source];
      if (!rows) throw notFound();
      return rows;
    },
    async histogram(params) { return (await cityPart(params, 8))[3].histogram; },
    async reliability(params) { return (await cityPart(params, 8))[3].reliability; },
    async sweep(params) { return (await cityPart(params, 8))[3].sweep; },
    async journeys(params) {
      const [meta, , , part] = await cityPart(params, 8);
      const pMin = number(one(params, "p_min", "0")), pMax = number(one(params, "p_max", "1"));
      const limit = Number(one(params, "limit", "25")), offset = Number(one(params, "offset", "0"));
      if (!(0 <= pMin && pMin <= pMax && pMax <= 1) || !Number.isInteger(limit) || limit < 1 || limit > 500 ||
          !Number.isInteger(offset) || offset < 0) {
        throw bad("Expected 0 <= p_min <= p_max <= 1, 1 <= limit <= 500 and offset >= 0");
      }
      const tol = meta.threshold_tolerance, cutoff = meta.default_minimum_probability - tol;
      const matching = part.journeys.filter((row) => row[4] >= pMin - tol && row[4] <= pMax + tol);
      return {total: matching.length, rows: matching.slice(offset, offset + limit).map(
        ([trip_id, split, start_at_utc, raw, probability, median_min]) =>
          ({trip_id, split, start_at_utc, raw, probability, median_min, selected: probability >= cutoff}))};
    },
    async arrivals(params) {
      const actual = one(params, "actual", "0");
      if (actual !== "0" && actual !== "1") throw bad("actual must be 0 or 1");
      const [, , , part] = await cityPart(params, 8);
      const result = {...part.arrivals[percent(params, "0.8")]};
      if (actual === "0") delete result.actual;
      return result;
    },
    async weather(params) {
      if (params.has("trip")) return perTrip("weather", params);
      const [, , , part] = await cityPart(params, 8);
      return part.weather[percent(params, "0.8")];
    },
    async attention(params) {
      if (params.has("trip")) return perTrip("attention", params);
      return (await cityPart(params, 8))[3].attention;
    },
    async whatif(params) {
      if (params.has("trip")) return perTrip("whatif", params);
      const [, , , part] = await cityPart(params, 8);
      return part.whatif[percent(params, "0.8")];
    },
    async replay(params) { return perTrip("replay", params); },
    async outcome(params) { return perTrip("outcome", params); },
    async grid(params) {
      const mode = one(params, "mode", "calibrated");
      const deadline = number(one(params, "deadline", "13"));
      const key = percent(params);
      const grid = await load("grid.json.gz");
      if (mode === "calibrated" && deadline === 13) return grid.calibrated[key];
      if (mode === "raw" && grid.raw[String(deadline)]) return grid.raw[String(deadline)][key];
      throw bad("The static lab holds the calibrated grid at 13 minutes and raw grids at whole-minute deadlines 9 to 30");
    },
    async query(params) {
      const mode = one(params, "mode", "calibrated");
      const deadline = number(one(params, "deadline", "13"));
      const page = Number(one(params, "page", "0"));
      const [meta, , minute, part] = await cityPart(params);
      const cutoff = number(one(params, "threshold")) - meta.threshold_tolerance;
      let rows;
      if (mode === "calibrated" && deadline === 13) rows = part.journeys.map((row) => [row[0], row[3], row[4]]);
      else if (mode === "raw" && part.raw[String(deadline)] && deadline > minute) {
        // Stored in the journeys' order; sort as the SQL does: p descending, then trip id (ASCII).
        const p = part.raw[String(deadline)];
        rows = part.journeys.map((row, i) => [row[0], p[i], p[i]])
          .sort((a, b) => (b[2] - a[2]) || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
      } else throw bad("The static lab holds calibrated queries at 13 minutes and raw ones at whole minutes 9 to 30");
      const kept = rows.filter((row) => row[2] >= cutoff);
      return {eligible: part.journeys.length, total: kept.length,
              rows: kept.slice(page * 12, page * 12 + 12).map(([id, raw, probability]) => ({id, raw, probability}))};
    },
    async "export.csv"(params) {
      const outcomes = one(params, "outcomes", "0");
      if (outcomes !== "0" && outcomes !== "1") throw bad("outcomes must be 0 or 1");
      const [meta, city, minute] = await cityPart(params);
      const file = meta.exports[city + "|" + minute + "|" + outcomes];
      const response = await realFetch(BASE + file);
      if (!response.ok) throw notFound();
      return {csv: await response.text()};
    },
  };

  async function answer(path) {
    const url = new URL(path, "http://static.invalid");
    const route = url.pathname.replace(/^\/api\//, "");
    const handler = Object.prototype.hasOwnProperty.call(routes, route) ? routes[route] : null;
    try {
      if (!handler) throw notFound();
      const body = await handler(url.searchParams);
      if (body && typeof body.csv === "string" && route === "export.csv") {
        return new Response(body.csv, {status: 200, headers: {"Content-Type": "text/csv; charset=utf-8"}});
      }
      return new Response(JSON.stringify(body), {status: 200, headers: {"Content-Type": "application/json"}});
    } catch (error) {
      if (!(error instanceof HttpError)) throw error;
      return new Response(JSON.stringify({error: error.message}), {status: error.status,
        headers: {"Content-Type": "application/json"}});
    }
  }

  const isApi = (input) => typeof input === "string" && input.startsWith("/api/");
  window.fetch = (input, init) => (isApi(input) ? answer(input) : realFetch(input, init));
  window.labStatic = {answer, bucket};

  // Download links (journey JSON, CSV export) point at /api/...; serve them from the same files.
  document.addEventListener("click", (event) => {
    const link = event.target && event.target.closest ? event.target.closest("a[href^='/api/']") : null;
    if (!link) return;
    event.preventDefault();
    const href = link.getAttribute("href");
    answer(href).then((response) => response.blob()).then((blob) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = link.getAttribute("download") || href.split("?")[0].split("/").pop();
      document.body.append(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }).catch((error) => console.warn(error));
  });
})();
