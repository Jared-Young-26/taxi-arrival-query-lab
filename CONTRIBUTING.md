# Working together

1. Accept the collaborator invitation (needed to push branches), clone the repo and follow [setup](docs/SETUP.md). Report and slides work has its own guide: [reports/final/README.md](reports/final/README.md). AI coding agents start with [AGENTS.md](AGENTS.md).
2. Start from current `main`; create a branch such as `feature/local-calibration`, `feature/query-lab`, or `docs/data-contract`.
3. Keep each pull request focused. Explain what changed, the notebook/evidence it relies on, and which limitations remain.
4. Request another teammate's review before merging. Branch protection is not automatically enabled; review is the initial team convention.
5. Pull the merged `main` before beginning the next branch. Avoid simultaneous edits to the same notebook cell; assign notebook sections or use separate experiment notebooks.

Example:

```bash
git switch main
git pull --ff-only
git switch -c feature/query-lab
git add src app docs
git commit -m "Add the first journey replay view"
git push -u origin feature/query-lab
```

Open a pull request on GitHub. Keep generated data, environments, credentials and model caches out of commits; `.gitignore` handles the common locations. Update code/configuration and provenance together when a model changes. Do not overwrite the v0.1.0 evidence assets: create a new versioned release and update manifests deliberately.

The approved notebook is the baseline narrative. Preserve issued forecasts and distinguish baseline reproduction from new experiments. Record fitting/calibration/evaluation roles, dates, seeds and data hashes for new work. An already examined city is not an untouched holdout.

Update the [roadmap](docs/ROADMAP.md) when a milestone or demo plan changes, the [forecast contract](docs/DATA_CONTRACT.md) when interfaces change, and the [decision log](docs/DECISIONS.md) when experiment scope changes. Include the validating run or result reference in the same pull request.

## Adding teammates

Owner: GitHub repo → **Settings → Collaborators → Add people**, then enter each GitHub username. Read-only repo links do not themselves grant access. Usernames are pending; no invitations have been sent by this setup.
