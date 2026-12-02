# Four-city Query Lab classroom release

## Build and verify

From the repository root with Python 3.12 and the [pinned environment and evidence](SETUP.md):

```sh
python scripts/fetch_data.py --bundle evidence --verify-only
python -m taxi_arrival.query_lab --verify-inference
python -m taxi_arrival.classroom_demo --verify-inference
python -m unittest discover -s tests -v
node --test tests/classroom_demo.test.cjs tests/query_lab.test.cjs
```

Open `outputs/query-lab.html` from the extracted submission or build directory. It reads no network resources. Use `outputs/query-lab-classroom.html` as the minimal offline fallback and identify the source transformer as the displayed model. The approved [notebook](../notebooks/00_final_project.ipynb) retains its eleven original figure groups, and the [companion notebook](../notebooks/01_four_city_query_lab.ipynb) works through the new calculations and evidence.

For a live local SQLite query against the pinned forecasts, build the HTML and run `python -m taxi_arrival.query_service` from the restored checkout. Open `http://127.0.0.1:8000`. The ranked list labels its SQLite source. If the service cannot answer, it uses the same bundled snapshot and labels the fallback. The SQLite service uses the same raw and calibrated query methods as the integration audit.

The four-city builder aligns all 99,042 saved states to their atom arrays. It verifies raw and calibrated fixed-event probabilities, checks the fitted normalizer IDs against source train roles, and reissues all 60 mapped checkpoint forecasts on CPU with `--verify-inference`. All 60 token matrices matched the approved notebook within 1e-6, with identical masks. At the 80% threshold, SQLite returns the same selected IDs as the exported fixture, and its raw probabilities at the two benchmark deadlines agree within 1e-12. A [build receipt](../experiments/results/query-lab-verification.json) records the counts and output hash.

| City | Paired journeys | Selected at 3 min | Selected at 5 min | Selected at 8 min |
| --- | ---: | ---: | ---: | ---: |
| Porto | 6,417 | 1,908 | 2,152 | 2,413 |
| San Francisco | 6,758 | 3,385 | 3,501 | 3,759 |
| Chengdu | 109 | 44 | 46 | 57 |
| Xi'an | 19,730 | 5,641 | 3,943 | 3,198 |

## Walkthrough

1. Start with Xi'an journey 95741, threshold 80%, and the fixed start-plus-13-minute event. At 3, 5 and 8 minutes, show the expanding GPS prefix and the fixed deadline.
2. Follow the raw sums 85%, 55%, and 92.5% and calibrations 86.30%, 64.90%, and 92.19%. Open the atom table and explain the inclusive cutoff and the checkpoint-specific isotonic map. The query decision goes included, excluded, included.
3. At minute 8 reveal the recorded arrival, 487 seconds after the start. Reopen the lab or press Reset and verify the reveal is hidden.
4. Switch to Chengdu. At minute 3 and threshold 80%, the fixed event selects 44 of 109 paired journeys. Switch to raw at start plus 20 minutes. The same threshold selects 105. Explain the difference in deadline before comparing counts.
5. Compare three displayed trips under the count query. The sum of their marginal probabilities is the expected count. Explain the independent-world assumption, then read the bounds for all or any arrivals.
6. Open the reliability evidence and show the empty Chengdu long group, Xi'an interval coverage and width, and the freshness benchmark. The older tree, history, spatial and learned-refresh experiments retain their original cohorts and scope.

## Static lab for GitHub Pages

The database-backed lab can be exported as a static site that needs no Python, server or setup at the
presentation. Build the lab database first, then export and check it against the live API:

```sh
python -m taxi_arrival.lab_db build --inference
python -m taxi_arrival.lab_static                 # outputs/lab-site/ and outputs/lab-static-parity.json
node --test tests/lab_static.test.cjs             # every recorded request matches the live Api
python -m http.server -d outputs/lab-site 8020    # optional local look at http://127.0.0.1:8020
```

