# Setup and reproduction

## 0. One-command setup

`./run.sh` (macOS/Linux) or `.\run.ps1` (Windows) runs `scripts/lab.py` with Python 3.12. It does the steps in sections 1 to 3 for you, skipping any whose result is already present and valid:

1. **Environment.** Creates `.venv` and installs `requirements.txt`. A stamp file records the requirements hash, so reruns skip the install.
2. **Evidence.** Runs `scripts/fetch_data.py --bundle evidence`, which first checks all 29 files against `data/manifest.json` and downloads only if one is missing. Download routes, in order: a `--from-dir` folder, a ZIP already in `.cache/downloads/`, `gh release download`, the GitHub REST asset endpoint through `gh api`, and an anonymous HTTPS download (public releases only). Each archive and member is SHA256-checked before extraction, and a changed local file is never overwritten. If every route fails, it exits with code 3 and prints instructions.
3. **Lab database.** Builds `outputs/lab.db` with `--inference` unless the existing file already has the code's schema version, the manifest's release tag and the frozen-model reissue.
4. **Offline pages.** Builds `outputs/query-lab.html` and `outputs/query-lab-classroom.html` with `--verify-inference`, if missing.
5. **Baseline guard.** Queries `lab.db`, and the new `outputs/query-lab.json` receipt when the pages were built, for all 12 city/checkpoint cohorts at 80% and start + 13 minutes, and stops if any eligible or selected count differs from `experiments/results/query-lab-verification.json`.
6. **Server.** Starts `taxi_arrival.lab_server` on 127.0.0.1:8010.

Subprocesses run with `PYTHONPATH=src`, so this checkout's code wins over a stale editable install from another folder.

`--retrain` is the only option that trains anything. It runs `taxi_arrival.transformer_weather` and `taxi_arrival.calibration.reliability_v2` into `outputs/retrain/`, which the lab database does not read, then re-verifies the evidence hashes. Its results are exploratory and need comparing with `experiments/results/eta-reliability-v2/` before they are cited. The lab's weather-on/off panel reads `outputs/transformer-weather-v2-final/`, which is not in the pinned release; without it that panel is empty and the script says so.

Run `./run.sh --help` for every option.

## 1. Access and clone

The repository and its data release are public; pushing branches needs a collaborator invitation from the owner. Install Python 3.12, Git and GitHub CLI, then:

```bash
gh auth login
gh repo clone Jared-Young-26/taxi-arrival-query-lab
cd taxi-arrival-query-lab
```

## 2. Environment

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe scripts/fetch_data.py --bundle evidence
./.venv/Scripts/python.exe -m ipykernel install --user --name taxi-arrival-team --display-name "Taxi Arrival Team"
./.venv/Scripts/python.exe -m jupyterlab
```

macOS/Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/fetch_data.py --bundle evidence
.venv/bin/python -m ipykernel install --user --name taxi-arrival-team --display-name "Taxi Arrival Team"
.venv/bin/python -m jupyterlab
```

Select the matching kernel and run `notebooks/00_final_project.ipynb` top-to-bottom. Saved outputs can be read without running Python; MathJax typesetting in HTML uses an online resource.

## 3. Run or export

From the installed environment, `python scripts/run_notebook.py` executes and exports to `outputs/reproduction/`. `python scripts/run_notebook.py --export-only` renders the approved saved outputs there without executing the notebook. Both commands preserve the tracked notebook and reading copy. The exporter registers the interpreter actually used.

The baseline uses local saved qualified data, frozen predictions and a fitted model. It recalculates metrics/figures, repeats one model inference and checks a database query. It does not download raw releases or retrain every historical comparison.

For a smaller integration check, verify the evidence and run the cohort query and one-journey replay:

```sh
python scripts/fetch_data.py --bundle evidence --verify-only
python -m taxi_arrival --city "Xi'an" --checkpoint 8 --minimum-probability 0.8 --limit 1
python -m taxi_arrival.replay_fixture --verify-inference
```

The expected cohort result is 19,730 stored and 3,198 selected. The [fixture contract](DATA_CONTRACT.md#recorded-fixture) gives expected three-checkpoint results. On Windows, if the `py` launcher does not discover Python 3.12, use the qualified 3.12 interpreter path in the venv creation command. Validate it first with `python --version` if using the interpreter on PATH.

For the four-city lab, follow the [classroom release runbook](CLASSROOM_RELEASE.md). The separate [companion notebook](../notebooks/01_four_city_query_lab.ipynb) exercises the raw CDF, fixed-event calibration, SQLite cohort queries, possible worlds, and evaluation.

## 4. Data choices and offline setup

`python scripts/fetch_data.py --bundle evidence` restores the default notebook inputs and four weather downloads. `--bundle raw` restores all four core raw trajectory releases. `--bundle all` restores both. The command verifies archive/member SHA256 and refuses to silently replace changed local files.

The owner can also share the release ZIP assets in OneDrive. Use `python scripts/fetch_data.py --bundle all --from-dir "PATH_TO_ASSET_FOLDER"`; that avoids a GitHub download while still checking the same hashes. The old all-in-one team ZIP has a different archive layout and is not the input to this command.

The default installed environment is pinned in `requirements.txt`; CPU is sufficient. A fresh installation on every teammate's OS is not yet validated. If an installation fails, retain the package error and use the executed reading copy while resolving it. `research/legacy/` retains raw-decoding/training source for extraction; those complete historic workflows additionally relied on scratch-era files/dependencies, so running those modules directly is not the default reproduction command.
