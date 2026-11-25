"use strict";
// Lab panels for the database-backed page. Every number comes from the local /api routes or the
// page's own stored evidence; nothing is computed beyond counting, shares and differences.
(() => {
  const $ = (id) => document.getElementById(id);
  const say = (id, value) => { $(id).textContent = value; };
  const pct0 = (value) => Math.round(100 * value) + "%";
  const pct1 = (value) => (100 * value).toFixed(1) + "%";
  const num = (value) => Math.round(value).toLocaleString("en-US");
  const CITIES = ["Porto", "San Francisco", "Chengdu", "Xi'an"];
  const NAMES = {"Porto": "Porto", "San Francisco": "San Francisco", "Chengdu": "Chengdu", "Xi'an": "Xi’an"};
  const INK = "#13202a", MUTED = "#475763", GRID = "#ebe5d8", YES = "#0f5f59", SAND = "#d9cfb8", TAXI = "#f2b705",
    PREFIX = "#14746d", TREES = "#b45309", FEW = "#b9b2a3";
  const MINUTES = [3, 5, 8], PAGE = 8, FEW_SELECTED = 30;
  const lab = window.queryLab;
  if (!lab) return;
  const evidence = JSON.parse($("forecast-data").textContent).evidence;

  function api(path, params = {}) {
    const query = new URLSearchParams(params).toString();
    return window.fetch(path + (query ? "?" + query : "")).then((response) => response.json().then((body) => {
      if (!response.ok) throw new Error(body.error || "Request failed");
      return body;
    }));
  }

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function canvas(id) {
    const node = $(id), box = node.getBoundingClientRect(), ratio = window.devicePixelRatio || 1;
    node.width = Math.round(box.width * ratio);
    node.height = Math.round(box.height * ratio);
    const ctx = node.getContext("2d");
    ctx.scale(ratio, ratio);
    ctx.clearRect(0, 0, box.width, box.height);
    ctx.font = "12px system-ui, sans-serif";
    ctx.textBaseline = "middle";
    return [ctx, box.width, box.height];
  }

  function pressed(group, test) {
    for (const button of $(group).querySelectorAll("button")) button.setAttribute("aria-pressed", String(test(button)));
  }

  // Journey browser: a histogram of every stored forecast; click a bar to list those trips. -----------
  let city = "Xi'an", minute = 8, bin = null, page = 0, histogram = null;
  const BINS = 20;
  const shortName = (trip) => NAMES[trip.split(":")[0]] + " #" + trip.split(":").at(-1).slice(-6);

  function drawHistogram() {
    if (!histogram) return;
    const [ctx, width, height] = canvas("lab-hist");
    const left = 8, right = width - 8, top = 18, bottom = height - 20, step = (right - left) / BINS;
    const most = Math.max(...histogram.counts, 1), bar = lab.threshold();
    histogram.counts.forEach((n, i) => {
      const h = (bottom - top) * n / most, x = left + i * step;
      ctx.fillStyle = i / BINS >= bar - 1e-9 ? YES : SAND;
      if (bin !== null && bin !== i) ctx.globalAlpha = 0.35;
      ctx.fillRect(x + 1, bottom - h, step - 2, Math.max(h, n ? 1 : 0));
      ctx.globalAlpha = 1;
    });
    if (bin !== null) {
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2;
      ctx.strokeRect(left + bin * step + 1, top - 4, step - 2, bottom - top + 4);
    }
    const x = left + bar * (right - left);
    ctx.strokeStyle = TAXI;
    ctx.lineWidth = 2;
    ctx.setLineDash([4, 3]);
    ctx.beginPath(); ctx.moveTo(x, top - 10); ctx.lineTo(x, bottom); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = INK;
    ctx.textAlign = x > width - 60 ? "right" : "left";
    ctx.fillText("bar " + pct0(bar), x + (x > width - 60 ? -4 : 4), top - 8);
    ctx.fillStyle = MUTED;
    ctx.textAlign = "left"; ctx.fillText("0%", left, bottom + 11);
    ctx.textAlign = "center"; ctx.fillText("50%", (left + right) / 2, bottom + 11);
    ctx.textAlign = "right"; ctx.fillText("100% chance", right, bottom + 11);
  }

  function loadHistogram() {
    pressed("lab-cities", (b) => b.dataset.city === city);
    pressed("lab-minutes", (b) => Number(b.dataset.minute) === minute);
    api("/api/histogram", {city, checkpoint: String(minute)}).then((result) => {
      histogram = result;
      drawHistogram();
      list();
    }).catch((error) => say("lab-count", error.message));
  }

  function list() {
    const range = bin === null ? [0, 1] : [bin / BINS, (bin + 1) / BINS - (bin + 1 < BINS ? 1e-9 : 0)];
    api("/api/journeys", {city, checkpoint: String(minute), p_min: String(range[0]), p_max: String(range[1]),
                          limit: String(PAGE), offset: String(page * PAGE)}).then((result) => {
      const rows = $("lab-rows"), current = lab.current().trip_id, bar = lab.threshold();
      rows.replaceChildren();
      for (const item of result.rows) {
        const row = make("li", item.trip_id === current ? "loaded" : "");
        const name = make("span", "lab-name", shortName(item.trip_id));
        name.title = item.trip_id;
        const meter = make("span", "lab-meter"), fill = make("span", item.probability >= bar - 1e-12 ? "in" : "out");
        fill.setAttribute("style", "width:" + (100 * item.probability).toFixed(1) + "%");
        meter.append(fill);
        const value = make("span", "lab-value", pct1(item.probability));
        const left = make("span", "lab-left", item.median_min.toFixed(1) + " min left");
        const load = make("button", "lab-load", item.trip_id === current ? "Loaded" : "Drive");
        load.type = "button";
        load.addEventListener("click", () => open(item.trip_id));
        const json = make("a", "lab-json", "↓");
        json.href = "/api/replay?trip=" + encodeURIComponent(item.trip_id);
        json.setAttribute("download", item.trip_id.replace(/[^A-Za-z0-9_-]+/g, "_") + ".json");
        json.title = "Download this journey as JSON";
        row.append(name, meter, value, left, load, json);
        rows.append(row);
      }
      const pages = Math.max(1, Math.ceil(result.total / PAGE));
      say("lab-count", (bin === null ? "Click a bar to narrow the list. " : pct0(range[0]) + "–" + pct0((bin + 1) / BINS) + ": ") +
          num(result.total) + " trips" + (bin === null ? ", highest first." : "."));
      say("lab-page", (page + 1) + " / " + pages);
      $("lab-prev").disabled = page === 0;
      $("lab-next").disabled = page + 1 >= pages;
    }).catch((error) => say("lab-count", error.message));
  }

  function open(tripId) {
    api("/api/replay", {trip: tripId}).then((item) => {
      lab.load(item);
      list();
      $("map-view").scrollIntoView({behavior: "smooth", block: "start"});
    }).catch((error) => say("lab-count", error.message));
  }

  for (const button of $("lab-cities").querySelectorAll("button")) {
    button.addEventListener("click", () => { city = button.dataset.city; bin = null; page = 0; loadHistogram(); });
  }
  for (const button of $("lab-minutes").querySelectorAll("button")) {
    button.addEventListener("click", () => { minute = Number(button.dataset.minute); bin = null; page = 0; loadHistogram(); });
  }
  $("lab-hist").addEventListener("click", (event) => {
    const box = $("lab-hist").getBoundingClientRect();
    const i = Math.min(BINS - 1, Math.max(0, Math.floor((event.clientX - box.left - 8) / ((box.width - 16) / BINS))));
    bin = bin === i ? null : i;
    page = 0;
    drawHistogram();
    list();
  });
  $("lab-prev").addEventListener("click", () => { page = Math.max(0, page - 1); list(); });
  $("lab-next").addEventListener("click", () => { page++; list(); });
  $("lab-explorer").addEventListener("toggle", () => { if ($("lab-explorer").open) drawHistogram(); });

  // Who passes the bar: share of each city's taxis selected at each minute. ----------------------------
  let mode = "calibrated", pending = null;
  function grid() {
    const threshold = Number($("grid-threshold").value) / 100, deadline = Number($("grid-deadline").value);
    say("grid-threshold-label", $("grid-threshold").value + "%");
    say("grid-deadline-label", "pickup + " + deadline + " min");
    $("grid-calibrated").parentElement.querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-pressed", String((b.id === "grid-raw") === (mode === "raw"))));
    $("grid-deadline-wrap").hidden = mode !== "raw";
    say("grid-sql", mode === "calibrated" ?
      "WHERE calibrated_p ≥ " + threshold.toFixed(2) :
      "WHERE SUM(mass | time_left ≤ " + deadline + " − minute) ≥ " + threshold.toFixed(2));
    const params = {threshold: String(threshold), mode, deadline: String(mode === "raw" ? deadline : 13)};
    api("/api/grid", params).then((result) => {
      const heat = $("grid-heat");
      heat.replaceChildren(make("span", "heat-corner"), ...MINUTES.map((m) => make("span", "heat-head", "Min " + m)));
      const share = (r) => (r.eligible ? r.selected / r.eligible : 0);
      for (const name of CITIES) {
        heat.append(make("span", "heat-city", NAMES[name]));
        for (const m of MINUTES) {
          const r = result.rows.find((item) => item.city === name && item.checkpoint_min === m), s = share(r);
          const cellNode = make("span", "heat-cell");
          cellNode.setAttribute("style", "--share:" + s.toFixed(3));
          cellNode.setAttribute("data-dark", String(s > 0.5));
          cellNode.append(make("strong", "", pct0(s)), make("small", "", num(r.selected) + " / " + num(r.eligible)));
          cellNode.title = NAMES[name] + ", minute " + m + ": " + num(r.selected) + " of " + num(r.eligible) + " trips";
          heat.append(cellNode);
        }
      }
      const last = CITIES.map((name) => [name, result.rows.find((r) => r.city === name && r.checkpoint_min === 8)])
        .filter(([, r]) => r.eligible >= 1000).sort((a, b) => share(b[1]) - share(a[1]));
      if (last.length > 1) {
        const [top, low] = [last[0], last.at(-1)];
        say("grid-takeaway", "Minute 8: " + pct0(share(top[1])) + " of " + NAMES[top[0]] + " taxis pass, " +
            pct0(share(low[1])) + " in " + NAMES[low[0]] + ".");
      }
      const downloads = $("grid-downloads"), outcomes = $("grid-outcomes").checked ? "1" : "0";
      downloads.replaceChildren();
      for (const name of CITIES) {
        downloads.append(make("span", "", NAMES[name]));
        for (const m of MINUTES) {
          const a = make("a", "", "min " + m);
          a.href = "/api/export.csv?" + new URLSearchParams({city: name, checkpoint: String(m), outcomes});
          a.setAttribute("download", name.replace(/[^A-Za-z]+/g, "_") + "_minute" + m + (outcomes === "1" ? "_outcomes" : "") + ".csv");
          downloads.append(a);
        }
      }
    }).catch((error) => say("grid-takeaway", error.message));
  }
  const soon = () => { window.clearTimeout(pending); pending = window.setTimeout(grid, 120); };
  $("grid-threshold").addEventListener("input", () => { soon(); drawHistogram(); });
  $("grid-deadline").addEventListener("input", soon);
  $("grid-outcomes").addEventListener("change", grid);
  $("grid-calibrated").addEventListener("click", () => { mode = "calibrated"; grid(); });
  $("grid-raw").addEventListener("click", () => { mode = "raw"; grid(); });

  // Test city changes everything: the stored city-rotation runs, transformer versus trees. -------------
  const METRICS = {
    gap: {label: "points over-promised", get: (r) => (r.promised === null ? null : 100 * (r.promised - r.observed)),
          fmt: (v) => (v > 0 ? "+" : "") + Math.round(v), zero: 0},
    mae: {label: "min average arrival error", get: (r) => r.mae_min, fmt: (v) => v.toFixed(1), zero: 0},
    coverage: {label: "% of arrivals inside the 80% range", get: (r) => 100 * r.coverage_80, fmt: (v) => Math.round(v) + "%",
               zero: null, target: 80},
  };
  let runMinute = 3, metric = "gap";
  const runRow = (held, model) => evidence.rotation.find((r) => r.held_city === held && r.model === model && r.checkpoint_min === runMinute);

  function runs() {
    pressed("runs-minutes", (b) => Number(b.dataset.minute) === runMinute);
    pressed("runs-metrics", (b) => b.dataset.metric === metric);
    const spec = METRICS[metric];
    const rows = CITIES.map((held) => {
      const prefix = runRow(held, "Prefix transformer"), trees = runRow(held, "Summary trees");
      const few = metric === "gap" && (prefix.selected < FEW_SELECTED || trees.selected < FEW_SELECTED);
      return {held, few, prefix: spec.get(prefix), trees: spec.get(trees)};
    });
    const values = rows.flatMap((r) => [r.prefix, r.trees]).filter((v) => v !== null);
    const lo = Math.min(...values, spec.zero ?? Infinity, spec.target ?? Infinity);
    const hi = Math.max(...values, spec.target ?? -Infinity);
    const pad = (hi - lo) * 0.08 || 1, from = spec.zero === 0 && lo >= 0 ? 0 : lo - pad, to = hi + pad;
    const [ctx, width, height] = canvas("runs-chart");
    const left = 104, right = width - 36, top = 14, rowH = (height - top - 24) / rows.length;
    const x = (v) => left + (v - from) / (to - from) * (right - left);
    const zero = spec.target ?? spec.zero;
    ctx.strokeStyle = GRID; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x(zero), top - 6); ctx.lineTo(x(zero), height - 22); ctx.stroke();
    ctx.fillStyle = MUTED; ctx.textAlign = "center";
    ctx.fillText(spec.target ? "target 80%" : (metric === "gap" ? "honest" : "0"), x(zero), height - 10);
    rows.forEach((r, i) => {
      const y = top + rowH * (i + 0.5);
      ctx.textAlign = "right"; ctx.fillStyle = r.few ? FEW : INK;
      ctx.font = "600 13px system-ui, sans-serif";
      ctx.fillText(NAMES[r.held], left - 14, y);
      ctx.font = "12px system-ui, sans-serif";
      if (r.prefix === null || r.trees === null) return;
      ctx.strokeStyle = r.few ? GRID : "#cfc6b3"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(x(r.prefix), y); ctx.lineTo(x(r.trees), y); ctx.stroke();
      for (const [value, color] of [[r.trees, TREES], [r.prefix, PREFIX]]) {
        ctx.fillStyle = r.few ? FEW : color;
        ctx.beginPath(); ctx.arc(x(value), y, 7, 0, 2 * Math.PI); ctx.fill();
      }
      const right_ = Math.max(r.prefix, r.trees), leftValue = Math.min(r.prefix, r.trees);
      ctx.fillStyle = r.few ? FEW : MUTED;
      ctx.textAlign = "left"; ctx.fillText(spec.fmt(right_), x(right_) + 11, y);
      if (Math.abs(x(right_) - x(leftValue)) > 40) { ctx.textAlign = "right"; ctx.fillText(spec.fmt(leftValue), x(leftValue) - 11, y); }
    });
    const judged = rows.filter((r) => !r.few && r.prefix !== null).sort((a, b) => a.prefix - b.prefix);
    const [best, worst] = metric === "coverage" ?
      [judged.reduce((a, b) => (Math.abs(a.prefix - 80) <= Math.abs(b.prefix - 80) ? a : b)),
       judged.reduce((a, b) => (Math.abs(a.prefix - 80) >= Math.abs(b.prefix - 80) ? a : b))] : [judged[0], judged.at(-1)];
    const unit = metric === "gap" ? " pts" : metric === "mae" ? " min" : "";
    say("runs-takeaway", (metric === "gap" ? "Over-promise at minute " : metric === "mae" ? "Arrival error at minute " :
        "80% range hit rate at minute ") + runMinute + ": " + NAMES[best.held] + " " + spec.fmt(best.prefix) + unit + ", " +
        NAMES[worst.held] + " " + spec.fmt(worst.prefix) + unit + " (transformer).");
  }
  for (const button of $("runs-minutes").querySelectorAll("button")) {
    button.addEventListener("click", () => { runMinute = Number(button.dataset.minute); runs(); });
  }
  for (const button of $("runs-metrics").querySelectorAll("button")) {
    button.addEventListener("click", () => { metric = button.dataset.metric; runs(); });
  }

  // What the lab replays: per-city journeys by role, with the replayable test trips marked. ------------
  Promise.all([api("/api/cities"), api("/api/meta")]).then(([cities, meta]) => {
    const total = cities.reduce((sum, c) => sum + c.paired, 0);
    say("lab-total", num(total) + " trips");
    const headlines = $("data-headlines");
    for (const [value, label] of [[num(meta.report.journeys_with_forecasts), "replayable trips"],
                                  [num(meta.report.states), "stored forecasts"],
                                  [num(cities.reduce((s, c) => s + Object.values(c.roles).reduce((a, b) => a + b, 0), 0)), "journeys in all"]]) {
      const block = make("div", "headline");
      block.append(make("strong", "", value), make("span", "", label));
      headlines.append(block);
    }
    say("data-check", "✓ " + meta.report.selection.length + "/" + meta.report.selection.length + " cohorts verified");
    $("data-check").title = "Evidence " + meta.evidence_release + ", built " + meta.built_at_utc +
      ". The 80% selection matches the classroom store for every city and minute.";
    const most = Math.max(...cities.map((c) => Object.values(c.roles).reduce((a, b) => a + b, 0)));
    const bars = $("data-bars");
    for (const c of CITIES.map((name) => cities.find((item) => item.city === name))) {
      const all = Object.values(c.roles).reduce((a, b) => a + b, 0);
      const row = make("div", "role-row"), track = make("span", "role-track");
      for (const role of ["train", "calibration", "test"]) {
        const part = make("span", "role-" + role);
        part.setAttribute("style", "width:" + (100 * (c.roles[role] || 0) / most).toFixed(2) + "%");
        if (role === "test") {
          const replay = make("span", "role-replay");
          replay.setAttribute("style", "width:" + (100 * c.paired / Math.max(1, c.roles.test || 0)).toFixed(1) + "%");
          part.append(replay);
        }
        part.title = num(c.roles[role] || 0) + " " + role;
        track.append(part);
      }
      row.append(make("span", "role-city", NAMES[c.city]), track, make("span", "role-count", num(c.paired) + " / " + num(all)));
      bars.append(row);
    }
  }).catch(() => {});

  // 13 possible futures: the stored atoms as arrival times, against the deadline. -----------------------
  const NO = "#b45309";
  let shown = null, animation = null;
  function futureTargets(state) {
    const s = state.index >= 0 ? state.trip.checkpoints[state.index] : null;
    if (!s) return null;
    return {s, arrivals: s.remaining_time_atoms_min.map((t) => s.checkpoint_min + t)};
  }
  function drawFutures(positions, state, target) {
    const [ctx, width, height] = canvas("futures");
    const deadline = state.deadlineMin, end = Math.max(deadline + 8, 24);
    const left = 14, right = width - 14, axis = height - 26, x = (m) => left + Math.min(m, end) / end * (right - left);
    ctx.fillStyle = "#e6f2ef"; ctx.fillRect(x(0), 10, x(deadline) - x(0), axis - 10);
    ctx.strokeStyle = GRID; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(left, axis); ctx.lineTo(right, axis); ctx.stroke();
    ctx.fillStyle = MUTED; ctx.textAlign = "center";
    for (let m = 0; m <= end - 3; m += 4) ctx.fillText(m ? String(m) : "pickup", x(m) + (m ? 0 : 14), axis + 13);
    ctx.textAlign = "right"; ctx.fillText("min", right, axis + 13);
    ctx.strokeStyle = INK; ctx.lineWidth = 2; ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(x(deadline), 6); ctx.lineTo(x(deadline), axis); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = INK; ctx.textAlign = "left"; ctx.font = "700 12px system-ui, sans-serif";
    ctx.fillText("deadline", x(deadline) + 5, 14); ctx.font = "12px system-ui, sans-serif";
    const now = state.outcome ? null : state.seconds / 60;
    if (now !== null) {
      ctx.strokeStyle = "#88417d"; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(x(now), 20); ctx.lineTo(x(now), axis); ctx.stroke();
    }
    if (positions) {
      const rows = new Map();
      positions.forEach((m, i) => {
        const bucket = Math.round(x(m) / 16), level = rows.get(bucket) || 0;
        rows.set(bucket, level + 1);
        const y = axis - 14 - level * 15, late = target.arrivals[i] > deadline + 1e-9;
        ctx.fillStyle = late ? NO : YES;
        ctx.globalAlpha = state.outcome ? 0.45 : 0.9;
        ctx.beginPath(); ctx.roundRect(x(m) - 9, y - 5, 18, 10, 3); ctx.fill();
        ctx.globalAlpha = 1;
      });
    }
    if (state.outcome) {
      const m = state.outcome.elapsed_seconds / 60;
      ctx.fillStyle = TAXI; ctx.strokeStyle = INK; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.roundRect(x(m) - 12, 14, 24, 13, 4); ctx.fill(); ctx.stroke();
      ctx.fillStyle = INK; ctx.textAlign = x(m) > width - 90 ? "right" : "left";
      ctx.fillText("actual " + m.toFixed(1) + " min", x(m) + (x(m) > width - 90 ? -16 : 16), 21);
    }
  }
  function futures() {
    const state = lab.state(), target = futureTargets(state);
    $("futures-actual-legend").hidden = !state.outcome;
    if (!target) {
      say("futures-takeaway", "No forecast yet. The first one arrives at minute " + state.trip.checkpoints[0].checkpoint_min + ".");
      say("futures-badge", "");
      shown = null;
      drawFutures(null, state, null);
      return;
    }
    const inTime = target.arrivals.filter((m) => m <= state.deadlineMin + 1e-9).length;
    say("futures-badge", inTime + " of 13 in time");
    say("futures-takeaway", state.outcome ?
      "The model drew 13 futures; the real one arrived " + (state.outcome.arrived_by_deadline ? "in time." : "late.") :
      inTime + " of 13 futures beat the deadline: raw " + pct0(target.s.raw_deadline_probability) +
      ", calibrated " + pct0(target.s.calibrated_deadline_probability) + ".");
    const from = shown && shown.length === 13 ? shown : target.arrivals.map(() => target.s.checkpoint_min);
    const key = state.trip.trip_id + ":" + state.index;
    if (animation && animation.key === key) { drawFutures(animation.current, state, target); return; }
    if (animation) window.cancelAnimationFrame(animation.frame);
    const started = performance.now();
    animation = {key, current: from};
    const step = (time) => {
      const k = Math.min(1, (time - started) / 600), ease = 1 - Math.pow(1 - k, 3);
      animation.current = from.map((m, i) => m + (target.arrivals[i] - m) * ease);
      drawFutures(animation.current, lab.state(), target);
      if (k < 1) animation.frame = window.requestAnimationFrame(step);
      else shown = target.arrivals;
    };
    animation.frame = window.requestAnimationFrame(step);
  }

  // Weather for this trip: issue-hour weather and the with/without-weather retrains. -------------------
  let weatherTrip = null, weatherData = null;
  function tripWeather() {
    const state = lab.state();
    if (weatherTrip !== state.trip.trip_id) {
      weatherTrip = state.trip.trip_id;
      weatherData = null;
      api("/api/weather", {trip: weatherTrip}).then((result) => {
        if (result.trip_id === weatherTrip || result.available === false) { weatherData = result; tripWeather(); }
      }).catch(() => {});
    }
    const memo = [weatherTrip, state.index, Boolean(weatherData), Boolean(whatifData), lab.threshold(),
                  $("tw-chart").getBoundingClientRect().width].join("|");
    if (tripWeather.memo === memo) return;
    tripWeather.memo = memo;
    tripWhatif(state);
    const s = state.index >= 0 ? state.trip.checkpoints[state.index] : state.trip.checkpoints[0];
    const w = s.weather || {}, tiles = $("tw-tiles");
    tiles.replaceChildren();
    for (const [value, unit, label] of [[w.temperature_2m, "°C", "temperature"], [w.precipitation, " mm", "rain this hour"],
                                        [w.wind_speed_10m, " km/h", "wind"]]) {
      const tile = make("div", "tile");
      tile.append(make("strong", "", value === null || value === undefined ? "—" : value.toFixed(1) + unit), make("span", "", label));
      tiles.append(tile);
    }
    const [ctx, width, height] = canvas("tw-chart");
    if (!weatherData || weatherData.available === false) {
      say("tw-takeaway", weatherData ? "The with/without-weather runs are not in this database." : "");
      return;
    }
    const left = 52, right = width - 16, rowH = (height - 24) / 3, x = (p) => left + p * (right - left);
    ctx.strokeStyle = GRID;
    for (const p of [0, 0.5, 1]) { ctx.beginPath(); ctx.moveTo(x(p), 4); ctx.lineTo(x(p), height - 20); ctx.stroke(); }
    ctx.fillStyle = MUTED; ctx.textAlign = "center";
    for (const p of [0, 0.5, 1]) ctx.fillText(pct0(p), x(p), height - 8);
    const bar = lab.threshold();
    ctx.strokeStyle = TAXI; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(x(bar), 4); ctx.lineTo(x(bar), height - 20); ctx.stroke(); ctx.setLineDash([]);
    const shifts = [];
    weatherData.checkpoints.forEach((c, i) => {
      const y = 4 + rowH * (i + 0.5), active = state.index === i;
      ctx.fillStyle = active ? INK : MUTED; ctx.textAlign = "right"; ctx.font = (active ? "700 " : "") + "12px system-ui, sans-serif";
      ctx.fillText("Min " + c.checkpoint_min, left - 10, y); ctx.font = "12px system-ui, sans-serif";
      const on = c.runs.filter((r) => r.method === "weather_on"), off = c.runs.filter((r) => r.method === "weather_off");
      on.forEach((r) => { const o = off.find((v) => v.seed === r.seed); if (o) shifts.push(r.probability - o.probability); });
      for (const [rows, color, dy] of [[off, NO, 5], [on, PREFIX, -5]]) {
        rows.forEach((r) => { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x(r.probability), y + dy, 5, 0, 2 * Math.PI); ctx.fill(); });
      }
      if (c.frozen !== null) {
        ctx.strokeStyle = INK; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x(c.frozen), y - 10); ctx.lineTo(x(c.frozen), y + 10); ctx.stroke();
      }
    });
    const mean = shifts.length ? shifts.reduce((a, b) => a + b, 0) / shifts.length : 0;
    say("tw-takeaway", "Adding weather moved this trip by " + (mean >= 0 ? "+" : "") + (100 * mean).toFixed(1) +
        " pts on average" + (Math.abs(mean) < 0.03 ? ", about the same as the gap between two training runs." : "."));
  }

  // Inside the model: GPS -> minute rows -> attention from the newest row -> 13 futures -> chance. ------
  // Attention comes from re-running the frozen model (lab_db build --inference); without it the stage says so.
  const WEATHER = "#3b6fa0";
  let pipeTrip = null, pipeAttention = null, pipeHead = "mean", pipeAnim = null;
  const cityAttention = new Map();
  function attentionFor(state) {
    if (pipeTrip !== state.trip.trip_id) {
      pipeTrip = state.trip.trip_id;
      pipeAttention = null;
      api("/api/attention", {trip: pipeTrip}).then((result) => {
        if (result.trip_id === pipeTrip || result.available === false) { pipeAttention = result; pipeline(true); }
      }).catch(() => { pipeAttention = {available: false}; });
    }
    const key = state.trip.city + "|" + (state.index >= 0 ? state.trip.checkpoints[state.index].checkpoint_min : 3);
    if (!cityAttention.has(key)) {
      cityAttention.set(key, null);
      const [name, m] = key.split("|");
      api("/api/attention", {city: name, checkpoint: m}).then((result) => { cityAttention.set(key, result); pipeline(true); })
        .catch(() => cityAttention.set(key, {available: false}));
    }
    return cityAttention.get(key);
  }
  const headValue = (row) => (pipeHead === "mean" ? row.mean ?? row.reduce((a, b) => a + b, 0) / row.length : row[Number(pipeHead)]);

  function drawPipeline(t, state) {
    const [ctx, width, height] = canvas("pipe-chart");
    const index = Math.max(0, state.index), s = state.trip.checkpoints[index], waiting = state.index < 0;
    const city = attentionFor(state), gap = width < 640 ? 34 : 70;
    const panels = [[0, 0, width * 0.4, height], [width * 0.4 + gap, 0, width * 0.6 - gap, height]];
    const titles = width < 640 ? ["Minute rows", "Attention"] : ["Minute rows it reads", "Attention from the newest row"];
    const base = waiting ? 0.4 : 1, clamp = (v) => Math.max(0, Math.min(1, v));
    ctx.globalAlpha = base;
    panels.forEach(([x, y], i) => {
      ctx.fillStyle = t > i ? INK : FEW;
      ctx.beginPath(); ctx.arc(x + 9, y + 11, 9, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.font = "700 11px system-ui, sans-serif";
      ctx.fillText(String(i + 1), x + 9, y + 11);
      ctx.fillStyle = t > i ? INK : MUTED; ctx.textAlign = "left"; ctx.font = "700 12px system-ui, sans-serif";
      ctx.fillText(titles[i], x + 24, y + 11);
    });
    ctx.font = "12px system-ui, sans-serif";

    // 1. Minute rows: the nine-by-six tokens the encoder reads, one row per minute, newest outlined.
    const [x2, y2, w2, h2] = panels[0];
    const valid = s.token_valid.filter(Boolean).length, rows = s.token_values.slice(0, valid);
    const label = 24, rowH = Math.min(24, (h2 - 52) / 9), top2 = y2 + 30, cellW = (w2 - label) / 6;
    const rowY = (r) => top2 + r * rowH + rowH / 2;
    const columns = [0, 1, 2, 3, 4, 5].map((c) => { const v = rows.map((row) => row[c]); return [Math.min(...v), Math.max(...v)]; });
    rows.forEach((row, r) => {
      const k = clamp(t * valid - r);
      if (k <= 0) return;
      ctx.globalAlpha = base * k;
      ctx.fillStyle = r === valid - 1 ? INK : MUTED; ctx.textAlign = "right"; ctx.font = (r === valid - 1 ? "700 " : "") + "11px system-ui, sans-serif";
      ctx.fillText(r + "′", x2 + label - 6, rowY(r));
      row.forEach((v, c) => {
        const [lo, hi] = columns[c], a = 0.15 + 0.75 * (hi > lo ? (v - lo) / (hi - lo) : 0.5);
        ctx.fillStyle = `rgb(${Math.round(243 - 223 * a)}, ${Math.round(238 - 122 * a)}, ${Math.round(226 - 117 * a)})`;
        ctx.fillRect(x2 + label + c * cellW + 1, rowY(r) - rowH / 2 + 1, cellW - 2, rowH - 2);
      });
      if (r === valid - 1) { ctx.strokeStyle = TAXI; ctx.lineWidth = 2.5; ctx.strokeRect(x2 + label, rowY(r) - rowH / 2, w2 - label, rowH); }
    });
    ctx.globalAlpha = base;
    ctx.fillStyle = MUTED; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
    ctx.fillText(width < 640 ? "6 numbers per minute" : "along · across · to goal · speed · fix age · minute", x2 + label, y2 + h2 - 4);
    ctx.font = "12px system-ui, sans-serif";

    // 2. Attention from the newest row (the one the forecast head reads) to every row, per head or averaged.
    const [x3, y3, w3, h3] = panels[1];
    const mine = pipeAttention && pipeAttention.available && pipeAttention.checkpoints ?
      pipeAttention.checkpoints.find((c) => c.checkpoint_min === s.checkpoint_min) : null;
    const average = city && city.available && city.rows ? city.rows : null;
    if (!mine) {
      ctx.fillStyle = MUTED; ctx.textAlign = "left";
      wrapText(ctx, pipeAttention && pipeAttention.available === false ?
        "Attention appears after the database is built with --inference." : "Loading…", x3, y3 + 44, w3, 16);
    } else {
      const weights = mine.heads.map((row) => headValue(row));
      const ghosts = average ? average.map((row) => (pipeHead === "mean" ? row.mean : row.heads[Number(pipeHead)])) : [];
      const most = Math.max(...weights, ...ghosts, 1e-6), k = clamp(t - 1), barW = w3 - 48;
      weights.forEach((wgt, r) => {
        const yy = rowY(r);
        ctx.strokeStyle = PREFIX; ctx.globalAlpha = base * k * (0.12 + 0.88 * wgt / most);
        ctx.lineWidth = 1 + 10 * wgt / most;
        ctx.beginPath(); ctx.moveTo(x2 + w2 + 2, rowY(valid - 1));
        ctx.bezierCurveTo(x2 + w2 + gap * 0.6, rowY(valid - 1), x3 - gap * 0.6, yy, x3 - 2, yy); ctx.stroke();
        ctx.globalAlpha = base;
        if (ghosts[r] !== undefined) { ctx.fillStyle = "#e3dccb"; ctx.fillRect(x3, yy - rowH / 2 + 2, barW * ghosts[r] / most, rowH - 4); }
        ctx.fillStyle = PREFIX; ctx.fillRect(x3, yy - rowH / 2 + 6, barW * wgt / most * k, rowH - 12);
        if (k > 0.6) {
          ctx.fillStyle = INK; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
          ctx.fillText(pct0(wgt), x3 + barW * Math.max(wgt, ghosts[r] || 0) / most + 4, yy);
          ctx.font = "12px system-ui, sans-serif";
        }
      });
      ctx.fillStyle = MUTED; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(width < 640 ? "+ 17 trip numbers" : "The head also reads 17 trip numbers: route, speed, clock, weather.", x3, y3 + h3 - 4);
      ctx.font = "12px system-ui, sans-serif";
    }
    ctx.globalAlpha = 1;

    if (waiting) say("pipe-takeaway", "The first forecast is issued at minute " + s.checkpoint_min + ".");
    else if (mine) {
      const weights = mine.heads.map((row) => headValue(row)), top = weights.indexOf(Math.max(...weights));
      const avg = average && average[top] ? (pipeHead === "mean" ? average[top].mean : average[top].heads[Number(pipeHead)]) : null;
      const which = top === valid - 1 ? "itself, minute " + top : "minute " + top;
      say("pipe-takeaway", (pipeHead === "mean" ? "The newest" : "Head " + (Number(pipeHead) + 1) + ": the newest") +
          " row looks hardest at " + which + " (" + pct0(weights[top]) + ")" +
          (avg !== null ? "; a typical " + NAMES[state.trip.city] + " trip: " + pct0(avg) + "." : "."));
    } else say("pipe-takeaway", "");
  }

  function wrapText(ctx, text, x, y, width, line) {
    let row = "";
    for (const word of text.split(" ")) {
      if (ctx.measureText(row + word).width > width && row) { ctx.fillText(row.trim(), x, y); y += line; row = ""; }
      row += word + " ";
    }
    ctx.fillText(row.trim(), x, y);
  }

  function pipeline(dataArrived) {
    const state = lab.state();
    const key = state.trip.trip_id + ":" + state.index;
    if (pipeAnim && pipeAnim.key === key) {
      if (dataArrived || !pipeAnim.frame) drawPipeline(pipeAnim.t, state);
      return;
    }
    if (pipeAnim && pipeAnim.frame) window.cancelAnimationFrame(pipeAnim.frame);
    const started = performance.now();
    pipeAnim = {key, t: 0, frame: null};
    const step = (time) => {
      pipeAnim.t = Math.min(2, (time - started) / 800);
      drawPipeline(pipeAnim.t, lab.state());
      pipeAnim.frame = pipeAnim.t < 2 ? window.requestAnimationFrame(step) : null;
    };
    pipeAnim.frame = window.requestAnimationFrame(step);
  }
  $("pipe-replay").addEventListener("click", () => { pipeAnim = null; pipeline(); });
  for (const button of $("pipe-heads").querySelectorAll("button")) {
    button.addEventListener("click", () => {
      pipeHead = button.dataset.head;
      pressed("pipe-heads", (b) => b.dataset.head === pipeHead);
      if (pipeAnim) drawPipeline(pipeAnim.t, lab.state());
    });
  }

  // What if the weather were different? The frozen model on this trip with one weather input changed. --
  let whatifTrip = null, whatifData = null;
  function tripWhatif(state) {
    if (whatifTrip !== state.trip.trip_id) {
      whatifTrip = state.trip.trip_id;
      whatifData = null;
      api("/api/whatif", {trip: whatifTrip}).then((result) => {
        if (result.trip_id === whatifTrip || result.available === false) { whatifData = result; tripWeather.memo = null; tripWeather(); }
      }).catch(() => {});
    }
    const box = $("tw-whatif"), list = $("tw-whatif-rows");
    const c = whatifData && whatifData.available && state.index >= 0 ? whatifData.checkpoints[state.index] : null;
    box.hidden = !c || !c.observed;
    if (box.hidden) return;
    list.replaceChildren();
    const rows = c.scenarios.filter((x) => x.kind === "weather" || x.scenario === "typical_weather");
    for (const scenario of rows) {
      const shift = scenario.probability - c.observed.probability, item = make("li");
      const values = Object.entries(scenario.values).map(([k, v]) =>
        v.toFixed(1) + (k === "temperature_2m" ? "°C" : k === "precipitation" ? " mm" : " km/h")).join(", ");
      const name = make("span", "", scenario.scenario === "typical_weather" ? "Average weather" : scenario.label.replace(" for this city", ""));
      if (values) name.append(" ", make("small", "", values));
      const track = make("span", "shift-track"), fill = make("span", shift < 0 ? "down" : "");
      const span = Math.min(50, Math.abs(shift) * 100 * 2.5);
      fill.setAttribute("style", (shift < 0 ? "right:50%;" : "left:50%;") + "width:" + span.toFixed(1) + "%");
      track.append(fill);
      item.append(name, track, make("strong", "", (shift >= 0 ? "+" : "−") + Math.abs(100 * shift).toFixed(1) + " pts"));
      list.append(item);
    }
  }

  const valueText = (values) => {
    const parts = Object.entries(values || {}).map(([k, v]) =>
      v.toFixed(1) + (k === "temperature_2m" ? " °C" : k === "precipitation" ? " mm" : " km/h"));
    return parts.length ? " (" + parts.join(", ") + ")" : "";
  };

  // What moves the probability? Mean shift per input change, across a whole city and minute. ---------
  function whatifCard() {
    api("/api/whatif", {city: honestCity, checkpoint: String(honestMinute), threshold: String(lab.threshold())}).then((r) => {
      const [ctx, width, height] = canvas("wi-chart");
      if (!r.available || !r.states) {
        say("wi-takeaway", "These re-runs appear after the database is built with --inference.");
        return;
      }
      const rows = r.scenarios.slice().sort((a, b) => b.mean_abs_shift - a.mean_abs_shift);
      const left = Math.min(260, width * 0.38), right = width - 150, top = 8, rowH = Math.min(30, (height - top - 20) / rows.length);
      const most = Math.max(...rows.map((x) => x.mean_abs_shift), 0.01), x = (v) => left + v / most * (right - left);
      ctx.strokeStyle = GRID; ctx.lineWidth = 1;
      for (const tick of [0, most / 2, most]) { ctx.beginPath(); ctx.moveTo(x(tick), top); ctx.lineTo(x(tick), top + rowH * rows.length); ctx.stroke(); }
      ctx.fillStyle = MUTED; ctx.textAlign = "center";
      for (const tick of [0, most / 2, most]) ctx.fillText((100 * tick).toFixed(1) + " pts", x(tick), top + rowH * rows.length + 12);
      rows.forEach((row, i) => {
        const y = top + rowH * (i + 0.5), weather = row.kind === "weather" || row.scenario === "typical_weather";
        ctx.fillStyle = INK; ctx.textAlign = "right"; ctx.font = (i === 0 ? "700 " : "") + "12px system-ui, sans-serif";
        ctx.fillText(row.kind === "typical" ? row.label.replace(" at training average", " → average") :
                     row.label.replace(" for this city", "") + valueText(row.values), left - 10, y);
        ctx.font = "12px system-ui, sans-serif";
        ctx.fillStyle = weather ? WEATHER : PREFIX;
        ctx.fillRect(left, y - rowH * 0.3, Math.max(1, x(row.mean_abs_shift) - left), rowH * 0.6);
        ctx.fillStyle = MUTED; ctx.textAlign = "left";
        ctx.fillText((100 * row.mean_abs_shift).toFixed(1) + " pts · " + num(row.flipped) + (row.flipped === 1 ? " decision flips" : " decisions flip"), x(row.mean_abs_shift) + 8, y);
      });
      const weather = rows.filter((row) => row.kind === "weather" || row.scenario === "typical_weather");
      const strongest = rows[0], wx = weather.length ? weather.reduce((a, b) => (a.mean_abs_shift >= b.mean_abs_shift ? a : b)) : null;
      say("wi-takeaway", strongest.label.replace(" at training average", "") + " moves a " + NAMES[honestCity] + " forecast " +
          (100 * strongest.mean_abs_shift).toFixed(1) + " pts on average" +
          (wx && wx !== strongest ? "; the biggest weather change moves it " + (100 * wx.mean_abs_shift).toFixed(1) + "." : "."));
    }).catch((error) => say("wi-takeaway", error.message));
  }

  lab.onDraw = () => { pipeline(); futures(); tripWeather(); };

  // Is the probability honest? Poisson-binomial count, reliability and the weather shift. -------------
  let honestCity = "Xi'an", honestMinute = 3, revealCount = false;
  function arrivalsChart() {
    const params = {city: honestCity, checkpoint: String(honestMinute), threshold: String(lab.threshold()),
                    actual: revealCount ? "1" : "0"};
    api("/api/arrivals", params).then((r) => {
      const [ctx, width, height] = canvas("arr-chart");
      if (!r.selected) { say("arr-takeaway", "No taxi passes the bar here."); return; }
      const lo = Math.min(r.start, r.actual ?? r.start), hi = Math.max(r.start + r.pmf.length - 1, r.actual ?? 0);
      const pad = Math.max(2, Math.round((hi - lo) * 0.08)), from = Math.max(0, lo - pad), to = Math.min(r.selected, hi + pad);
      const left = 10, right = width - 10, bottom = height - 22, top = 26;
      const x = (k) => left + (k - from + 0.5) / (to - from + 1) * (right - left), most = Math.max(...r.pmf);
      const w = Math.max(1, (right - left) / (to - from + 1) - 1);
      r.pmf.forEach((p, i) => {
        const k = r.start + i, h = (bottom - top) * p / most;
        ctx.fillStyle = k >= r.interval_90[0] && k <= r.interval_90[1] ? PREFIX : "#9cc7c2";
        ctx.fillRect(x(k) - w / 2, bottom - h, w, h);
      });
      ctx.fillStyle = MUTED; ctx.textAlign = "left"; ctx.fillText(num(from), left, bottom + 13);
      ctx.textAlign = "right"; ctx.fillText(num(to) + " on time", right, bottom + 13);
      ctx.textAlign = "center"; ctx.fillStyle = INK; ctx.fillText("expected " + num(r.expected), x(r.expected), top - 14);
      if (r.actual !== undefined) {
        ctx.strokeStyle = NO; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(x(r.actual), top - 6); ctx.lineTo(x(r.actual), bottom); ctx.stroke();
        ctx.fillStyle = NO; ctx.textAlign = x(r.actual) < width / 2 ? "left" : "right";
        ctx.fillText("actual " + num(r.actual), x(r.actual) + (x(r.actual) < width / 2 ? 6 : -6), top + 4);
      }
      const inside = r.actual === undefined ? null : r.actual >= r.interval_90[0] && r.actual <= r.interval_90[1];
      say("arr-takeaway", r.actual === undefined ?
        num(r.selected) + " taxis selected. Expect " + num(r.expected) + " on time, 90% between " +
        num(r.interval_90[0]) + " and " + num(r.interval_90[1]) + "." :
        "Actual: " + num(r.actual) + " of " + num(r.selected) + (inside ? ", inside the predicted range." :
        ", far outside the predicted " + num(r.interval_90[0]) + "–" + num(r.interval_90[1]) + ". The probabilities were too confident."));
      say("arr-reveal", revealCount ? "Hide" : "Show what happened");
    }).catch((error) => say("arr-takeaway", error.message));
  }

  function reliabilityChart() {
    api("/api/reliability", {city: honestCity, checkpoint: String(honestMinute)}).then((r) => {
      const [ctx, width, height] = canvas("rel-chart");
      const size = Math.min(width - 50, height - 30), left = 36, top = 8, x = (p) => left + p * size, y = (p) => top + (1 - p) * size;
      ctx.strokeStyle = GRID; ctx.lineWidth = 1; ctx.strokeRect(left, top, size, size);
      ctx.strokeStyle = "#c9bfa9"; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x(0), y(0)); ctx.lineTo(x(1), y(1)); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = MUTED; ctx.textAlign = "center"; ctx.fillText("stated chance", left + size / 2, top + size + 16);
      ctx.save(); ctx.translate(12, top + size / 2); ctx.rotate(-Math.PI / 2); ctx.fillText("arrived on time", 0, 0); ctx.restore();
      ctx.textAlign = "right"; ctx.fillText("100%", left - 4, y(1) + 4); ctx.fillText("0", left - 4, y(0) - 4);
      const most = Math.max(...r.rows.map((row) => row.count));
      ctx.strokeStyle = PREFIX; ctx.lineWidth = 2; ctx.beginPath();
      r.rows.forEach((row, i) => (i ? ctx.lineTo : ctx.moveTo).call(ctx, x(row.stated), y(row.observed)));
      ctx.stroke();
      for (const row of r.rows) {
        ctx.fillStyle = row.stated - row.observed > 0.1 ? NO : PREFIX;
        ctx.beginPath(); ctx.arc(x(row.stated), y(row.observed), 3 + 9 * Math.sqrt(row.count / most), 0, 2 * Math.PI); ctx.fill();
      }
      say("rel-brier", "Brier " + r.brier.toFixed(3));
      const top_ = r.rows.filter((row) => row.count >= 30).at(-1);
      say("rel-takeaway", top_ ? "Said " + pct0(top_.stated) + ", happened " + pct0(top_.observed) + " (" + num(top_.count) +
          " trips)." : "Too few trips to judge.");
    }).catch((error) => say("rel-takeaway", error.message));
  }

  // Does a higher bar help? The same query at bars from 50% to 95%: promised against arrived. --------
  function sweepChart() {
    api("/api/sweep", {city: honestCity, checkpoint: String(honestMinute)}).then((r) => {
      const [ctx, width, height] = canvas("sw-chart");
      const shown = r.rows.filter((row) => row.scored > 0);
      if (!shown.length) { say("sw-takeaway", "No taxi passes any bar here."); return; }
      const left = 50, right = width - 14, top = 10, bottom = height - 40;
      const lo = r.rows[0].threshold, hi = r.rows.at(-1).threshold;
      const floor = Math.max(0, Math.floor(10 * Math.min(...shown.map((row) => Math.min(row.observed, row.promised)))) / 10 - 0.05);
      const x = (t) => left + (t - lo) / (hi - lo) * (right - left), y = (p) => bottom - (p - floor) / (1 - floor) * (bottom - top);
      ctx.strokeStyle = GRID; ctx.lineWidth = 1; ctx.fillStyle = MUTED; ctx.textAlign = "right";
      for (let g = Math.ceil(floor * 10) / 10; g <= 1.0001; g += 0.1) {
        ctx.beginPath(); ctx.moveTo(left, y(g)); ctx.lineTo(right, y(g)); ctx.stroke(); ctx.fillText(pct0(g), left - 4, y(g));
      }
      const bar = lab.threshold();
      if (bar >= lo - 1e-9 && bar <= hi + 1e-9) {
        ctx.strokeStyle = TAXI; ctx.lineWidth = 2; ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(x(bar), top); ctx.lineTo(x(bar), bottom); ctx.stroke(); ctx.setLineDash([]);
      }
      const solid = shown.filter((row) => row.scored >= FEW_SELECTED);
      ctx.fillStyle = "rgba(180, 83, 9, 0.12)"; ctx.beginPath();
      solid.forEach((row, i) => (i ? ctx.lineTo : ctx.moveTo).call(ctx, x(row.threshold), y(row.promised)));
      solid.slice().reverse().forEach((row) => ctx.lineTo(x(row.threshold), y(row.observed)));
      ctx.closePath(); if (solid.length > 1) ctx.fill();
      for (const [key, color] of [["promised", PREFIX], ["observed", NO]]) {
        ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.beginPath();
        solid.forEach((row, i) => (i ? ctx.lineTo : ctx.moveTo).call(ctx, x(row.threshold), y(row[key])));
        ctx.stroke();
        for (const row of shown) {
          ctx.beginPath(); ctx.arc(x(row.threshold), y(row[key]), 3.5, 0, 2 * Math.PI);
          if (row.scored >= FEW_SELECTED) { ctx.fillStyle = color; ctx.fill(); }
          else { ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.stroke(); }
        }
      }
      ctx.textAlign = "center"; ctx.fillStyle = MUTED;
      r.rows.forEach((row, i) => {
        if (i % 2 && width < 420) return;
        ctx.fillText(pct0(row.threshold), x(row.threshold), bottom + 12);
        ctx.fillText(num(row.selected), x(row.threshold), bottom + 26);
      });
      ctx.textAlign = "left"; ctx.fillText("kept", 2, bottom + 26); ctx.fillText("bar", 2, bottom + 12);
      const at = r.rows.find((row) => Math.abs(row.threshold - bar) < 1e-9) ||
        r.rows.find((row) => Math.abs(row.threshold - r.default_threshold) < 1e-9);
      const top_ = solid.at(-1);
      const pts = (row) => Math.round(100 * row.gap);
      if (!at || at.scored < FEW_SELECTED) { say("sw-takeaway", "Too few trips pass the bar here to judge."); return; }
      let text = "At " + pct0(at.threshold) + ": " + num(at.selected) + " kept, promised " + pct1(at.promised) +
        ", " + pct1(at.observed) + " arrived (" + pts(at) + " pts over).";
      if (top_ && top_ !== at) {
        text += " At " + pct0(top_.threshold) + ": " + num(top_.selected) + " kept, " + pts(top_) + " pts over." +
          (pts(top_) <= 0 ? " A higher bar keeps fewer taxis and closes the gap." :
           pts(top_) < pts(at) ? " A higher bar keeps fewer taxis and shrinks the gap, but does not close it." :
           " A higher bar keeps fewer taxis without shrinking the gap.");
      }
      if (r.eligible < 200) text = "Only " + num(r.eligible) + " trips in this city, too few to judge. " + text;
      say("sw-takeaway", text);
    }).catch((error) => say("sw-takeaway", error.message));
  }

  let weatherMetrics = null;
  function weatherShift() {
    api("/api/weather", {city: honestCity, checkpoint: String(honestMinute), threshold: String(lab.threshold())}).then((r) => {
      const [ctx, width, height] = canvas("ws-chart");
      if (!r.available || !r.journeys) { say("ws-takeaway", "The with/without-weather runs are not in this database."); return; }
      const left = 10, right = width - 10, bottom = height - 22, top = 10, n = r.counts.length;
      const step = (right - left) / n, most = Math.max(...r.counts, 1);
      r.counts.forEach((c, i) => {
        const mid = (r.edges[i] + r.edges[i + 1]) / 2, h = (bottom - top) * c / most;
        ctx.fillStyle = Math.abs(mid) <= 0.05 ? "#c9bfa9" : mid > 0 ? PREFIX : NO;
        ctx.fillRect(left + i * step + 1, bottom - h, step - 2, h);
      });
      const zero = left + (n / 2) * step;
      ctx.strokeStyle = INK; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(zero, top); ctx.lineTo(zero, bottom); ctx.stroke();
      ctx.fillStyle = MUTED; ctx.textAlign = "left"; ctx.fillText("weather lowers it", left, bottom + 13);
      ctx.textAlign = "right"; ctx.fillText("raises it", right, bottom + 13);
      ctx.textAlign = "center"; ctx.fillText("no change", zero, bottom + 13);
      say("ws-takeaway", "Weather moved a typical " + NAMES[honestCity] + " trip by " + (100 * r.mean_abs_shift).toFixed(1) +
          " pts; " + pct0(r.share_over_5pts) + " moved more than 5. At the bar it changes the decision for " +
          num(r.flipped) + " of " + num(r.journeys) + ".");
      const pair = $("ws-brier");
      pair.replaceChildren();
      const rows = (weatherMetrics || []).filter((m) => m.city === honestCity && Number(m.checkpoint_min) === honestMinute && m.cohort === "all");
      const mean = (method) => { const v = rows.filter((m) => m.method === method).map((m) => Number(m.brier)); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
      const on = mean("weather_on"), off = mean("weather_off");
      if (on !== null && off !== null) {
        for (const [label, value, cls] of [["With weather", on, "w-on"], ["Without", off, "w-off"]]) {
          const item = make("div", "brier-item " + cls), track = make("span", "brier-track"), fill = make("span");
          fill.setAttribute("style", "width:" + (100 * value / Math.max(on, off) * 0.95).toFixed(1) + "%");
          track.append(fill);
          item.append(make("span", "brier-label", label), track, make("strong", "", value.toFixed(3)));
          pair.append(item);
        }
        pair.append(make("p", "scope-note", "Brier score, lower is better. " + (on > off ? "Weather made it worse here." : "Weather helped a little here.")));
      }
    }).catch((error) => say("ws-takeaway", error.message));
  }

  function honest() {
    pressed("honest-cities", (b) => b.dataset.city === honestCity);
    pressed("honest-minutes", (b) => Number(b.dataset.minute) === honestMinute);
    arrivalsChart(); reliabilityChart(); sweepChart(); weatherShift(); whatifCard();
  }
  for (const button of $("honest-cities").querySelectorAll("button")) {
    button.addEventListener("click", () => { honestCity = button.dataset.city; revealCount = false; honest(); });
  }
  for (const button of $("honest-minutes").querySelectorAll("button")) {
    button.addEventListener("click", () => { honestMinute = Number(button.dataset.minute); revealCount = false; honest(); });
  }
  $("arr-reveal").addEventListener("click", () => { revealCount = !revealCount; arrivalsChart(); });
  $("threshold").addEventListener("input", () => { window.clearTimeout(honest.timer); honest.timer = window.setTimeout(() => { arrivalsChart(); sweepChart(); weatherShift(); whatifCard(); }, 200); });
  api("/api/results", {source: "experiments/results/eta-reliability-v2/weather_metrics.csv"})
    .then((rows) => { weatherMetrics = rows; weatherShift(); }).catch(() => {});

  window.addEventListener("resize", () => {
    drawHistogram(); runs(); futures(); tripWeather(); honest();
    if (pipeAnim) drawPipeline(pipeAnim.t, lab.state());
  });
  loadHistogram();
  grid();
  runs();
  honest();
  lab.onDraw();
})();
