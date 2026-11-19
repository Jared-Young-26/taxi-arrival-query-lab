"use strict";

const $ = (id) => document.getElementById(id);
const show = (id, value) => { $(id).textContent = value; };
const pct = (value) => (100 * value).toFixed(2) + "%";
const decimal = (value) => Number(value).toFixed(3);
const utc = (value) => new Date(value).toISOString().slice(11, 19) + " UTC";
const size = (value) => value.toLocaleString("en-US");

function options(select, values, initial) {
  select.replaceChildren(...values.map((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value || "None";
    return option;
  }));
  select.value = initial;
}

function rows(target, values, heading = false) {
  target.replaceChildren();
  for (const row of values) {
    const tr = target.insertRow ? target.insertRow() : target.appendChild(document.createElement("tr"));
    for (const value of row) {
      const cell = document.createElement(heading ? "th" : "td");
      if (heading) cell.scope = "col";
      if (typeof value === "object") cell.append(value);
      else cell.textContent = value;
      tr.append(cell);
    }
  }
}

function canvas(id) {
  const node = $(id), ratio = window.devicePixelRatio || 1;
  const {width, height} = node.getBoundingClientRect();
  node.width = Math.round(width * ratio);
  node.height = Math.round(height * ratio);
  const ctx = node.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.font = "12px system-ui";
  return {ctx, width, height};
}

function trace(ctx, points, color, lineWidth, dash = []) {
  if (!points.length) return;
  ctx.beginPath();
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.setLineDash(dash);
  ctx.moveTo(...points[0]);
  for (const p of points.slice(1)) ctx.lineTo(...p);
  ctx.stroke();
  ctx.setLineDash([]);
}

function point(ctx, [x, y], color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x, y, 4, 0, Math.PI * 2);
  ctx.fill();
}

function drawGps(snapshot, goal, late) {
  const {width, height, ctx} = canvas("gps");
  const gps = [...snapshot, ...late];
  const lons = [...gps.map((p) => p[1]), goal.lon], lats = [...gps.map((p) => p[2]), goal.lat];
  const west = Math.min(...lons), east = Math.max(...lons), south = Math.min(...lats), north = Math.max(...lats);
  const factor = Math.cos((south + north) * Math.PI / 360);
  const scale = Math.min((width - 36) / Math.max((east - west) * factor, .0001),
                         (height - 36) / Math.max(north - south, .0001));
  const project = ([, lon, lat]) => [width / 2 + (lon - (east + west) / 2) * scale * factor,
    height / 2 - (lat - (south + north) / 2) * scale];
  for (let x = 16; x < width; x += 30) trace(ctx, [[x, 0], [x, height]], "#e5efee", 1);
  for (let y = 16; y < height; y += 30) trace(ctx, [[0, y], [width, y]], "#e5efee", 1);
  trace(ctx, snapshot.map(project), "#006e72", 3);
  trace(ctx, [snapshot.at(-1), ...late].map(project), "#6e7e89", 2, [5, 4]);
  point(ctx, project(snapshot.at(-1)), "#006e72");
  const [x, y] = project([0, goal.lon, goal.lat]);
  ctx.fillStyle = "#995a0d";
  ctx.fillRect(x - 4, y - 4, 8, 8);
  ctx.fillStyle = "#405e70";
  ctx.fillText("N ↑", 8, 16);
}

function drawCdf(atoms, masses, cutoff, raw) {
  const {ctx, width, height} = canvas("cdf");
  const limit = Math.max(5, Math.ceil(Math.max(cutoff, ...atoms) / 5) * 5);
  const x = (n) => 42 + n / limit * (width - 60);
  const y = (p) => height - 30 - p * (height - 50);
  for (const p of [0, .5, 1]) {
    trace(ctx, [[x(0), y(p)], [x(limit), y(p)]], "#deebeb", 1);
    ctx.fillStyle = "#405e70";
    ctx.fillText(Math.round(p * 100) + "%", 5, y(p) + 4);
  }
  const line = [[x(0), y(0)]];
  let cumulative = 0;
  atoms.forEach((atom, i) => {
    line.push([x(atom), y(cumulative)]);
    cumulative += masses[i];
    line.push([x(atom), y(cumulative)]);
  });
  line.push([x(limit), y(cumulative)]);
  trace(ctx, line, "#006e72", 2.3);
  trace(ctx, [[x(cutoff), y(0)], [x(cutoff), y(1)]], "#a47125", 1.5, [5, 4]);
  point(ctx, [x(cutoff), y(raw)], "#a47125");
  ctx.fillStyle = "#405e70";
  ctx.fillText("0", x(0), height - 9);
  ctx.textAlign = "right";
  ctx.fillText(limit + " min", x(limit), height - 9);
}

