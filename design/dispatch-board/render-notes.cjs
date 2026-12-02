// Print the speaker notes of a dispatch-board deck: one A4-landscape page per slide,
// with a picture of the slide above its <aside class="notes"> text.
//
//   node design/dispatch-board/render-notes.cjs [deck.html] [out.pdf]
//
// Defaults: reports/final/slides/slides.html -> outputs/TAXI_ARRIVAL_SPEAKER_NOTES.pdf (outputs/ is gitignored).
// Exits non-zero if any slide has no notes.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const esc = t => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

(async () => {
  const deck = path.resolve(process.argv[2] || 'reports/final/slides/slides.html');
  const out = path.resolve(process.argv[3] || 'outputs/TAXI_ARRIVAL_SPEAKER_NOTES.pdf');
  fs.mkdirSync(path.dirname(out), { recursive: true });

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  await page.goto('file://' + deck, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  const title = await page.title();
  const slides = await page.$$('.slide');
  const items = [];
  for (let i = 0; i < slides.length; i++) {
    const png = await slides[i].screenshot({ type: 'jpeg', quality: 80 });
    const note = await slides[i].$eval('aside.notes', a => a.textContent.trim()).catch(() => '');
    items.push({ img: 'data:image/jpeg;base64,' + png.toString('base64'), note });
  }
  const missing = items.map((it, i) => (it.note ? null : i + 1)).filter(Boolean);

  const doc = `<!doctype html><html><head><meta charset="utf-8"><style>
    @page { size: A4 landscape; margin: 12mm; }
    body { font-family: Inter, system-ui, sans-serif; color: #13202a; margin: 0; }
    .p { page-break-after: always; display: grid; grid-template-columns: 58% 1fr; gap: 8mm; align-items: start; }
    .p:last-child { page-break-after: auto; }
    img { width: 100%; border: 1px solid #ddd5c4; border-radius: 6px; }
    h2 { font-size: 11pt; margin: 0 0 3mm; color: #8a5a00; letter-spacing: .08em; text-transform: uppercase; }
    p { font-size: 15pt; line-height: 1.45; margin: 0; }
  </style></head><body>${items.map((it, i) => `
    <section class="p"><img src="${it.img}"><div><h2>Slide ${i + 1} · ${esc(title)}</h2><p>${esc(it.note || '(no notes)')}</p></div></section>`).join('')}
  </body></html>`;

  const notesPage = await browser.newPage();
  await notesPage.setContent(doc, { waitUntil: 'load' });
  await notesPage.pdf({ path: out, format: 'A4', landscape: true, printBackground: true });
  await browser.close();
  console.log('wrote ' + out + ' (' + items.length + ' slides)');
  if (missing.length) {
    console.error('slides without notes: ' + missing.join(', '));
    process.exit(1);
  }
})();
