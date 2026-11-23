const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const math = require("../app/query_math.js");

const artifact = process.env.QUERY_LAB_HTML || path.resolve(__dirname, "../outputs/query-lab.html");
const page = fs.readFileSync(artifact, "utf8");
const forecast = page.match(/id="forecast-data">([\s\S]*?)<\/script>/)[1];
const retrospective = page.match(/id="outcome-data">([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(forecast);
const scripts = [...page.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((entry) => entry[1]);
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-10, a + " differs from " + b);

test("browser selection agrees with the SQLite audit at all city checkpoints", () => {
  for (const receipt of data.counts) {
    const cohort = data.cohorts[receipt.city], block = cohort.steps[receipt.minute];
    const settings = {ids: cohort.ids, block, masses: data.masses, elapsed: receipt.minute,
      minimum: .8, tolerance: data.tolerance};
    assert.equal(math.query({...settings, deadline: 13, mode: "calibrated"}).length, receipt.selected);
    for (const [end, count] of Object.entries(receipt.raw_selected)) {
      assert.equal(math.query({...settings, deadline: Number(end), mode: "raw"}).length, count);
    }
    const knots = data.knots[receipt.minute];
    block.a.forEach((atoms, i) => near(math.calibrate(math.cdf(atoms, data.masses, 13 - receipt.minute), knots), block.p[i]));
  }
  assert.equal(data.counts.reduce((sum, row) => sum + row.eligible, 0), 99042);
  assert.equal(Object.keys(data.figures).length, 11);
  assert.equal(Object.keys(data.cases).length, 20);
});

test("inclusive atoms, isotonic interpolation and independent possible worlds", () => {
  near(math.cdf([1, 2, 2, 3], [.1, .2, .3, .4], 2), .6);
  near(math.calibrate(.5, [[.2, .8], [.1, .7]]), .4);
  near(math.calibrate(0, [[.2, .8], [.1, .7]]), .1);
  near(math.calibrate(1, [[.2, .8], [.1, .7]]), .7);
  const joint = math.arrivalCount([.8, .7]);
  joint.mass.forEach((value, k) => near(value, [.06, .38, .56][k]));
  near(joint.expectation, 1.5);
  assert.deepEqual(joint.all, [.5, .7]);
  assert.deepEqual(joint.any, [.8, 1]);
  assert.deepEqual(math.arrivalCount([1, 0]).mass, [0, 1, 0]);
  assert.throws(() => math.arrivalCount([]), RangeError);
  assert.throws(() => math.query({mode: "calibrated", deadline: 20}));
  near(math.probabilityAt({research: [[.2, .6, 1]]}, 0, 0, "research", 15, [10, 20, 30]), .4);
  assert.throws(() => math.probabilityAt({research: [[.2, 1]]}, 0, 0, "research", 9, [10, 30]), RangeError);
});

class NodeStub {
  constructor() {
    this.children = [];
    this.listeners = new Map();
    this.value = "";
    this.dataset = {};
    this.style = {};
    this.classList = {toggle() {}};
    this.attributes = {};
  }
  append(...nodes) { this.children.push(...nodes); }
  appendChild(node) { this.append(node); return node; }
  replaceChildren(...nodes) { this.children = nodes; }
  insertRow() { return this.appendChild(new NodeStub()); }
  addEventListener(name, handler) { this.listeners.set(name, handler); }
  setAttribute(name, value) { this.attributes[name] = value; }
  fire(name) { this.listeners.get(name)(); }
  getBoundingClientRect() { return {width: 500, height: 210}; }
  getContext() { return new Proxy({}, {get: (_, prop) => this.style[prop] ?? (() => {})}); }
}

test("a clean UI supports the Xi’an walkthrough, switching cities, raw queries and reset", () => {
  const nodes = new Map(), get = (id) => {
    if (!nodes.has(id)) nodes.set(id, new NodeStub());
    return nodes.get(id);
  };
  const checkpoints = [3, 5, 8].map((minute) => Object.assign(new NodeStub(), {dataset: {minute}}));
  get("forecast-data").textContent = forecast;
  let outcomeReads = 0;
  Object.defineProperty(get("outcome-data"), "textContent", {get: () => { outcomeReads += 1; return retrospective; }});
  const document = {getElementById: get, createElement: () => new NodeStub(), querySelectorAll: () => checkpoints};
  const window = {addEventListener() {}, clearInterval() {}, setInterval() { return 1; }};
  const context = vm.createContext({document, window, console: {error(error) { throw error; }}});
  scripts.forEach((script) => vm.runInContext(script, context));
  assert.equal(get("lab").hidden, false);
  assert.equal(get("reveal").disabled, true);
  for (const [i, probability] of ["86.30%", "64.90%", "92.19%"].entries()) {
    checkpoints[i].fire("click");
    assert.equal(get("probability").textContent, probability);
    assert.match(get("decision").textContent, i === 1 ? /^Excluded/ : /^Included/);
    assert.equal(outcomeReads, 0);
  }
  get("reveal").fire("click");
  assert.equal(outcomeReads, 1);
  assert.match(get("outcome").textContent, /487 s.*Deadline met/);
  assert.equal(get("research-mode").hidden, !data.researchCurve);
  if (data.researchCurve) {
    get("mode").value = "research";
    get("mode").fire("change");
    get("deadline").value = "18";
    get("deadline").fire("change");
    const cohort = data.cohorts["Xi'an"], block = cohort.steps[8];
    const index = cohort.ids.indexOf(data.defaultCase);
    const expected = .5 * (block.research[index][2] + block.research[index][3]);
    assert.equal(get("probability").textContent, (expected * 100).toFixed(2) + "%");
    assert.match(get("event").textContent, /Interpolated research estimate/);
    assert.match(get("query-source").textContent, /research deadline curve/);
  }
  get("city").value = "Chengdu";
  get("city").fire("change");
  assert.match(get("query-summary").textContent, /44 of 109 Chengdu.*minute 3/);
  assert.equal(get("research-mode").hidden, true);
  assert.equal(get("outcome").hidden, true);
  get("mode").value = "raw";
  get("mode").fire("change");
  get("deadline").value = "20";
  get("deadline").fire("change");
  assert.match(get("query-summary").textContent, /105 of 109 Chengdu/);
  get("threshold").value = "100";
  get("threshold").fire("input");
  assert.match(get("threshold-label").textContent, /100/);
  get("reset").fire("click");
  assert.equal(get("city").value, "Xi'an");
  assert.equal(get("deadline").value, "13");
  assert.equal(get("probability").textContent, "86.30%");
  assert.equal(get("outcome").hidden, true);
  assert.doesNotMatch(forecast, /"arrived_by_deadline"|"arrival":/);
});
