# Dispatch board design system

The visual language of the Taxi Arrival Query Lab, packaged for slides and other static pages. It has a night-ink top bar with a taxi-checker band, warm paper surfaces, cream cards, dark equation slates with gold text, and green "in" / orange "out" states. The app introduced it in PR #19 (`app/query_lab.css`, `app/classroom.css`). This folder makes it reusable.

| File | What it is |
| --- | --- |
| `tokens.css` | Colors, fonts, shadow and checker pattern as CSS custom properties. Matches the app stylesheets at main 6529354. |
| `slides.css` | Slide components for 1280×720 px (16:9) pages. Needs `tokens.css`. |
| `starter.html` | A six-slide starter deck that shows every component. Copy it to begin a new deck. |
| `render.cjs` | Renders a deck to PDF (and optional PNGs) with Playwright and Chromium. It fails if an image is missing or a slide overflows. |

The class presentation built with it is `reports/final/slides/slides.html`.

## Render

```bash
npm i playwright && npx playwright install chromium   # once, outside the repo is fine
node design/dispatch-board/render.cjs                 # class deck -> outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf
node design/dispatch-board/render.cjs design/dispatch-board/starter.html outputs/starter.pdf outputs/starter-png
```

Opening the HTML in a browser shows the slides stacked for editing. Printing from Chrome with "Background graphics" turned on also works, but `render.cjs` is the reference build.

## Tokens

| Token | Value | Use |
| --- | --- | --- |
| `--ink` | `#13202a` | Text, slates, active controls |
| `--night` | `#0f1b24` | Top bar and hero |
| `--paper` / `--card` | `#f5f2ea` / `#fffdf8` | Page / panel surfaces |
| `--line` / `--tint` / `--soft` | `#e1dacb` / `#f1ecdf` / `#f6f2e8` | Borders / table headers / inner tiles |
| `--muted` | `#475763` | Secondary text, labels |
| `--taxi` / `--taxi-deep` | `#f2b705` / `#855600` | Checker band, markers / eyebrows, arrows |
| `--accent` | `#006762` | Teal headline numbers |
| `--yes` / `--no` | `#0f5f59` / `#b45309` | Kept or arrived / dropped or missed |
| `--in-bg`, `--in-fg`, `--out-bg`, `--out-fg` | | Badge fills |
| `--highlight` | `#fff4cf` | Focused table row, "say it simply" box |
| `--promised` | `#c9bfa9` | Sand bars for promised values in charts |
| `--font-ui` | Segoe UI Variable, Segoe UI, Inter, system-ui | All text |
| `--font-mono` | Cascadia Mono, DejaVu Sans Mono, monospace | Equations and SQL |

The app still keeps its own copy of these values, because its build embeds CSS verbatim in the page under a strict CSP. If you change a color, change it in `app/*.css` and `tokens.css` together.

## Components (`slides.css`)

| Class | Purpose |
| --- | --- |
| `.slide` | One 1280×720 page, a flex column. |
| `.hero` (+ `.course`, `h1`, `.q`, `.pills`, `.who`) | Title page and section dividers. |
| `.topbar` › `.topbar-inner` › `.wordmark`, `ol.chapters > li(.on / .done)` | Top bar with the chapter tracker. |
| `.body` | Content area under the top bar. Add `.grow` to the child that should take the leftover height. |
| `.eyebrow`, `.title`, `.lede` | Slide heading stack. |
| `.cols-2/3/4`, `.row`, `.col`, `.grow` | Layout. `.row` aligns to the top unless it has `.grow` or `.stretch`. |
| `.card` (`h3`, `.big`, `p`), `.soft` | Panels and stat tiles. |
| `.badge.in / .out / .dark` | Decision chips. |
| `.equation` (`.c` for a comment line), `.sql` | Dark slates. |
| `table`, `td.r`, `tr.focus` | Data tables with tabular figures. |
| `ol.points` | Numbered list with taxi-yellow markers. |
| `ol.stages > li.stage` | Pipeline cards with arrows, like the app's "How the model got it" panel. |
| `.fig` + `img`, `.legend > span[style="--sw: …"]` | Figure frame that scales the image to fit, plus a color legend. |
| `.kid` | A "Say it simply" box with a plain-language restatement. |
| `.atoms`, `.line` | The 13-weight strip and the number line used in the class deck. |
| `.takeaway` | Dark narration bar at the bottom: one sentence to remember. |
| `.pageno` | Page number. |

## Writing rules used in the class deck

- One idea per slide, and a title written as a sentence. Every slide ends with a takeaway bar.
- Put a "Say it simply" box on any slide with math or jargon.
- Copy numbers from the evidence (`reports/final/report/*.tex`, `reports/final/slides/slides.tex`, notebook, experiment tables). Do not round them differently from the report.
- Keep raw deadline probabilities, adjusted (calibrated) fixed-event probabilities and nominal intervals visibly distinct. Label exploratory results as exploratory.
- Name the colors in a legend on the slide. Do not rely on the chart alone.
