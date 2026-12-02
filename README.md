# Taxi Arrival Query Lab

**Approved group project:** trustworthy probabilistic taxi arrival queries across cities.

Given the GPS path observed so far, a supplied destination and matching historical weather, estimate the chance of arrival before a deadline. Store and query those evolving probability records, then measure reliability across cities/trip lengths and the cost of keeping answers current.

## Working on this repo: teammates and AI agents

- **AI coding agents** (Claude Code, Codex, Copilot, Cursor…): read [AGENTS.md](AGENTS.md) first. It has the repo map, entry points, tests and the invariants that must never change. `CLAUDE.md` points there too.
- **Writing the report or slides:** everything is in [reports/final/](reports/final/README.md). The [contributor guide](reports/final/README.md) covers where each part lives, how to build the PDFs (pdfLaTeX/tectonic, Overleaf, and `render.cjs` for the HTML deck), how to keep numbers in sync with the evidence, and the branch/pull request workflow.
- **Slide design system:** [design/dispatch-board/](design/dispatch-board/README.md) (tokens, components, starter deck, writing rules).
- **Code and experiments:** [CONTRIBUTING.md](CONTRIBUTING.md) and the [setup guide](docs/SETUP.md).

| Deliverable | Source | Build |
|---|---|---|
| Written report | `reports/final/report/main.tex` (+ `results.tex`, `references.tex`) | `cd reports/final/report && pdflatex main.tex` (run twice) |
| Class presentation | `reports/final/slides/slides.html` | `node design/dispatch-board/render.cjs` → `outputs/TAXI_ARRIVAL_SLIDES_QUERYLAB.pdf` |
| LaTeX slides (same numbers) | `reports/final/slides/slides.tex` | `cd reports/final/slides && pdflatex slides.tex` |
| Query Lab | `src/taxi_arrival/`, `app/` | `./run.sh` / `.\run.ps1` |

## Read first

1. [The executed notebook, readable HTML](docs/FINAL_PROJECT_NOTEBOOK.html): begins with the plain-language explanation and contains all saved figures/code/results. Download/open the HTML locally; GitHub's file view shows its source.
2. [Foundation notebook](notebooks/00_final_project.ipynb): the exact executed notebook shared with the group, preserved as the initial baseline.
3. Current Query Lab docs: [architecture](docs/ARCHITECTURE.md), [forecast contract](docs/DATA_CONTRACT.md), [lab database and local server](docs/LAB_DATABASE.md), [classroom release](docs/CLASSROOM_RELEASE.md), [rehearsal](docs/REHEARSAL.md) and [submission checklist](docs/SUBMISSION_CHECKLIST.md).
4. [Team workflow](CONTRIBUTING.md) and [data guide](data/README.md).

Historical planning, kept for the record: the [approved project plan](docs/FINAL_PROJECT_PLAN.md) (October 2026) and the [implementation roadmap and UI concept](docs/ROADMAP.md) (November 17, 2026). Earlier findings that name the notebook's old working title are in [reports/history/](reports/history/).

The [repository status note](docs/REPOSITORY_STATUS.md) maps historical handoff instructions to this repo's current layout. Use this README and the setup guide for installation.

GitHub repository: https://github.com/Jared-Young-26/taxi-arrival-query-lab

## One command: clone to running lab

From the repository root, with Python 3.12 installed:

```sh
./run.sh            # macOS / Linux
.\run.ps1           # Windows PowerShell
```

It creates `.venv`, installs `requirements.txt`, verifies (or downloads) the SHA256-pinned evidence release, builds `outputs/lab.db` with the frozen-model CPU reissue, builds the two offline pages with `--verify-inference`, checks all twelve 80% start-plus-13-minute cohort counts against [the tracked receipt](experiments/results/query-lab-verification.json), then serves the lab at http://127.0.0.1:8010. Later runs reuse whatever is already present and valid. Nothing is retrained by default; the forecasts are the pinned ones.

| Option | Effect |
|---|---|
| `--test` | Also run the Python and Node test suites |
| `--from-dir PATH` | Read the release ZIPs from a folder (e.g. shared OneDrive) instead of GitHub |
| `--rebuild` | Rebuild `lab.db` and the pages even if present |
| `--retrain` | Opt in: exploratory weather-on/off retrain and deadline-curve fit, written only to `outputs/retrain/` |
| `--static` | Also run the static export (`taxi_arrival.lab_static`) when it is in the checkout |
| `--raw` | Also restore the raw trajectory archives |
| `--no-serve`, `--port N`, `--open` | Build only; choose the port; open a browser |

