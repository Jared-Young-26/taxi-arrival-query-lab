"use strict";

const element = (id) => document.getElementById(id);
const text = (id, value) => { element(id).textContent = value; };
const pct = (value) => (100 * value).toFixed(2) + "%";
const pct1 = (value) => (100 * value).toFixed(1) + "%";
const utc = (value) => new Date(value).toISOString().slice(11, 19) + " UTC";
const COLORS = {ink: "#13202a", muted: "#475763", grid: "#ebe5d8", path: "#237395", now: "#88417d", goal: "#a66b18",
  later: "#677d90", yes: "#0f5f59", no: "#b45309", taxi: "#d89c00", promise: "#c9bfa9"};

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

// The frame is fixed to the whole recorded trip so each checkpoint visibly extends the same path.
function drawGps(points, frame, goal, later) {
  const {ctx, width, height} = canvasArea("map");
  const west = Math.min(...frame.map((p) => p.lon)), east = Math.max(...frame.map((p) => p.lon));
  const south = Math.min(...frame.map((p) => p.lat)), north = Math.max(...frame.map((p) => p.lat));
  const longitudeScale = Math.cos((north + south) * Math.PI / 360);
  const scale = Math.min((width - 80) / Math.max((east - west) * longitudeScale, .0001),
                         (height - 60) / Math.max(north - south, .0001));
  const project = (p) => [
    width / 2 + (p.lon - (east + west) / 2) * longitudeScale * scale,
    height / 2 - (p.lat - (north + south) / 2) * scale,
  ];
  for (let x = 22; x < width; x += 28) stroke(ctx, [[x, 1], [x, height - 1]], COLORS.grid, 1);
  for (let y = 20; y < height; y += 28) stroke(ctx, [[1, y], [width - 1, y]], COLORS.grid, 1);
  label(ctx, "N ↑", 11, 14);
  const observed = points.map(project);
  if (later.length) stroke(ctx, [observed.at(-1), ...later.map(project)], COLORS.later, 2.5, [6, 4]);
  stroke(ctx, observed, COLORS.path, 4);
  dot(ctx, observed[0], 4, COLORS.path);
  label(ctx, "Pickup", observed[0][0] + 9, observed[0][1] + 2, COLORS.path, "left", "600 12px system-ui, sans-serif");
  const [gx, gy] = project(goal);
  ctx.fillStyle = COLORS.goal;
  ctx.fillRect(gx - 7, gy - 7, 14, 14);
  label(ctx, "Drop-off", gx - 12, gy + 1, COLORS.goal, "right", "600 12px system-ui, sans-serif");
  dot(ctx, observed.at(-1), 7, COLORS.now);
}

// Probability at each issued checkpoint so far, against the threshold and the fixed deadline.
function drawTimeline(states, upTo, threshold, deadlineMin) {
  const {ctx, width, height} = canvasArea("timeline");
  const left = 40, right = width - 16, top = 14, bottom = height - 26;
  const x = (minute) => left + (right - left) * minute / deadlineMin;
  const y = (p) => bottom - (bottom - top) * p;
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", left - 6, y(p), COLORS.muted, "right");
  }
  stroke(ctx, [[left, y(threshold)], [right, y(threshold)]], COLORS.taxi, 2, [6, 4]);
  label(ctx, "query bar " + Math.round(100 * threshold) + "%", right, y(threshold) - 9, "#855600", "right", "600 12px system-ui, sans-serif");
  stroke(ctx, [[x(deadlineMin), top], [x(deadlineMin), bottom]], COLORS.ink, 1.5, [3, 3]);
  for (const minute of [0, ...states.map((s) => s.checkpoint_min), deadlineMin]) {
    label(ctx, minute === deadlineMin ? "13 min deadline" : minute + " min", x(minute), bottom + 14, COLORS.muted,
          minute === deadlineMin ? "right" : "center");
  }
  const shown = states.slice(0, upTo + 1).map((s) => [x(s.checkpoint_min), y(s.calibrated_deadline_probability)]);
  stroke(ctx, shown, COLORS.ink, 2);
  states.slice(0, upTo + 1).forEach((s, i) => {
    const pass = s.calibrated_deadline_probability >= threshold;
    dot(ctx, shown[i], i === upTo ? 8 : 6, pass ? COLORS.yes : COLORS.no);
    label(ctx, pct1(s.calibrated_deadline_probability), shown[i][0], shown[i][1] - 16, COLORS.ink, "center",
          "700 13px system-ui, sans-serif");
  });
}

