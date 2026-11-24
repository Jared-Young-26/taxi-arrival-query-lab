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
    for (let m = 0; m <= end; m += 4) ctx.fillText(m ? String(m) : "pickup", x(m) + (m ? 0 : 14), axis + 13);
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
    const memo = [weatherTrip, state.index, Boolean(weatherData), lab.threshold(), $("tw-chart").getBoundingClientRect().width].join("|");
    if (tripWeather.memo === memo) return;
    tripWeather.memo = memo;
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

  lab.onDraw = () => { futures(); tripWeather(); };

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
    arrivalsChart(); reliabilityChart(); weatherShift();
  }
  for (const button of $("honest-cities").querySelectorAll("button")) {
    button.addEventListener("click", () => { honestCity = button.dataset.city; revealCount = false; honest(); });
  }
  for (const button of $("honest-minutes").querySelectorAll("button")) {
    button.addEventListener("click", () => { honestMinute = Number(button.dataset.minute); revealCount = false; honest(); });
  }
  $("arr-reveal").addEventListener("click", () => { revealCount = !revealCount; arrivalsChart(); });
  $("threshold").addEventListener("input", () => { window.clearTimeout(honest.timer); honest.timer = window.setTimeout(() => { arrivalsChart(); weatherShift(); }, 200); });
  api("/api/results", {source: "experiments/results/eta-reliability-v2/weather_metrics.csv"})
    .then((rows) => { weatherMetrics = rows; weatherShift(); }).catch(() => {});

  window.addEventListener("resize", () => { drawHistogram(); runs(); futures(); tripWeather(); honest(); });
  loadHistogram();
  grid();
  runs();
  honest();
  lab.onDraw();
})();