If no download route works (GitHub CLI signed in, GitHub REST, or an anonymous public download), the script stops before building and prints what to do. Details: [setup guide](docs/SETUP.md#0-one-command-setup).

## Get running step by step — Python 3.12

Clone the repository, open a terminal in its root, then on Windows:

```powershell
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
gh auth login
./.venv/Scripts/python.exe scripts/fetch_data.py --bundle evidence
./.venv/Scripts/python.exe -m ipykernel install --user --name taxi-arrival-team --display-name "Taxi Arrival Team"
./.venv/Scripts/python.exe -m jupyterlab
```

Open `notebooks/00_final_project.ipynb`, select **Taxi Arrival Team**, then restart/run all cells. On macOS/Linux, use `python3.12` to create the environment and `.venv/bin/python` in place of `./.venv/Scripts/python.exe` in subsequent commands. The detailed [setup guide](docs/SETUP.md) includes copyable commands and an offline OneDrive option.

Alternative: execute/export directly with `python scripts/run_notebook.py` from the installed environment. The default run uses the included snapshot restored by `fetch_data.py`, redraws the analysis, repeats one frozen transformer inference and demonstrates a SQLite probability query. It does not retrain every historic experiment or connect to live taxis.

Try the first reusable query module:

```powershell
./.venv/Scripts/python.exe -m taxi_arrival --city "Xi'an" --checkpoint 8 --minimum-probability 0.8
```

This queries actual saved forecasts for arrival by recorded start + 13 minutes. At checkpoint 8, five minutes remain until that deadline. It does not silently apply that event's calibrator to arbitrary deadlines.

Run the one-journey replay, including an independent CPU inference comparison against the saved forecasts:

```powershell
./.venv/Scripts/python.exe -m taxi_arrival.replay_fixture --verify-inference
```

The [fixture contract](docs/DATA_CONTRACT.md#recorded-fixture) shows the expected checkpoints. Run without `--verify-inference` for the saved-forecast JSON alone.

## Datasets and materials

- **Four trajectory datasets:** Porto, San Francisco, Chengdu and Xi’an.
- **Historical weather:** ERA5 through Open-Meteo, matched to each city's own dates/hour. Four downloads from one weather source.
- Qualified inputs, frozen predictions/calibrators and evidence tables for the exact approved notebook.
- All 62 survey-compatible references and the 14 additional methodological PDFs collected for this investigation. The original shared survey paper library is separately maintained; its bibliography entries are here.
- Raw core trajectory inputs are available through `python scripts/fetch_data.py --bundle raw`; use `--bundle all` for both raw and evidence.

Large data/models are **not Git objects**. They are pinned GitHub release assets, with file sizes and SHA256 values in [data/manifest.json](data/manifest.json). All baseline inputs are already present in the owner's local checkout; teammates restore them with the same command. Original acquisition manifests/URLs remain in `data/`.

## Repository map

| Location | Purpose |
|---|---|
| `notebooks/` | Approved executed investigation; new experiments belong under `notebooks/experiments/` |
| `src/taxi_arrival/` | Forecast contract, past-only token features, frozen CPU model, replay fixture, and SQLite query CLI |
| `scripts/` | Restore pinned datasets and execute/export the notebook |
| `app/` | Query Lab interface brief and replay JSON integration instructions |
| `docs/` | Project plan, architecture, setup, decisions, roadmap and baseline provenance |
| `data/` | Tracked manifests/guides; ignored local raw and qualified data |
| `outputs/` | Ignored reproducible prediction/model/cache artifacts |
| `experiments/` | Versioned experiment designs, not large generated results |
| `reports/final/` | Final report (`report/`), class deck and LaTeX slides (`slides/`), shared figures; see its [guide](reports/final/README.md) |
| `reports/` | Supporting findings; `reports/history/` keeps superseded write-ups |
| `design/dispatch-board/` | Slide design system shared with the Query Lab look |
| `tests/` | Python and Node tests, including the report/slides number-sync checks |
| `references/` | Bibliography, source register and collected methods papers |
| `research/legacy/` | Historical adapter/training implementation references; not the default entry point |

## What is established and what remains

The foundation is an exploratory historical benchmark. Every current city release has already been examined; a fresh period/city is needed before confirmatory claims. A supplied recorded endpoint is assumed. Current inputs do not establish future street-route inference, operational traffic, dispatch optimization or a calibrated joint route/time posterior.

Next: expand shared city/context loaders, run the [frozen exploratory transformer calibration protocol](experiments/transformer-local-calibration-v1.md), extend SQLite to an evolving replay clock, and implement Query Lab. The notebook's existing local-calibration evidence comes from the earlier tree experiment. Spatial/CBAM/U-Net/RL experiments are supporting evidence outside the core app.

No software license has been selected for this course repository yet. Dataset/paper rights remain with their respective sources; the manifests preserve attribution rather than granting new redistribution rights.