// Selected-set reliability: mean promised probability versus the observed on-time share.
function drawCohort(rows) {
  const {ctx, width, height} = canvasArea("cohort");
  const left = 40, right = width - 12, top = 26, bottom = height - 30;
  const y = (p) => bottom - (bottom - top) * p;
  for (const p of [0, .5, 1]) {
    stroke(ctx, [[left, y(p)], [right, y(p)]], COLORS.grid, 1);
    label(ctx, Math.round(100 * p) + "%", left - 6, y(p), COLORS.muted, "right");
  }
  const group = (right - left) / rows.length, bar = Math.min(54, group / 3.2);
  rows.forEach((row, i) => {
    const centre = left + group * (i + .5);
    for (const [offset, value, color] of [[-1, row.mean_promise, COLORS.promise], [0, row.observed_success, COLORS.yes]]) {
      const x0 = centre + offset * bar + (offset ? -3 : 3);
      ctx.fillStyle = color;
      ctx.fillRect(x0, y(value), bar, bottom - y(value));
      label(ctx, pct1(value), x0 + bar / 2, y(value) - 11, COLORS.ink, "center", "700 13px system-ui, sans-serif");
    }
    label(ctx, "Minute " + row.checkpoint_min, centre, bottom + 16, COLORS.ink, "center", "600 12px system-ui, sans-serif");
  });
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
  const {fixture, evidence} = JSON.parse(element("forecast-data").textContent);
  const states = fixture.checkpoints;
  if (states.map((s) => s.checkpoint_min).join(",") !== "3,5,8") {
    throw new Error("Expected the three recorded replay checkpoints.");
  }
  const cohort = [...evidence.selection].sort((a, b) => a.checkpoint_min - b.checkpoint_min);
  if (cohort.map((r) => r.checkpoint_min).join(",") !== "3,5,8") throw new Error("Expected cohort rows for 3, 5 and 8.");
  const deadlineMin = Math.round((new Date(fixture.deadline_at_utc) - new Date(fixture.start_at_utc)) / 60000);
  const goal = fixture.supplied_destination;
  const track = element("scrub"), threshold = element("threshold"), reveal = element("reveal");
  const buttons = [...document.querySelectorAll("[data-step]")];
  const views = {forecast: element("forecast-view"), cohort: element("cohort-view"), takeaway: element("takeaway-view")};
  let index = 0, view = "forecast", timer = null, observedOutcome = null;
  const level = () => Number(threshold.value) / 100;
  const passes = (s) => s.calibrated_deadline_probability >= level() - fixture.threshold_tolerance;
  startControls();
  element("workspace").hidden = false;
  text("journey", fixture.trip_id.replace("Xi'an:", "#"));
  text("query-trip", fixture.trip_id);
  text("deadline-clock", "Pickup + " + deadlineMin + " min · " + utc(fixture.deadline_at_utc));
  text("model-version", fixture.model_version);
  const total = cohort[0].journeys.toLocaleString("en-US");
  text("cohort-chip", total + " trips");
  text("cohort-caption", "Trips the 80% query selected, out of " + total + " Xi’an test trips: " +
       cohort.map((r) => r.selected.toLocaleString("en-US") + " at minute " + r.checkpoint_min).join(", ") +
       ". Xi’an is the held-out city: the model and its calibrator were fitted on other cities.");
  const gapPts = (r) => Math.round(100 * (r.mean_promise - r.observed_success));
  text("takeaway-gap", "At minute " + cohort[0].checkpoint_min + ", taxis promised " + pct1(cohort[0].mean_promise) +
       " but only " + pct1(cohort[0].observed_success) + " arrived on time. Probabilities must be checked against outcomes.");
  text("takeaway-trend", "Promise gap: " + cohort.map(gapPts).join(" → ") + " points at minutes " +
       cohort.map((r) => r.checkpoint_min).join(" → ") + ". Later promises are the ones to trust.");
  draw();

  function stop() {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    text("play", "Play");
  }

  function select(step) {
    if (index !== step) observedOutcome = null;
    index = step;
    view = "forecast";
    draw();
  }

  function show(name) {
    stop();
    view = name;
    draw();
  }

  function startControls() {
    threshold.value = String(fixture.minimum_probability * 100);
    if (!states.every((s) => passes(s) === s.selected)) throw new Error("Saved query selection disagrees with the threshold.");
    track.addEventListener("input", () => { stop(); select(Number(track.value)); });
    for (const button of buttons) {
      button.addEventListener("click", () => { stop(); select(Number(button.dataset.step)); });
    }
    threshold.addEventListener("input", draw);
    element("reset").addEventListener("click", () => {
      stop();
      threshold.value = String(fixture.minimum_probability * 100);
      observedOutcome = null;
      select(0);
    });
    element("play").addEventListener("click", () => {
      if (timer !== null) { stop(); return; }
      if (index === states.length - 1 || view !== "forecast") select(0);
      text("play", "Pause");
      timer = window.setInterval(() => {
        select(index + 1);
        if (index === states.length - 1) stop();
      }, 1800);
    });
    reveal.addEventListener("click", () => { stop(); revealOutcome(); });
    element("story-cohort").addEventListener("click", () => show("cohort"));
    element("story-takeaway").addEventListener("click", () => show("takeaway"));
    element("next").addEventListener("click", () => {
      stop();
      if (view === "cohort") show("takeaway");
      else if (view === "takeaway") return;
      else if (observedOutcome) show("cohort");
      else if (index === states.length - 1) revealOutcome();
      else select(index + 1);
    });
    window.addEventListener("resize", drawCharts);
  }

  function revealOutcome() {
    // The outcome is parsed only after the user asks what happened.
    if (!observedOutcome) observedOutcome = JSON.parse(element("outcome-data").textContent);
    view = "forecast";
    draw();
  }

  function step() {
    if (view === "takeaway") return 5;
    if (view === "cohort") return 4;
    return observedOutcome ? 3 : index;
  }

  function drawCharts() {
    const s = states[index];
    const later = observedOutcome ? observedOutcome.later_gps : [];
    drawGps(s.observed_gps, [...states.at(-1).observed_gps, goal, ...later], goal, later);
    if (view === "forecast") drawTimeline(states, index, level(), deadlineMin);
    if (view === "cohort") drawCohort(cohort);
    drawCdf(s);
  }

  function narration(s, selected) {
    const current = step();
    if (current === 5) return "One trip shows the mechanics. The cohort shows whether to believe them.";
    if (current === 4) return "One trip is an anecdote. Across every selected Xi’an trip, early promises were too optimistic.";
    if (current === 3) {
      const seconds = observedOutcome.elapsed_seconds;
      return "It arrived " + Math.floor(seconds / 60) + " min " + seconds % 60 + " s after pickup, well inside " + deadlineMin +
             " min. The minute-8 promise held.";
    }
    const pts = s.observed_gps, previous = index ? states[index - 1] : null;
    const value = pct1(s.calibrated_deadline_probability), verdict = selected ? "in the query." : "out of the query.";
    if (!previous) return minuteLabel(s) + " in: " + value + " chance of making it. " + (selected ? "Above" : "Below") + " the bar → " + verdict;
    const moved = kmBetween(previous.observed_gps.at(-1), pts.at(-1)), left = kmBetween(pts.at(-1), goal);
    const change = s.calibrated_deadline_probability < previous.calibrated_deadline_probability ? "falls" : "rises";
    if (moved < 0.1) return "Stuck: the taxi moved " + Math.round(moved * 1000) + " m in " + (s.checkpoint_min - previous.checkpoint_min) +
                            " min. Confidence " + change + " to " + value + " → " + verdict;
    return "Moving again, " + (left < 0.1 ? "almost at the drop-off" : left.toFixed(1) + " km to go") + ". Confidence " + change +
           " to " + value + " → " + verdict;
  }

  function minuteLabel(s) { return s.checkpoint_min + " minutes"; }

  function draw() {
    const s = states[index], minute = s.checkpoint_min, probability = pct(s.calibrated_deadline_probability);
    const selected = passes(s), status = selected ? "Included" : "Excluded", current = step();
    track.value = String(index);
    track.setAttribute("aria-valuetext", "Minute " + minute);
    for (const [i, button] of buttons.entries()) {
      const state = states[i];
      button.setAttribute("aria-pressed", String(current === i));
      button.setAttribute("data-state", passes(state) ? "in" : "out");
      button.querySelector("span").textContent = pct1(state.calibrated_deadline_probability) + " · " + (passes(state) ? "in" : "out");
    }
    reveal.setAttribute("aria-pressed", String(current === 3));
    element("story-cohort").setAttribute("aria-pressed", String(current === 4));
    element("story-takeaway").setAttribute("aria-pressed", String(current === 5));
    for (const [name, section] of Object.entries(views)) section.hidden = name !== view;
    text("narration", narration(s, selected));
    text("clock", "Minute " + minute + " of " + deadlineMin);
    text("pings", String(s.observed_gps.length));
    const toGo = kmBetween(s.observed_gps.at(-1), goal);
    text("distance", toGo < 0.1 ? "< 0.1 km" : toGo.toFixed(1) + " km");
    text("remaining", s.deadline_remaining_min + " min");
    text("probability", probability);
    text("membership", selected ? "In the query" : "Out of the query");
    element("membership").className = "badge " + (selected ? "included" : "excluded");
    element("gauge-fill").setAttribute("style", "width:" + (100 * s.calibrated_deadline_probability).toFixed(2) + "%");
    element("gauge-fill").setAttribute("data-state", selected ? "in" : "out");
    element("gauge-bar").setAttribute("style", "left:" + threshold.value + "%");
    text("gauge-label", "bar " + threshold.value + "%");
    text("median", s.median_min.toFixed(2) + " min");
    text("interval", s.interval_80_min.map((n) => n.toFixed(2)).join("–") + " min");
    text("cdf-caption", "Raw chance of finishing within " + s.deadline_remaining_min + " min: " + pct(s.raw_deadline_probability) +
         ". Calibrated: " + probability + ".");
    text("threshold-label", threshold.value + "%");
    text("threshold-echo", threshold.value + "%");
    text("sql-threshold", threshold.value + "%");
    text("query-minute", "Minute " + minute);
    text("query-probability", probability);
    text("query-state", status);
    text("age", s.forecast_age_seconds + " s");
    text("versions", s.forecast_version + " · " + s.calibration_version);
    text("issued", utc(s.issued_at_utc));
    reveal.disabled = index !== states.length - 1;
    reveal.setAttribute("aria-expanded", String(Boolean(observedOutcome)));
    element("reveal-hint").textContent = reveal.disabled ? "after minute 8" : (observedOutcome ? "arrived" : "reveal");
    element("outcome").hidden = !observedOutcome;
    element("later-legend").hidden = !observedOutcome || !observedOutcome.later_gps.length;
    if (observedOutcome) {
      const seconds = observedOutcome.elapsed_seconds;
      text("outcome", "Recorded arrival: " + Math.floor(seconds / 60) + " min " + seconds % 60 + " s after pickup (" +
           utc(observedOutcome.arrival_at_utc) + "). Deadline " + (observedOutcome.arrived_by_deadline ? "met." : "missed."));
    } else {
      text("outcome", "");
    }
    drawCharts();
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
