# Final report and slides: contributor guide

Everything the team writes for the final submission lives here. The report and the LaTeX slides are pdfLaTeX sources, the class presentation is an HTML deck styled by the [dispatch-board design system](../../design/dispatch-board/README.md), and the tests keep the numbers in all of them in sync with each other.

## Where each part lives

```
reports/final/
├── README.md                this guide
├── report/                  the written report (pdfLaTeX)
│   ├── main.tex             entry point: title, Sections 1–4, then \input{results} and \input{references}
│   ├── results.tex          Sections 5–8: techniques, visual walkthrough, experiments, conclusion, reproducibility
│   └── references.tex       thebibliography (keys match references/ in the repo root)
├── slides/                  the presentation
│   ├── slides.html          the class deck (25 pages at 1280×720: 20 main, a backup divider, 4 backup)
│   ├── img/                 images the HTML deck shows
│   ├── slides.tex           LaTeX record of the same numbers (15 pages, article class)
│   └── README.md            where each deck image comes from
└── figures/                 figures the LaTeX sources include
    ├── *.png                app captures and slide charts
    └── approved/            byte-identical copies of approved notebook figures 03, 05 and 07

design/dispatch-board/       the slide design system (tokens.css, slides.css, starter.html, render.cjs)
tests/slide_deck.test.cjs    every number in slides.tex must appear in slides.html
tests/report_sources.test.cjs every LaTeX figure resolves to a committed file; approved copies match the deck's
scripts/overleaf_bundle.py   flat ZIP of the report and LaTeX slides for Overleaf
```

| You want to change… | Edit | Then |
| --- | --- | --- |
| Report text, Sections 1–4 | `report/main.tex` | Build the report |
| Methods, walkthrough, experiments, conclusion | `report/results.tex` | Build the report |
| A citation | `report/references.tex` (and `references/` if you add a source) | Build the report |
| What is said in class | `slides/slides.html` | Render the deck, run the tests |
| A number on a slide | Its evidence first (see below), then `slides/slides.tex` **and** `slides/slides.html` | Run the tests |
| Colors, fonts, slide components | `design/dispatch-board/tokens.css` / `slides.css` (and the matching `app/*.css` for colors) | Render the deck and `starter.html` |

## Build the PDFs

All PDFs go to places Git ignores (`outputs/` or a temporary folder). Never commit generated PDFs.

### Report and LaTeX slides

Both compile from a fresh clone without the private evidence. Either engine works; both were checked with pdfLaTeX.

```sh
cd reports/final/report && pdflatex main.tex && pdflatex main.tex      # twice, for references; or: tectonic main.tex
cd ../slides && pdflatex slides.tex && pdflatex slides.tex             # or: tectonic slides.tex
```

`\graphicspath` looks in `outputs/approved-figures/` first, so a fresh `python -m taxi_arrival.notebook_figures` extraction is used when it exists, then the committed copies in `figures/approved/`, then `figures/`. Delete the `.aux/.log/.out/.toc/.pdf` files afterwards or compile with `-output-directory` pointed outside the repo.

**Overleaf:** `python scripts/overleaf_bundle.py` writes `outputs/overleaf-final.zip`. Upload it with *New project → Upload project*, then compile `main.tex` and `slides.tex` (set each as the main document in turn). Overleaf edits do not flow back automatically. Copy changed `.tex` files back into `report/` or `slides/` and open a pull request.

### Class deck (HTML → PDF)

Needs Node 18+ and Playwright with Chromium.

```sh
npm i playwright && npx playwright install chromium     # once; outside the repo is fine
node design/dispatch-board/render.cjs                   # -> outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf
```

`render.cjs` fails if an image is missing or any slide's content spills off its page, so a long edit cannot silently clip. For quick edits, open `slides/slides.html` in a browser: the slides stack vertically. To start a new deck, copy `design/dispatch-board/starter.html`. It shows every component.

## Keep the numbers in sync with the evidence

Numbers flow one way: **evidence → report → slides**. Never type a number into the slides that is not in the report or the evidence.

1. **Evidence** is the source of truth: the approved notebook (`notebooks/00_final_project.ipynb`, reading copy `docs/FINAL_PROJECT_NOTEBOOK.html`), the experiment tables under `experiments/results/*/` (each has a README), and the 80% cohort receipt `experiments/results/query-lab-verification.json`.
2. **Report** (`report/*.tex`) quotes the evidence. When you add or change a number, name its source file in the pull request.
3. **Slides**: `slides.tex` and `slides.html` must agree. `node --test tests/slide_deck.test.cjs` fails if any number in `slides.tex` is missing from `slides.html`. Keep the same rounding as the report.

Run before every push that touches this folder:

```sh
node --test tests/slide_deck.test.cjs tests/report_sources.test.cjs
```

Writing rules that keep the claims defensible:

- The fixed event is **arrival by recorded start + 13 minutes**, and the classroom default minimum probability is **80%**. Do not change either in text, figures or examples.
- Keep three things visibly distinct: raw deadline probabilities `P(T ≤ d)` from the stored distribution, calibrated probabilities for the fixed start + 13 event, and nominal 80% prediction intervals.
- "Exact" means exact relative to the stored distribution. Empirical accuracy and reliability against outcomes are separate claims.
- Label exploratory work (retrospective weather, the research deadline curve, extra architectures) as exploratory. Keep unfavorable results.
- Report paired and subgroup counts with their limits, especially the small Chengdu cohort.
- The slide writing rules (one idea per slide, a "Say it simply" box for math, a takeaway bar) are in the [design system README](../../design/dispatch-board/README.md#writing-rules-used-in-the-class-deck).

## Branch and pull request workflow

`main` is the only working branch. `gh-pages` is the published Query Lab site: never commit to it by hand from a writing branch.

```sh
git switch main && git pull --ff-only
git switch -c docs/report-results-wording       # or docs/slides-transfer, design/slide-tokens …
# edit, build, run the two tests
git add reports/final design/dispatch-board
git commit -m "Report: tighten the transfer paragraph"
git push -u origin docs/report-results-wording
```

Open a pull request into `main` and say:

- which sections or slides changed;
- for any changed number, the evidence file it comes from;
- that `node --test tests/slide_deck.test.cjs tests/report_sources.test.cjs` passed, and which PDFs you built.

Ask a teammate to review before merging. Two people editing the same `.tex` file is fine as long as you edit different sections; pull `main` before you start and keep pull requests small. The general team workflow is in [CONTRIBUTING.md](../../CONTRIBUTING.md); AI coding agents should read [AGENTS.md](../../AGENTS.md).
