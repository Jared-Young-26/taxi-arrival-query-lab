"use strict";

const element = (id) => document.getElementById(id);
const text = (id, value) => { element(id).textContent = value; };
const pct = (value) => (100 * value).toFixed(2) + "%";
const utc = (value) => new Date(value).toISOString().slice(11, 19) + " UTC";

function canvasArea(id) {
  const canvas = element(id);
  const {width, height} = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.font = "11px system-ui, sans-serif";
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

function drawGps(points, goal, later) {
  const {ctx, width, height} = canvasArea("map");
  const visible = [...points, goal, ...later];
  const west = Math.min(...visible.map((p) => p.lon)), east = Math.max(...visible.map((p) => p.lon));
  const south = Math.min(...visible.map((p) => p.lat)), north = Math.max(...visible.map((p) => p.lat));
  const longitudeScale = Math.cos((north + south) * Math.PI / 360);
  const scale = Math.min((width - 70) / Math.max((east - west) * longitudeScale, .0001),
                         (height - 48) / Math.max(north - south, .0001));
  const project = (p) => [
    width / 2 + (p.lon - (east + west) / 2) * longitudeScale * scale,
    height / 2 - (p.lat - (north + south) / 2) * scale,
  ];
  for (let x = 22; x < width; x += 28) stroke(ctx, [[x, 1], [x, height - 1]], "#e4edf3", 1);
  for (let y = 20; y < height; y += 28) stroke(ctx, [[1, y], [width - 1, y]], "#e4edf3", 1);
  ctx.fillStyle = "#435f75";
  ctx.fillText("N ↑", 11, 14);
  const observed = points.map(project);
  stroke(ctx, observed, "#237395", 3);
  dot(ctx, observed[0], 3, "#237395");
  if (later.length) stroke(ctx, [observed.at(-1), ...later.map(project)], "#677d90", 2, [6, 4]);
  const [gx, gy] = project(goal);
  ctx.fillStyle = "#a66b18";
  ctx.fillRect(gx - 5, gy - 5, 10, 10);
  dot(ctx, observed.at(-1), 5, "#88417d");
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
    stroke(ctx, [[left, y(p)], [right, y(p)]], "#dbe6ed", 1);
    ctx.fillStyle = "#435f75";
    ctx.fillText(Math.round(100 * p) + "%", 0, y(p));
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
  ctx.fillStyle = "#435f75";
  ctx.fillText("0 min", left, bottom + 12);
  ctx.textAlign = "right";
  ctx.fillText(limit + " min", right, bottom + 12);
}

function fillTable(id, rows) {
  const tbody = element(id);
  for (const row of rows) {
    const tr = tbody.insertRow();
    for (const value of row) tr.insertCell().textContent = value;
  }
}

function showEvidence(evidence) {
  const methods = {
    frozen_source: "Frozen source", local_calibration: "Local calibration",
    shift_and_local_calibration: "Shift + local calibration",
  };
  const policies = {
    bulk_1m: "Bulk · 1 min", incremental_1m: "Incremental · 1 min",
    incremental_2m: "Incremental · 2 min", incremental_5m: "Incremental · 5 min",
  };
  const all = evidence.reliability.find((r) => r.method === "frozen_source" && r.cohort === "all");
  const long = evidence.reliability.find((r) => r.method === "frozen_source" && r.cohort === "long");
  text("reliability-cohort", all.journeys.toLocaleString("en-US") + " journeys. Long trips last at least 23 minutes (" +
       long.journeys.toLocaleString("en-US") + ").");
  fillTable("reliability", evidence.reliability.map((r) => [
    (r.cohort === "all" ? "All" : "Long") + " · " + methods[r.method],
    pct(r.coverage), r.width_min.toFixed(2) + " min", r.brier.toFixed(4),
  ]));
  fillTable("policies", evidence.policies.map((r) => [
    policies[r.policy], r.writes.toLocaleString("en-US"), pct(r.disagreement),
  ]));
}

function start() {
  const {fixture, evidence} = JSON.parse(element("forecast-data").textContent);
  const states = fixture.checkpoints;
  if (states.map((s) => s.checkpoint_min).join(",") !== "3,5,8") {
    throw new Error("Expected the three recorded replay checkpoints.");
  }
  const track = element("scrub"), threshold = element("threshold"), reveal = element("reveal");
  const buttons = [...document.querySelectorAll("[data-step]")];
  let index = 0, timer = null, observedOutcome = null;
  const passes = (s) => s.calibrated_deadline_probability >= Number(threshold.value) / 100 - fixture.threshold_tolerance;
  startControls();
  showEvidence(evidence);
  element("workspace").hidden = false;
  text("journey", fixture.trip_id);
  text("query-trip", fixture.trip_id);
  text("deadline-clock", utc(fixture.deadline_at_utc));
  text("model-version", fixture.model_version + " · issued historical forecasts");
  draw();

  function stop() {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    text("play", "Play");
  }

  function select(step) {
    if (index !== step) observedOutcome = null;
    index = step;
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
      if (index === states.length - 1) select(0);
      text("play", "Pause");
      timer = window.setInterval(() => {
        select(index + 1);
        if (index === states.length - 1) stop();
      }, 1500);
    });
    reveal.addEventListener("click", () => {
      // The outcome is parsed only after the user requests the retrospective view.
      observedOutcome = observedOutcome ? null : JSON.parse(element("outcome-data").textContent);
      draw();
    });
    window.addEventListener("resize", drawCharts);
  }

  function drawCharts() {
    const s = states[index];
    drawGps(s.observed_gps, fixture.supplied_destination, observedOutcome ? observedOutcome.later_gps : []);
    drawCdf(s);
  }

  function draw() {
    const s = states[index], minute = s.checkpoint_min, probability = pct(s.calibrated_deadline_probability);
    const selected = passes(s), status = selected ? "Included" : "Excluded";
    track.value = String(index);
    track.setAttribute("aria-valuetext", "Minute " + minute);
    for (const [i, button] of buttons.entries()) {
      const state = states[i];
      button.setAttribute("aria-pressed", String(i === index));
      button.querySelector("span").textContent = pct(state.calibrated_deadline_probability) + " · " + (passes(state) ? "Included" : "Excluded");
    }
    text("current-status", "Minute " + minute + ". " + probability + ". " + status + " in the query.");
    text("gps-caption", s.observed_gps.length + " recorded fixes through minute " + minute + ".");
    text("remaining", s.deadline_remaining_min + " min left to meet the fixed deadline.");
    text("probability", probability);
    text("membership", status + " at " + threshold.value + "%");
    element("membership").className = "badge " + (selected ? "included" : "excluded");
    text("median", s.median_min.toFixed(2) + " min");
    text("interval", s.interval_80_min.map((n) => n.toFixed(2)).join("–") + " min");
    text("cdf-caption", pct(s.raw_deadline_probability) + " raw probability at the " + s.deadline_remaining_min + "-minute cutoff.");
    text("threshold-label", threshold.value + "%");
    text("query-minute", "Minute " + minute);
    text("query-probability", probability);
    text("query-state", status);
    text("age", s.forecast_age_seconds + " s");
    text("versions", s.forecast_version + " · " + s.calibration_version);
    text("issued", "Issued at " + utc(s.issued_at_utc));
    reveal.disabled = index !== states.length - 1;
    reveal.setAttribute("aria-expanded", String(Boolean(observedOutcome)));
    text("reveal", observedOutcome ? "Hide recorded outcome" : "Reveal recorded outcome");
    element("reveal-hint").hidden = !reveal.disabled;
    element("outcome").hidden = !observedOutcome;
    element("later-legend").hidden = !observedOutcome || !observedOutcome.later_gps.length;
    if (observedOutcome) {
      const seconds = observedOutcome.elapsed_seconds;
      text("outcome", "Recorded arrival: " + Math.floor(seconds / 60) + " min " + seconds % 60 + " s after start (" +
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
