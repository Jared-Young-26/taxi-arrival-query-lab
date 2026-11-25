// Record a ~90-second silent fallback video of the classroom main path, with on-screen captions.
//
//   node scripts/record_fallback.cjs outputs/query-lab-classroom.html outputs/fallback
//
// Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).
// Writes fallback.webm in the output folder. Captions are injected for the recording only; the page
// itself is not changed. Use it only if the live page cannot run in the room.
"use strict";
const path = require("path");
const fs = require("fs");
const {chromium} = require("playwright");

const [html = "outputs/query-lab-classroom.html", outDir = "outputs/fallback"] = process.argv.slice(2);
const SIZE = {width: 1280, height: 720};

async function caption(page, text) {
  await page.evaluate((t) => {
    let box = document.getElementById("fallback-caption");
    if (!box) {
      box = document.createElement("div");
      box.id = "fallback-caption";
      box.style.cssText = "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:9999;max-width:1100px;" +
        "padding:10px 18px;border-radius:10px;background:rgba(19,32,42,.92);color:#fff;" +
        "font:600 20px/1.35 system-ui,sans-serif;text-align:center;box-shadow:0 4px 18px rgba(0,0,0,.25)";
      document.body.appendChild(box);
    }
    box.textContent = t;
  }, text);
}

async function focus(page, selector) {
  await page.evaluate((sel) => document.querySelector(sel).scrollIntoView({block: "end", behavior: "smooth"}), selector);
  await page.waitForTimeout(700);
}

async function until(page, test, limitMs) {
  const start = Date.now();
  while (Date.now() - start < limitMs) {
    if (await page.evaluate(test)) return true;
    await page.waitForTimeout(200);
  }
  return false;
}

(async () => {
  fs.mkdirSync(outDir, {recursive: true});
  const browser = await chromium.launch();
  const context = await browser.newContext({viewport: SIZE, recordVideo: {dir: outDir, size: SIZE}});
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("file://" + path.resolve(html));
  await page.waitForTimeout(800);

  await caption(page, "Question: when the database says a taxi is at least 80% likely to arrive within 13 minutes, can you believe it?");
  await page.waitForTimeout(6000);

  await caption(page, "Xi'an taxi 95741. The model sees one GPS dot per minute and issues a forecast at minutes 3, 5 and 8.");
  await page.click("#play");
  await focus(page, "#forecast-view");
  const reached = await until(page, () => !document.getElementById("reveal").disabled, 45000);
  if (!reached) throw new Error("Drive did not reach minute 8");
  await caption(page, "Minute 3: 86%, kept. Minute 5: stuck, 65%, dropped. Minute 8: 92%, kept again. The answer changed because the data changed.");
  await page.waitForTimeout(6000);

  await page.evaluate(() => window.scrollTo({top: 0, behavior: "smooth"}));
  await page.click("#reveal");
  await focus(page, "#forecast-view");
  await caption(page, "It arrived at 8:07. But one trip proves nothing. What about every Xi'an taxi the query kept?");
  await page.waitForTimeout(6000);

  await page.click("#story-cohort");
  await focus(page, "#cohort-view");
  await caption(page, "Promised about 92%. At minute 3 only 59% arrived on time; at minute 8, 90%. Only trips still driving at minute 8 are scored.");
  await page.waitForTimeout(10000);

  await page.click("#story-transfer");
  await focus(page, "#transfer-view");
  await caption(page, "Train on three cities, test on the fourth. San Francisco: 4 points off at minute 3.");
  await page.waitForTimeout(6000);
  await page.click("#city-3");
  await focus(page, "#transfer-view");
  await caption(page, "Xi'an: 31 points off. Which city you test on matters more than which model you pick.");
  await page.waitForTimeout(7000);

  await page.click("#story-takeaway");
  await focus(page, "#takeaway-view");
  await caption(page, "The query is exact. The probability is not automatically honest. A new city is the hard part.");
  await page.waitForTimeout(9000);

  const video = page.video();
  await context.close();
  await browser.close();
  const target = path.join(outDir, "fallback.webm");
  fs.renameSync(await video.path(), target);
  console.log(target, errors.length ? "page errors: " + JSON.stringify(errors) : "no page errors");
})().catch((error) => { console.error(error); process.exit(1); });
