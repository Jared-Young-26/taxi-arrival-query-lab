# Class presentation deck

`slides.html` is the presentation: 21 main slides, a backup divider and 5 backup slides at 1280×720 px. Each slide carries its speaker notes in `<aside class="notes">` (hidden on the slide). It is styled with the [dispatch-board design system](../../../design/dispatch-board/README.md), the same look as the Query Lab app.

- Edit the text in `slides.html`. Each `<section class="slide">` is one page.
- Render: `node design/dispatch-board/render.cjs` (from the repo root) writes `outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf`. It fails if a slide overflows or an image is missing.
- Speaker notes: `node design/dispatch-board/render-notes.cjs` writes `outputs/TAXI_ARRIVAL_SPEAKER_NOTES.pdf` (one page per slide, picture plus notes). It fails if a slide has no notes.
- Check: `node --test tests/slide_deck.test.cjs` confirms that every number in `slides.tex` (next to this file) still appears here.

Figures in `img/`:

| File | Source |
| --- | --- |
| `slide-cohort.png`, `slide-transfer-xian.png`, `slide-sweep-xian-m3.png` | `reports/final/figures/` |

In `slides.html` the threshold-sweep backup (slide 24) is an inline SVG drawn in the deck colours from the Query Lab's `/api/sweep` rows for Xi'an at minute 3 (static build: `lab-data/part/3-3.json.gz`, `sweep`). `slides.tex` keeps the `slide-sweep-xian-m3.png` capture.
| `city-maps.png`, `map-to-probability.png`, `tail-and-reliability.png` | Approved notebook figures 03, 05 and 07 (the same images `slides.tex` reads from `outputs/approved-figures/`) |
| `raw-cdf-95741.png` | Right half of `map-to-probability.png` |
| `app-minute8.png` | Chromium capture of the classroom page at minute 8 of Xi'an trip 95741 |
| `confidence-95741.png` | Chromium capture of the Query Lab's "Confidence over the trip" panel at minute 8 of Xi'an trip 95741 (public site build) |
