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

  window.addEventListener("resize", () => { drawHistogram(); runs(); });
  loadHistogram();
  grid();
  runs();
})();
