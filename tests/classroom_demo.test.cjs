// Exercise the generated page with fresh DOM and timer stubs and no network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const html = fs.readFileSync(process.env.QUERY_LAB_HTML || "outputs/query-lab-classroom.html", "utf8");
const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];

class Element {
  textContent = "";
  hidden = false;
  value = "";
  disabled = false;
  attributes = new Map();
  listeners = new Map();
  children = [];
  setAttribute(name, value) { this.attributes.set(name, value); }
  addEventListener(name, callback) { this.listeners.set(name, callback); }
  fire(name) { if (!this.disabled) this.listeners.get(name)(); }
  querySelector() { return this.children[0]; }
  insertRow() { return this.append(); }
  insertCell() { return this.append(); }
  append() {
    const el = new Element();
    this.children.push(el);
    return el;
  }
  getBoundingClientRect() { return {width: 500, height: 240}; }
  getContext() {
    const draw = () => {};
    return Object.fromEntries(["scale", "beginPath", "setLineDash", "moveTo", "lineTo", "stroke",
      "arc", "fill", "fillText", "fillRect", "save", "restore", "translate", "rotate"].map((name) => [name, draw]));
  }
}

function cleanStart() {
  const elements = new Map();
  for (const item of html.matchAll(/<[a-z][^>]*?\bid="([^"]+)"[^>]*>/g)) {
    assert(!elements.has(item[1]), "DOM IDs must be unique");
    const e = new Element();
    e.hidden = /\shidden(?:\s|>)/.test(item[0]);
    e.disabled = /\sdisabled(?:\s|>)/.test(item[0]);
    elements.set(item[1], e);
  }
  const get = (id) => {
    assert(elements.has(id), "Missing expected element " + id);
    return elements.get(id);
  };
  const buttons = [...html.matchAll(/<button[^>]+data-step="([0-2])"[^>]*>/g)].map(([, step]) => {
    const el = new Element();
    el.dataset = {step};
    el.append();
    return el;
  });
  get("forecast-data").textContent = scripts.find(([, attrs]) => attrs.includes('id="forecast-data"'))[2];
  const outcome = scripts.find(([, attrs]) => attrs.includes('id="outcome-data"'))[2];
  let outcomeReads = 0;
  Object.defineProperty(get("outcome-data"), "textContent", {get() { outcomeReads++; return outcome; }});
  const timers = new Map();
  let timerId = 0;
  vm.runInNewContext(scripts.find(([, attrs]) => !attrs)[2], {
    console: {error(error) { throw error; }},
    document: {getElementById: get, querySelectorAll: () => buttons},
    window: {
      addEventListener() {},
      setInterval(callback) { const id = ++timerId; timers.set(id, callback); return id; },
      clearInterval(id) { timers.delete(id); },
    },
  });
  // Tick the drive timer until the shown checkpoint changes (or the drive ends).
  const driveUntilChange = () => {
    const before = get("query-minute").textContent;
    for (let i = 0; i < 2000 && timers.size && get("query-minute").textContent === before; i++) timers.values().next().value();
  };
  const driveToEnd = () => { for (let i = 0; i < 2000 && timers.size; i++) timers.values().next().value(); };
  return {get, buttons, timers, readCount: () => outcomeReads, driveUntilChange, driveToEnd};
}

function expectCheckpoint(get, minute, probability, status) {
  assert.equal(get("query-minute").textContent, "Minute " + minute);
  assert.equal(get("probability").textContent, probability);
  assert.equal(get("query-state").textContent, status);
}

