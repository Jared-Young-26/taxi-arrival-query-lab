"use strict";
// Replays the live Api's answers (outputs/lab-static-parity.json) through the static site's fetch shim.
// Build first: python -m taxi_arrival.lab_db build --inference && python -m taxi_arrival.lab_static
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..");
const SITE = path.resolve(process.env.LAB_STATIC_SITE || path.join(ROOT, "outputs", "lab-site"));
const PARITY = path.resolve(process.env.LAB_STATIC_PARITY || path.join(ROOT, "outputs", "lab-static-parity.json"));

function shim() {
  const files = [];
  const realFetch = async (url) => {
    const file = path.join(SITE, decodeURIComponent(new URL(url).pathname).replace(/^\/site\//, ""));
    files.push(file);
    if (!file.startsWith(SITE + path.sep) || !fs.existsSync(file)) return new Response("missing", {status: 404});
    return new Response(fs.readFileSync(file));
  };
  const window = {fetch: realFetch, setTimeout};
  const document = {baseURI: "https://example.test/site/", addEventListener() {}};
  const context = vm.createContext({window, document, URL, Response, Blob, TextEncoder, TextDecoder,
    DecompressionStream, Uint8Array, JSON, Math, Number, String, Object, Promise, Error, console, setTimeout});
  vm.runInContext(fs.readFileSync(path.join(ROOT, "app", "lab_static.js"), "utf8"), context);
  return window;
}

test("the static page carries the shim and the lab page", () => {
  const html = fs.readFileSync(path.join(SITE, "index.html"), "utf8");
  assert.match(html, /<body data-backend="lab" data-static="1">/);
  const lf = (text) => text.replace(/\r\n/g, "\n");  // Windows checkouts may carry CRLF
  assert.ok(lf(html).includes(lf(fs.readFileSync(path.join(ROOT, "app", "lab_static.js"), "utf8"))));
  assert.ok(html.indexOf("labStatic") < html.indexOf('id="forecast-data"'), "shim must load before the page scripts");
  assert.ok(fs.existsSync(path.join(SITE, ".nojekyll")));
});

test("no absolute local paths in the site", () => {
  const pattern = /[A-Za-z]:\\\\?Users|\/home\/[a-z]|\/Users\/[A-Za-z]|OneDrive - /;
  const walk = (dir) => fs.readdirSync(dir, {withFileTypes: true}).flatMap((entry) =>
    entry.isDirectory() ? walk(path.join(dir, entry.name)) : [path.join(dir, entry.name)]);
  const zlib = require("node:zlib");
  for (const file of walk(SITE)) {
    let text = fs.readFileSync(file);
    if (text[0] === 0x1f && text[1] === 0x8b) text = zlib.gunzipSync(text);
    assert.ok(!pattern.test(text.toString("utf8")), "local path in " + path.relative(SITE, file));
  }
});

test("every recorded request gets the live server's answer", async () => {
  const {cases} = JSON.parse(fs.readFileSync(PARITY, "utf8"));
  const window = shim();
  assert.ok(cases.length > 100);
  let checked = 0;
  for (const item of cases) {
    const response = await window.fetch(item.path);
    assert.equal(response.status, item.status, item.path);
    if (item.csv) assert.equal(await response.text(), item.body, item.path);
    else assert.deepStrictEqual(await response.json(), JSON.parse(JSON.stringify(item.body)), item.path);
    checked += 1;
  }
  assert.equal(checked, cases.length);
});
