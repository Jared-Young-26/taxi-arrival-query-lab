# AGENTS.md: guide for AI coding agents

Read this before changing anything. It tells you what this repository is, where everything lives, how to run and check it, and what must never change. Humans: the same rules apply; start with [README.md](README.md).

## What this project is

A graduate course project (CS 63018/73018, Probabilistic Data Management). For a taxi journey in progress, a frozen transformer turns the GPS prefix observed at minute 3, 5 or 8, a supplied destination and historical weather into a finite distribution of remaining time (13 atoms with masses). From that distribution the system answers probabilistic queries such as "which journeys arrive by recorded start + 13 minutes with probability ≥ 80%?", stores versioned forecasts in SQLite, and measures reliability and freshness across four cities: Porto, San Francisco, Chengdu and Xi'an. The Query Lab web app demonstrates it. The deliverables are the app, a written report and a class presentation.

This is a frozen, evidence-backed baseline plus documentation and presentation work. Most tasks are writing, verification or small, opt-in additions. Retraining, new data and new product features are out of scope unless the project owner asks.

## Repository map

| Path | What is there |
| --- | --- |
| `run.sh`, `run.ps1` → `scripts/lab.py` | One-command setup: venv, evidence restore and hash check, `outputs/lab.db`, offline pages, 80% baseline guard, local server |
| `src/taxi_arrival/` | Python package. `contracts.py` (event, default threshold, tolerance), `features.py`, `frozen_model.py`, `probability.py`, `store.py`, `query_service.py`, `replay*.py`, `lab_db.py`, `lab_server.py`, `lab_static.py`, `query_lab.py`, `classroom_demo.py`, `notebook_figures.py`, `calibration/` |
| `app/` | Query Lab front end (HTML/CSS/JS, embedded into the built pages) |
| `notebooks/00_final_project.ipynb` | **Approved** executed notebook (the baseline). Reading copy: `docs/FINAL_PROJECT_NOTEBOOK.html` |
| `notebooks/01_four_city_query_lab.ipynb` | Companion four-city notebook |
| `experiments/` | Protocols (`*.md`) and committed results tables (`results/*/`), including `results/query-lab-verification.json`, the 80% cohort receipt |
| `data/` | `manifest.json` (release assets and SHA256 hashes), acquisition records, data guide. Data itself is gitignored |
| `reports/final/` | **Report and slides.** `report/` (LaTeX report), `slides/` (HTML class deck and LaTeX slides), `figures/`. Guide: [reports/final/README.md](reports/final/README.md) |
| `design/dispatch-board/` | Slide design system: `tokens.css`, `slides.css`, `starter.html`, `render.cjs` |
| `reports/` (other files), `reports/history/` | Supporting findings and historical write-ups, kept for the record |
| `docs/` | Contract (`DATA_CONTRACT.md`), `ARCHITECTURE.md`, `SETUP.md`, `LAB_DATABASE.md`, `CLASSROOM_RELEASE.md`, `REHEARSAL.md`, `SUBMISSION_CHECKLIST.md`, `DECISIONS.md`, `provenance/` |
| `tests/` | Python (`test_*.py`, unittest/pytest) and Node (`*.test.cjs`, `node --test`) |
| `references/` | Bibliography, source register, method papers |
| `research/legacy/` | Historical training code embedded in the approved notebook. Reference only, not an entry point |
| `protocol.json`, `attention_protocol.json` | Loaded by code from the repo root. Do not move. Other root `*_protocol.json` files are historical records |
| `outputs/` | Gitignored build products (`lab.db`, built pages, PDFs). Never commit it |

## Entry points

```sh
./run.sh                 # macOS/Linux, Python 3.12 required. Windows: .\run.ps1
./run.sh --test          # also run the Python and Node suites
./run.sh --static        # also export the static site to outputs/lab-site (python -m taxi_arrival.lab_static)
./run.sh --no-serve      # build and check only
./run.sh --retrain       # opt-in exploratory retrain; writes only outputs/retrain/
python -m taxi_arrival --city "Xi'an" --checkpoint 8 --minimum-probability 0.8   # snapshot query CLI
python -m taxi_arrival.replay_fixture --verify-inference                         # one-journey replay
```