test("offline export carries pinned forecast inputs and a separate retrospective record", () => {
  assert.match(html, /default-src 'none'/);
  assert.doesNotMatch(html, /<script[^>]*\bsrc=|<link[^>]*\bhref=/);
  const raw = scripts.find(([, attrs]) => attrs.includes('id="forecast-data"'))[2];
  const {fixture, evidence} = JSON.parse(raw);
  assert.equal(fixture.trip_id, "Xi'an:95741");
  assert.equal(fixture.model_version, "prefix-63810");
  assert.doesNotMatch(raw, /arrived_by_deadline|arrival_at_utc|later_gps/);
  assert.deepEqual(fixture.checkpoints.map((row) => row.deadline_remaining_min), [10, 8, 5]);
  assert.equal(fixture.provenance.evidence_release, "v0.1.0");
  for (const row of fixture.checkpoints) {
    assert(row.observed_gps.every((p) => p.elapsed_seconds <= row.checkpoint_min * 60));
  }
  assert.equal(evidence.reliability.length, 6);
  assert.equal(evidence.policies.length, 4);
  const selection = Object.fromEntries(evidence.selection.map((row) => [row.checkpoint_min, row]));
  assert.deepEqual(Object.keys(selection), ["3", "5", "8"]);
  assert.deepEqual([3, 5, 8].map((m) => selection[m].selected), [5641, 3943, 3198]);
  assert.deepEqual([3, 5, 8].map((m) => (100 * selection[m].observed_success).toFixed(2)), ["58.96", "73.17", "89.74"]);
  assert.deepEqual([3, 5, 8].map((m) => (100 * selection[m].mean_promise).toFixed(2)), ["91.99", "92.04", "92.51"]);
  assert(evidence.selection.every((row) => row.journeys === 19730));
  // The transformer reads one six-number token per observed minute; the calibrator reproduces the stored values.
  const data = JSON.parse(raw);
  for (const row of fixture.checkpoints) {
    assert.equal(row.token_valid.filter(Boolean).length, row.checkpoint_min + 1);
    const inTime = row.remaining_time_atoms_min.reduce((sum, atom, i) => sum + (atom <= row.deadline_remaining_min ? row.probability_masses[i] : 0), 0);
    assert(Math.abs(inTime - row.raw_deadline_probability) < 1e-9);
    const [xs, ys] = data.calibration[String(row.checkpoint_min)];
    const k = xs.findIndex((x) => x >= row.raw_deadline_probability);
    const share = xs[k] === xs[k - 1] ? 0 : (row.raw_deadline_probability - xs[k - 1]) / (xs[k] - xs[k - 1]);
    assert(Math.abs(ys[k - 1] + share * (ys[k] - ys[k - 1]) - row.calibrated_deadline_probability) < 1e-9);
  }
  // City rotation rows come from the existing leave-one-city-out study for every held-out city.
  const fold = (city, model, minute) => evidence.rotation.find((r) => r.held_city === city && r.model === model && r.checkpoint_min === minute);
  assert.deepEqual(["Porto", "San Francisco", "Chengdu", "Xi'an"].map((c) => fold(c, "Prefix transformer", 8).mae_min.toFixed(3)),
                   ["2.738", "1.787", "2.310", "4.061"]);
  assert.deepEqual(["Porto", "San Francisco", "Chengdu", "Xi'an"].map((c) => fold(c, "Prefix transformer", 8).journeys), [6417, 6758, 109, 19730]);
  assert(evidence.rotation.every((r) => r.seeds === (r.model === "Prefix transformer" ? 3 : 1)));
  assert.equal(evidence.cities["San Francisco"].roles.train, 41358);
});

