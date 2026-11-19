# Setup and reproduction

## 1. Access and clone

The repository and data release are private. Accept the owner's invitation, install Python 3.12, Git and GitHub CLI, then:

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