The first run downloads the pinned v0.1.0 evidence release (data and frozen model) and takes several minutes. Later runs reuse it. The public site is published from the `gh-pages` branch; see `docs/CLASSROOM_RELEASE.md`.

## Tests

```sh
python -m unittest discover -s tests -v                  # needs the evidence restored (./run.sh does it)
node --test tests/*.test.cjs                             # lab_static/classroom/query_lab tests need outputs/ built first
node --test tests/slide_deck.test.cjs tests/report_sources.test.cjs   # report/slides checks; work on a bare clone
```

Report what you actually ran, on which commit, and the result. A test you did not run has not passed.

## Invariants: never change these

1. **The event.** `arrival_by_start_plus_13m`: arrival by recorded start + 13 minutes (`src/taxi_arrival/contracts.py`). At checkpoints 3, 5 and 8 the remaining budget is 10, 8 and 5 minutes. An arrival exactly at the deadline counts.
2. **The default threshold.** Minimum probability **0.8** (`DEFAULT_MINIMUM_PROBABILITY`), selection with tolerance `1e-12`. The classroom default stays 80%.
3. **Evidence and hashes.** Do not overwrite the v0.1.0 release assets or edit hashes in `data/manifest.json`. New evidence means a new versioned release plus a deliberate manifest update. The builders refuse inputs whose hash differs, and you must not weaken that check.
4. **The approved notebook** (`notebooks/00_final_project.ipynb`, SHA256 in `docs/provenance/approved-notebook.json`) and its reading copy are preserved byte for byte. New experiments go in new notebooks or `experiments/`.
5. **Baseline results.** `experiments/results/**` and `experiments/results/query-lab-verification.json` are records of runs. Do not regenerate or edit them to make something pass. The run script checks all twelve 80% cohort counts against the receipt.
6. **Calibration scope.** The isotonic calibration applies only to the fixed start + 13 event at its checkpoint. Do not apply it to other deadlines. Raw deadline probabilities, calibrated fixed-event probabilities and nominal 80% intervals are different quantities: keep them labelled apart in code, UI and text.
7. **Input/outcome separation.** Model inputs are the observed prefix, the supplied destination and allowlisted context. Outcomes, later GPS and durations belong to evaluation only. Weather is retrospective historical context and is exploratory.
8. **Numbers in writing** come from evidence. Change a number in the report or slides only with its evidence source. Keep `slides.tex` and `slides.html` in sync (`tests/slide_deck.test.cjs`).
9. **Public repository.** Commit only relative paths. No personal machine paths, credentials, tokens, email addresses or private infrastructure. Do not add names or contact details that are not already in the repo.

New methods are opt-in and labelled exploratory, with their scope stated. They never replace the defaults above.

## Working on the report and slides

Read [reports/final/README.md](reports/final/README.md). In short:

- Report: `reports/final/report/main.tex` (Sections 1–4), `results.tex` (5–8), `references.tex`. Build with `pdflatex` or `tectonic` from that folder. It compiles on a bare clone.
- Class deck: `reports/final/slides/slides.html`, rendered by `node design/dispatch-board/render.cjs` to `outputs/`. LaTeX record: `reports/final/slides/slides.tex`.
- Style: `design/dispatch-board/` (tokens, components, writing rules).
- Before pushing: `node --test tests/slide_deck.test.cjs tests/report_sources.test.cjs`.

## Git workflow

- `main` is the only working branch. Branch from current `main` (`docs/…`, `feature/…`, `fix/…`), keep the pull request focused, and open it into `main`.
- Never push to `gh-pages` from a feature branch, never force-push `main`, never commit `outputs/`, `data/raw/`, `data/final/` or `.venv/`.
- In the pull request say what changed, which evidence it relies on, what you ran and what remains uncertain. Get a human review before merging.
- Human team workflow: [CONTRIBUTING.md](CONTRIBUTING.md).
