"use strict";

const element = (id) => document.getElementById(id);
const text = (id, value) => { element(id).textContent = value; };
const pct = (value) => (100 * value).toFixed(2) + "%";
const pct1 = (value) => (100 * value).toFixed(1) + "%";
const pct0 = (value) => Math.round(100 * value) + "%";
const count = (value) => Math.round(value).toLocaleString("en-US");
const trips = (value) => count(value) + (Math.round(value) === 1 ? " trip" : " trips");
const utc = (value) => new Date(value).toISOString().slice(11, 19) + " UTC";
const clockLabel = (seconds) => Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2, "0");
const COLORS = {ink: "#13202a", muted: "#475763", grid: "#ebe5d8", path: "#237395", now: "#88417d", goal: "#a66b18",
  later: "#677d90", yes: "#0f5f59", no: "#b45309", taxi: "#f2b705", taxiLine: "#d89c00", promise: "#c9bfa9",
  cell: [242, 183, 5]};
const CITY_ORDER = ["Porto", "San Francisco", "Chengdu", "Xi'an"];
const CITY_NAMES = {"Porto": "Porto", "San Francisco": "San Francisco", "Chengdu": "Chengdu", "Xi'an": "Xi’an"};
const MODELS = {prefix: "Prefix transformer", trees: "Summary trees"};
const TOKEN_COLUMNS = [["along", "km", 2], ["across", "km", 2], ["to goal", "km", 2], ["speed", "km/h", 1], ["fix age", "s", 0],
  ["time", "min", 2]];
// Playback: 50 ms ticks, 1.5 trip-seconds per tick (8 trip minutes in about 16 s), with a short hold when a forecast is issued.
const TRIP_SLOTS = 6;
const tripLabel = (item) => (CITY_NAMES[item.city] || item.city) + " #" + item.trip_id.split(":").at(-1).slice(-6);
const TICK_MS = 50, TRIP_SECONDS_PER_TICK = 1.5, HOLD_TICKS = 22, FEW_SELECTED = 30;

function kmBetween(a, b) {
  const rad = Math.PI / 180, dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

function canvasArea(id) {
  const canvas = element(id);
  const {width, height} = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.font = "12px system-ui, sans-serif";
  ctx.textBaseline = "middle";
  return {ctx, width, height};
}

function stroke(ctx, points, color, width, dash = []) {
  if (!points.length) return;
  ctx.beginPath();
  ctx.lineWidth = width;
  ctx.strokeStyle = color;
  ctx.setLineDash(dash);
  ctx.moveTo(...points[0]);
  for (const point of points.slice(1)) ctx.lineTo(...point);
  ctx.stroke();
  ctx.setLineDash([]);
}

function dot(ctx, [x, y], radius, color) {
  ctx.beginPath();
  ctx.fillStyle = color;
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.fill();
}

function label(ctx, value, x, y, color = COLORS.muted, align = "left", font = "12px system-ui, sans-serif") {
  ctx.fillStyle = color;
  ctx.textAlign = align;
  ctx.font = font;
  ctx.fillText(value, x, y);
  ctx.textAlign = "left";
}

function box(ctx, x, y, w, h, color) {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, w, h);
}

// Position on the recorded path at a trip time. Between two fixes the car is drawn on the straight
// line joining them: a display interpolation only. The model reads the fixes, never these points.
function positionAt(fixes, seconds) {
  let i = 0;
  while (i + 1 < fixes.length && fixes[i + 1].elapsed_seconds <= seconds) i++;
  const a = fixes[i], b = fixes[Math.min(i + 1, fixes.length - 1)];
  const span = b.elapsed_seconds - a.elapsed_seconds;
  const share = span > 0 ? Math.min(1, Math.max(0, (seconds - a.elapsed_seconds) / span)) : 0;
  return {i, lon: a.lon + (b.lon - a.lon) * share, lat: a.lat + (b.lat - a.lat) * share};
}

// The frame is fixed to the whole recorded trip so the car always drives across the same map.
function drawGps({fixes, seconds, frame, goal, later, arrived}) {
  const {ctx, width, height} = canvasArea("map");
  const west = Math.min(...frame.map((p) => p.lon)), east = Math.max(...frame.map((p) => p.lon));
  const south = Math.min(...frame.map((p) => p.lat)), north = Math.max(...frame.map((p) => p.lat));
  const longitudeScale = Math.cos((north + south) * Math.PI / 360);
  const scale = Math.min((width - 90) / Math.max((east - west) * longitudeScale, .0001),
                         (height - 70) / Math.max(north - south, .0001));
  const project = (p) => [
    width / 2 + (p.lon - (east + west) / 2) * longitudeScale * scale,
    height / 2 - (p.lat - (north + south) / 2) * scale,
  ];
  for (let x = 22; x < width; x += 28) stroke(ctx, [[x, 1], [x, height - 1]], COLORS.grid, 1);
  for (let y = 20; y < height; y += 28) stroke(ctx, [[1, y], [width - 1, y]], COLORS.grid, 1);
  label(ctx, "N ↑", 11, 14);
  const here = positionAt(fixes, seconds);
  const seen = fixes.filter((p) => p.elapsed_seconds <= seconds).map(project);
  const car = arrived && later.length ? project(later.at(-1)) : project(here);
  if (later.length) stroke(ctx, [project(fixes.at(-1)), ...later.map(project)], COLORS.later, 2.5, [6, 4]);
  stroke(ctx, [...seen, project(here)], COLORS.path, 4);
  dot(ctx, project(fixes[0]), 4, COLORS.path);
  label(ctx, "Pickup", project(fixes[0])[0] + 9, project(fixes[0])[1] + 2, COLORS.path, "left", "600 12px system-ui, sans-serif");
  const [gx, gy] = project(goal);
  box(ctx, gx - 7, gy - 7, 14, 14, COLORS.goal);
  label(ctx, "Drop-off", gx - 12, gy + 1, COLORS.goal, "right", "600 12px system-ui, sans-serif");
  // The fix the model reads for each whole minute so far: the same rows as the token table below.
  for (let minute = 0; minute * 60 <= Math.min(seconds, fixes.at(-1).elapsed_seconds); minute++) {
    const [sx, sy] = project(fixes[positionAt(fixes, minute * 60).i]);
    dot(ctx, [sx, sy], 7, COLORS.ink);
    label(ctx, String(minute), sx, sy + .5, COLORS.taxi, "center", "700 9px system-ui, sans-serif");
  }
  drawTaxi(ctx, car, heading(fixes, here.i, project));
}

