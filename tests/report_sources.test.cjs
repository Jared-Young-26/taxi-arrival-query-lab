// Checks that the LaTeX report and slides compile from a clean clone as far as files go:
// every \includegraphics resolves through the source's \graphicspath to a committed file
// (outputs/ is gitignored, so it is skipped here), and the committed copies of the approved
// notebook figures are byte-identical to the ones the HTML deck shows.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const root = path.resolve(__dirname, "..");
const final = path.join(root, "reports/final");
const sources = ["report/results.tex", "slides/slides.tex"];  // main.tex \input{}s results.tex

function graphicsPath(file) {
  const main = file.startsWith("report/") ? "report/main.tex" : file;
  const line = fs.readFileSync(path.join(final, main), "utf8").match(/\\graphicspath\{((?:\{[^}]*\})+)\}/);
  assert.ok(line, `${main} has a \\graphicspath`);
  return [...line[1].matchAll(/\{([^}]*)\}/g)].map(m => m[1]);
}

for (const file of sources) {
  test(`${file}: every figure resolves to a committed file`, () => {
    const dir = path.dirname(path.join(final, file));
    const prefixes = ["", ...graphicsPath(file)].filter(p => !p.includes("outputs/"));
    const text = fs.readFileSync(path.join(final, file), "utf8");
    const names = [...text.matchAll(/\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}/g)].map(m => m[1]);
    assert.ok(names.length > 0);
    for (const name of names) {
      const hit = prefixes.some(p => fs.existsSync(path.join(dir, p, name)));
      assert.ok(hit, `${name} not found via ${prefixes.join(", ")}`);
    }
  });
}

test("committed approved figures match the deck's copies", () => {
  const pairs = {
    "03_observed_city_maps.png": "city-maps.png",
    "05_map_to_probability.png": "map-to-probability.png",
    "07_tail_and_reliability.png": "tail-and-reliability.png",
  };
  for (const [approved, deck] of Object.entries(pairs)) {
    const a = fs.readFileSync(path.join(final, "figures/approved", approved));
    const b = fs.readFileSync(path.join(final, "slides/img", deck));
    assert.ok(a.equals(b), `${approved} differs from slides/img/${deck}`);
  }
});