function evidence(data) {
  rows($("cities"), Object.entries(data.cities).map(([city, row]) => [
    city, row.first + " – " + row.last, row.episode, size(row.roles.train), size(row.roles.calibration),
    size(row.roles.test), size(data.cohorts[city].ids.length), row.cadence.toFixed(1) + " s",
  ]));
  const experiments = Object.keys(data.tables), figures = Object.keys(data.figures);
  options($("evidence-select"), experiments, experiments[0]);
  options($("figure-select"), figures, figures[0]);
  let page = 0;
  function table() {
    const entry = data.tables[$("evidence-select").value];
    const term = $("evidence-search").value.trim().toLowerCase();
    const columns = Object.keys(entry.rows[0]);
    const visible = entry.rows.filter((row) => Object.values(row).some((part) => part.toLowerCase().includes(term)));
    const last = Math.max(0, Math.ceil(visible.length / 10) - 1);
    page = Math.min(page, last);
    rows($("evidence-head"), [columns.map((name) => name.replaceAll("_", " "))], true);
    rows($("evidence-body"), visible.slice(page * 10, page * 10 + 10).map((row) => columns.map((key) => {
      const value = row[key];
      if (!value || value === "nan" || value === "NaN") return "Undefined";
      return value.length > 10 && Number.isFinite(Number(value)) ? Number(value).toPrecision(5) : value;
    })));
    show("evidence-info", entry.path + " · " + size(visible.length) + " matching rows");
    show("evidence-page", (page + 1) + " / " + (last + 1));
    $("evidence-prev").disabled = page === 0;
    $("evidence-next").disabled = page === last;
  }
  function figure() {
    const title = $("figure-select").value;
    $("figure").src = "data:image/png;base64," + data.figures[title];
    $("figure").alt = title;
    show("figure-caption", title + " · approved notebook");
  }
  for (const [id, event] of [["evidence-select", "change"], ["evidence-search", "input"]]) {
    $(id).addEventListener(event, () => { page = 0; table(); });
  }
  $("evidence-prev").addEventListener("click", () => { page -= 1; table(); });
  $("evidence-next").addEventListener("click", () => { page += 1; table(); });
  $("figure-select").addEventListener("change", figure);
  table();
  figure();
}