function heading(fixes, i, project) {
  for (let j = Math.min(i + 1, fixes.length - 1); j > 0; j--) {
    const [x0, y0] = project(fixes[j - 1]), [x1, y1] = project(fixes[j]);
    if (Math.hypot(x1 - x0, y1 - y0) > .5) return Math.atan2(y1 - y0, x1 - x0);
  }
  return 0;
}

function drawTaxi(ctx, [x, y], angle) {
  dot(ctx, [x, y], 17, "rgba(242, 183, 5, .28)");
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  box(ctx, -12, -7, 24, 14, COLORS.ink);
  box(ctx, -11, -6, 22, 12, COLORS.taxi);
  box(ctx, -3, -5, 8, 10, "#9fc4d6");
  box(ctx, -1, -5, 1, 10, COLORS.taxi);
  box(ctx, 9, -5, 2, 3, "#fff7d6");
  box(ctx, 9, 2, 2, 3, "#fff7d6");
  ctx.restore();
}

// Issued probability as a step line: each forecast holds until the next one is issued. This is the default view
// and the only one that drives the headline number, the gauge and query membership.
//
// Opt-in "between forecasts" view (exploratory): the last forecast's 13 futures conditioned on the taxi still
// driving, P(arrive by the deadline | not arrived by t). It is shown as a RAW probability. The checkpoint
// calibrators were fitted for the unconditioned start+13 event, so passing this value through them would not give
// a calibrated probability of anything.
// The opt-in between-forecasts view. Off by default, so the classroom shows issued forecasts only.
function clockView() {
  const box = element("clock-view");
  return Boolean(box && box.checked);
}

function clockChance(s, seconds, deadlineMin) {
  const t = seconds / 60;
  if (t <= s.checkpoint_min + 1e-9) return {raw: s.raw_deadline_probability, left: s.probability_masses.length};
  let alive = 0, onTime = 0, left = 0;
  s.remaining_time_atoms_min.forEach((remaining, i) => {
    const arrival = s.checkpoint_min + remaining;
    if (arrival <= t) return;
    alive += s.probability_masses[i];
    left++;
    if (arrival <= deadlineMin + 1e-9) onTime += s.probability_masses[i];
  });
  if (alive <= 1e-12) return null;  // every future had the taxi arriving by now: nothing left to condition on
  return {raw: onTime / alive, left};
}

// The forecasts known by a given time in the opt-in view: issued checkpoints up to the current one, plus
// exploratory minute re-runs (lab only) that fall after that checkpoint and at or before the current time.
function forecastsUntil(states, extra, issued, seconds) {
  if (issued < 0) return [];
  const items = states.slice(0, issued + 1).map((s, index) => ({s, index, exploratory: false}));
  for (const run of extra || []) {
    if (run.minute * 60 > seconds + 1e-9 || run.minute < states[0].checkpoint_min) continue;
    if (issued + 1 < states.length && run.minute >= states[issued + 1].checkpoint_min) continue;
    items.push({exploratory: true, s: {...run, checkpoint_min: run.minute}});
  }
  return items.sort((a, b) => a.s.checkpoint_min - b.s.checkpoint_min);
}

function drawTimeline({states, issued, seconds, threshold, deadlineMin, clock, extra}) {
  const {ctx, width, height} = canvasArea("timeline");
  const left = 40, right = width - 16, top = 18, bottom = height - 26;
  const x = (minute) => left + (right - left) * minute / deadlineMin;
  const y = (p) => bottom - (bottom - top) * p;
  const first = states[0].checkpoint_min;
  box(ctx, x(0), top, x(first) - x(0), bottom - top, "#f6f2e8");
  label(ctx, "no forecast", (x(0) + x(first)) / 2, y(.42), COLORS.muted, "center", "11px system-ui, sans-serif");
  label(ctx, "yet", (x(0) + x(first)) / 2, y(.42) + 13, COLORS.muted, "center", "11px system-ui, sans-serif");
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", left - 6, y(p), COLORS.muted, "right");
  }
  stroke(ctx, [[left, y(threshold)], [right, y(threshold)]], COLORS.taxiLine, 2, [6, 4]);
  label(ctx, "query bar " + Math.round(100 * threshold) + "%", right, y(threshold) - 9, "#855600", "right", "600 12px system-ui, sans-serif");
  stroke(ctx, [[x(deadlineMin), top], [x(deadlineMin), bottom]], COLORS.ink, 1.5, [3, 3]);
  for (const minute of [0, ...states.map((s) => s.checkpoint_min), deadlineMin]) {
    label(ctx, minute === deadlineMin ? "13 min deadline" : minute + " min", x(minute), bottom + 14, COLORS.muted,
          minute === deadlineMin ? "right" : "center");
  }
  const now = Math.min(seconds / 60, deadlineMin);
  // Issued forecasts (calibrated): these decide membership.
  states.slice(0, issued + 1).forEach((s, i) => {
    const until = i < issued ? states[i + 1].checkpoint_min : Math.max(now, s.checkpoint_min);
    const value = s.calibrated_deadline_probability, pass = value >= threshold;
    if (i) stroke(ctx, [[x(s.checkpoint_min), y(states[i - 1].calibrated_deadline_probability)], [x(s.checkpoint_min), y(value)]],
                  COLORS.ink, 1.5, [2, 3]);
    stroke(ctx, [[x(s.checkpoint_min), y(value)], [x(until), y(value)]], pass ? COLORS.yes : COLORS.no, 3);
  });
  if (clock) {
    // Opt-in, exploratory: raw clock-conditioned chance as a thin dashed line, minute re-runs as hollow raw dots.
    const shown = forecastsUntil(states, extra, issued, seconds);
    shown.forEach((item, i) => {
      const s = item.s, minute = s.checkpoint_min;
      const until = i + 1 < shown.length ? shown[i + 1].s.checkpoint_min : Math.max(now, minute);
      let previous = null;
      for (let t = minute * 60; t < until * 60 + 5; t += 5) {
        const live = clockChance(s, Math.min(t, until * 60), deadlineMin);
        if (!live) break;
        const point = [x(Math.min(t, until * 60) / 60), y(live.raw)];
        if (previous) stroke(ctx, [previous, point], COLORS.muted, 1.5, [4, 3]);
        previous = point;
      }
    });
    for (const item of shown) {
      if (!item.exploratory) continue;
      ctx.save(); ctx.fillStyle = "#fffdf8"; ctx.strokeStyle = COLORS.muted; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(x(item.s.checkpoint_min), y(item.s.raw_deadline_probability), 4.5, 0, 2 * Math.PI);
      ctx.fill(); ctx.stroke(); ctx.restore();
    }
  }
  states.slice(0, issued + 1).forEach((s, i) => {
    const value = s.calibrated_deadline_probability;
    dot(ctx, [x(s.checkpoint_min), y(value)], i === issued ? 8 : 6, value >= threshold ? COLORS.yes : COLORS.no);
    label(ctx, pct1(value), x(s.checkpoint_min), y(value) - 16, COLORS.ink, "center", "700 13px system-ui, sans-serif");
  });
  stroke(ctx, [[x(now), top], [x(now), bottom]], COLORS.taxiLine, 2);
  dot(ctx, [x(now), bottom], 5, COLORS.taxiLine);
}

