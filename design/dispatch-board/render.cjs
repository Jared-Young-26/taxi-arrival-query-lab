// Render a dispatch-board slide deck (HTML, one <section class="slide"> per 1280x720 page) to PDF.
//
//   node design/dispatch-board/render.cjs [deck.html] [out.pdf] [pngDir]
//
// Defaults: reports/final/slides/slides.html -> outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf (outputs/ is gitignored).
// Needs Node 18+ and Playwright with Chromium (npm i playwright && npx playwright install chromium).
// Exits non-zero if any slide's content spills off its page, so a text edit cannot silently clip.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const deck = path.resolve(process.argv[2] || 'reports/final/slides/slides.html');
  const out = path.resolve(process.argv[3] || 'outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf');
  const pngDir = process.argv[4] ? path.resolve(process.argv[4]) : null;
  fs.mkdirSync(path.dirname(out), { recursive: true });
  if (pngDir) fs.mkdirSync(pngDir, { recursive: true });

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 2 });
  await page.goto('file://' + deck, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);

  const issues = await page.evaluate(() => {
    const bad = [];
    const broken = [...document.images].filter(img => !img.complete || img.naturalWidth === 0);
    broken.forEach(img => bad.push('missing image: ' + img.getAttribute('src')));
    document.querySelectorAll('.slide').forEach((slide, i) => {
      const box = slide.getBoundingClientRect();
      slide.querySelectorAll('*').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width && (r.bottom > box.bottom + 1 || r.right > box.right + 1)) {
          bad.push('slide ' + (i + 1) + ': <' + el.tagName.toLowerCase() + ' class="' + el.className + '"> spills off the page');
        }
      });
      const body = slide.querySelector('.body');
      if (body && body.scrollHeight > body.clientHeight + 2) {
        bad.push('slide ' + (i + 1) + ': content taller than the slide (' + body.scrollHeight + ' > ' + body.clientHeight + ')');
      }
    });
    return bad;
  });

  await page.pdf({ path: out, width: '1280px', height: '720px', printBackground: true, preferCSSPageSize: true });
  if (pngDir) {
    const slides = await page.$$('.slide');
    for (let i = 0; i < slides.length; i++) {
      await slides[i].screenshot({ path: path.join(pngDir, 'slide-' + String(i + 1).padStart(2, '0') + '.png') });
    }
  }
  const count = await page.$$eval('.slide', s => s.length);
  await browser.close();
  console.log('wrote ' + out + ' (' + count + ' slides)');
  if (issues.length) {
    console.error(issues.join('\n'));
    process.exit(1);
  }
  console.log('layout ok: no missing images, nothing spills off a slide');
})();
