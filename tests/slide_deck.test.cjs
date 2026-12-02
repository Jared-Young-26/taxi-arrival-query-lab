// Checks the dispatch-board class deck without a browser:
// its stylesheets and images exist, and every number in the LaTeX deck also appears in the HTML deck.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const root = path.resolve(__dirname, "..");
const deckPath = path.join(root, "reports/final/slides/slides.html");
const deck = fs.readFileSync(deckPath, "utf8");

test("deck stylesheets and images resolve", () => {
  const refs = [...deck.matchAll(/(?:href|src)="([^"#:]+)"/g)].map(m => m[1]);
  assert.ok(refs.some(r => r.endsWith("tokens.css")), "tokens.css is linked");
  assert.ok(refs.some(r => r.endsWith("slides.css")), "slides.css is linked");
  for (const ref of refs) {
    assert.ok(fs.existsSync(path.resolve(path.dirname(deckPath), ref)), `missing ${ref}`);
  }
});

test("every number in slides.tex appears in the HTML deck", () => {
  const tex = fs.readFileSync(path.join(root, "reports/final/slides/slides.tex"), "utf8")
    .split("\\begin{document}")[1]
    .replace(/\\(?:vspace\*?|hspace|fontsize)\{[^}]*\}(?:\{[^}]*\})?/g, " ")  // layout lengths
    .replace(/\[[^\]]*(?:in|linewidth)\]/g, " ")                               // [height=3.3in]
    .replace(/\{\.?\d*\\?linewidth\}/g, " ")                                    // minipage widths
    .replace(/\d\d_[a-z_]+\.png/g, " ")                                         // notebook figure names
    .replace(/\\%/g, "%").replace(/\{,\}/g, ",");
  const text = deck.replace(/<[^>]+>/g, " ").replace(/&[a-z]+;/g, " ");
  const numbers = new Set(tex.match(/\d[\d,]*(?:\.\d+)?/g).map(n => n.replace(/,$/, "")));
  const missing = [...numbers].filter(n => !text.includes(n));
  assert.deepEqual(missing, [], "numbers from slides.tex missing in the HTML deck");
});