// Promised probability versus observed on-time share for one selected set per minute.
function drawPromises(id, rows) {
  const {ctx, width, height} = canvasArea(id);
  const left = 40, right = width - 12, top = 30, bottom = height - 42;
  const y = (p) => bottom - (bottom - top) * p;
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", left - 6, y(p), COLORS.muted, "right");
  }
  const group = (right - left) / rows.length, bar = Math.min(54, group / 3.2);
  rows.forEach((row, i) => {
    const centre = left + group * (i + .5);
    label(ctx, "Minute " + row.checkpoint_min, centre, bottom + 16, COLORS.ink, "center", "600 12px system-ui, sans-serif");
    if (row.promised === null || row.selected < 1) {
      label(ctx, "none selected", centre, y(.25), COLORS.muted, "center");
      return;
    }
    for (const [offset, value, color] of [[-1, row.promised, COLORS.promise], [0, row.observed, COLORS.yes]]) {
      const x0 = centre + offset * bar + (offset ? -3 : 3);
      box(ctx, x0, y(value), bar, bottom - y(value), color);
      label(ctx, pct1(value), x0 + bar / 2, y(value) - 11, COLORS.ink, "center", "700 13px system-ui, sans-serif");
    }
    const gap = Math.round(100 * (row.promised - row.observed));
    if (gap >= 5 && bar >= 34) {
      label(ctx, gap + " pts", centre + 3 + bar / 2, (y(row.observed) + bottom) / 2, "#fff", "center", "800 13px system-ui, sans-serif");
      label(ctx, "short", centre + 3 + bar / 2, (y(row.observed) + bottom) / 2 + 15, "#fff", "center", "600 11px system-ui, sans-serif");
    }
    if (row.selected < FEW_SELECTED) {
      label(ctx, "only " + trips(row.selected), centre, bottom + 31, COLORS.no, "center", "700 11px system-ui, sans-serif");
    } else {
      const approx = Number.isInteger(row.selected) ? "" : "≈";  // pooled runs average the kept count
      label(ctx, approx + count(row.selected) + " kept", centre, bottom + 31, COLORS.muted, "center", "11px system-ui, sans-serif");
    }
  });
}

// One row per minute, six measurements per row: the transformer's whole input for this checkpoint.
function drawTokens(tokens, scaleTokens) {
  const {ctx, width, height} = canvasArea("tokens");
  const left = 26, top = 30, columns = TOKEN_COLUMNS.length, rows = 9;
  const cell = (width - left) / columns, rowHeight = (height - top) / rows;
  const scale = TOKEN_COLUMNS.map((_, c) => Math.max(...scaleTokens.map((row) => Math.abs(row[c])), 1e-9));
  TOKEN_COLUMNS.forEach(([name, unit], c) => {
    label(ctx, name, left + cell * (c + .5), 8, COLORS.ink, "center", "700 11px system-ui, sans-serif");
    label(ctx, unit, left + cell * (c + .5), 21, COLORS.muted, "center", "10px system-ui, sans-serif");
  });
  for (let r = 0; r < rows; r++) {
    const top0 = top + r * rowHeight;
    if (r < tokens.length) dot(ctx, [left - 12, top0 + rowHeight / 2], 7, COLORS.ink);
    label(ctx, String(r), left - 12, top0 + rowHeight / 2 + .5, r < tokens.length ? COLORS.taxi : "#c9bfa9", "center",
          "700 9px system-ui, sans-serif");
    for (let c = 0; c < columns; c++) {
      const x0 = left + c * cell + 1;
      if (r >= tokens.length) { box(ctx, x0, top0 + 1, cell - 2, rowHeight - 2, "#f6f2e8"); continue; }
      const value = tokens[r][c], strength = Math.min(1, Math.abs(value) / scale[c]);
      const [red, green, blue] = COLORS.cell;
      box(ctx, x0, top0 + 1, cell - 2, rowHeight - 2, "rgba(" + red + "," + green + "," + blue + "," + (.08 + .72 * strength).toFixed(3) + ")");
      label(ctx, (Math.abs(value) < .005 ? 0 : value).toFixed(TOKEN_COLUMNS[c][2]), x0 + cell / 2 - 1, top0 + rowHeight / 2,
            COLORS.ink, "center", (r === tokens.length - 1 ? "700 " : "") + "11px system-ui, sans-serif");
    }
  }
}