test("fresh start plays the three recorded checkpoints and reveals the outcome only on request", () => {
  const app = cleanStart(), {get} = app;
  assert.equal(get("workspace").hidden, false);
  assert.equal(get("load-error").hidden, true);
  assert.equal(get("threshold-label").textContent, "80%");
  assert.equal(get("outcome").hidden, true);
  expectCheckpoint(get, 3, "86.30%", "Included");
  get("play").fire("click");
  assert.equal(get("probability").textContent, "—");
  assert.equal(get("query-state").textContent, "Not issued");
  assert.match(get("narration").textContent, /needs 3 minutes of GPS/);
  app.driveUntilChange();
  expectCheckpoint(get, 3, "86.30%", "Included");
  app.driveUntilChange();
  expectCheckpoint(get, 5, "64.90%", "Excluded");
  assert.equal(get("reveal").disabled, true);
  app.driveUntilChange();
  expectCheckpoint(get, 8, "92.19%", "Included");
  app.driveToEnd();
  assert.equal(app.timers.size, 0);
  assert.equal(get("reveal").disabled, false);
  assert.equal(app.readCount(), 0);
  get("reveal").fire("click");
  assert.equal(get("outcome").hidden, false);
  assert.match(get("outcome").textContent, /Recorded arrival: .*Deadline met\./);
  assert.equal(app.readCount(), 1);
  get("reset").fire("click");
  expectCheckpoint(get, 3, "86.30%", "Included");
  assert.equal(get("outcome").hidden, true);
  const separate = cleanStart();
  expectCheckpoint(separate.get, 3, "86.30%", "Included");
  assert.equal(separate.readCount(), 0);
});

test("scrubbing cancels playback and the threshold changes the cohort query result", () => {
  const {get, buttons, timers} = cleanStart();
  get("play").fire("click");
  buttons[1].fire("click");
  assert.equal(timers.size, 0);
  expectCheckpoint(get, 5, "64.90%", "Excluded");
  get("threshold").value = "60";
  get("threshold").fire("input");
  expectCheckpoint(get, 5, "64.90%", "Included");
  get("scrub").value = "2";
  get("scrub").fire("input");
  expectCheckpoint(get, 8, "92.19%", "Included");
  get("reset").fire("click");
  assert.equal(get("threshold-label").textContent, "80%");
  expectCheckpoint(get, 3, "86.30%", "Included");
});

test("Next walks the seven story steps and only reads the outcome when it is reached", () => {
  const app = cleanStart(), {get} = app;
  assert.equal(get("forecast-view").hidden, false);
  assert.equal(get("cohort-view").hidden, true);
  assert.match(get("narration").textContent, /86\.3%.*in the query/);
  get("next").fire("click");
  expectCheckpoint(get, 5, "64.90%", "Excluded");
  assert.match(get("narration").textContent, /Stuck.*64\.9%.*out of the query/);
  get("next").fire("click");
  expectCheckpoint(get, 8, "92.19%", "Included");
  assert.equal(app.readCount(), 0);
  get("next").fire("click");
  assert.equal(app.readCount(), 1);
  assert.equal(get("outcome").hidden, false);
  assert.match(get("narration").textContent, /arrived 8 min 7 s after pickup/);
  get("next").fire("click");
  assert.equal(get("cohort-view").hidden, false);
  assert.equal(get("forecast-view").hidden, true);
  assert.match(get("cohort-caption").textContent, /5,641 at minute 3, 3,943 at minute 5, 3,198 at minute 8/);
  assert.match(get("cohort-caption").textContent, /Only trips still driving at minute 8 are scored/);
  get("next").fire("click");
  assert.equal(get("transfer-view").hidden, false);
  assert.equal(get("map-view").hidden, true);
  assert.equal(get("held-city").textContent, "San Francisco");
  assert.match(get("narration").textContent, /Learn from Porto, Chengdu, Xi’an\. Test on San Francisco: minute 3 promised \d+%, \d+% arrived/);
  get("city-3").fire("click");
  assert.match(get("narration").textContent, /Learn from Porto, San Francisco, Chengdu\. Test on Xi’an: minute 3 promised 91%, 60% arrived/);
  get("next").fire("click");
  assert.equal(get("takeaway-view").hidden, false);
  assert.match(get("takeaway-transfer").textContent, /San Francisco 4, Porto 15, Xi’an 31 points/);
  assert.match(get("takeaway-gap").textContent, /promised 92\.0% but only 59\.0% arrived on time/);
  assert.match(get("takeaway-trend").textContent, /33 → 19 → 3 points.*less time is left/);
  get("reset").fire("click");
  expectCheckpoint(get, 3, "86.30%", "Included");
  assert.equal(get("forecast-view").hidden, false);
  assert.equal(get("takeaway-view").hidden, true);
  assert.equal(get("outcome").hidden, true);
});

