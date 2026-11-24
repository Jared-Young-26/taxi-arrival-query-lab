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
      "arc", "fill", "fillText", "fillRect"].map((name) => [name, draw]));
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
  return {get, buttons, timers, readCount: () => outcomeReads,
    advancePlayback: () => timers.values().next().value()};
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
});

test("fresh start plays the three recorded checkpoints and reveals the outcome only on request", () => {
  const app = cleanStart(), {get} = app;
  assert.equal(get("workspace").hidden, false);
  assert.equal(get("load-error").hidden, true);
  assert.equal(get("threshold-label").textContent, "80%");
  assert.equal(get("outcome").hidden, true);
  expectCheckpoint(get, 3, "86.30%", "Included");
  get("play").fire("click");
  app.advancePlayback();
  expectCheckpoint(get, 5, "64.90%", "Excluded");
  assert.equal(get("reveal").disabled, true);
  app.advancePlayback();
  expectCheckpoint(get, 8, "92.19%", "Included");
  assert.equal(app.timers.size, 0);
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

test("Next walks the six story steps and only reads the outcome when it is reached", () => {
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
  get("next").fire("click");
  assert.equal(get("takeaway-view").hidden, false);
  assert.match(get("takeaway-gap").textContent, /promised 92\.0% but only 59\.0% arrived on time/);
  assert.match(get("takeaway-trend").textContent, /33 → 19 → 3 points/);
  get("reset").fire("click");
  expectCheckpoint(get, 3, "86.30%", "Included");
  assert.equal(get("forecast-view").hidden, false);
  assert.equal(get("takeaway-view").hidden, true);
  assert.equal(get("outcome").hidden, true);
});