// Thirteen ranked guesses of remaining time; the mass left of the deadline is the raw probability.
function drawAtoms(snapshot) {
  const {ctx, width, height} = canvasArea("atoms");
  const left = 10, right = width - 10, top = 26, bottom = height - 22;
  const atoms = snapshot.remaining_time_atoms_min, masses = snapshot.probability_masses, cutoff = snapshot.deadline_remaining_min;
  const limit = Math.max(15, Math.ceil(Math.max(...atoms, cutoff) / 5) * 5);
  const x = (minutes) => left + (right - left) * minutes / limit;
  const tallest = Math.max(...masses);
  box(ctx, x(0), top, x(cutoff) - x(0), bottom - top, "rgba(15, 95, 89, .07)");
  atoms.forEach((atom, i) => {
    const h = (bottom - top - 10) * masses[i] / tallest;
    box(ctx, x(atom) - 3, bottom - h, 6, h, atom <= cutoff ? COLORS.yes : COLORS.promise);
  });
  stroke(ctx, [[left, bottom], [right, bottom]], COLORS.muted, 1);
  stroke(ctx, [[x(cutoff), top - 10], [x(cutoff), bottom]], COLORS.ink, 1.6, [4, 3]);
  label(ctx, "deadline", x(cutoff) + 5, top - 6, COLORS.ink, "left", "600 11px system-ui, sans-serif");
  const share = pct1(snapshot.raw_deadline_probability) + " in time";
  if (x(cutoff) - left > 80) label(ctx, share, x(cutoff) - 5, top + 6, COLORS.yes, "right", "700 12px system-ui, sans-serif");
  else label(ctx, share, x(cutoff) + 5, top + 8, COLORS.yes, "left", "700 12px system-ui, sans-serif");
  for (let minute = 0; minute <= limit; minute += 5) {
    label(ctx, String(minute), x(minute), bottom + 11, COLORS.muted, "center", "10px system-ui, sans-serif");
  }
  label(ctx, "min left", right, bottom - 8, COLORS.muted, "right", "10px system-ui, sans-serif");
}

// The source-only isotonic calibrator: raw probability in, calibrated probability out.
function drawCalibration(knots, raw, calibrated) {
  const {ctx, width, height} = canvasArea("calibration");
  const size = Math.min(width - 70, height - 24), left = Math.max(32, (width - size) / 2), top = 6;
  const bottom = top + size, right = left + size;
  const x = (p) => left + size * p, y = (p) => bottom - size * p;
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[x(p), top], [x(p), bottom]], COLORS.grid, 1);
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", left - 4, y(p), COLORS.muted, "right", "10px system-ui, sans-serif");
    label(ctx, Math.round(100 * p) + "%", x(p), bottom + 10, COLORS.muted, "center", "10px system-ui, sans-serif");
  }
  stroke(ctx, [[x(0), y(0)], [x(1), y(1)]], COLORS.promise, 1.2, [4, 3]);
  stroke(ctx, knots[0].map((value, i) => [x(value), y(knots[1][i])]), COLORS.path, 2.4);
  stroke(ctx, [[x(raw), bottom], [x(raw), y(calibrated)], [left, y(calibrated)]], COLORS.now, 1.6, [3, 3]);
  dot(ctx, [x(raw), y(calibrated)], 5, COLORS.now);
  label(ctx, "raw", right + 4, bottom - 6, COLORS.muted, "left", "10px system-ui, sans-serif");
  label(ctx, "calibrated", left + 4, top + 6, COLORS.muted, "left", "10px system-ui, sans-serif");
}

function drawCdf(snapshot) {
  const {ctx, width, height} = canvasArea("cdf");
  const left = 35, top = 14, bottom = height - 25, right = width - 11;
  const atoms = snapshot.remaining_time_atoms_min;
  const cutoff = snapshot.deadline_remaining_min;
  const limit = Math.max(5, Math.ceil(Math.max(...atoms, cutoff) / 5) * 5);
  const x = (value) => left + (right - left) * value / limit;
  const y = (value) => bottom - (bottom - top) * value;
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", 0, y(p));
  }
  let cumulative = 0;
  const points = [[x(0), y(0)]];
  atoms.forEach((atom, i) => {
    points.push([x(atom), y(cumulative)]);
    cumulative += snapshot.probability_masses[i];
    points.push([x(atom), y(Math.min(1, cumulative))]);
  });
  points.push([right, y(Math.min(1, cumulative))]);
  stroke(ctx, [[x(cutoff), top], [x(cutoff), bottom]], "#9a6111", 1.4, [4, 3]);
  stroke(ctx, points, "#14746d", 2.2);
  dot(ctx, [x(cutoff), y(snapshot.raw_deadline_probability)], 3.5, "#14746d");
  label(ctx, "0 min", left, bottom + 12);
  label(ctx, limit + " min left", right, bottom + 12, COLORS.muted, "right");
}