`lab_static` asks the same `Api` the lab server uses for every answer and writes them as compressed JSON under
`lab-data/`. The page is the lab server's page plus `app/lab_static.js`, which answers its `/api/...` requests
from those files. Bars are stored for every whole percent (the sliders' steps), raw grid deadlines for every
whole minute from 9 to 30, and each journey's replay, outcome, weather, attention and what-ifs in hash
buckets. Outcomes stay in their own files and are read only when the page asks what happened. The fixed
start-plus-13-minute event and the 80% default are unchanged. `manifest.json` records the source commit, the
lab database hash and every file's SHA-256.

Publish the folder on the `gh-pages` branch, which holds only the built site, then choose
**Settings → Pages → Deploy from a branch → gh-pages / (root)**:

```sh
git worktree add --orphan -b gh-pages ../taxi-pages      # first time only
cp -r outputs/lab-site/. ../taxi-pages/
cd ../taxi-pages && git add -A && git commit -m "Static lab from <commit>" && git push -u origin gh-pages
```

The published site contains GPS prefixes, forecasts and recorded outcomes derived from all four trajectory
sources. The project owner approved publishing it; the source attributions in `data/` still apply.

## Report and slides

The November 23 Chrome rehearsal exercised the actual UI at 3, 5 and 8 minutes, the delayed outcome reveal, reset, the Chengdu deadline switch, the probability math pane, and the offline fallback. A live browser request also selected 3,198 of 19,730 Xi'an journeys at minute 8 through the local SQLite service. Perform the equipment check on the classroom device before presenting.

The [LaTeX sources](../reports/final/) include the revised Sections 1–4, technical methods, visual walkthrough, linked experiments, conclusions, references, and the slide deck. The report is in `reports/final/report/` and the LaTeX deck in `reports/final/slides/`. Both compile from a clean clone: the three approved notebook figures they include are committed under `reports/final/figures/approved/`, and a fresh `python -m taxi_arrival.notebook_figures` extraction in `outputs/approved-figures/` takes precedence when present. The [report and slides guide](../reports/final/README.md) has the full workflow.

```sh
cd reports/final/report && tectonic main.tex
cd ../slides && tectonic slides.tex
```

The class presentation deck is [`reports/final/slides/slides.html`](../reports/final/slides/slides.html). It uses the Query Lab's dispatch-board style from [`design/dispatch-board/`](../design/dispatch-board/README.md) and covers background, how the system is built, the math, the results and a wrap-up in plain language. Render it to a 16:9 PDF with Node and Playwright (the PDF lands in the gitignored `outputs/`):

```sh
node design/dispatch-board/render.cjs
node --test tests/slide_deck.test.cjs   # stylesheets and images resolve; every number in slides.tex appears in the deck
```

`slides.tex` stays as the LaTeX record of the same numbers.

The presentation browser rehearsal and Canvas upload use the final extracted package. Confirm the group presentation slot and package size in the course's announcement. Check source terms before transferring original trajectory archives. The source [manifest](../data/manifest.json) and [restoration instructions](SETUP.md) identify exact release assets and hashes.

Package from the repository checkout after rendering the report, slides, and the companion notebook HTML:

```sh
python -m nbconvert --to html --execute notebooks/01_four_city_query_lab.ipynb
python scripts/package_classroom.py --report path/to/main.pdf --slides path/to/slides.pdf --notebook-html path/to/query_lab_notebook.html
```

The output ZIP contains the report and deck, both offline demos, the companion reading copy, sources, and an outcome-free derived dataset of all 99,042 issued states. Original provider archives are restored separately through the pinned manifest subject to their source terms.

To include the optional research build, generate it with the [ETA follow-up commands](../experiments/results/eta-reliability-v2/README.md) and `--verify-inference`, then supply `--research-demo outputs/query-lab-research.html` to the package command. The packager verifies the research build's receipt and version. The screenshots under `reports/final/figures/` are captures of the running app during browser rehearsal. The [bounded extension plan](DEMO_ENHANCEMENTS.md) lists the questions, scope, and evidence requirements for future visuals.

## Workstream verification

| Issues | Evidence |
| --- | --- |
| #1 | Baseline execution and hashes are documented. Fresh teammate dependency installation and notebook execution remain open. |
| #2–#4 | The contract, four raw adapters and weather joins, portable context, and past-only prefix features are exercised by the raw and replay audits. |
| #5–#6 | The frozen CPU model reissues the mapped cases. The tree control remains a matched saved comparison. Independent scoring reproduces the frozen seed across four paired cohorts. |
| #7–#8 | The frozen exploratory protocol and matched Xi'an local experiment record fit/calibration segregation, issued forecasts, and all acceptance criteria. |
| #9–#10 | SQLite handles version replacement, expiry, completion, raw sums, and the cached fixed event. Replay costs and delayed-refresh disagreement are measured separately. |
| #11 | The four-city interface exposes mapped journeys, cohort queries, probability calculations, retrospective reveal, and the evidence tables and figures. |
| #12 | The full, fallback, and research builds worked in Chrome from the extracted review ZIP. The live SQLite path was also tested in Chrome. The classroom equipment check remains a presentation handoff task. |
| #13 | The report, slides, companion notebook and derived-data archive are implemented. Final handoff depends on course packaging requirements and group review. |
| #14 | The matched weather-on/off experiment is complete under its recorded exploratory protocol. |
| #15 | The active tracker links the remaining handoff checks. |

## Evidence

- [Raw source rebuild and exclusion audit](../experiments/results/raw-audit-v1/)
- [Independent paired evaluation and figures](../experiments/results/paired-evaluation-v1/)
- [Xi'an local calibration](../experiments/results/transformer-local-calibration-v1/)
- [Chronological replay and SQLite refresh](../experiments/results/replay-benchmark-v1/)
- [Weather ablation](../experiments/results/weather-ablation-v1/)