function start(data) {
  const cities = Object.keys(data.cities), checkpointButtons = [...document.querySelectorAll("[data-minute]")];
  const selects = Array.from({length: 3}, (_, i) => {
    const label = document.createElement("label"), select = document.createElement("select");
    label.append("Journey " + (i + 1), select);
    $("joint-controls").append(label);
    select.addEventListener("change", drawJoint);
    return select;
  });
  const defaultCity = data.defaultCase.split(":")[0];
  const sqlite = document.body?.dataset.queryBackend === "sqlite";
  let cohort, cases, indices, trip, outcome = null, step = 0, timer = null, page = 0, results = [];
  let requestVersion = 0;
  options($("city"), cities, defaultCity);
  const mode = $("mode"), deadline = $("deadline"), threshold = $("threshold");
  const settings = () => ({
    elapsed: data.checkpoints[step], deadline: Number(deadline.value), mode: mode.value,
    minimum: Number(threshold.value) / 100, tolerance: data.tolerance, masses: data.masses,
    grid: data.researchCurve?.deadlines,
  });
  const block = () => cohort.steps[data.checkpoints[step]];

  function loadCity(city, initial) {
    cohort = data.cohorts[city];
    const research = city === data.researchCurve?.city;
    $("research-mode").hidden = !research;
    $("research-mode").disabled = !research;
    if (!research && mode.value === "research") mode.value = "calibrated";
    indices = new Map(cohort.ids.map((id, i) => [id, i]));
    cases = Object.keys(data.cases).filter((id) => id.startsWith(city + ":"));
    trip = initial ?? cases[0];
    options($("trip"), cases, trip);
    selects.forEach((select, i) => options(select, ["", ...cases], cases[i]));
    const source = data.cities[city];
    show("source-note", source.episode + " · " + source.timezone + " · " + source.caveat);
  }

  function listen(id, event, handler) { $(id).addEventListener(event, handler); }
  function stop() {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    show("play", "Play");
  }
  function changeStep(next) {
    step = next;
    outcome = null;
    update();
  }
  function reset() {
    stop();
    $("city").value = defaultCity;
    mode.value = "calibrated";
    deadline.value = String(data.deadline);
    threshold.value = "80";
    loadCity(defaultCity, data.defaultCase);
    changeStep(0);
  }

  function drawCharts() {
    const {elapsed, deadline: end} = settings(), cutoff = end - elapsed;
    const example = data.cases[trip], atoms = block().a[indices.get(trip)];
    drawGps(example.steps[step].gps, example.goal, outcome?.gps ?? []);
    drawCdf(atoms, data.masses, cutoff, QueryMath.cdf(atoms, data.masses, cutoff));
  }

  function drawJoint() {
    const selected = selects.map((select) => select.value).filter(Boolean);
    show("joint-summary", "");
    show("bounds", "");
    rows($("joint"), []);
    if (!selected.length || new Set(selected).size !== selected.length) {
      show("joint-summary", "Choose one to three distinct journeys.");
      return;
    }
    const {elapsed, deadline: end, mode: probabilityMode, grid} = settings();
    const probabilities = selected.map((id) => {
      const i = indices.get(id);
      const raw = QueryMath.cdf(block().a[i], data.masses, end - elapsed);
      return QueryMath.probabilityAt(block(), i, raw, probabilityMode, end, grid);
    });
    const count = QueryMath.arrivalCount(probabilities);
    show("joint-summary", probabilities.map(pct).join(" + ") + " gives E[K] = " + decimal(count.expectation) + " arrivals.");
    rows($("joint"), count.mass.map((p, k) => [k, pct(p)]));
    show("bounds", "Without independence: P(all) is " + count.all.map(pct).join("–") +
         " and P(at least one) is " + count.any.map(pct).join("–") + ".");
  }

  function drawPage() {
    const query = settings(), city = $("city").value, startAt = page * 12;
    const generation = ++requestVersion;
    render(results.slice(startAt, startAt + 12), results.length);
    if (query.mode === "research") {
      show("query-source", "Source · Offline research deadline curve");
      return;
    }
    show("query-source", sqlite ? "Using offline snapshot while SQLite answers." : "Source · Offline issued snapshot");
    if (!sqlite) return;
    const params = new URLSearchParams({city, checkpoint: query.elapsed, deadline: query.deadline,
      mode: query.mode, threshold: query.minimum, page});
    fetch("/api/query?" + params).then((response) => {
      if (!response.ok) throw new Error("SQLite query failed");
      return response.json();
    }).then((answer) => {
      if (generation !== requestVersion) return;
      render(answer.rows, answer.total);
      show("query-source", "Source · Local SQLite query");
    }).catch(() => {
      if (generation === requestVersion) show("query-source", "SQLite unavailable · Showing the offline issued snapshot.");
    });

    function render(visible, total) {
      rows($("results"), visible.length ? visible.map((row) => [row.id, pct(row.raw), pct(row.probability)])
        : [["No journeys satisfy this query.", "—", "—"]]);
      for (const [i, row] of visible.entries()) {
        $("results").children[i].classList.toggle("focused", row.id === trip);
      }
      show("page-info", total ? size(startAt + 1) + "–" + size(startAt + visible.length) + " of " + size(total) : "0 results");
      $("prev").disabled = page === 0;
      $("next").disabled = startAt + visible.length >= total;
      show("query-summary", size(total) + " of " + size(cohort.ids.length) + " " + city +
           " journeys qualify at minute " + query.elapsed + ".");
    }
  }

  function update() {
    const current = data.cases[trip].steps[step], {elapsed, minimum, tolerance} = settings();
    const calibrated = mode.value === "calibrated", research = mode.value === "research";
    const grid = data.researchCurve?.deadlines;
    const min = research ? grid[0] : 9, max = research ? grid.at(-1) : 60;
    deadline.min = String(min);
    deadline.max = String(max);
    deadline.value = String(calibrated ? data.deadline :
      Math.max(min, Math.min(max, Number(deadline.value) || data.deadline)));
    deadline.disabled = calibrated;
    const query = settings(), cutoff = query.deadline - elapsed, index = indices.get(trip);
    const atoms = block().a[index], raw = QueryMath.cdf(atoms, data.masses, cutoff);
    const probability = QueryMath.probabilityAt(block(), index, raw, query.mode, query.deadline, grid);
    const included = probability >= minimum - tolerance;
    $("scrub").value = String(step);
    $("scrub").setAttribute("aria-valuetext", "Minute " + elapsed);
    checkpointButtons.forEach((button) => button.setAttribute("aria-pressed", String(Number(button.dataset.minute) === elapsed)));
    show("probability", pct(probability));
    show("decision", included ? "Included at " + pct(minimum) : "Excluded at " + pct(minimum));
    const event = research ? (grid.includes(query.deadline) ? "Research calibration" : "Interpolated research estimate")
      : calibrated ? "Calibrated fixed event" : "Raw deadline event";
    show("event", event + " · start + " +
         query.deadline + " min · " + cutoff + " min remaining");
    show("interval", "Median " + current.median.toFixed(2) + " min · nominal 80% interval " +
         current.interval.map((n) => n.toFixed(2)).join("–") + " min");
    show("gps-summary", current.gps.length + " recorded fixes through minute " + elapsed + ".");
    show("context", "Own-city weather at issue hour · " + current.weather[0] + " °C · " + current.weather[1] +
         " mm rain · " + current.weather[2] + " km/h wind");
    show("version", current.version + " · issued " + utc(current.issued) + " · age 0 s · " +
         (research ? data.researchCurve.version :
           calibrated ? current.calibration + " · deadline " + utc(data.cases[trip].deadline) : "direct atom sum"));
    show("raw-summary", "F(" + cutoff + ") = " + pct(raw) + " before event calibration.");
    show("threshold-label", pct(minimum));
    rows($("tokens"), current.tokens.map((row) => row.map(decimal)));
    rows($("atoms"), atoms.map((atom, i) => [pct(data.quantiles[i]), String(atom), pct(data.masses[i]),
      atom <= cutoff ? pct(data.masses[i]) : "0.00%"]));
    const knots = data.knots[elapsed];
    rows($("knots"), knots[0].map((value, i) => [pct(value), pct(knots[1][i])]));
    const fixed = QueryMath.cdf(atoms, data.masses, data.deadline - elapsed);
    show("calibration-math", "For start + 13 min, checkpoint-specific g(F(" + (data.deadline - elapsed) + ")) = g(" +
         pct(fixed) + ") = " + pct(QueryMath.calibrate(fixed, knots)) +
         (research ? ". The research curve fits separate maps, projects them onto a nondecreasing curve, and interpolates between fitted deadlines."
           : ". Raw mode sums the finite CDF for any supported deadline."));
    $("reveal").disabled = step !== data.checkpoints.length - 1;
    $("reveal").setAttribute("aria-expanded", String(Boolean(outcome)));
    show("reveal", outcome ? "Hide recorded arrival" : "Reveal recorded arrival");
    $("outcome").hidden = !outcome;
    $("later-key").hidden = !outcome?.gps.length;
    show("outcome", outcome ? "Recorded arrival at " + utc(outcome.arrival) + " (" + outcome.seconds +
         " s after start). " + (outcome.seconds <= query.deadline * 60 ? "Deadline met." : "Deadline missed.") : "");
    results = QueryMath.query({...query, ids: cohort.ids, block: block()});
    page = 0;
    show("query-explanation", research
      ? "WHERE checkpoint = " + elapsed + " AND research_curve_at(" + query.deadline + ") >= " + minimum.toFixed(2)
      : calibrated
      ? "WHERE checkpoint = " + elapsed + " AND calibrated_start_plus_13_probability >= " + minimum.toFixed(2)
      : "WHERE checkpoint = " + elapsed + " AND SUM(mass WHERE atom_minutes <= " + cutoff + ") >= " + minimum.toFixed(2));
    drawPage();
    drawJoint();
    drawCharts();
  }

  listen("city", "change", () => { stop(); loadCity($("city").value); changeStep(0); });
  listen("trip", "change", () => { stop(); trip = $("trip").value; outcome = null; update(); });
  listen("scrub", "input", () => { stop(); changeStep(Number($("scrub").value)); });
  checkpointButtons.forEach((button, i) => button.addEventListener("click", () => { stop(); changeStep(i); }));
  listen("reset", "click", reset);
  listen("play", "click", () => {
    if (timer !== null) { stop(); return; }
    if (step === data.checkpoints.length - 1) changeStep(0);
    show("play", "Pause");
    timer = window.setInterval(() => {
      changeStep(step + 1);
      if (step === data.checkpoints.length - 1) stop();
    }, 1500);
  });
  listen("mode", "change", update);
  listen("threshold", "input", update);
  listen("deadline", "change", update);
  listen("reveal", "click", () => {
    if ($("reveal").disabled) return;
    outcome = outcome ? null : JSON.parse($("outcome-data").textContent)[trip];
    update();
  });
  listen("prev", "click", () => { page -= 1; drawPage(); });
  listen("next", "click", () => { page += 1; drawPage(); });
  window.addEventListener("resize", drawCharts);
  $("lab").hidden = false;
  evidence(data);
  reset();
}

try {
  start(JSON.parse($("forecast-data").textContent));
} catch (error) {
  $("lab").hidden = true;
  $("error").hidden = false;
  show("error", "The embedded evidence could not be opened. Rebuild Query Lab from the repository.");
  console.error(error);
}