function start() {
  const {fixture, trips: extraTrips, evidence, calibration} = JSON.parse(element("forecast-data").textContent);
  const allTrips = [fixture, ...extraTrips];
  if (allTrips.length > TRIP_SLOTS) throw new Error("More journeys than picker slots.");
  const cohort = [...evidence.selection].sort((a, b) => a.checkpoint_min - b.checkpoint_min);
  if (cohort.map((r) => r.checkpoint_min).join(",") !== "3,5,8") throw new Error("Expected cohort rows for 3, 5 and 8.");
  const tokensOf = (s) => s.token_values.filter((_, i) => s.token_valid[i]);
  // Tokens are past-only, so each checkpoint's rows are the first rows of the last checkpoint's table.
  // That lets the table fill in minute by minute while the taxi drives.
  function checkTrip(item) {
    if (item.checkpoints.map((s) => s.checkpoint_min).join(",") !== "3,5,8") {
      throw new Error("Expected the three recorded replay checkpoints.");
    }
    const final = tokensOf(item.checkpoints.at(-1));
    for (const s of item.checkpoints) {
      const rows = tokensOf(s);
      if (rows.length !== s.checkpoint_min + 1 || !calibration[String(s.checkpoint_min)] ||
          rows.some((row, r) => row.some((value, c) => Math.abs(value - final[r][c]) > 1e-6))) {
        throw new Error("Missing or inconsistent model inputs.");
      }
    }
  }
  allTrips.forEach(checkTrip);
  // Served by the local lab database: outcomes come from /api/outcome and any stored journey can be loaded.
  const fromLab = Boolean(document.body && document.body.dataset && document.body.dataset.backend === "lab");
  const rotation = evidence.rotation, cities = evidence.cities;
  let trip, states, finalTokens, deadlineMin, goal, fixes, lastSecond, tripIndex = 0;
  const track = element("scrub"), threshold = element("threshold"), reveal = element("reveal");
  const buttons = [...document.querySelectorAll("[data-step]")];
  const cityButtons = CITY_ORDER.map((_, i) => element("city-" + i));
  const views = {forecast: element("forecast-view"), cohort: element("cohort-view"), transfer: element("transfer-view"),
    takeaway: element("takeaway-view")};
  let index = 0, seconds = fixture.checkpoints[0].checkpoint_min * 60, view = "forecast", timer = null, hold = 0, paused = false;
  let observedOutcome = null, outcomeRecord = null, heldCity = "San Francisco", model = MODELS.prefix, pulse = 0;
  const level = () => Number(threshold.value) / 100;
  const passes = (s) => s.calibrated_deadline_probability >= level() - fixture.threshold_tolerance;
  const issuedAt = (checkpoints, t) => checkpoints.reduce((found, s, i) => (s.checkpoint_min * 60 <= t ? i : found), -1);
  const latestIssued = (t) => issuedAt(states, t);
  const revealed = new Map();
  const fleetRows = allTrips.slice(1).map(() => {
    const row = element("fleet-rows").insertRow();
    return [row, ...[0, 1, 2, 3].map(() => row.insertCell())];
  });
  let fleetOrder = [];
  useTrip(0);
  const fold = (city, name = model) => [3, 5, 8].map((m) => {
    const row = rotation.find((r) => r.held_city === city && r.model === name && r.checkpoint_min === m);
    if (!row) throw new Error("Missing rotation result for " + city);
    return row;
  });
  for (const city of CITY_ORDER) { fold(city, MODELS.prefix); fold(city, MODELS.trees); }
  startControls();
  if (fromLab) {
    // The lab panel swaps a stored journey into the selected taxi slot.
    window.queryLab = {
      load(item) {
        checkTrip(item);
        const existing = allTrips.findIndex((other) => other.trip_id === item.trip_id);
        if (existing >= 0) { chooseTrip(existing); return; }
        halt();
        revealed.delete(allTrips[tripIndex].trip_id);
        allTrips[tripIndex] = item;
        chooseTrip(tripIndex);
      },
      current: () => trip,
      state: () => ({trip, index, seconds, outcome: observedOutcome, deadlineMin}),
      onDraw: null,
      threshold: level,
    };
  }
  element("workspace").hidden = false;
  text("model-version", fixture.model_version);
  const total = cohort[0].journeys.toLocaleString("en-US");
  text("cohort-chip", total + " trips");
  text("cohort-caption", "Trips the 80% query selected, out of " + total + " Xi’an test trips: " +
       cohort.map((r) => r.selected.toLocaleString("en-US") + " at minute " + r.checkpoint_min).join(", ") +
       ". Xi’an is the held-out city: the model and its calibrator were fitted on other cities. Only trips still driving at minute 8 are scored, the same trips at every minute.");
  const gapPts = (r) => Math.round(100 * (r.mean_promise - r.observed_success));
  text("takeaway-gap", "At minute " + cohort[0].checkpoint_min + ", taxis promised " + pct1(cohort[0].mean_promise) +
       " but only " + pct1(cohort[0].observed_success) + " arrived on time. Probabilities must be checked against outcomes.");
  text("takeaway-trend", "Promise gap: " + cohort.map(gapPts).join(" → ") + " points at minutes " +
       cohort.map((r) => r.checkpoint_min).join(" → ") + ". Partly the extra GPS, partly that less time is left to go wrong.");
  const judged = CITY_ORDER.map((city) => [city, fold(city, MODELS.prefix)[0]]).filter(([, r]) => r.selected >= FEW_SELECTED)
    .sort((a, b) => (a[1].promised - a[1].observed) - (b[1].promised - b[1].observed));
  text("takeaway-transfer", "Minute-3 promise gap with each city held out: " +
       judged.map(([city, r]) => CITY_NAMES[city] + " " + Math.round(100 * (r.promised - r.observed))).join(", ") +
       " points. Test on the city you will deploy in.");
  draw();

  function useTrip(i) {
    tripIndex = i;
    trip = allTrips[i];
    states = trip.checkpoints;
    finalTokens = tokensOf(states.at(-1));
    deadlineMin = Math.round((new Date(trip.deadline_at_utc) - new Date(trip.start_at_utc)) / 60000);
    goal = trip.supplied_destination;
    fixes = states.at(-1).observed_gps;
    lastSecond = states.at(-1).checkpoint_min * 60;
    observedOutcome = revealed.get(trip.trip_id) || null;
    text("journey", tripLabel(trip));
    text("query-trip", trip.trip_id);
    text("deadline-clock", "Pickup + " + deadlineMin + " min · " + utc(trip.deadline_at_utc));
  }

  function chooseTrip(i) {
    halt();
    useTrip(i);
    index = observedOutcome ? states.length - 1 : 0;
    seconds = states[index].checkpoint_min * 60;
    view = "forecast";
    draw();
  }

  function stop() {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    text("play", paused ? "Resume" : "Drive");
  }

  function select(step) {
    if (index !== step) { observedOutcome = null; revealed.delete(trip.trip_id); }
    index = step;
    seconds = states[step].checkpoint_min * 60;
    view = "forecast";
    draw();
  }

  function show(name) {
    paused = false;
    stop();
    view = name;
    draw();
  }

  // Drive the recorded trip from pickup. The probability changes only when a forecast is issued. The opt-in
  // between-forecasts view (clockChance) is drawn on the timeline only and never changes membership.
  function drive() {
    if (timer !== null) { paused = true; stop(); draw(); return; }
    if (!paused || view !== "forecast" || observedOutcome) {
      observedOutcome = null;
      revealed.delete(trip.trip_id);
      seconds = 0;
      index = -1;
      view = "forecast";
    }
    paused = false;
    hold = 0;
    timer = window.setInterval(() => {
      if (hold > 0) { hold--; return; }
      seconds = Math.min(lastSecond, seconds + TRIP_SECONDS_PER_TICK);
      const issued = latestIssued(seconds);
      if (issued !== index) { index = issued; hold = HOLD_TICKS; pulse++; }
      if (seconds >= lastSecond) stop();
      draw();
    }, TICK_MS);
    text("play", "Pause");
    draw();
  }

  function halt() { paused = false; stop(); }

  function startControls() {
    threshold.value = String(fixture.minimum_probability * 100);
    if (!fixture.checkpoints.every((s) => passes(s) === s.selected)) throw new Error("Saved query selection disagrees with the threshold.");
    track.addEventListener("input", () => { halt(); select(Number(track.value)); });
    for (const button of buttons) {
      button.addEventListener("click", () => { halt(); select(Number(button.dataset.step)); });
    }
    for (let i = 0; i < TRIP_SLOTS; i++) {
      element("trip-" + i).hidden = i >= allTrips.length;
      if (i < allTrips.length) element("trip-" + i).addEventListener("click", () => chooseTrip(i));
    }
    fleetRows.forEach(([row], r) => row.addEventListener("click", () => chooseTrip(fleetOrder[r])));
    cityButtons.forEach((button, i) => button.addEventListener("click", () => { heldCity = CITY_ORDER[i]; show("transfer"); }));
    element("model-prefix").addEventListener("click", () => { model = MODELS.prefix; draw(); });
    element("model-trees").addEventListener("click", () => { model = MODELS.trees; draw(); });
    threshold.addEventListener("input", draw);
    element("clock-view").addEventListener("change", () => { element("clock-note").hidden = !clockView(); draw(); });
    element("reset").addEventListener("click", () => {
      halt();
      threshold.value = String(fixture.minimum_probability * 100);
      revealed.clear();
      useTrip(0);
      heldCity = "San Francisco";
      model = MODELS.prefix;
      select(0);
    });
    element("play").addEventListener("click", drive);
    reveal.addEventListener("click", () => { halt(); revealOutcome(); });
    element("story-cohort").addEventListener("click", () => show("cohort"));
    element("story-transfer").addEventListener("click", () => show("transfer"));
    element("story-takeaway").addEventListener("click", () => show("takeaway"));
    element("next").addEventListener("click", () => {
      halt();
      if (view === "transfer") show("takeaway");
      else if (view === "cohort") show("transfer");
      else if (view === "takeaway") return;
      else if (observedOutcome) show("cohort");
      else if (index === states.length - 1) revealOutcome();
      else select(index + 1);
    });
    window.addEventListener("resize", drawCharts);
  }

  function revealOutcome() {
    if (fromLab) {
      const asked = trip;
      reveal.disabled = true;
      window.fetch("/api/outcome?trip=" + encodeURIComponent(asked.trip_id))
        .then((response) => (response.ok ? response.json() : Promise.reject(new Error("Outcome unavailable"))))
        .then((record) => { if (trip === asked) showOutcome(record); })
        .catch((error) => { text("narration", "The recorded outcome could not be read from the lab database."); console.warn(error); });
      return;
    }
    // The outcome is parsed only after the user asks what happened.
    if (!outcomeRecord) outcomeRecord = JSON.parse(element("outcome-data").textContent);
    showOutcome(tripIndex === 0 ? outcomeRecord : outcomeRecord.others[trip.trip_id]);
  }

  function showOutcome(record) {
    observedOutcome = record;
    revealed.set(trip.trip_id, observedOutcome);
    index = states.length - 1;
    seconds = lastSecond;
    view = "forecast";
    draw();
  }

  function step() {
    if (view === "takeaway") return 6;
    if (view === "transfer") return 5;
    if (view === "cohort") return 4;
    return observedOutcome ? 3 : index;
  }

  function drawCharts() {
    const s = index >= 0 ? states[index] : null;
    const later = observedOutcome ? observedOutcome.later_gps : [];
    if (view === "forecast" || view === "cohort") {
      drawGps({fixes, seconds, frame: [...fixes, goal, ...later], goal, later, arrived: Boolean(observedOutcome)});
    }
    if (view === "forecast") drawTimeline({states, issued: index, seconds, threshold: level(), deadlineMin,
                                           clock: clockView(), extra: trip.exploratory_minutes});
    if (view === "cohort") {
      drawPromises("cohort", cohort.map((r) => ({checkpoint_min: r.checkpoint_min, selected: r.selected,
        promised: r.mean_promise, observed: r.observed_success})));
    }
    if (view === "transfer") drawPromises("transfer-chart", fold(heldCity));
    drawTokens(finalTokens.slice(0, Math.min(finalTokens.length, Math.floor(seconds / 60) + 1)), finalTokens);
    if (!s) for (const id of ["atoms", "calibration", "cdf"]) canvasArea(id);
    if (s) {
      drawAtoms(s);
      drawCalibration(calibration[String(s.checkpoint_min)], s.raw_deadline_probability, s.calibrated_deadline_probability);
      drawCdf(s);
    }
  }

  function narration(s, selected) {
    const current = step();
    if (current === 6) return "One trip shows the mechanics. The cohort and the city swap show whether to believe them.";
    if (current === 5) {
      const [first] = fold(heldCity), others = CITY_ORDER.filter((c) => c !== heldCity).map((c) => CITY_NAMES[c]);
      if (first.selected < FEW_SELECTED) {
        return "Held out " + CITY_NAMES[heldCity] + ": only " + trips(first.selected) + " selected at minute 3. Too few to judge.";
      }
      return "Learn from " + others.join(", ") + ". Test on " + CITY_NAMES[heldCity] + ": minute 3 promised " +
             pct0(first.promised) + ", " + pct0(first.observed) + " arrived on time.";
    }
    if (current === 4) return "One trip is an anecdote. Across every selected Xi’an trip, early promises were too optimistic.";
    if (current === 3) {
      const elapsed = observedOutcome.elapsed_seconds, made = observedOutcome.arrived_by_deadline;
      const when = "It arrived " + Math.floor(elapsed / 60) + " min " + elapsed % 60 + " s after pickup";
      const margin = Math.abs(deadlineMin * 60 - elapsed), close = margin <= 30;
      const lead = when + (made ? (close ? ", " + margin + " s before the " : ", well inside ") + deadlineMin + " min." :
        (close ? ", " + margin + " s after the " : ", past the ") + deadlineMin + "-min deadline.");
      return lead + " " + verdictFor(states.at(-1), observedOutcome);
    }
    if (!s) {
      return seconds < 1 ? "Pickup. The model needs 3 minutes of GPS before its first forecast." :
        "Driving " + clockLabel(seconds) + ". First forecast at minute " + states[0].checkpoint_min + ".";
    }
    const pts = s.observed_gps, previous = index ? states[index - 1] : null;
    const value = pct1(s.calibrated_deadline_probability), verdict = selected ? "in the query." : "out of the query.";
    if (!previous) return minuteLabel(s) + " in: " + value + " chance of making it. " + (selected ? "Above" : "Below") + " the bar → " + verdict;
    const moved = kmBetween(previous.observed_gps.at(-1), pts.at(-1)), left = kmBetween(pts.at(-1), goal);
    const before = index > 1 ? kmBetween(states[index - 2].observed_gps.at(-1), previous.observed_gps.at(-1)) : 1;
    const change = s.calibrated_deadline_probability < previous.calibrated_deadline_probability ? "falls" : "rises";
    if (moved < 0.1) return "Stuck: the taxi moved " + Math.round(moved * 1000) + " m in " + (s.checkpoint_min - previous.checkpoint_min) +
                            " min. Confidence " + change + " to " + value + " → " + verdict;
    return (before < 0.1 ? "Moving again, " : "Moving, ") + (left < 0.1 ? "almost at the drop-off" : left.toFixed(1) + " km to go") + ". Confidence " + change +
           " to " + value + " → " + verdict;
  }

  function minuteLabel(s) { return s.checkpoint_min + " minutes"; }

  // Compare the last issued promise with what happened. Shown only for journeys whose outcome was revealed.
  function verdictFor(last, outcome) {
    const kept = passes(last);
    if (kept && outcome.arrived_by_deadline) return "The minute-8 promise held.";
    if (kept) return "The minute-8 promise broke.";
    if (outcome.arrived_by_deadline) return "The query had dropped it, but it made it.";
    return "The query was right to drop it.";
  }

  function badgeFor(last, outcome) {
    const kept = passes(last);
    if (kept) return outcome.arrived_by_deadline ? ["held", "promise held"] : ["broke", "promise broke"];
    return outcome.arrived_by_deadline ? ["missed", "dropped, made it"] : ["right", "rightly dropped"];
  }

  function drawFleet() {
    allTrips.forEach((item, i) => {
      element("trip-" + i).setAttribute("aria-pressed", String(i === tripIndex));
      text("trip-" + i + "-name", tripLabel(item));
      text("trip-" + i + "-sub", item.checkpoints.map((s) => Math.round(100 * s.calibrated_deadline_probability)).join(" → ") + "%" +
           (item.city === "Xi'an" ? " · held-out city" : " · training city"));
      const outcome = revealed.get(item.trip_id), badge = element("trip-" + i + "-badge");
      badge.hidden = !outcome;
      if (outcome) {
        const [state, words] = badgeFor(item.checkpoints.at(-1), outcome);
        badge.setAttribute("data-state", state);
        badge.textContent = words;
      }
    });
    fleetOrder = allTrips.map((_, i) => i).filter((i) => i !== tripIndex);
    let included = 0;
    fleetOrder.forEach((i, r) => {
      const item = allTrips[i], at = issuedAt(item.checkpoints, seconds), s = at >= 0 ? item.checkpoints[at] : null;
      const [row, name, minute, probability, state] = fleetRows[r];
      row.setAttribute("data-state", s ? (passes(s) ? "in" : "out") : "none");
      name.textContent = tripLabel(item);
      minute.textContent = s ? "Minute " + s.checkpoint_min : "—";
      probability.textContent = s ? pct(s.calibrated_deadline_probability) : "—";
      state.textContent = s ? (passes(s) ? "Included" : "Excluded") : "Not issued";
      if (s && passes(s)) included++;
    });
    const own = index >= 0 && passes(states[index]) ? 1 : 0;
    text("fleet-count", (included + own) + " of " + allTrips.length + " taxis in the query at minute " + clockLabel(seconds));
  }

  function drawPipeline(s, selected) {
    for (const id of ["pipe-gps", "pipe-tokens", "pipe-atoms", "pipe-calibration", "pipe-query"]) {
      element(id).setAttribute("data-pulse", s ? (pulse % 2 ? "a" : "b") : "off");
    }
    if (!s) {
      text("pipe-answer", "its answer");
      text("pipe-minute", "First forecast at minute " + states[0].checkpoint_min);
      text("pipe-gps-value", fixes.filter((p) => p.elapsed_seconds <= seconds).length + " fixes");
      text("pipe-tokens-note", "A new row every minute. The model waits for " + (states[0].checkpoint_min + 1) + " rows.");
      for (const id of ["pipe-atoms-note", "pipe-calibration-note", "pipe-query-note"]) {
        text(id, "Waiting for minute " + states[0].checkpoint_min + ".");
      }
      text("pipe-query-value", "—");
      element("pipe-query-value").setAttribute("data-state", "none");
      return;
    }
    const tokens = tokensOf(s), last = tokens.at(-1);
    text("pipe-answer", pct1(s.calibrated_deadline_probability));
    text("pipe-minute", "Forecast issued at minute " + s.checkpoint_min);
    text("pipe-gps-value", s.observed_gps.length + " fixes");
    text("pipe-tokens-note", tokens.length + " rows × 6 numbers. Minute " + (tokens.length - 1) + ": " +
         last[3].toFixed(1) + " km/h, " + last[2].toFixed(2) + " km to go.");
    text("pipe-atoms-note", "13 weighted guesses of time left (middle seven 10% each), median " + s.median_min.toFixed(1) + " min. Share before the deadline: " +
         pct1(s.raw_deadline_probability) + " (raw).");
    text("pipe-calibration-note", "Raw " + pct1(s.raw_deadline_probability) + " → " + pct1(s.calibrated_deadline_probability) +
         ". Adjusted with other cities' history. In Xi’an this adjustment scores slightly worse than the raw number.");
    text("pipe-query-value", selected ? "In" : "Out");
    element("pipe-query-value").setAttribute("data-state", selected ? "in" : "out");
    text("pipe-query-note", pct1(s.calibrated_deadline_probability) + (selected ? " ≥ " : " < ") + threshold.value + "% bar.");
  }

  function drawTransfer() {
    cityButtons.forEach((button, i) => button.setAttribute("aria-pressed", String(CITY_ORDER[i] === heldCity)));
    element("model-prefix").setAttribute("aria-pressed", String(model === MODELS.prefix));
    element("model-trees").setAttribute("aria-pressed", String(model === MODELS.trees));
    const most = Math.max(...CITY_ORDER.map((c) => cities[c].roles.train));
    CITY_ORDER.filter((c) => c !== heldCity).forEach((city, i) => {
      text("train-name-" + i, CITY_NAMES[city]);
      element("train-bar-" + i).setAttribute("style", "width:" + (100 * cities[city].roles.train / most).toFixed(1) + "%");
      text("train-count-" + i, count(cities[city].roles.train) + " trips · GPS every " + cities[city].cadence + " s");
    });
    const rows = fold(heldCity), [first, , last] = rows;
    text("fold-model", model === MODELS.prefix ? "Prefix transformer" : "Simple trees");
    text("fold-seeds", first.seeds > 1 ? "retrained " + first.seeds + " times, pooled" : "retrained once");
    text("held-city", CITY_NAMES[heldCity]);
    text("held-detail", count(first.journeys) + " test trips · GPS every " + cities[heldCity].cadence + " s");
    text("fold-mae", last.mae_min.toFixed(2) + " min");
    text("fold-coverage", pct0(last.coverage_80) + " of trips");
    const gap = first.promised === null ? null : Math.round(100 * (first.promised - first.observed));
    text("fold-gap", gap === null ? "—" : (gap > 0 ? "+" : "") + gap + " pts");
    text("transfer-scope", "Exploratory city rotation from the project’s spatial study. Each fold retrains on the other three " +
         "cities, so these runs differ from the frozen model above. Trips selected at the 80% bar, pooled over training runs." +
         (first.selected < FEW_SELECTED ? " " + CITY_NAMES[heldCity] + " has very few test trips, so treat its bars as noise." : ""));
  }

  function draw() {
    const s = index >= 0 ? states[index] : null;
    const selected = s ? passes(s) : false, current = step();
    track.value = String(Math.max(index, 0));
    track.setAttribute("aria-valuetext", s ? "Minute " + s.checkpoint_min : "Before the first forecast");
    for (const [i, button] of buttons.entries()) {
      const state = states[i];
      button.setAttribute("aria-pressed", String(current === i));
      button.setAttribute("data-state", passes(state) ? "in" : "out");
      button.querySelector("span").textContent = pct1(state.calibrated_deadline_probability) + " · " + (passes(state) ? "in" : "out");
    }
    reveal.setAttribute("aria-pressed", String(current === 3));
    element("story-cohort").setAttribute("aria-pressed", String(current === 4));
    element("story-transfer").setAttribute("aria-pressed", String(current === 5));
    element("story-takeaway").setAttribute("aria-pressed", String(current === 6));
    for (const [name, section] of Object.entries(views)) section.hidden = name !== view;
    element("map-view").hidden = view === "transfer" || view === "takeaway";
    text("narration", narration(s, selected));
    const shown = observedOutcome ? observedOutcome.elapsed_seconds : seconds;
    text("clock", clockLabel(shown) + " of " + deadlineMin + ":00");
    const here = observedOutcome && observedOutcome.later_gps.length ? observedOutcome.later_gps.at(-1) : positionAt(fixes, seconds);
    text("pings", String(fixes.filter((p) => p.elapsed_seconds <= seconds).length));
    const toGo = kmBetween(here, goal);
    text("distance", toGo < 0.1 ? "< 0.1 km" : toGo.toFixed(1) + " km");
    text("remaining", s && !observedOutcome && seconds === s.checkpoint_min * 60 ? s.deadline_remaining_min + " min" :
         clockLabel(Math.max(0, deadlineMin * 60 - shown)));
    drawPipeline(s, selected);
    drawFleet();
    if (view === "transfer") drawTransfer();
    text("threshold-label", threshold.value + "%");
    text("threshold-echo", threshold.value + "%");
    text("sql-threshold", threshold.value + "%");
    element("gauge-bar").setAttribute("style", "left:" + threshold.value + "%");
    text("gauge-label", "bar " + threshold.value + "%");
    if (s) {
      const probability = pct(s.calibrated_deadline_probability), next = states[index + 1];
      const latest = clockView() ? forecastsUntil(states, trip.exploratory_minutes, index, seconds).at(-1) : null;
      const live = latest && !observedOutcome && seconds > latest.s.checkpoint_min * 60 + 1e-9 ?
        clockChance(latest.s, seconds, deadlineMin) : null;
      text("probability", probability);
      text("issued-note", "issued at minute " + s.checkpoint_min + (next ? " · next at minute " + next.checkpoint_min : " · last forecast") +
        (live ? " · between forecasts (exploratory, raw): " + pct1(live.raw) + ", " + live.left + " of 13 futures left" : ""));
      text("membership", selected ? "In the query" : "Out of the query");
      element("membership").className = "badge " + (selected ? "included" : "excluded");
      element("gauge-fill").setAttribute("style", "width:" + (100 * s.calibrated_deadline_probability).toFixed(2) + "%");
      element("gauge-fill").setAttribute("data-state", selected ? "in" : "out");
      text("median", s.median_min.toFixed(2) + " min");
      text("interval", s.interval_80_min.map((n) => n.toFixed(2)).join("–") + " min");
      text("cdf-caption", "Raw chance of finishing within " + s.deadline_remaining_min + " min: " + pct(s.raw_deadline_probability) +
           ". Calibrated: " + probability + ".");
      text("query-minute", "Minute " + s.checkpoint_min);
      text("query-probability", probability);
      text("query-state", selected ? "Included" : "Excluded");
      text("age", (s.forecast_age_seconds ?? 0) + " s");
      text("versions", s.forecast_version + " · " + s.calibration_version);
      text("issued", utc(s.issued_at_utc));
    } else {
      text("probability", "—");
      text("issued-note", "first forecast at minute " + states[0].checkpoint_min);
      text("membership", "No forecast yet");
      element("membership").className = "badge";
      element("gauge-fill").setAttribute("style", "width:0%");
      text("query-minute", "—");
      text("query-probability", "—");
      text("query-state", "Not issued");
    }
    reveal.disabled = index !== states.length - 1 || timer !== null;
    reveal.setAttribute("aria-expanded", String(Boolean(observedOutcome)));
    element("reveal-hint").textContent = reveal.disabled ? "after minute 8" : (observedOutcome ? "arrived" : "reveal");
    element("outcome").hidden = !observedOutcome;
    element("later-legend").hidden = !observedOutcome || !observedOutcome.later_gps.length;
    if (observedOutcome) {
      const elapsed = observedOutcome.elapsed_seconds;
      text("outcome", "Recorded arrival: " + Math.floor(elapsed / 60) + " min " + elapsed % 60 + " s after pickup (" +
           utc(observedOutcome.arrival_at_utc) + "). Deadline " + (observedOutcome.arrived_by_deadline ? "met." : "missed."));
      element("outcome").setAttribute("data-state", observedOutcome.arrived_by_deadline ? "met" : "missed");
    } else {
      text("outcome", "");
    }
    drawCharts();
    if (fromLab && window.queryLab && window.queryLab.onDraw) window.queryLab.onDraw();
  }
}

try {
  start();
} catch (error) {
  element("workspace").hidden = true;
  element("load-error").hidden = false;
  text("load-error", "Classroom evidence could not be opened. Rebuild the demo from the project repository.");
  console.error(error);
}
