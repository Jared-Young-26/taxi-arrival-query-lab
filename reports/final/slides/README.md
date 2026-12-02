# Class presentation deck

`slides.html` is the presentation: 20 main slides, a backup divider and 4 backup slides at 1280×720 px. It is styled with the [dispatch-board design system](../../../design/dispatch-board/README.md), the same look as the Query Lab app.

- Edit the text in `slides.html`. Each `<section class="slide">` is one page.
- Render: `node design/dispatch-board/render.cjs` (from the repo root) writes `outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf`. It fails if a slide overflows or an image is missing.
- Check: `node --test tests/slide_deck.test.cjs` confirms that every number in `slides.tex` (next to this file) still appears here.

Figures in `img/`:

| File | Source |
| --- | --- |
| `slide-cohort.png`, `slide-transfer-xian.png`, `slide-sweep-xian-m3.png` | `reports/final/figures/` |
| `city-maps.png`, `map-to-probability.png`, `tail-and-reliability.png` | Approved notebook figures 03, 05 and 07 (the same images `slides.tex` reads from `outputs/approved-figures/`) |
| `raw-cdf-95741.png` | Right half of `map-to-probability.png` |
| `app-minute8.png` | Chromium capture of the classroom page at minute 8 of Xi'an trip 95741 |