test("swapping the held-out city shows that fold's real rotation result", () => {
  const {get} = cleanStart();
  get("story-transfer").fire("click");
  get("city-1").fire("click");
  assert.equal(get("held-city").textContent, "San Francisco");
  assert.equal(get("fold-mae").textContent, "1.79 min");
  assert.equal(get("fold-gap").textContent, "+4 pts");
  assert.deepEqual([0, 1, 2].map((i) => get("train-name-" + i).textContent), ["Porto", "Chengdu", "Xi’an"]);
  get("city-2").fire("click");
  assert.match(get("narration").textContent, /Chengdu: only 1 trip selected at minute 3\. Too few to judge/);
  assert.match(get("transfer-scope").textContent, /very few test trips/);
  get("model-trees").fire("click");
  assert.equal(get("fold-model").textContent, "Simple trees");
  assert.equal(get("fold-seeds").textContent, "retrained once");
  get("reset").fire("click");
  assert.equal(get("transfer-view").hidden, true);
  expectCheckpoint(get, 3, "86.30%", "Included");
});

test("other taxis replay their own stored forecasts and reveal outcomes only on request", () => {
  const app = cleanStart(), {get} = app;
  const {trips} = JSON.parse(scripts.find(([, attrs]) => attrs.includes('id="forecast-data"'))[2]);
  assert.equal(trips.length, 5);
  assert(trips.every((t) => !("arrived_by_deadline" in t) && t.checkpoints.every((c) => !("later_gps" in c))));
  assert.match(get("fleet-count").textContent, /^2 of 6 taxis in the query/);
  get("trip-1").fire("click");
  assert.equal(get("query-trip").textContent, "San Francisco:new_udguic:1212738448");
  expectCheckpoint(get, 3, "92.78%", "Included");
  get("next").fire("click");
  get("next").fire("click");
  expectCheckpoint(get, 8, "97.16%", "Included");
  assert.equal(app.readCount(), 0);
  get("next").fire("click");
  assert.equal(app.readCount(), 1);
  assert.match(get("narration").textContent, /2 s after the 13-min deadline\. The minute-8 promise broke\./);
  assert.match(get("outcome").textContent, /Deadline missed\./);
  assert.equal(get("trip-1-badge").textContent, "promise broke");
  assert.equal(get("trip-0-badge").hidden, true);
  get("trip-3").fire("click");
  expectCheckpoint(get, 3, "72.87%", "Excluded");
  get("trip-1").fire("click");
  assert.equal(get("outcome").hidden, false);
  get("reset").fire("click");
  assert.equal(get("query-trip").textContent, "Xi'an:95741");
  assert.equal(get("trip-1-badge").hidden, true);
});

test("the between-forecasts view is opt-in and never changes the issued number or membership", () => {
  const app = cleanStart(), {get} = app;
  assert.equal(get("clock-note").hidden, true);
  get("play").fire("click");
  app.driveUntilChange();
  assert.doesNotMatch(get("issued-note").textContent, /between forecasts/);
  get("clock-view").checked = true;
  get("clock-view").fire("change");
  // Drive on past minute 3 (after the checkpoint hold) without reaching minute 5.
  for (let i = 0; i < 200 && app.timers.size && !/between/.test(get("issued-note").textContent); i++) app.timers.values().next().value();
  assert.equal(get("clock-note").hidden, false);
  expectCheckpoint(get, 3, "86.30%", "Included");
  assert.match(get("issued-note").textContent, /between forecasts \(exploratory, raw\): \d+\.\d%, \d+ of 13 futures left/);
  assert.match(get("gauge-fill").attributes.get("style"), /width:86\.30%/);
});
